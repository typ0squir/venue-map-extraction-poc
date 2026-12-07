"""Recover printed CAD faces using source walls and local numbered groups."""
import cv2
import numpy as np

from . import cad_frames as cad, cad_caption_frames as caption
from . import outlined_booths as outline, open_cad_frames as opened
from .narrow_cad_frames import _center,_long_diagonal
from .drawing_clutter import source_boxes


def _printed_row(ink,hsv,box,font):
    x,y,w,h=box;band=min(h-2,int(np.ceil(font*1.6)))
    if band<4:return None
    # Source perimeter and long leader stems are geometry, not caption glyphs.
    source=hsv[y+1:y+1+band,x+1:x+w-1]
    for mask in [ink[y+1:y+1+band,x+1:x+w-1]]+[((source[:,:,2]<v)&(source[:,:,1]<25)).astype(np.uint8) for v in [204,178]]:
        patch=mask.copy()
        vertical=cv2.morphologyEx(patch,cv2.MORPH_OPEN,np.ones((max(3,round(font*1.4)),1),np.uint8))
        patch&=~vertical
        # Padding keeps a printed row distinguishable from its nearby frame.
        _,stats,complete=outline._complete_components(np.pad(patch,1))
        glyphs=[s for i in complete if (s:=stats[i])[4]>=2 and font*.7<=s[3]<=font*1.4 and s[1]<=font*.8]
        if not glyphs:continue
        lo=min(s[0] for s in glyphs);hi=max(s[0]+s[2] for s in glyphs)
        if lo>font or not font*1.5<=hi-lo<=font*8:continue
        if len(glyphs)>=2 and outline._label_shape(glyphs,max(w,int(font*8)),int(font*3)):
            return float(np.median([s[3] for s in glyphs]))
    return None


