"""Source-supported column cores and printed glyph fragments in pale drawings."""
from copy import deepcopy
import cv2
import numpy as np
from .drawing_context import _walls
from .drawing_clutter import source_boxes
from .colored_frame_reconciliation import _anchors
from .colored_drawing_filter import _closed_frame
from .document_regions import _characters,_intersection


def _number_counters(hsv,boxes,protected,scale):
    frame_dark=(hsv[:,:,2]<115).astype(np.uint8)
    dark=(hsv[:,:,2]<210).astype(np.uint8);length=max(3,round(scale*1.3))
    lines=cv2.morphologyEx(dark,cv2.MORPH_OPEN,np.ones((1,length),np.uint8))|cv2.morphologyEx(dark,cv2.MORPH_OPEN,np.ones((length,1),np.uint8))
    ink=dark&~lines;chars=_characters(ink);out={}
    for c in chars:
        if not c.irregular or not scale*.3<c.h<scale*.8 or not .3<c.w/c.h<.8:continue
        peers=[p for p in chars if p is not c and .7*c.h<p.h<1.3*c.h and p.w<p.h*.8 and
               abs(p.y+p.h/2-c.y-c.h/2)<c.h*.2 and abs(p.x-c.x)<c.h*4]
        if len(peers)<2:continue
        glyph=[c.x,c.y,c.w,c.h]
        for i,b in enumerate(boxes):
            if i in protected or max(b[2:])>scale*.4 or _closed_frame(frame_dark,b):continue
            if _intersection(b,glyph)<b[2]*b[3]*.85 or b[2]*b[3]>c.w*c.h*.6:continue
            xx,yy,ww,hh=map(round,b);patch=hsv[yy:yy+hh,xx:xx+ww]
            if ((patch[:,:,1]>25)&(patch[:,:,1]<160)&(patch[:,:,2]>210)).mean()<.7:continue
            out[i]=dict(reason='printed_glyph_fragment',glyph_bounds=glyph,aligned_characters=len(peers)+1)
    return out


def symbol_rejections(image,data,*,columns=True,letters=True):
    hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);boxes=source_boxes(data)
    anchors=_anchors(hsv,(hsv[:,:,2]<115).astype(np.uint8),boxes,data['booths'])
    if len(anchors)<12 or len(anchors)<len(boxes)*.4:return {}
    scale=float(np.median([min(a['bounds'][2:]) for a in anchors]))
    protected={a['index'] for a in anchors}|{a['finalPredictionIndex'] for a in data['diagnostics'].get('coloredFrameReconciliations',[]) if a['finalPredictionIndex'] is not None}
    out=_walls(hsv,boxes,protected,scale,symbols=True) if columns else {}
    if letters:out.update(_number_counters(hsv,boxes,protected,scale))
    return out


def filter_drawing_symbols(image,data,*,columns=True,letters=True):
    removed=symbol_rejections(image,data,columns=columns,letters=letters)
    if not removed:return data
    result=deepcopy(data);kept=[i for i in range(len(data['booths'])) if i not in removed];mapping={i:j for j,i in enumerate(kept)}
    result['booths']=[result['booths'][i] for i in kept]
    for values in result['diagnostics'].values():
        if isinstance(values,list):
            for a in values:
                if isinstance(a,dict):
                    for key in ['finalPredictionIndex','adjustedBoothFinalIndex']:
                        if key in a:a[key]=mapping.get(a[key])
    result['diagnostics']['drawingSymbolRejections']=[dict(candidateIndex=i,boothId=data['booths'][i]['id'],**e) for i,e in sorted(removed.items())]
    if 'outlinedBoothAdditions' in result['diagnostics']:
        result['diagnostics']['outlinedBoothsRetained']=sum(a.get('finalPredictionIndex') is not None for a in result['diagnostics']['outlinedBoothAdditions'])
    return result
