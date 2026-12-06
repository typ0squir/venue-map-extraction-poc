"""Recover neutral CAD faces using repeated corner captions and source strokes.

This stage does not establish the hall scale or use newly recovered faces as
anchors. Complete corner print establishes the document convention; attached
small print needs that convention, old neighbors and stronger closed walls.
"""
import cv2
import numpy as np

from . import outlined_booths as outline
from .drawing_clutter import source_boxes
from .render import booth_mask, rings


def _source(image):
    hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV)
    white=float(np.percentile(hsv[:,:,2],95))
    ink=((hsv[:,:,2]<white*.94)&(hsv[:,:,1]<=30)).astype(np.uint8)
    length=max(8,round(min(ink.shape)*.004))
    horizontal=cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((1,length),np.uint8))
    vertical=cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((length,1),np.uint8))
    return hsv,ink,horizontal,vertical


def _corner_caption(ink,box):
    """Measure whole short print starting just inside the upper-left corner."""
    x,y,w,h=box;patch=ink[y:y+h,x:x+w]
    _,stats,complete=outline._complete_components(patch)
    glyphs=[s for i in complete if (s:=stats[i])[4]>=2 and 3<=s[3]<=h*.35
            and s[1]<=max(2,s[3]*.7+.5) and s[0]<w*.65 and s[4]<s[2]*s[3]*.9]
    if not glyphs:return None
    height=float(np.median([s[3] for s in glyphs]));left=min(s[0] for s in glyphs)
    right=max(s[0]+s[2] for s in glyphs)
    # Raster scaling can round the caption offset and height in opposite
    # directions. Half a pixel accounts for that quantization.
    if left>max(2,height*.7+.5) or right-left<height*2:return None
    if not outline._label_shape(glyphs,w,h):return None
    return height


def _raw(r):
    inset=int(r.inset_frame)
    return r.x-inset,r.y-inset,r.w+1+inset,r.h+1+inset


def _anchors(established,ink,hsv):
    result=[]
    for r in established:
        box=_raw(r);height=_corner_caption(ink,box)
        if height is not None and _white_face(hsv,box):result.append((box,height))
    return result


def _layout_anchors(established,ink,lettering,hsv):
    anchors=_anchors(established,ink,hsv)
    if len(anchors)<6:return []
    complete=list(anchors);known={box for box,_ in anchors}
    for r in established:
        box=_raw(r)
        if box in known:continue
        font=_corner_caption(lettering,box)
        if font is None or min(r.w,r.h)>font*6 or not _white_face(hsv,box,minimum=.6):continue
        if sum(abs(height-font)<=max(1,height*.2) for _,height in complete)>=6:anchors.append((box,font))
    return anchors


def _white_face(hsv,box,minimum=.75):
    x,y,w,h=box;patch=hsv[y+2:y+h-2,x+2:x+w-2]
    return bool(patch.size and np.mean((patch[:,:,1]<25)&(patch[:,:,2]>240))>=minimum)


def _support(box,height,anchors):
    x,y,w,h=box;count=0
    for (bx,by,bw,bh),font in anchors:
        if abs(font-height)>max(1,font*.2):continue
        gap=max(bx-x-w,x-bx-bw,by-y-h,y-by-bh,0)
        if gap>min(w,h,bw,bh)*8:continue
        count+=1
    return count if count>=3 else 0


def _coverage(data,shape):
    unit=data['hall']['unitSizePixels'];origin=np.asarray(data['hall']['originPixels'])
    coverage=np.zeros(shape[:2],np.uint16)
    for b in data['booths']:
        points=[(np.asarray(p)+[b['x'],b['y']])*unit+origin for p in rings(b)]
        lo=np.maximum(0,np.floor(np.concatenate(points).min(0))).astype(int)
        hi=np.minimum([shape[1],shape[0]],np.ceil(np.concatenate(points).max(0))).astype(int)
        if np.any(hi<=lo):continue
        coverage[lo[1]:hi[1],lo[0]:hi[0]]+=(booth_mask(dict(x=0,y=0,polygons=[(p-lo).tolist() for p in points]),(hi[1]-lo[1],hi[0]-lo[0]),1)>0).astype(np.uint16)
    return coverage


def _stroke_edges(hsv,box):
    """Snap measured stroke centers to native integer edges, with ties upward.

    A two-pixel stroke is centered between pixels; a one-pixel stroke is
    centered on a pixel. Use all four source sides, not a uniform erosion or
    expansion of the previous mask. Integer endpoints serialize consistently.
    """
    x,y,w,h=box;pad=max(2,round(min(w,h)*.25))
    if min(x,y)<1 or x+w>=hsv.shape[1] or y+h>=hsv.shape[0]:return None
    bands=[hsv[y+pad:y+h-pad,x-1:x+2,2],hsv[y-1:y+2,x+pad:x+w-pad,2].T,
           hsv[y+pad:y+h-pad,x+w-2:x+w+1,2],hsv[y+h-2:y+h+1,x+pad:x+w-pad,2].T]
    edges=[]
    for band,position in zip(bands,[x,y,x+w-1,y+h-1]):
        weights=(255-band).astype(float);strong=weights[:,1]>175
        if strong.mean()<.85:return None
        offset=np.median((weights[strong]*[-1,0,1]).sum(1)/weights[strong].sum(1))+.5
        edges.append(int(np.floor(position+offset+.5)))
    left,top,right,bottom=edges
    return left,top,right-left,bottom-top


