"""Distinguish grid captions, spill ink and architectural column marks.

Requires repeated source-confirmed pale frames; no reference geometry, event
identity, page coordinates or recognized booth-number values are inputs.
"""
from copy import deepcopy

import cv2
import numpy as np

from .colored_frame_reconciliation import _anchors,_edge_fit
from .drawing_clutter import source_boxes,_internal_label
from .document_regions import _intersection,_characters,_lines


def _near(box,anchor,scale):
    x,y,w,h=box;a,b,c,d=anchor
    return max(a-x-w,x-a-c,0)<=scale*.35 and max(b-y-h,y-b-d,0)<=scale*.35


def _closed_frame(dark,box):
    x,y,w,h=map(round,box);pad=max(2,round(min(w,h)*.06));trim=max(2,round(min(w,h)*.2))
    if min(x,y)<pad or x+w+pad>=dark.shape[1] or y+h+pad>=dark.shape[0]:return False
    edges=[dark[y-pad:y+pad+1,x+trim:x+w-trim],dark[y+h-pad:y+h+pad+1,x+trim:x+w-trim],
           dark[y+trim:y+h-trim,x-pad:x+pad+1],dark[y+trim:y+h-trim,x+w-pad:x+w+pad+1]]
    return all(p.size and np.any(p,axis=0 if i<2 else 1).mean()>=.85 for i,p in enumerate(edges))


def _spill(hsv,dark,box,anchors,scale):
    x,y,w,h=map(round,box)
    if min(w,h)>scale*.45 or max(w,h)>scale*3.5 or min(w,h)<3:return None
    patch=hsv[y:y+h,x:x+w]
    pale=(patch[:,:,1]>25)&(patch[:,:,1]<160)&(patch[:,:,2]>180)
    if not patch.size or pale.mean()<.5 or _closed_frame(dark,box):return None
    hue=float(np.median(patch[:,:,0][pale]));neighbors=[];coverage=np.zeros(max(w,h),bool)
    for a in anchors:
        if abs(a['hue']-hue)>10 or not _near(box,a['bounds'],scale):continue
        if _intersection(box,a['bounds'])>w*h*.15:continue
        xx,yy,ww,hh=a['bounds']
        lo,hi=(max(0,yy-y),min(h,yy+hh-y)) if h>=w else (max(0,xx-x),min(w,xx+ww-x))
        if hi>lo:coverage[lo:hi]=True;neighbors.append(a['index'])
    required=2 if max(w,h)>scale*1.3 else 1
    if len(neighbors)>=required and coverage.mean()>=.6:
        return dict(reason='pale_fill_outside_source_frames',anchor_indices=neighbors)
    return None


