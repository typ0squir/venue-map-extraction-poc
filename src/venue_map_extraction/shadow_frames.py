"""Recover closed light faces whose rounded gray strokes carry soft shadows.

Raw local-contrast contours preserve curved corners lost by line opening. A
repeated gray rounded-frame convention and compact centered print are required;
new faces do not change the existing scale, hall, IDs or occupied geometry.
"""
from copy import deepcopy
import cv2
import numpy as np
from . import outlined_booths as outline


def _code(hsv,box,white):
    x,y,w,h=box
    ink=(hsv[y:y+h,x:x+w,2]<white*.51).astype(np.uint8)
    _,stats,complete=outline._complete_components(ink)
    # A resampled curved border can leave tiny complete corner fragments.
    # They are not centered print; interior ink coverage below still prevents
    # dropping an extra word or a clipped label inside the candidate.
    glyphs=[s for i in complete if (s:=stats[i])[4]>=2 and
            (w*.15<s[0]+s[2]/2<w*.85 or h*.15<s[1]+s[3]/2<h*.85)]
    if not 2<=len(glyphs)<=6:return None
    values=np.array(glyphs);low=values[:,:2].min(0);high=(values[:,:2]+values[:,2:4]).max(0)
    width,height=high-low;font=float(np.median(values[:,3]))
    if font<3 or font>min(w,h)*.5:return None
    if not 1.2*font<=width<=4.5*font or height>font*1.25:return None
    if abs((low[0]+high[0])/2-w/2)>w*.2 or abs((low[1]+high[1])/2-h/2)>h*.2:return None
    if not outline._label_shape(glyphs,w,h):
        # A run of thin solid '1' stems needs at least one irregular glyph
        # on the same baseline; a row of bars cannot establish printed codes.
        irregular=any(.2<s[4]/(s[2]*s[3])<.85 for s in glyphs)
        if len(glyphs)<3 or not irregular or any(abs(s[3]-font)>max(1,font*.2) for s in glyphs):return None
    # A row alone cannot hide another label or a component clipped by the wall.
    pad=max(2,round(min(w,h)*.12))
    if sum(s[4] for s in glyphs)<np.count_nonzero(ink[pad:-pad,pad:-pad])*.95:return None
    return dict(font=font,bounds=[int(x+low[0]),int(y+low[1]),int(width),int(height)],glyphs=len(glyphs))


def _frame_evidence(hsv,contour,box):
    x,y,w,h=box;pad=max(3,round(min(w,h)*.2))
    if min(x,y)<3 or x+w+3>=hsv.shape[1] or y+h+3>=hsv.shape[0]:return None
    bands=[hsv[y-2:y+3,x+pad:x+w-pad],hsv[y+h-3:y+h+2,x+pad:x+w-pad],
           hsv[y+pad:y+h-pad,x-2:x+3].transpose(1,0,2),hsv[y+pad:y+h-pad,x+w-3:x+w+2].transpose(1,0,2)]
    strokes=[b[np.argmax(np.maximum(255-b[:,:,2],b[:,:,1]),axis=0),np.arange(b.shape[1])] for b in bands]
    edge_support=[float(np.mean((v[:,2]<230)|(v[:,1]>30))) for v in strokes]
    if min(edge_support)<.9:return None
    shape=np.zeros((h,w),np.uint8);cv2.drawContours(shape,[contour-[x,y]],-1,1,-1)
    corner=max(2,round(min(w,h)*.12))
    corners=[float(p.mean()) for p in [shape[:corner,:corner],shape[:corner,-corner:],shape[-corner:,:corner],shape[-corner:,-corner:]]]
    pixels=np.concatenate(strokes)
    neutral=float(np.mean(pixels[:,1]<25));value=float(np.median(pixels[:,2]))
    seed=neutral>.9 and 70<value<220 and sum(c<.9 for c in corners)>=2 and min(corners)>.2
    return dict(edge_support=edge_support,corner_fill=corners,neutral_fraction=neutral,stroke_value=value,rounded_gray_seed=bool(seed))


def _blank_quad(box,numbered):
    """A blank face needs the other three printed cells of its complete 2x2."""
    x,y,w,h=box;tol=max(2,min(w,h)*.08)
    peers=[v for v in numbered if abs(v['bounds'][2]-w)<=tol and abs(v['bounds'][3]-h)<=tol]
    def at(px,py):
        return next((v for v in peers if abs(v['bounds'][0]-px)<=tol and abs(v['bounds'][1]-py)<=tol),None)
    for dx in [-w,w]:
        for dy in [-h,h]:
            group=[at(x+dx,y),at(x,y+dy),at(x+dx,y+dy)]
            if all(v is not None for v in group):return [v['bounds'] for v in group]
    return None


