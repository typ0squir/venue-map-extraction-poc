"""Occluded registration captions require an empty counter and a staffed-desk row.

The visible-glyph score is a shape similarity, not an OCR probability. Templates
come from portable OpenCV vector fonts; no page coordinates or GT are used.
"""
from copy import deepcopy
from functools import lru_cache
import cv2
import numpy as np
from .colored_frame_reconciliation import _anchors
from .colored_drawing_filter import _closed_frame
from .drawing_clutter import source_boxes


@lru_cache(maxsize=1)
def _templates():
    result=[]
    for font in [cv2.FONT_HERSHEY_SIMPLEX,cv2.FONT_HERSHEY_DUPLEX]:
        for thickness in [2,3,4,5,6,7,8]:
            picture=np.zeros((100,1000),np.uint8)
            cv2.putText(picture,'REGISTRATION',(10,70),font,2,1,thickness,cv2.LINE_8)
            ys,xs=np.nonzero(picture);picture=picture[ys.min():ys.max()+1,xs.min():xs.max()+1]
            for fraction in [.3,.35,.4,.45,.5,.55,.6,.65]:
                result.append((picture[round(picture.shape[0]*(1-fraction)):],font,thickness,fraction))
    return result


def _caption_similarity(ink):
    h,w=ink.shape
    if h<4 or not 8<w/h<40 or not .1<ink.mean()<.65:return None
    # Normalize the distance tolerance with visible text height so one source
    # pixel is not a different decision rule at each image resolution.
    tolerance=max(1.,h/9)*2
    distance=cv2.distanceTransform(1-ink,cv2.DIST_L2,3)
    best=None
    for template,font,thickness,fraction in _templates():
        resized=cv2.resize(template,(w,h),interpolation=cv2.INTER_AREA)>.5
        if not resized.any():continue
        reverse=cv2.distanceTransform((~resized).astype(np.uint8),cv2.DIST_L2,3)
        score=1-(np.minimum(distance[resized],tolerance).mean()+np.minimum(reverse[ink>0],tolerance).mean())/(2*tolerance)
        if best is None or score>best['similarity']:
            best=dict(similarity=float(score),font=int(font),stroke=thickness,visible_fraction=fraction)
    return best if best and best['similarity']>=.78 else None


def _captions(hsv,box,scale):
    x,y,w,h=map(round,box);pad=max(2,round(h*.08));left=x+pad;right=x+w-pad
    top=max(0,y+h-round(h*.2));bottom=min(hsv.shape[0],y+h+round(h*.4))
    dark=(hsv[top:bottom,left:right,2]<180).astype(np.uint8)
    if not dark.size:return []
    length=max(3,round(scale*.8));lines=cv2.morphologyEx(dark,cv2.MORPH_OPEN,np.ones((1,length),np.uint8));ink=dark&~lines
    active=ink.sum(1)>=3;edges=np.diff(np.r_[False,active,False].astype(int));out=[]
    for a,b in zip(np.flatnonzero(edges==1),np.flatnonzero(edges==-1)):
        if b-a<4 or b-a>h*.35 or not y+h-2<=top+a<=y+h+h*.15:continue
        xs=np.flatnonzero(ink[a:b].any(0));lo,hi=int(xs[0]),int(xs[-1]+1)
        if not w*.12<hi-lo<w*.65 or abs(left+(lo+hi)/2-(x+w/2))>w*.2:continue
        # The counter's full-width dark edge must actually clip the caption.
        if a<1 or dark[max(0,a-3):a,lo:hi].mean()<.8:continue
        evidence=_caption_similarity(ink[a:b,lo:hi])
        if evidence:out.append(dict(bounds=[left+lo,top+int(a),hi-lo,int(b-a)],**evidence))
    return out


def _desk_at_threshold(hsv,box,label,scale,threshold=115):
    x,y,w,h=map(round,box);lx,ly,lw,lh=label['bounds'];margin=round(lw*.25)
    left=max(0,lx-margin);right=min(hsv.shape[1],lx+lw+margin)
    top=ly+lh;bottom=min(hsv.shape[0],top+round(h*1.3))
    ink=(hsv[top:bottom,left:right,2]<threshold).astype(np.uint8)
    contours,hierarchy=cv2.findContours(ink,cv2.RETR_TREE,cv2.CHAIN_APPROX_SIMPLE)
    if hierarchy is None:return None
    holes=[]
    for i,c in enumerate(contours):
        parent=int(hierarchy[0,i,3]);a,b,cw,ch=cv2.boundingRect(c)
        if parent<0 or not h*.08<min(cw,ch)<h*.3 or not .7<cw/ch<1.4:continue
        fraction=cv2.contourArea(c)/max(1,(cw-1)*(ch-1))
        if not .8<fraction<.98:continue
        holes.append(dict(bounds=[a,b,cw,ch],parent=parent))
    for seed in holes:
        a,b,cw,ch=seed['bounds']
        row=sorted([q for q in holes if q['parent']==seed['parent'] and abs(q['bounds'][1]+q['bounds'][3]/2-b-ch/2)<ch*.2 and .8*ch<q['bounds'][3]<1.2*ch],key=lambda q:q['bounds'][0])
        if not 6<=len(row)<=30:continue
        centers=np.array([q['bounds'][0]+q['bounds'][2]/2 for q in row]);pitch=np.diff(centers)
        if np.std(pitch)/np.mean(pitch)>.12 or not cw*1.4<np.median(pitch)<cw*3:continue
        rx=row[0]['bounds'][0];rw=row[-1]['bounds'][0]+row[-1]['bounds'][2]-rx
        if not lw*.8<rw<lw*1.5 or abs(left+rx+rw/2-(lx+lw/2))>lw*.15:continue
        dx,dy,dw,dh=cv2.boundingRect(contours[seed['parent']])
        if dx==0 or dy==0 or dx+dw>=ink.shape[1] or dy+dh>=ink.shape[0]:continue
        if not ch*2<dh<ch*6 or dw<rw or dw>w*.65 or top+dy<ly+lh+lh*.3:continue
        # Long desk rails above the seats, not a freestanding row of glyphs.
        region=ink[dy:b,dx:dx+dw]
        rails=np.flatnonzero(region.sum(1)>=dw*.85)
        if not len(rails) or rails[-1]-rails[0]<ch*.8:continue
        return dict(bounds=[left+dx,top+dy,dw,dh],seats=len(row),seat_bounds=[[left+q['bounds'][0],top+q['bounds'][1],q['bounds'][2],q['bounds'][3]] for q in row],pitch=float(np.median(pitch)))
    return None


