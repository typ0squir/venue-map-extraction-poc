"""Repeated, labeled light booth interiors enclosed by orthogonal source lines."""
from dataclasses import dataclass

import cv2
import numpy as np

from .render import booth_mask,rings


@dataclass(frozen=True)
class Outline:
    x: int
    y: int
    w: int
    h: int
    peers: int
    contrast_label: bool = False
    adaptive_label: bool = False
    mixed_layout: bool = False
    inset_frame: bool = False


def _label_shape(complete,w,h):
    glyphs=[s for s in complete if 2<=s[3]<=h*.5 and s[2]<=w*.5 and
            s[4]>=2 and s[4]<s[2]*s[3]*.9]
    connected=any(ww>=hh*1.5 and 3<=hh<=h*.5 and ww<w and
                  6<=area<ww*hh*.8 for _,_,ww,hh,area in complete)
    return len(glyphs)>=2 or connected


def _complete_components(mask):
    _,labels,stats,_=cv2.connectedComponentsWithStats(mask,connectivity=8)
    complete=[i for i,s in enumerate(stats) if i and s[0]>0 and s[1]>0 and
              s[0]+s[2]<mask.shape[1] and s[1]+s[3]<mask.shape[0]]
    return labels,stats,complete


def _contrast_label(core,hsv_core,white,w,h, *, adaptive=False):
    """Recheck blurred lettering without making clipped components complete.

    Pale antialiasing can join a short booth code into a dense solid-looking
    component. Strong ink may expose its strokes and counters again. Restrict
    the retry to components already wholly inside the original frame; lowering
    ink sensitivity must not disconnect a clipped caption from the frame.
    """
    labels,stats,complete=_complete_components(core)
    eligible=[i for i in complete if 3<=stats[i,3]<=h*.5 and stats[i,2]<w and stats[i,4]>=6]
    if not eligible:return False
    supported=np.isin(labels,eligible)
    if adaptive:
        # Estimate a stroke/core threshold from the already complete lettering.
        # A fixed high saturation discards muted teal or gold print entirely.
        strength=np.maximum(np.clip(white-hsv_core[:,:,2].astype(float),0,255),hsv_core[:,:,1]).astype(np.uint8)
        threshold,_=cv2.threshold(strength[supported],0,255,cv2.THRESH_BINARY|cv2.THRESH_OTSU)
        strong=(strength>threshold)&supported
    else:strong=((hsv_core[:,:,2]<white*.65)|(hsv_core[:,:,1]>128))&supported
    _,strong_stats,indices=_complete_components(strong.astype(np.uint8))
    return _label_shape([strong_stats[i] for i in indices],w,h)


def _mixed_support(box,anchors,hsv):
    """Require nearby established faces on the same modular colored layout."""
    x,y,w,h=box;support=[]
    def frame_color(b):
        xx,yy,ww,hh=b
        samples=np.concatenate([hsv[yy,xx:xx+ww],hsv[yy+hh-1,xx:xx+ww],
                                hsv[yy:yy+hh,xx],hsv[yy:yy+hh,xx+ww-1]])
        return np.median(samples,axis=0)
    color=frame_color(box)
    for other in anchors:
        bx,by,bw,bh=other;uw=bw-1;uh=bh-1;tol=max(1.5,min(uw,uh)*.08)
        if not (1<=round((w-1)/uw)<=8 and 1<=round((h-1)/uh)<=8):continue
        if abs((w-1)-round((w-1)/uw)*uw)>tol or abs((h-1)-round((h-1)/uh)*uh)>tol:continue
        if max(bx-x-w,x-bx-bw,0)>uw*4 or max(by-y-h,y-by-bh,0)>uh*4:continue
        aligned_x=min(abs(a-b) for a in [x,x+w-1] for b in [bx,bx+bw-1])<=tol
        aligned_y=min(abs(a-b) for a in [y,y+h-1] for b in [by,by+bh-1])<=tol
        if not (aligned_x or aligned_y):continue
        other_color=frame_color(other);hue=abs(color[0]-other_color[0]);hue=min(hue,180-hue)
        if (color[1]>30)!=(other_color[1]>30) or (color[1]>30 and hue>12):continue
        support.append((aligned_x,aligned_y))
    return len(support) if len(support)>=3 and any(a for a,b in support) and any(b for a,b in support) else 0


