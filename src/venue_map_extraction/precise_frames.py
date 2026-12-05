"""Conservative source-frame retries after the established extraction stages."""
from copy import deepcopy

import cv2
import numpy as np

from . import outlined_booths as base


def _edge_label(core,ink,box):
    """An intact caption may touch the one-pixel inset, but not continue outside.

    Inspect the original neighboring pixels after excluding full-height source
    frame columns. Never disconnect a caption by erasing weak ink or accept a
    word clipped on both sides by a background grid.
    """
    x,y,w,h=box;_,stats,_=base._complete_components(core)
    for sx,sy,ww,hh,area in stats[1:]:
        left=sx==0;right=sx+ww==core.shape[1]
        if left==right or sy<2 or sy+hh>core.shape[0]-2:continue
        if not base._label_shape([[sx,sy,ww,hh,area]],w,h):continue
        pad=max(4,round(hh*.8))
        if x<pad or x+w+pad>=ink.shape[1]:continue
        outside=ink[y+1:y+h-1,x-pad:x] if left else ink[y+1:y+h-1,x+w:x+w+pad]
        columns=np.flatnonzero(outside.mean(0)<.8)
        if not len(columns):continue
        # Neighboring booths may have labels on the same baseline. Inspect the
        # nearest non-frame column, not an entire neighboring caption.
        nearest=columns[-1] if left else columns[0]
        if np.count_nonzero(outside[sy:sy+hh,nearest])>max(1,hh*.1):continue
        return True
    return False


def _dense_stems(complete):
    """A dense short digit run needs a separate irregular glyph on its baseline."""
    for x,y,w,h,a in complete:
        if not (3<=h and 1.2<=w/h<=2.2 and .8<=a/(w*h)<.97):continue
        for xx,yy,ww,hh,aa in complete:
            if xx+ww>x or x-xx-ww>h*.5:continue
            if .8<=hh/h<=1.2 and abs((yy+hh/2)-(y+h/2))<=h*.2 and 2<=ww<=h*.7 and .2<aa/(ww*hh)<.8:
                return True
    return False


def _frame_color(hsv,box):
    x,y,w,h=box
    return np.median(np.concatenate([hsv[y,x:x+w],hsv[y+h-1,x:x+w],hsv[y:y+h,x],hsv[y:y+h,x+w-1]]),axis=0)


def _same_color(a,b):
    d=abs(a[0]-b[0])
    return (a[1]>30)==(b[1]>30) and (a[1]<=30 or min(d,180-d)<=12)


def _attached_strips(boxes,anchors,hsv):
    """Three adjacent short faces must share full edges with two old booths."""
    colors=[_frame_color(hsv,b) for b in boxes];ac=[_frame_color(hsv,b) for b in anchors]
    graph={i:set() for i in range(len(boxes))};touch={i:set() for i in graph}
    for i,(x,y,w,h) in enumerate(boxes):
        if not .5<=h/w<=.9:continue
        tol=max(1.5,min(w,h)*.08)
        for j,(xx,yy,ww,hh) in enumerate(anchors):
            if not _same_color(colors[i],ac[j]):continue
            overlap=min(x+w-1,xx+ww-1)-max(x,xx)
            if overlap>=min(w-1,ww-1)*.8 and min(abs(y+h-1-yy),abs(yy+hh-1-y))<=tol:
                touch[i].add(j)
        for j in range(i):
            xx,yy,ww,hh=boxes[j]
            if not .5<=hh/ww<=.9 or not _same_color(colors[i],colors[j]):continue
            if abs(w-ww)>w*.12 or abs(h-hh)>h*.12 or abs(y-yy)>tol:continue
            if min(abs(x+w-1-xx),abs(xx+ww-1-x))<=tol:
                graph[i].add(j);graph[j].add(i)
    accepted=set();unseen=set(graph)
    while unseen:
        seed=unseen.pop();component={seed};todo=[seed]
        while todo:
            for j in graph[todo.pop()]:
                if j in unseen:unseen.remove(j);component.add(j);todo.append(j)
        if len(component)>=3 and all(touch[i] for i in component) and len(set().union(*(touch[i] for i in component)))>=2:
            accepted.update(component)
    return accepted