def _boxes(ink,font):
    """Short lines also propose faces; original source evidence decides later."""
    boxes=set()
    for length in sorted({max(3,2*int(font*f//2)+1) for f in [.6,1,1.8]}):
        h=cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((1,length),np.uint8))
        v=cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((length,1),np.uint8))
        for gap in sorted({1,2*int(font//2)+1,2*int(font)+1}):
            repaired=cv2.morphologyEx(h,cv2.MORPH_CLOSE,np.ones((1,gap),np.uint8))|cv2.morphologyEx(v,cv2.MORPH_CLOSE,np.ones((gap,1),np.uint8))
            cs,hs=cv2.findContours(repaired,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
            if hs is None:continue
            for i,c in enumerate(cs):
                if hs[0,i,3]<0:continue
                x,y,w,hh=box=cv2.boundingRect(c)
                if min(w,hh)<font*1.5 or max(w,hh)>min(w,hh)*16 or cv2.contourArea(c)<w*hh*.5:continue
                boxes.add(box)
    return boxes


def _crossed_frame(box,ink):
    x,y,w,h=box
    lines=cv2.HoughLinesP(ink[y+1:y+h-1,x+1:x+w-1],1,np.pi/180,
        threshold=max(6,round(min(w,h)*.2)),minLineLength=min(w,h)*.5,maxLineGap=1)
    if lines is None:return False
    slopes={int(np.sign((x2-x1)*(y2-y1))) for x1,y1,x2,y2 in lines[:,0]
            if abs(x2-x1)>=w*.3 and abs(y2-y1)>=h*.4}
    strong=any(abs(x2-x1)>w*.65 and abs(y2-y1)>h*.6 for x1,y1,x2,y2 in lines[:,0])
    return strong and {-1,1}<=slopes


def find_detail_frames(image,established,*,prior_boxes=(),observations=None):
    if len(established)<6:return []
    hsv,ink,h,v=cad._source(image);letters=ink&~(h|v)
    anchors=cad._layout_anchors(established,ink,letters,hsv)
    if len(anchors)<6:return []
    font=float(np.median([f for _,f in anchors]));prior=[]
    for b in prior_boxes:
        x,y,w,hh=map(lambda v:int(round(v)),b);box=(x,y,w+1,hh+1)
        if min(x,y)<2 or x+w+2>=ink.shape[1] or y+hh+2>=ink.shape[0]:continue
        height,_=caption._caption(ink,letters,hsv,box,font,255)
        if height is not None and cad._white_face(hsv,box,minimum=.6):anchors.append((box,height))
    caption.find_caption_frames(image,established,observations=prior)
    boxes={tuple(n['bounds']) for n in prior}|_boxes(ink,font)
    gray=(hsv[:,:,1]<25)&(hsv[:,:,2]>102)&(hsv[:,:,2]<219)
    _,_,stats,_=cv2.connectedComponentsWithStats(gray.astype(np.uint8),8)
    cores=[s[:4] for s in stats[1:] if s[2]>=font and s[3]>=font*4 and s[4]/(s[2]*s[3])>.85]
    accepted=[]
    for box in sorted(boxes,key=lambda b:(b[2]*b[3],b)):
        x,y,w,hh=box;note=dict(bounds=list(box))
        def record(reason):
            if observations is not None:observations.append(dict(note,reason=reason))
        if min(x,y)<2 or x+w+2>ink.shape[1] or y+hh+2>ink.shape[0]:continue
        if w<font*3.5 or hh<font*1.5 or max(w,hh)>font*24:record('detail_size');continue
        if hh<font*3:
            if not any(min(abs(y+hh-gy),abs(y-gy-gh))<=3 and max(0,min(x+w,gx+gw)-max(x,gx))>w*.3
                       for gx,gy,gw,gh in cores):record('shallow_without_structure');continue
        profiles=opened._edge_profiles(ink,box);scores=[float(p.mean()) for p in profiles]
        note['source_edge_support']=scores
        if min(scores[:2])<.9 or min(scores[2:])<.35:record('source_edges');continue
        if not all(p[:2].all() and p[-2:].all() for p in profiles):record('source_corners');continue
        printed=_printed_row(ink,hsv,box,font)
        if printed is None:record('caption_row');continue
        patch=hsv[y+2:y+hh-2,x+2:x+w-2]
        white=float(np.mean((patch[:,:,1]<25)&(patch[:,:,2]>240))) if patch.size else 0
        if white<.3:record('white_surface');continue
        if _long_diagonal(box,ink) or _crossed_frame(box,ink):record('diagonal_partition');continue
        note.update(caption_height=printed,white_fraction=white)
        accepted.append((box,note))
    # A caption/leader cannot consume a subrectangle before its whole source
    # face. Reject parents with real complete interior partitions first.
    def partitioned(b):
        x,y,w,hh=b;pad=max(3,round(font*1.6))
        profiles=opened._edge_profiles(ink,b)
        rows=np.flatnonzero(h[y+pad:y+hh-pad,x+2:x+w-2].mean(1)>.8)+pad if hh>pad*2 else []
        return (any(all(p[r-2:r+3].mean()>=.8 for p in profiles[2:]) for r in rows) or
                (w>pad*2 and np.any(v[y:y+hh,x+pad:x+w-pad].mean(0)>.9)))
    filtered=[]
    for b,n in accepted:
        if partitioned(b):
            if observations is not None:observations.append(dict(n,reason='interior_partition'))
        else:filtered.append((b,n))
    accepted=filtered
    result=[]
    # Require an existing layout and repeated, source-certified numbered faces.
    # New faces do not set the hall scale or recursively authorize each other.
    for box,note in sorted(accepted,key=lambda bn:(-bn[0][2]*bn[0][3],bn[0])):
        x,y,w,hh=box
        peers=sum(max(ax-x-w,x-ax-aw,ay-y-hh,y-ay-ah,0)<=font*48 for (ax,ay,aw,ah),f in anchors if abs(f-font)<=font*.5)
        group=sum(opened._box_iou(box,b)<.1 and max(b[0]-x-w,x-b[0]-b[2],b[1]-y-hh,y-b[1]-b[3],0)<=font*8 for b,n in accepted)
        if peers<2 and not (peers>=1 and group>=3):
            if observations is not None:observations.append(dict(note,reason='old_neighbors',peers=peers,group=group))
            continue
        # Measure actual edge centers even when the middle is interrupted by
        # lettering; the observed source corners already certify the sides.
        centers=[_center(hsv[:,:,2],axis,p,start,stop,255) for axis,p,start,stop in
                 [(0,x,y+2,y+hh-2),(0,x+w-1,y+2,y+hh-2),(1,y,x+2,x+w-2),(1,y+hh-1,x+2,x+w-2)]]
        if any(v is None for v in centers):continue
        left,right,top,bottom=[int(np.floor(v+.5)) for v in centers]
        bounds=(left,top,right-left,bottom-top)
        result.append(outline.Outline(*bounds,peers))
        if observations is not None:observations.append(dict(note,reason='accepted',output_bounds=list(bounds),peers=peers,group=group))
    return result


def append_detail_frames(data,image,established):
    notes=[];proposals=find_detail_frames(image,established,prior_boxes=source_boxes(data),observations=notes)
    if not proposals:return data
    evidence={tuple(n['output_bounds']):n for n in notes if n['reason']=='accepted'}
    keys=['outlinedCandidates','outlinedBoothsAdded','outlinedCandidatesBlocked','outlinedBoothAdditions']
    previous={k:data['diagnostics'].get(k) for k in keys}
    outline.append_outlined_booths(data,proposals,image,edge_collisions=True)
    additions=data['diagnostics']['outlinedBoothAdditions']
    for a in additions:
        b=a.get('originalBoundsPixels',a['boundsPixels'])
        a['sourceEvidence']=evidence[tuple(b)]
    for k,v in previous.items():
        if v is None:data['diagnostics'].pop(k,None)
        else:data['diagnostics'][k]=v
    if additions:data['diagnostics'].update(detailCadFrameCandidates=len(proposals),detailCadFrameAdditions=additions)
    return data
