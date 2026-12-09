"""Source-connected architectural ink and externally labelled facility context.

Enabled only for drawings with many independently confirmed pale booth frames.
No annotation, event identity, booth code or page coordinate is consulted.
"""
from copy import deepcopy
import os
import unicodedata

import cv2
import numpy as np

from .colored_frame_reconciliation import _anchors
from .colored_drawing_filter import _closed_frame
from .drawing_clutter import source_boxes
from .document_regions import _characters,_lines,_intersection
from .facility_labels import _runtime,_read_line,DEFAULT_MODEL


def _printed_core(hsv,box):
    x,y,w,h=map(round,box);pad=max(2,round(min(w,h)*.12))
    crop=hsv[y+pad:y+h-pad,x+pad:x+w-pad]
    if not crop.size:return True
    # Large, enclosed contrasting glyphs distinguish labels from fine hatching.
    for ink in [(crop[:,:,2]<90),(crop[:,:,2]>170)&(crop[:,:,1]<80)]:
        _,_,stats,_=cv2.connectedComponentsWithStats(ink.astype(np.uint8),8)
        if any(a>0 and b>0 and a+c<crop.shape[1] and b+d<crop.shape[0] and
               d>h*.32 and c>w*.12 and area<c*d*.85 for a,b,c,d,area in stats[1:]):return True
    return False


def _rimmed_column(hsv,box,scale):
    """A vivid four-sided rim around a dark or finely hatched column core."""
    x,y,w,h=map(round,box)
    if max(w,h)>scale*.65 or min(w,h)<scale*.2:return False
    crop=hsv[y:y+h,x:x+w];pad=max(2,round(min(w,h)*.22))
    edges=[crop[:pad,pad:-pad],crop[-pad:,pad:-pad],crop[pad:-pad,:pad],crop[pad:-pad,-pad:]]
    if any(not e.size for e in edges):return False
    hues=[]
    for n,e in enumerate(edges):
        ink=(e[:,:,1]>180)&(e[:,:,2]>170)
        if np.any(ink,axis=0 if n<2 else 1).mean()<.85:return False
        hues.append(float(np.median(e[:,:,0][ink])))
    if max(min(abs(a-b),180-abs(a-b)) for a in hues for b in hues)>10:return False
    core=crop[pad:-pad,pad:-pad]
    if (core[:,:,2]<85).mean()>.8:
        # Inspect a wider core for labels; tight trimming can cut a glyph at
        # the crop edge and must not turn a numbered dark stand into a column.
        return not _printed_core(hsv,box)
    # Fine disconnected hatch marks, not a large printed booth number.
    _,_,stats,_=cv2.connectedComponentsWithStats((core[:,:,2]<150).astype(np.uint8),8)
    dots=[s for s in stats[1:] if 1<=s[4]<=core.size/3*.04 and max(s[2:4])<min(w,h)*.3]
    return bool((core[:,:,1]<65).mean()>.65 and len(dots)>=8 and
                sum(s[4] for s in dots)>np.count_nonzero(core[:,:,2]<150)*.75)