def find_precise_frames(image,established):
    hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);white=float(np.percentile(hsv[:,:,2],95))
    gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY);length=max(8,round(min(gray.shape)*.004))
    anchors=[(r.x-int(r.inset_frame),r.y-int(r.inset_frame),r.w+1+int(r.inset_frame),r.h+1+int(r.inset_frame)) for r in established]
    if not anchors:return []
    result=[]
    for local in [False,True]:
        ink=cv2.adaptiveThreshold(gray,1,cv2.ADAPTIVE_THRESH_GAUSSIAN_C,cv2.THRESH_BINARY_INV,3*length|1,white*.025) if local else ((hsv[:,:,2]<white*.94)|(hsv[:,:,1]>30)).astype(np.uint8)
        lines=cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((1,length),np.uint8))|cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((length,1),np.uint8))
        contours,hierarchy=cv2.findContours(lines,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
        if hierarchy is None:continue
        boxes=[];weak=[];background=[]
        for i,c in enumerate(contours):
            if hierarchy[0,i,3]<0:continue
            x,y,w,h=box=tuple(map(int,cv2.boundingRect(c)))
            if min(w,h)<max(10,min(gray.shape)*.003) or max(w,h)>min(w,h)*8 or cv2.contourArea(c)<w*h*.85:continue
            patch=hsv[y:y+h,x:x+w];strong=(patch[:,:,2]<white*.8)|(patch[:,:,1]>30)
            if min(np.any(p,axis=axis).mean() for p,axis in [(strong[:2],0),(strong[-2:],0),(strong[:,:2],1),(strong[:,-2:],1)])<.8:continue
            band=max(2,round(min(w,h)*.08))
            if not .015<=ink[y+band:y+h-band,x+band:x+w-band].mean()<=.35:continue
            core=ink[y+1:y+h-1,x+1:x+w-1];_,stats,indices=base._complete_components(core)
            complete=[stats[k] for k in indices]
            regular=base._label_shape(complete,w,h) or base._contrast_label(core,patch[1:-1,1:-1],white,w,h,adaptive=True) or base._source_label(ink[y:y+h,x:x+w],patch,white,w,h)
            retry=_edge_label(core,ink,box) or _dense_stems(complete)
            if not (regular or retry):continue
            if base._diagonal_divider(box,ink):continue
            if local:
                pixels=image[y+2:y+h-2,x+2:x+w-2].reshape(-1,3).astype(float);surface=np.median(pixels,axis=0)
                if min(surface)<160 or np.mean(np.linalg.norm(pixels-surface,axis=1)<12)<.55:continue
            boxes.append(box);weak.append(not regular and retry);background.append(not local or base._shared_light_background(image,box))
        strips=_attached_strips(boxes,anchors,hsv)
        for i,box in enumerate(boxes):
            peers=base._modular_support(box,anchors,hsv) if weak[i] and background[i] else 0
            if i not in strips and not peers:continue
            x,y,w,h=box
            if any(max(0,min(x+w-1,r.x+r.w)-max(x,r.x))*max(0,min(y+h-1,r.y+r.h)-max(y,r.y))>.1*min((w-1)*(h-1),r.w*r.h) for r in established+result):continue
            inset=base._thin_frame_inset(box,ink) or base._leading_stroke_inset(box,ink,hsv)
            result.append(base.Outline(x+int(inset),y+int(inset),w-1-int(inset),h-1-int(inset),
                peers or 3,inset_frame=bool(inset),local_background=local,detail_recovery=True))
    return result


def append_precise_frames(data,image,established):
    extra=find_precise_frames(image,established)
    if not extra:return data
    old=deepcopy(data['diagnostics']);result=base.append_outlined_booths(data,extra,image)
    additions=result['diagnostics']['outlinedBoothAdditions'];blocked=result['diagnostics']['outlinedCandidatesBlocked']
    for a in additions:a['detailEvidence']='border_caption_or_attached_strip'
    result['diagnostics'].update(old)
    result['diagnostics']['precisionFrameCandidates']=len(extra)
    result['diagnostics']['precisionFrameAdditions']=deepcopy(additions)
    result['diagnostics']['outlinedCandidatesBlocked']=old.get('outlinedCandidatesBlocked',0)+blocked
    for key in ['outlinedCandidates','outlinedBoothsAdded']:
        result['diagnostics'][key]=old.get(key,0)+(len(extra) if key=='outlinedCandidates' else len(additions))
    result['diagnostics']['outlinedBoothAdditions']=old.get('outlinedBoothAdditions',[])+additions
    return result