def reconcile_cad_edges(data,image,established):
    """Keep the normal half-open source edge on small, corner-labeled CAD faces."""
    if len(established)<6:return data
    hsv,ink,horizontal,vertical=_source(image)
    # A line-connected caption cannot establish this document convention.
    anchors=_anchors(established,ink,hsv)
    if len(anchors)<6:return data
    lettering=ink&~(horizontal|vertical);coverage=_coverage(data,image.shape)
    boxes=source_boxes(data);unit=data['hall']['unitSizePixels'];origin=np.asarray(data['hall']['originPixels']);changes=[]
    for r in established:
        if not r.leading_inset:continue
        raw=_raw(r);height=_corner_caption(lettering,raw)
        if height is None or min(r.w,r.h)>height*4 or not _white_face(hsv,raw,minimum=.6):continue
        # Small faces can share a printed-code size without sharing the large
        # exhibition module. The old repeated layout already validated them.
        if sum(abs(font-height)<=max(1,font*.2) for _,font in anchors)<6:continue
        indices=[i for i,b in enumerate(boxes) if np.max(np.abs(np.asarray(b)-[r.x,r.y,r.w,r.h]))<.05]
        if len(indices)!=1:continue
        b=data['booths'][indices[0]];polygons=rings(b)
        if len(polygons)!=1 or len(polygons[0])!=4 or abs(b['areaUnits']-b['width']*b['height'])>1e-3:continue
        proposal=_stroke_edges(hsv,raw)
        if proposal is None or proposal==(r.x,r.y,r.w,r.h):continue
        i=indices[0];x,y,w,h=proposal
        if min(w,h)<=0 or max(abs(x-r.x),abs(y-r.y),abs(x+w-r.x-r.w),abs(y+h-r.y-r.h))>1:continue
        hx,hy,hw,hh=data['hall']['boundsPixels']
        if x<max(hx,origin[0]) or y<max(hy,origin[1]) or x+w>hx+hw or y+h>hy+hh:continue
        occupied=coverage[y:y+h,x:x+w].copy()
        lx=max(x,r.x);ly=max(y,r.y);rx=min(x+w,r.x+r.w);by=min(y+h,r.y+r.h)
        occupied[ly-y:by-y,lx-x:rx-x]-=1
        if occupied.any():continue
        booth=dict(data['booths'][i]);ww=round(w/unit,6);hh=round(h/unit,6)
        booth.pop('cells',None)
        booth.update(x=round((x-origin[0])/unit,6),y=round((y-origin[1])/unit,6),width=ww,height=hh,
            polygons=[[[0,0],[ww,0],[ww,hh],[0,hh]]],areaUnits=round(w*h/unit**2,6))
        data['booths'][i]=booth
        coverage[r.y:r.y+r.h,r.x:r.x+r.w]-=1;coverage[y:y+h,x:x+w]+=1
        changes.append(dict(candidateIndex=i,beforeBoundsPixels=[r.x,r.y,r.w,r.h],afterBoundsPixels=[x,y,w,h],captionHeight=height))
    if changes:data['diagnostics']['cadEdgeReconciliations']=changes
    return data


def find_cad_frames(image,established):
    if len(established)<6:return []
    hsv,ink,horizontal,vertical=_source(image);lettering=ink&~(horizontal|vertical)
    anchors=_layout_anchors(established,ink,lettering,hsv)
    if len(anchors)<6:return []
    contours,hierarchy=cv2.findContours(horizontal|vertical,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
    if hierarchy is None:return []
    result=[]
    for i,c in enumerate(contours):
        if hierarchy[0,i,3]<0:continue
        x,y,w,h=box=cv2.boundingRect(c)
        if min(w,h)<12 or max(w,h)>min(w,h)*16 or cv2.contourArea(c)<w*h*.85:continue
        if any(max(0,min(x+w,r.x+r.w)-max(x,r.x))*max(0,min(y+h,r.y+r.h)-max(y,r.y))>.1*min(w*h,r.w*r.h) for r in established):continue
        height=_corner_caption(ink,box);attached=height is None
        if attached:height=_corner_caption(lettering,box)
        if height is None or (attached and min(w,h)>height*6):continue
        if not _white_face(hsv,box,minimum=.6 if attached else .75):continue
        count=_support(box,height,anchors)
        if not count:continue
        pad=max(2,round(min(w,h)*.1))
        edges=[ink[y:y+2,x+pad:x+w-pad],ink[y+h-2:y+h,x+pad:x+w-pad],
               ink[y+pad:y+h-pad,x:x+2].T,ink[y+pad:y+h-pad,x+w-2:x+w].T]
        if min(np.any(e,axis=0).mean() for e in edges)<(.95 if attached else .85):continue
        if outline._diagonal_divider(box,ink):continue
        bounds=_stroke_edges(hsv,box) if min(w,h)<=height*6 else None
        if bounds is None:bounds=(x,y,w-1,h-1)
        result.append(outline.Outline(*bounds,count))
    return sorted(result,key=lambda r:(r.y,r.x))


def append_cad_frames(data,image,established):
    proposals=find_cad_frames(image,established)
    if not proposals:return data
    old={k:data['diagnostics'].get(k) for k in ['outlinedCandidates','outlinedBoothsAdded','outlinedCandidatesBlocked','outlinedBoothAdditions']}
    outline.append_outlined_booths(data,proposals,image,edge_collisions=False)
    additions=data['diagnostics']['outlinedBoothAdditions']
    for k,v in old.items():
        if v is None:data['diagnostics'].pop(k,None)
        else:data['diagnostics'][k]=v
    data['diagnostics']['cadFrameCandidates']=len(proposals)
    data['diagnostics']['cadFrameAdditions']=additions
    return data