def _caption_background(hsv,box,caption,white):
    """Measure real background outside a complete code and its antialias rim."""
    x,y,w,h=box;band=max(3,round(min(w,h)*.15))
    core=hsv[y+band:y+h-band,x+band:x+w-band]
    keep=np.ones(core.shape[:2],bool)
    a,b,c,d=caption['bounds'];left=max(0,a-x-band-1);top=max(0,b-y-band-1)
    right=min(keep.shape[1],a+c-x-band+1);bottom=min(keep.shape[0],b+d-y-band+1)
    keep[top:bottom,left:right]=False
    fraction=float(keep.mean())
    light=float(np.mean((core[:,:,1][keep]<25)&(core[:,:,2][keep]>white*.9))) if keep.any() else 0.
    return dict(background_fraction=fraction,light_fraction=light)


def find_shadow_frames(image, *, observations=None):
    hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
    white=float(np.percentile(hsv[:,:,2],95));length=max(8,round(min(gray.shape)*.004))
    ink=cv2.adaptiveThreshold(gray,1,cv2.ADAPTIVE_THRESH_GAUSSIAN_C,cv2.THRESH_BINARY_INV,3*length|1,white*.025)
    contours,hierarchy=cv2.findContours(ink,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
    if hierarchy is None:return []
    notes=[]
    for i,c in enumerate(contours):
        if hierarchy[0,i,3]<0:continue
        x,y,w,h=box=cv2.boundingRect(c)
        if min(w,h)<max(12,min(gray.shape)*.005) or max(w,h)>min(w,h)*8 or cv2.contourArea(c)<w*h*.85:continue
        note=dict(bounds=list(box),gate='surface');notes.append(note)
        band=max(3,round(min(w,h)*.15));core=hsv[y+band:y+h-band,x+band:x+w-band]
        if not core.size:continue
        note['light_surface']=float(np.mean((core[:,:,1]<25)&(core[:,:,2]>white*.9)))
        caption=None
        if note['light_surface']<.65:
            # Small faces can spend over a third of their core on valid print.
            # Do not lower the surface threshold: verify the code first, then
            # require ample, nearly white background outside its complete box.
            caption=_code(hsv,box,white)
            if caption is None:continue
            evidence=_caption_background(hsv,box,caption,white);note['caption_background']=evidence
            if evidence['background_fraction']<.35 or evidence['light_fraction']<.9:continue
        note['gate']='source_frame';frame=_frame_evidence(hsv,c,box)
        if frame is None:continue
        note.update(frame=frame,caption=caption or _code(hsv,box,white),gate='layout')
    printed=[v for v in notes if v.get('caption')]
    seeds=[v for v in printed if v['frame']['rounded_gray_seed']]
    result=[]
    for v in printed:
        font=v['caption']['font'];x,y,w,h=v['bounds']
        nearby=[]
        for other in seeds:
            if other is v or abs(other['caption']['font']-font)>max(1,font*.2):continue
            a,b,c,d=other['bounds'];gap=max(a-x-w,x-a-c,b-y-h,y-b-d,0)
            if gap<=min(w,h,c,d)*6:nearby.append(other)
        # Independent source candidates establish the convention simultaneously.
        # The new output itself is never an anchor for a further recovery.
        if len(seeds)<6 or len(nearby)<3:continue
        v.update(gate='proposed',peer_count=len(nearby));result.append(v)
    numbered=tuple(result)
    for v in notes:
        if v.get('gate')!='layout' or v.get('caption') or v['light_surface']<.98:continue
        peers=_blank_quad(v['bounds'],numbered)
        if peers:v.update(gate='proposed',peer_count=3,blank_quad=peers);result.append(v)
    if observations is not None:observations.extend(notes)
    return sorted(result,key=lambda v:(v['bounds'][1],v['bounds'][0]))


def append_shadow_frames(data,image, *, observations=None):
    proposals=find_shadow_frames(image,observations=observations)
    if not proposals:return data
    result=deepcopy(data)
    saved={k:result['diagnostics'].get(k) for k in ['outlinedCandidates','outlinedBoothsAdded','outlinedCandidatesBlocked','outlinedBoothAdditions']}
    outlines=[outline.Outline(x,y,w,h,v['peer_count']) for v in proposals for x,y,w,h in [v['bounds']]]
    count=len(result['booths']);outline.append_outlined_booths(result,outlines,image,edge_collisions=False)
    added=result['diagnostics']['outlinedBoothAdditions'];by_box={(r.x,r.y,r.w,r.h):v for r,v in zip(outlines,proposals)}
    used={b['id'] for b in data['booths']};serial=0
    for b,record in zip(result['booths'][count:],added):
        while f'shadow_booth_{serial}' in used:serial+=1
        b['id']=f'shadow_booth_{serial}';used.add(b['id']);serial+=1
        record.update(boothId=b['id'],finalPredictionIndex=record['candidateIndex'],sourceEvidence=by_box[tuple(record['boundsPixels'])])
    for key,value in saved.items():
        if value is None:result['diagnostics'].pop(key,None)
        else:result['diagnostics'][key]=value
    if not added:return data
    result['diagnostics'].update(shadowFrameCandidates=len(proposals),shadowFrameAdditions=added)
    return result