def _zone_panels(hsv,dark,anchors,scale):
    panels=[]
    for hue in sorted({int(round(a['hue']/10)*10)%180 for a in anchors}):
        delta=np.abs(hsv[:,:,0].astype(np.int16)-hue)
        affinity=((np.minimum(delta,180-delta)<9)&(hsv[:,:,1]>180)&(hsv[:,:,2]>200)).astype(np.uint8)
        contours,_=cv2.findContours(affinity,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            x,y,w,h=cv2.boundingRect(contour)
            if min(w,h)<scale*.6 or max(w,h)>scale*1.35 or cv2.contourArea(contour)<w*h*.65:continue
            peers=[a for a in anchors if abs(a['hue']-hue)<10 and _near((x,y,w,h),a['bounds'],scale)]
            if not peers or _edge_fit(dark,(x,y,w,h),scale*.15):continue
            pad=max(3,round(min(w,h)*.12));crop=hsv[y+pad:y+h-pad,x+pad:x+w-pad]
            delta=np.abs(crop[:,:,0].astype(float)-hue)
            ink=(((np.minimum(delta,180-delta)>20)&(crop[:,:,1]>120))|(crop[:,:,2]<90)).astype(np.uint8)
            _,labels,stats,_=cv2.connectedComponentsWithStats(ink,8)
            glyphs=[(i,s) for i,s in enumerate(stats[1:],1) if s[3]>h*.35 and s[2]>w*.1 and s[4]>20]
            if len(glyphs)!=1:continue
            i,(a,b,c,d,area)=glyphs[0]
            if c>w*.75 or d>h*.8 or area>c*d*.85:continue
            # The panel is rimmed by another vivid ink, not a physical dark frame.
            rim=hsv[max(0,y-pad):y+h+pad,max(0,x-pad):x+w+pad]
            delta=np.abs(rim[:,:,0].astype(float)-hue)
            contrast=((np.minimum(delta,180-delta)>20)&(rim[:,:,1]>180)&(rim[:,:,2]>180)).astype(np.uint8)
            cs,_=cv2.findContours(contrast,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
            if not any(cv2.contourArea(c)>w*h*.9 for c in cs):continue
            glyph=cv2.resize((labels[b:b+d,a:a+c]==i).astype(np.uint8),(32,32),interpolation=cv2.INTER_NEAREST)>0
            panels.append(dict(bounds=[x,y,w,h],hue=hue,glyph=glyph,anchor_indices=[a['index'] for a in peers]))
    accepted=[]
    for p in panels:
        repeated=[q for q in panels if q['hue']==p['hue'] and
            np.count_nonzero(q['glyph']&p['glyph'])/max(1,np.count_nonzero(q['glyph']|p['glyph']))>=.8]
        if len(repeated)>=3:accepted.append({k:v for k,v in p.items() if k!='glyph'}|dict(repeated_panels=len(repeated)))
    return accepted


def _architectural_columns(hsv,boxes,protected,scale):
    candidates=[]
    for i,box in enumerate(boxes):
        if i in protected:continue
        x,y,w,h=map(round,box)
        if min(w,h)<scale*.15 or max(w,h)>scale*.7 or not .4<w/h<2.5:continue
        pad=max(2,round(min(w,h)*.18));core=hsv[y+pad:y+h-pad,x+pad:x+w-pad]
        if not core.size or (core[:,:,2]<85).mean()<.72:continue
        _,_,marks,_=cv2.connectedComponentsWithStats((core[:,:,2]>170).astype(np.uint8),8)
        if any(s[0]>0 and s[1]>0 and s[0]+s[2]<core.shape[1] and s[1]+s[3]<core.shape[0] and
               s[3]>h*.3 and s[2]>w*.15 and s[4]<s[2]*s[3]*.8 for s in marks[1:]):continue
        crop=hsv[y:y+h,x:x+w];colored=(crop[:,:,1]>180)&(crop[:,:,2]>140)
        if colored.mean()<.12:continue
        candidates.append((i,box,float(np.median(crop[:,:,0][colored]))))
    if len(candidates)<6:return {}
    found={}
    for hue in range(0,180,15):
        supported={}
        delta=np.abs(hsv[:,:,0].astype(np.int16)-hue)
        affinity=((np.minimum(delta,180-delta)<9)&(hsv[:,:,1]>180)&(hsv[:,:,2]>160)).astype(np.uint8)
        _,labels,stats,_=cv2.connectedComponentsWithStats(affinity,8)
        for label,(x,y,w,h,area) in enumerate(stats[1:],1):
            if max(w,h)<scale*6 or area>w*h*.2:continue
            ink=(labels[y:y+h,x:x+w]==label).astype(np.uint8)
            length=max(3,round(scale*3))
            lines=cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((1,length),np.uint8))|cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((length,1),np.uint8))
            if lines.sum()<scale*6:continue
            hits=[]
            for i,box,rim_hue in candidates:
                if min(abs(rim_hue-hue),180-abs(rim_hue-hue))<20:continue
                xx,yy,ww,hh=map(round,box);pad=max(3,round(scale*.2));lx=max(0,xx-pad);ly=max(0,yy-pad)
                if np.count_nonzero(labels[ly:yy+hh+pad,lx:xx+ww+pad]==label)>min(ww,hh)*2:hits.append(i)
            for i in hits:supported[i]=dict(reason='repeated_dark_columns_on_colored_wall',wall_hue=hue,wall_bounds=[int(x),int(y),int(w),int(h)])
        if len(supported)>=6:
            for i,e in supported.items():found[i]=e|dict(matching_columns=len(supported))
    return found