def _thin_frame_inset(box,ink):
    """Use the open interior of a crisp one-pixel frame, symmetrically.

    A contour includes the left/top stroke while its exclusive end omits the
    right/bottom stroke. Exclude all four strokes only with strong evidence of
    a one-pixel border and a bounded area change; do not erode blurry frames.
    """
    x,y,w,h=box
    if x<1 or y<1 or x+w>=ink.shape[1] or y+h>=ink.shape[0]:return False
    if (w-2)*(h-2)<(w-1)*(h-1)*.9:return False
    trim=max(2,round(min(w,h)*.2))
    bands=[ink[y-1:y+2,x+trim:x+w-trim],ink[y+h-2:y+h+1,x+trim:x+w-trim],
           ink[y+trim:y+h-trim,x-1:x+2].T,ink[y+trim:y+h-trim,x+w-2:x+w+1].T]
    return all(np.mean((b[1]>0)&(b[0]==0)&(b[2]==0))>=.85 for b in bands)


def find_outlined_booths(image, *, contrast_labels=True, adaptive_labels=True, mixed_sizes=True, inset_frames=True):
    """Require closed rectangles, interior lettering and repeated nearby sizes.

    Connected lettering is allowed, but blank furniture, solid blocks, nested
    faces and isolated boxes do not establish a booth layout. No OCR or map ID
    is used. The contour's inclusive maximum becomes an exclusive pixel edge,
    so neighboring faces do not both occupy their shared source stroke.
    """
    hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV)
    white=float(np.percentile(hsv[:,:,2],95))
    ink=((hsv[:,:,2]<white*.94)|(hsv[:,:,1]>30)).astype(np.uint8)
    length=max(8,round(min(ink.shape)*.004))
    horizontal=cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((1,length),np.uint8))
    vertical=cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((length,1),np.uint8))
    contours,hierarchy=cv2.findContours(horizontal|vertical,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
    raw=[];contrast_supported=set();adaptive_supported=set()
    if hierarchy is None:return []
    for index,contour in enumerate(contours):
        if hierarchy[0,index,3]<0:continue
        x,y,w,h=cv2.boundingRect(contour)
        if (min(w,h)<max(10,min(ink.shape)*.003) or max(w,h)>min(w,h)*8 or
                cv2.contourArea(contour)<w*h*.85):continue
        patch=hsv[y:y+h,x:x+w]
        strong=(patch[:,:,2]<white*.8)|(patch[:,:,1]>30)
        edges=[np.any(p,axis=axis).mean() for p,axis in
               [(strong[:2],0),(strong[-2:],0),(strong[:,:2],1),(strong[:,-2:],1)]]
        if min(edges)<.8:continue
        band=max(2,round(min(w,h)*.08))
        core=ink[y+band:y+h-band,x+band:x+w-band]
        if not .015<=float(core.mean())<=.35:continue
        # Background grids can cut a large caption into letter-like pieces.
        # Require complete components inside the frame, using only a one-pixel
        # inset so small booth numbers placed near a border are still legible.
        core=ink[y+1:y+h-1,x+1:x+w-1]
        _,stats,indices=_complete_components(core)
        if not _label_shape([stats[i] for i in indices],w,h):
            if contrast_labels and _contrast_label(core,hsv[y+1:y+h-1,x+1:x+w-1],white,w,h):
                contrast_supported.add((int(x),int(y),int(w),int(h)))
            elif contrast_labels and adaptive_labels and _contrast_label(core,hsv[y+1:y+h-1,x+1:x+w-1],white,w,h,adaptive=True):
                adaptive_supported.add((int(x),int(y),int(w),int(h)))
            else:continue
        raw.append((int(x),int(y),int(w),int(h)))
    adjacency=[]
    for i,(x,y,w,h) in enumerate(raw):
        adjacency.append([j for j,(bx,by,bw,bh) in enumerate(raw) if i!=j and
            abs(w-bw)<=w*.18 and abs(h-bh)<=h*.18 and
            ((abs(x-bx)<=w*.2 and abs(y-by)<h*8) or
             (abs(y-by)<=h*.2 and abs(x-bx)<w*8))])
    selected=[];eligible=[]
    for i,(x,y,w,h) in enumerate(raw):
        if any(bx<=x and by<=y and bx+bw>=x+w and by+bh>=y+h and
               w*h*2<bw*bh<ink.size*.1 for bx,by,bw,bh in raw):continue
        eligible.append(i)
        if len(adjacency[i])<2:continue
        seen={i};todo=[i]
        while todo:
            for j in adjacency[todo.pop()]:
                if j not in seen:seen.add(j);todo.append(j)
        if len(seen)<4:continue
        selected.append(i)
    if not selected:return []
    anchors=[raw[i] for i in selected];mixed={}
    if mixed_sizes:
        for i in eligible:
            if i in selected:continue
            count=_mixed_support(raw[i],anchors,hsv)
            if count:mixed[i]=count
    typical=float(np.median([min(w-1,h-1) for x,y,w,h in anchors]));result=[]
    for i in selected+list(mixed):
        x,y,w,h=raw[i]
        if min(w-1,h-1)<typical*.4:continue
        inset=inset_frames and _thin_frame_inset(raw[i],ink)
        result.append(Outline(x+int(inset),y+int(inset),w-1-int(inset),h-1-int(inset),
            mixed.get(i,len(adjacency[i])),raw[i] in contrast_supported,raw[i] in adaptive_supported,i in mixed,bool(inset)))
    return sorted(result,key=lambda r:(r.y,r.x))


def append_outlined_booths(data,outlines,image):
    """Add only unoccupied faces, preserving all previous booth geometry/IDs."""
    unit=data['hall']['unitSizePixels'];origin=data['hall']['originPixels']
    coverage=np.zeros(image.shape[:2],np.uint8)
    for booth in data['booths']:
        polygons=[(np.asarray(p)+[booth['x'],booth['y']])*unit+origin for p in rings(booth)]
        points=np.concatenate(polygons)
        left,top=np.maximum(0,np.floor(points.min(axis=0))).astype(int)
        right,bottom=np.minimum([image.shape[1],image.shape[0]],np.ceil(points.max(axis=0))).astype(int)
        if right<=left or bottom<=top:continue
        mask=booth_mask(dict(x=0,y=0,polygons=[(p-[left,top]).tolist() for p in polygons]),
                        (bottom-top,right-left),1)
        coverage[top:bottom,left:right]|=mask
    added=[];blocked=0
    hx,hy,hw,hh=data['hall']['boundsPixels']
    for r in outlines:
        if (r.x<max(hx,origin[0]) or r.y<max(hy,origin[1]) or r.x+r.w>hx+hw or r.y+r.h>hy+hh):
            blocked+=1;continue
        if coverage[r.y:r.y+r.h,r.x:r.x+r.w].any():blocked+=1;continue
        # Native integer edges stay away from pixel centers after serialization.
        w=round(r.w/unit,4);h=round(r.h/unit,4)
        color=np.median(image[r.y:r.y+r.h,r.x:r.x+r.w].reshape(-1,3),axis=0).astype(int)
        index=len(data['booths'])
        data['booths'].append(dict(id=f'booth_{index}',x=round((r.x-origin[0])/unit,4),
            y=round((r.y-origin[1])/unit,4),width=w,height=h,polygons=[[[0,0],[w,0],[w,h],[0,h]]],
            areaUnits=round(r.w*r.h/(unit*unit),4),color='#{:02x}{:02x}{:02x}'.format(*color[::-1]),
            name='',description=''))
        coverage[r.y:r.y+r.h,r.x:r.x+r.w]=255
        added.append(dict(candidateIndex=index,boundsPixels=[r.x,r.y,r.w,r.h],peerCount=r.peers))
        if r.contrast_label:added[-1]['labelEvidence']='contrast_retry'
        if r.adaptive_label:added[-1]['labelEvidence']='adaptive_contrast'
        if r.mixed_layout:added[-1]['layoutEvidence']='mixed_size_neighbors'
        if r.inset_frame:added[-1]['boundaryEvidence']='thin_frame_interior'
    data['hall']['cols']=max(data['hall']['cols'],int(np.ceil(max(b['x']+b['width'] for b in data['booths']))))
    data['hall']['rows']=max(data['hall']['rows'],int(np.ceil(max(b['y']+b['height'] for b in data['booths']))))
    data['diagnostics'].update(outlinedCandidates=len(outlines),outlinedBoothsAdded=len(added),
                               outlinedCandidatesBlocked=blocked,outlinedBoothAdditions=added)
    return data
