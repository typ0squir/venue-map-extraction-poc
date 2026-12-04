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


def _contrast_label(core,hsv_core,white,w,h):
    """Recheck blurred lettering without making clipped components complete.

    Pale antialiasing can join a short booth code into a dense solid-looking
    component. Strong ink may expose its strokes and counters again. Restrict
    the retry to components already wholly inside the original frame; lowering
    ink sensitivity must not disconnect a clipped caption from the frame.
    """
    labels,stats,complete=_complete_components(core)
    eligible=[i for i in complete if 3<=stats[i,3]<=h*.5 and stats[i,2]<w and stats[i,4]>=6]
    if not eligible:return False
    strong=((hsv_core[:,:,2]<white*.65)|(hsv_core[:,:,1]>128))&np.isin(labels,eligible)
    _,strong_stats,indices=_complete_components(strong.astype(np.uint8))
    return _label_shape([strong_stats[i] for i in indices],w,h)


def find_outlined_booths(image, *, contrast_labels=True):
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
    raw=[];contrast_supported=set()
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
            if not contrast_labels or not _contrast_label(core,hsv[y+1:y+h-1,x+1:x+w-1],white,w,h):continue
            contrast_supported.add((int(x),int(y),int(w),int(h)))
        raw.append((int(x),int(y),int(w),int(h)))
    adjacency=[]
    for i,(x,y,w,h) in enumerate(raw):
        adjacency.append([j for j,(bx,by,bw,bh) in enumerate(raw) if i!=j and
            abs(w-bw)<=w*.18 and abs(h-bh)<=h*.18 and
            ((abs(x-bx)<=w*.2 and abs(y-by)<h*8) or
             (abs(y-by)<=h*.2 and abs(x-bx)<w*8))])
    selected=[]
    for i,(x,y,w,h) in enumerate(raw):
        if len(adjacency[i])<2:continue
        seen={i};todo=[i]
        while todo:
            for j in adjacency[todo.pop()]:
                if j not in seen:seen.add(j);todo.append(j)
        if len(seen)<4:continue
        if any(bx<=x and by<=y and bx+bw>=x+w and by+bh>=y+h and
               w*h*2<bw*bh<ink.size*.1 for bx,by,bw,bh in raw):continue
        selected.append(Outline(x,y,w-1,h-1,len(adjacency[i]),(x,y,w,h) in contrast_supported))
    if not selected:return []
    typical=float(np.median([min(r.w,r.h) for r in selected]))
    return sorted([r for r in selected if min(r.w,r.h)>=typical*.4],key=lambda r:(r.y,r.x))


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
    data['hall']['cols']=max(data['hall']['cols'],int(np.ceil(max(b['x']+b['width'] for b in data['booths']))))
    data['hall']['rows']=max(data['hall']['rows'],int(np.ceil(max(b['y']+b['height'] for b in data['booths']))))
    data['diagnostics'].update(outlinedCandidates=len(outlines),outlinedBoothsAdded=len(added),
                               outlinedCandidatesBlocked=blocked,outlinedBoothAdditions=added)
    return data