def _header(hsv,dark,boxes,protected,anchors,scale):
    """A typographic header, separated from the drawing by full-width whitespace."""
    end=min(a['bounds'][1] for a in anchors)
    if end<scale*2:return {}
    patch=hsv[:end];ink=((patch[:,:,1]>35)|(patch[:,:,2]<180)).astype(np.uint8)
    lines=[a for a in _lines(_characters(ink)) if a['font']>=scale*.5 and a['w']>scale*10 and
           len(a['chars'])>=10 and sum(c.irregular for c in a['chars'])>=len(a['chars'])*.6]
    if len(lines)<2:return {}
    bottom=max(a['y']+a['h'] for a in lines)
    blank=ink[bottom:].mean(axis=1)<.003;changes=np.diff(np.r_[False,blank,False].astype(int))
    bands=[(a,b) for a,b in zip(np.flatnonzero(changes==1),np.flatnonzero(changes==-1)) if b-a>scale*.2]
    if not bands:return {}
    a,b=max(bands,key=lambda r:r[1]-r[0]);cut=bottom+(a+b)//2
    palette=set()
    for line in lines:
        x,y,w,h=(line[k] for k in ('x','y','w','h'));crop=patch[y:y+h,x:x+w];colored=(crop[:,:,1]>40)&(crop[:,:,2]>80)
        hues,counts=np.unique((crop[:,:,0][colored].astype(int)+5)//10*10,return_counts=True)
        palette.update(int(h)%180 for h,n in zip(hues,counts) if n>scale*3)
    out={}
    for i,box in enumerate(boxes):
        if i in protected:continue
        x,y,w,h=map(round,box)
        if y+h>=cut or max(w,h)>scale*1.5 or _edge_fit(dark,(x,y,w,h),max(2,min(w,h)*.15)):continue
        if _internal_label(hsv,255,box):continue
        crop=hsv[y:y+h,x:x+w];colored=(crop[:,:,1]>40)&(crop[:,:,2]>80)
        if not colored.any():continue
        hue=float(np.median(crop[:,:,0][colored]))
        if any(min(abs(hue-k),180-abs(hue-k))<12 for k in palette):
            out[i]=dict(reason='separated_typographic_header',text_lines=len(lines),separator_row=int(cut),header_hues=sorted(palette))
    return out


def drawing_rejections(image,data):
    hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);dark=(hsv[:,:,2]<115).astype(np.uint8);boxes=source_boxes(data)
    anchors=_anchors(hsv,dark,boxes,data['booths'])
    if len(anchors)<12 or len(anchors)<len(boxes)*.4:return {}
    scale=float(np.median([min(a['bounds'][2:]) for a in anchors]))
    protected={a['index'] for a in anchors}|{a['finalPredictionIndex'] for a in data['diagnostics'].get('coloredFrameReconciliations',[]) if a['finalPredictionIndex'] is not None}
    out={}
    for i,box in enumerate(boxes):
        if i in protected:continue
        reason=_spill(hsv,dark,box,anchors,scale)
        if reason:out[i]=reason
    for panel in _zone_panels(hsv,dark,anchors,scale):
        x,y,w,h=panel['bounds'];pad=max(2,round(scale*.1));expanded=[x-pad,y-pad,w+2*pad,h+2*pad]
        for i,box in enumerate(boxes):
            if i not in protected and _intersection(box,expanded)>=box[2]*box[3]*.95:
                out[i]=dict(reason='repeated_single_glyph_grid_caption',**panel)
    out.update(_architectural_columns(hsv,boxes,protected,scale))
    out.update(_header(hsv,dark,boxes,protected,anchors,scale))
    return out


def filter_colored_drawing(image,data):
    removed=drawing_rejections(image,data)
    if not removed:return data
    result=deepcopy(data);kept=[i for i in range(len(data['booths'])) if i not in removed];mapping={i:j for j,i in enumerate(kept)}
    result['booths']=[result['booths'][i] for i in kept]
    for values in result['diagnostics'].values():
        if isinstance(values,list):
            for a in values:
                if isinstance(a,dict):
                    for key in ['finalPredictionIndex','adjustedBoothFinalIndex']:
                        if key in a:a[key]=mapping.get(a[key])
    result['diagnostics']['coloredDrawingRejections']=[dict(candidateIndex=i,boothId=data['booths'][i]['id'],**e) for i,e in sorted(removed.items())]
    if 'outlinedBoothAdditions' in result['diagnostics']:
        result['diagnostics']['outlinedBoothsRetained']=sum(a.get('finalPredictionIndex') is not None for a in result['diagnostics']['outlinedBoothAdditions'])
    return result