def _walls(hsv,boxes,protected,scale,*,symbols=False):
    out={};length=max(3,round(scale*3));gap=max(3,round(scale*.18))
    dark=(hsv[:,:,2]<115).astype(np.uint8)
    for hue in range(0,180,15):
        delta=np.abs(hsv[:,:,0].astype(np.int16)-hue)
        ink=((np.minimum(delta,180-delta)<9)&(hsv[:,:,1]>180)&(hsv[:,:,2]>160)).astype(np.uint8)
        joined=cv2.morphologyEx(ink,cv2.MORPH_CLOSE,np.ones((gap,gap),np.uint8))
        _,labels,stats,_=cv2.connectedComponentsWithStats(joined,8)
        networks=[]
        for label,(x,y,w,h,area) in enumerate(stats[1:],1):
            if max(w,h)<scale*8 or area>w*h*.5:continue
            local=ink[y:y+h,x:x+w]*(labels[y:y+h,x:x+w]==label)
            lines=cv2.morphologyEx(local,cv2.MORPH_OPEN,np.ones((1,length),np.uint8))|cv2.morphologyEx(local,cv2.MORPH_OPEN,np.ones((length,1),np.uint8))
            if lines.sum()>=scale*6:networks.append(label)
        if len(networks)<2:continue
        for label,(x,y,w,h,area) in enumerate(stats[1:],1):
            if max(w,h)<scale*.8 or area>w*h*.65:continue
            for i,box in enumerate(boxes):
                if i in protected:continue
                xx,yy,ww,hh=map(round,box)
                column=symbols and _rimmed_column(hsv,box,scale)
                if min(ww,hh)>scale*.85 or max(ww,hh)>scale*3:continue
                if not column and (_printed_core(hsv,box) or _closed_frame(dark,box)):continue
                pad=max(2,round(scale*.12));left=max(0,xx-pad);top=max(0,yy-pad)
                near=labels[top:yy+hh+pad,left:xx+ww+pad]==label
                if near.sum()<min(ww,hh)*3 or max(w,h)<max(ww,hh)*1.4:continue
                crop=hsv[yy:yy+hh,xx:xx+ww]
                delta=np.abs(crop[:,:,0].astype(float)-hue)
                wall=(np.minimum(delta,180-delta)<9)&(crop[:,:,1]>180)&(crop[:,:,2]>160)
                # Same-ink architectural pockets, or a small rimmed column or
                # door sitting on that wall. Solid coloured stands stay intact.
                core=crop[max(1,hh//5):hh-max(1,hh//5),max(1,ww//5):ww-max(1,ww//5)]
                neutral=((core[:,:,1]<65)|((core[:,:,2]<85)&symbols)).mean()>.65
                if wall.mean()<.15 and not (max(ww,hh)<scale*.65 and neutral):continue
                out[i]=dict(reason='connected_architectural_ink',wall_hue=hue,wall_bounds=[int(x),int(y),int(w),int(h)],supporting_networks=len(networks))
    return out


def _read_pair(runtime,line,terms):
    reads=[_read_line(runtime,line)]
    up=cv2.resize(line,None,fx=3,fy=3,interpolation=cv2.INTER_CUBIC)
    _,binary=cv2.threshold(cv2.cvtColor(up,cv2.COLOR_BGR2GRAY),0,255,cv2.THRESH_BINARY|cv2.THRESH_OTSU)
    reads.append(_read_line(runtime,cv2.cvtColor(binary,cv2.COLOR_GRAY2BGR)))
    text=[unicodedata.normalize('NFKC',r['text']).strip().casefold() for r in reads]
    if text[0] in terms and text[0]==text[1] and all(r['confidence']>=.94 and r['minimum_confidence']>=.8 for r in reads):
        return dict(term=text[0],reads=reads)
    return None


def _labels(image,hsv,boxes,protected,scale):
    runtime,_=_runtime(os.environ.get('VENUE_OCR_MODEL',str(DEFAULT_MODEL)))
    if runtime is None:return {}
    out={}
    # Only short irregular glyph rows that intersect small candidates are read.
    for hue in range(0,180,15):
        delta=np.abs(hsv[:,:,0].astype(np.int16)-hue)
        ink=((np.minimum(delta,180-delta)<9)&(hsv[:,:,1]>100)&(hsv[:,:,2]>140)).astype(np.uint8)
        for line in _lines(_characters(ink)):
            x,y,w,h=(line[k] for k in ['x','y','w','h'])
            if not 3<=len(line['chars'])<=12 or h>scale*.7:continue
            hits=[i for i,b in enumerate(boxes) if i not in protected and max(b[2:])<scale*.8 and _intersection(b,(x,y,w,h))>=b[2]*b[3]*.7]
            if not hits:continue
            evidence=_read_pair(runtime,image[max(0,y-2):y+h+2,max(0,x-2):x+w+2],{'entry','exit','entrance','pax'})
            if evidence:
                for i in hits:out[i]=dict(reason='external_direction_glyph',label_bounds=[x,y,w,h],**evidence)
    return out


def context_rejections(image,data,*,structural=True,labels=True):
    hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);boxes=source_boxes(data)
    anchors=_anchors(hsv,(hsv[:,:,2]<115).astype(np.uint8),boxes,data['booths'])
    if len(anchors)<12 or len(anchors)<len(boxes)*.4:return {}
    scale=float(np.median([min(a['bounds'][2:]) for a in anchors]))
    protected={a['index'] for a in anchors}|{a['finalPredictionIndex'] for a in data['diagnostics'].get('coloredFrameReconciliations',[]) if a['finalPredictionIndex'] is not None}
    out=_walls(hsv,boxes,protected,scale) if structural else {}
    if labels:out.update(_labels(image,hsv,boxes,protected,scale))
    return out


def filter_drawing_context(image,data,*,structural=True,labels=True):
    removed=context_rejections(image,data,structural=structural,labels=labels)
    if not removed:return data
    result=deepcopy(data);kept=[i for i in range(len(data['booths'])) if i not in removed];mapping={i:j for j,i in enumerate(kept)}
    result['booths']=[result['booths'][i] for i in kept]
    for values in result['diagnostics'].values():
        if isinstance(values,list):
            for a in values:
                if isinstance(a,dict):
                    for key in ['finalPredictionIndex','adjustedBoothFinalIndex']:
                        if key in a:a[key]=mapping.get(a[key])
    result['diagnostics']['drawingContextRejections']=[dict(candidateIndex=i,boothId=data['booths'][i]['id'],**e) for i,e in sorted(removed.items())]
    if 'outlinedBoothAdditions' in result['diagnostics']:
        result['diagnostics']['outlinedBoothsRetained']=sum(a.get('finalPredictionIndex') is not None for a in result['diagnostics']['outlinedBoothAdditions'])
    return result