def _stable_desks(first,second):
    """Both thresholds must identify the same frame and individual seats."""
    if first['seats']!=second['seats']:
        return False
    a=np.asarray(first['bounds'],dtype=float);b=np.asarray(second['bounds'],dtype=float)
    overlap=np.maximum(0,np.minimum(a[:2]+a[2:],b[:2]+b[2:])-np.maximum(a[:2],b[:2]))
    intersection=float(np.prod(overlap))
    if intersection/(np.prod(a[2:])+np.prod(b[2:])-intersection)<.9:
        return False
    for aa,bb in zip(first['seat_bounds'],second['seat_bounds']):
        a=np.asarray(aa,dtype=float);b=np.asarray(bb,dtype=float)
        if np.linalg.norm(a[:2]+a[2:]/2-b[:2]-b[2:]/2)>min(*a[2:],*b[2:])*.2:
            return False
        if np.any(np.maximum(a[2:],b[2:])/np.minimum(a[2:],b[2:])>1.25):
            return False
    return abs(first['pitch']-second['pitch'])<=min(first['pitch'],second['pitch'])*.1


def _desk(hsv,box,label,scale):
    original=_desk_at_threshold(hsv,box,label,scale)
    if original:
        return original
    # Compression can move a contour extremum by one pixel at a single cutoff.
    # Do not relax the seat-shape/spacing gates or repair missing frame lines:
    # require the complete structure on BOTH sides of the original cutoff.
    darker=_desk_at_threshold(hsv,box,label,scale,100)
    lighter=_desk_at_threshold(hsv,box,label,scale,130)
    if darker and lighter and _stable_desks(darker,lighter):
        return dict(darker,thresholdConsensus=dict(thresholds=[100,130],
            comparison_bounds=lighter['bounds'],comparison_seat_bounds=lighter['seat_bounds']))
    return None


def registration_rejections(image,data):
    hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);boxes=source_boxes(data);dark=(hsv[:,:,2]<115).astype(np.uint8)
    anchors=_anchors(hsv,dark,boxes,data['booths'])
    if len(anchors)<12 or len(anchors)<len(boxes)*.4:return {}
    scale=float(np.median([min(a['bounds'][2:]) for a in anchors]));protected={a['index'] for a in anchors}|{a['finalPredictionIndex'] for a in data['diagnostics'].get('coloredFrameReconciliations',[]) if a['finalPredictionIndex'] is not None};out={}
    for i,b in enumerate(boxes):
        if i in protected:continue
        x,y,w,h=map(round,b)
        if not (w>scale*6 and .5*scale<h<1.5*scale):continue
        if w<h*6 or not _closed_frame(dark,b):continue
        pad=max(3,round(h*.08));core=hsv[y+pad:y+h-pad,x+pad:x+w-pad]
        if not core.size or np.mean((core[:,:,1]>150)&(core[:,:,2]>180))<.95:continue
        # Contrasting internal labels make this a possible real stand.
        hue=float(np.median(core[:,:,0]));sat=float(np.median(core[:,:,1]));delta=np.abs(core[:,:,0].astype(float)-hue)
        contrasting=(core[:,:,2]<150)|(core[:,:,1]<sat*.5)|(np.minimum(delta,180-delta)>15)
        if any(c>=2 and d>=3 and area>=5 for a,b,c,d,area in cv2.connectedComponentsWithStats(contrasting.astype(np.uint8),8)[2][1:]):continue
        for label in _captions(hsv,boxes[i],scale):
            desk=_desk(hsv,boxes[i],label,scale)
            if desk:out[i]=dict(reason='occluded_registration_counter',caption=label,desk=desk);break
    return out


def filter_registration_counters(image,data):
    removed=registration_rejections(image,data)
    if not removed:return data
    result=deepcopy(data);kept=[i for i in range(len(data['booths'])) if i not in removed];mapping={i:j for j,i in enumerate(kept)}
    result['booths']=[result['booths'][i] for i in kept]
    for values in result['diagnostics'].values():
        if isinstance(values,list):
            for a in values:
                if isinstance(a,dict):
                    for key in ['finalPredictionIndex','adjustedBoothFinalIndex']:
                        if key in a:a[key]=mapping.get(a[key])
    result['diagnostics']['registrationCounterRejections']=[dict(candidateIndex=i,boothId=data['booths'][i]['id'],**e) for i,e in sorted(removed.items())]
    if 'outlinedBoothAdditions' in result['diagnostics']:
        result['diagnostics']['outlinedBoothsRetained']=sum(a.get('finalPredictionIndex') is not None for a in result['diagnostics']['outlinedBoothAdditions'])
    return result
