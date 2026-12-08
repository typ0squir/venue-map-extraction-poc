"""Recover a printed cell with an occluded shared edge from two adjacent rows."""
from copy import deepcopy

import cv2
import numpy as np

from . import cad_frames as cad,cad_detail_frames as detail,outlined_booths as outline
from .open_cad_frames import _edge_profiles
from .drawing_clutter import source_boxes
from .render import booth_mask,rings


def append_occluded_frames(data,image,established):
    if len(established)<6:return data
    hsv,ink,h,v=cad._source(image);anchors=cad._layout_anchors(established,ink,ink&~(h|v),hsv)
    if len(anchors)<6:return data
    font=float(np.median([f for _,f in anchors]));boxes=source_boxes(data);changes=[]
    # Work from a frozen set of original rectangular faces. Newly proposed cells
    # cannot extend the lattice or become evidence for another repair.
    prior=[(i,tuple(int(round(z)) for z in b)) for i,b in enumerate(boxes)
           if data['booths'][i]['areaUnits']>=data['booths'][i]['width']*data['booths'][i]['height']*.99]
    candidates=[]
    for i,(x,y,w,hh) in prior:
        if not font*3<=hh<=font*6 or not 1.5*hh<=w<=4.2*hh:continue
        for j,(xx,yy,ww,hhh) in prior:
            if i==j or abs(yy-y-hh)>1 or abs(hhh-hh)>1 or abs(xx-x)>1 or abs(ww-w)>2:continue
            for side in [-1,1]:
                left=x-hh if side<0 else x+w;box=(left,y,hh,hh)
                if min(left,y)<3 or left+hh+3>=ink.shape[1] or y+hh+3>=ink.shape[0]:continue
                # Require observed continuation of the missing row in BOTH old
                # faces; the supplied prediction geometry alone is insufficient.
                if min(_edge_profiles(ink,(x,y,w+1,hh+1))[0].mean(),
                       _edge_profiles(ink,(xx,yy,ww+1,hhh+1))[0].mean())<.95:continue
                for k,(bx,by,bw,bh) in prior:
                    if abs(bx-left)>1 or abs(bw-hh)>1 or not 1<=y+hh-by<=max(2,font*.5):continue
                    if abs(by+bh-(y+2*hh))>2:continue
                    profiles=_edge_profiles(ink,(left,y,hh+1,hh+1));scores=[float(p.mean()) for p in profiles]
                    if scores[0]<.95 or min(scores[2:])<.65 or scores[1]>.5:continue
                    if not all(p[:max(3,round(font))].all() for p in profiles[2:]):continue
                    if detail._printed_row(ink,hsv,(left,y,hh+1,hh+1),font) is None:continue
                    # Dark company print must cross the occluded row and side;
                    # blank openings never authorize a completed rectangle.
                    band=ink[y+hh-round(font):y+hh+1,left-round(font):left+hh]
                    if band.mean()<.25 or band[:,:round(font)].mean()<.15:continue
                    core=hsv[y+2:y+hh-2,left+2:left+hh-2]
                    if np.mean((core[:,:,1]<25)&(core[:,:,2]>240))<.25:continue
                    new_below=(bx,y+hh,bw,by+bh-y-hh)
                    if detail._printed_row(ink,hsv,(new_below[0],new_below[1],new_below[2]+1,new_below[3]+1),font) is None:continue
                    candidates.append((box,k,new_below,dict(row_anchors=[i,j],source_edge_support=scores,caption_height=font)))
    if not candidates:return data
    result=deepcopy(data);unit=data['hall']['unitSizePixels'];origin=np.asarray(data['hall']['originPixels'])
    coverage=cad._coverage(result,image.shape)
    for box,k,new_below,evidence in candidates:
        left,y,w,hh=box
        b=result['booths'][k];polys=[(np.asarray(p)+[b['x'],b['y']])*unit+origin for p in rings(b)]
        old_mask=booth_mask(dict(x=0,y=0,polygons=[p.tolist() for p in polys]),image.shape,1)>0
        coverage-=old_mask.astype(np.uint16)
        if coverage[y:y+hh,left:left+w].any():coverage+=old_mask.astype(np.uint16);continue
        bx,by,bw,bh=new_below;prior_booth=deepcopy(b);ww=round(bw/unit,6);height=round(bh/unit,6)
        b.update(x=round((bx-origin[0])/unit,6),y=round((by-origin[1])/unit,6),width=ww,height=height,
                 polygons=[[[0,0],[ww,0],[ww,height],[0,height]]],areaUnits=round(bw*bh/unit**2,6))
        coverage[by:by+bh,bx:bx+bw]+=1
        keys=['outlinedCandidates','outlinedBoothsAdded','outlinedCandidatesBlocked','outlinedBoothAdditions']
        saved={key:result['diagnostics'].get(key) for key in keys};n=len(result['booths'])
        outline.append_outlined_booths(result,[outline.Outline(*box,2)],image,edge_collisions=False)
        assert len(result['booths'])==n+1
        for key,value in saved.items():
            if value is None:result['diagnostics'].pop(key,None)
            else:result['diagnostics'][key]=value
        coverage[y:y+hh,left:left+w]+=1
        changes.append(dict(candidateIndex=n,boundsPixels=list(box),adjustedBoothIndex=k,
            adjustedBoothId=b['id'],beforeBooth=prior_booth,afterBooth=deepcopy(b),**evidence))
    if changes:result['diagnostics']['occludedCadFrameAdditions']=changes
    return result
