"""Door arcs, wall pockets and capacity labels supported by source pixels."""
from copy import deepcopy
import os
import re
import unicodedata
import cv2
import numpy as np
from .colored_frame_reconciliation import _anchors
from .colored_drawing_filter import _closed_frame
from .drawing_clutter import source_boxes
from .document_regions import _characters,_lines,_intersection
from .facility_labels import _runtime,_read_line,DEFAULT_MODEL


def _arc_fit(local):
    h,w=local.shape;area=int(local.sum())
    if not .6<w/h<1.7 or not area or area>w*h*.6:return None
    pad=max(1,round(min(w,h)*.08))
    for corner in range(4):
        tile=np.rot90(local,corner);hh,ww=tile.shape
        if max(np.any(tile[-pad:,:],axis=0).mean(),np.any(tile[:,-pad:],axis=1).mean())<.8:continue
        angles=np.linspace(0,np.pi/2,30)
        xs=np.rint((ww-1)*(1-np.cos(angles))).astype(int);ys=np.rint((hh-1)*(1-np.sin(angles))).astype(int)
        support=np.mean([tile[max(0,yy-pad):yy+pad+1,max(0,xx-pad):xx+pad+1].any() for xx,yy in zip(xs,ys)])
        if support<.85:continue
        yy,xx=np.indices(tile.shape);radius=np.hypot((xx-ww+1)/(ww-1),(yy-hh+1)/(hh-1))
        expected=(np.abs(radius-1)<.2)|(xx>ww-1-pad*1.5)|(yy>hh-1-pad*1.5)
        if tile[~expected].sum()>area*.2:continue
        return dict(corner=corner,arc_support=float(support),radial_support=[float(np.any(tile[-pad:,:],axis=0).mean()),float(np.any(tile[:,-pad:],axis=1).mean())])
    return None


def _door_arcs(hsv,scale):
    arcs=[]
    for hue in range(0,180,15):
        delta=np.abs(hsv[:,:,0].astype(np.int16)-hue)
        ink=((np.minimum(delta,180-delta)<9)&(hsv[:,:,1]>60)&(hsv[:,:,2]>160)).astype(np.uint8)
        _,labels,stats,_=cv2.connectedComponentsWithStats(ink,8)
        for label,(x,y,w,h,area) in enumerate(stats[1:],1):
            # Component dimensions are integer pixels; round the source-scale
            # minimum as well so a fractional cutoff does not reject a 1 px
            # compression change despite the same supported quarter-ellipse.
            if min(w,h)<max(3,round(scale*.2)) or max(w,h)>scale*2.6:continue
            local=(labels[y:y+h,x:x+w]==label).astype(np.uint8)
            parts=[(0,local)]
            if 1.7<w/h<2.5:
                mid=w//2;parts=[(0,local[:,:mid]),(mid,local[:,mid:])]
            for offset,part in parts:
                if max(part.shape)>scale*1.3:continue
                fit=_arc_fit(part)
                if fit:arcs.append(dict(bounds=[int(x+offset),int(y),int(part.shape[1]),int(h)],hue=hue,**fit))
    return arcs


def _wall_palettes(hsv,scale):
    """At least two sparse, long, same-ink building networks are required."""
    gap=max(3,round(scale*.18));length=max(3,round(scale*3))
    for hue in range(0,180,15):
        delta=np.abs(hsv[:,:,0].astype(np.int16)-hue)
        ink=((np.minimum(delta,180-delta)<9)&(hsv[:,:,1]>180)&(hsv[:,:,2]>160)).astype(np.uint8)
        joined=cv2.morphologyEx(ink,cv2.MORPH_CLOSE,np.ones((gap,gap),np.uint8))
        _,labs,stats,_=cv2.connectedComponentsWithStats(joined,8);networks=[]
        for label,(x,y,w,h,area) in enumerate(stats[1:],1):
            if max(w,h)<scale*8 or area>w*h*.5:continue
            local=ink[y:y+h,x:x+w]*(labs[y:y+h,x:x+w]==label)
            lines=cv2.morphologyEx(local,cv2.MORPH_OPEN,np.ones((1,length),np.uint8))|cv2.morphologyEx(local,cv2.MORPH_OPEN,np.ones((length,1),np.uint8))
            if lines.sum()>=scale*6:networks.append(label)
        if len(networks)>=2:yield hue,ink,len(networks)


def _architectural(hsv,boxes,protected,scale):
    out={};arcs=_door_arcs(hsv,scale);dark=(hsv[:,:,2]<115).astype(np.uint8)
    for hue,wall,networks in _wall_palettes(hsv,scale):
        for i,box in enumerate(boxes):
            if i in protected or _closed_frame(dark,box):continue
            x,y,w,h=map(round,box)
            if min(w,h)<scale*.15 or max(w,h)>scale*3:continue
            pad=round(scale*.18);near=wall[max(0,y-pad):y+h+pad,max(0,x-pad):x+w+pad]
            if near.sum()<min(w,h)*3:continue
            # A small candidate contained in a quarter-ellipse with both radial
            # door leaves is supported by nearby wall ink, not by colour alone.
            for arc in arcs:
                if max(w,h)>scale*.5 or min(arc['radial_support'])<.8:continue
                if _intersection(box,arc['bounds'])>=w*h*.7:
                    out[i]=dict(reason='door_swing_fragment',wall_hue=hue,supporting_networks=networks,arc=arc);break
            if i in out:continue
            local=wall[y:y+h,x:x+w]
            if not .2<local.mean()<.65 or min(w,h)<scale*.4:continue
            # Hollow wall pockets have no printed interior identifier and are
            # flanked by independent door arcs; solid or framed stands survive.
            crop=dark[y+2:y+h-2,x+2:x+w-2]
            _,_,glyphs,_=cv2.connectedComponentsWithStats(crop,8)
            if any(a>0 and b>0 and a+c<crop.shape[1] and b+d<crop.shape[0] and d>h*.25 and c>h*.12 and .08<c_area/(c*d)<.85 for a,b,c,d,c_area in glyphs[1:]):continue
            left=[];right=[]
            for arc in arcs:
                a,b,c,d=arc['bounds']
                if b+d<y-scale*.4 or b>y+h:continue
                if -scale*.12<=x-a-c<=scale*.5:left.append(arc)
                if -scale*.12<=a-x-w<=scale*.5:right.append(arc)
            if left and right:
                out[i]=dict(reason='door_flanked_wall_pocket',wall_hue=hue,supporting_networks=networks,arcs=[left[-1],right[0]])
    # An island fully inside a confirmed hollow wall pocket belongs to that
    # architectural object. Protected/framed stands are still never inherited.
    parents=[(i,e) for i,e in out.items() if e['reason']=='door_flanked_wall_pocket']
    for i,b in enumerate(boxes):
        if i in protected or i in out or _closed_frame(dark,b):continue
        for j,e in parents:
            if b[2]*b[3]<boxes[j][2]*boxes[j][3]*.25 and _intersection(b,boxes[j])>=b[2]*b[3]*.98:
                out[i]=dict(reason='wall_pocket_inner_island',parent_bounds=[float(v) for v in boxes[j]],wall_hue=e['wall_hue']);break
    return out


def _circled_diamond(hsv,box,scale):
    """Require both a circular ring and four interior diamond sides in one ink."""
    x,y,w,h=map(round,box)
    if not scale*.35<min(w,h)<scale or max(w,h)>min(w,h)*1.4:return None
    pad=round(min(w,h)*.5);left=max(0,x-pad);top=max(0,y-pad)
    crop=hsv[top:y+h+pad,left:x+w+pad]
    for hue in range(0,180,15):
        delta=np.abs(crop[:,:,0].astype(np.int16)-hue)
        ink=((np.minimum(delta,180-delta)<12)&(crop[:,:,1]>120)&(crop[:,:,2]>160)).astype(np.uint8)
        if not .03<ink.mean()<.3:continue
        circles=cv2.HoughCircles(cv2.GaussianBlur(ink*255,(3,3),0),cv2.HOUGH_GRADIENT,1,min(w,h)*.5,
                                param1=80,param2=12,minRadius=round(min(w,h)*.4),maxRadius=round(max(w,h)*.7))
        if circles is None:continue
        def support(points,width):
            return float(np.mean([ink[max(0,round(b)-width):round(b)+width+1,max(0,round(a)-width):round(a)+width+1].any() for a,b in points]))
        for cx,cy,r in circles[0]:
            if not x-left<=cx<=x+w-left or not y-top<=cy<=y+h-top:continue
            yy,xx=np.indices(ink.shape);core=(xx-cx)**2+(yy-cy)**2<(r*.5)**2
            if np.mean((crop[:,:,1][core]<65)&(crop[:,:,2][core]>190))<.75:continue
            stroke=max(1,round(r*.08))
            angles=np.linspace(0,2*np.pi,72,endpoint=False)
            ring=support(np.column_stack([cx+r*np.cos(angles),cy+r*np.sin(angles)]),stroke)
            if ring<.85:continue
            points=np.array([[0,-r],[r,0],[0,r],[-r,0],[0,-r]])
            sides=[support(points[k]+(points[k+1]-points[k])*np.linspace(.15,.85,12)[:,None]+[cx,cy],max(1,stroke//2)) for k in range(4)]
            if min(sides)>=.75:
                return dict(reason='circled_diamond_symbol',hue=hue,center=[float(cx+left),float(cy+top)],radius=float(r),ring_support=ring,diamond_support=sides)
    return None


def _capacity_read(runtime,ink):
    line=np.full((*ink.shape,3),255,np.uint8);line[ink>0]=0
    reads=[_read_line(runtime,line),_read_line(runtime,cv2.resize(line,None,fx=2,fy=2,interpolation=cv2.INTER_CUBIC))]
    text=[unicodedata.normalize('NFKC',r['text']).strip().casefold() for r in reads]
    if re.fullmatch(r'[0-9]{1,4}\s+pax',text[0]) and text[0]==text[1] and all(r['confidence']>=.94 and r['minimum_confidence']>=.8 for r in reads):
        return dict(term=text[0],reads=reads)
    return None


def _capacity(hsv,boxes,protected,scale):
    runtime,_=_runtime(os.environ.get('VENUE_OCR_MODEL',str(DEFAULT_MODEL)))
    if runtime is None:return {}
    out={};dark=(hsv[:,:,2]<115).astype(np.uint8)
    for hue in range(0,180,15):
        delta=np.abs(hsv[:,:,0].astype(np.int16)-hue)
        ink=((np.minimum(delta,180-delta)<10)&(hsv[:,:,1]>40)&(hsv[:,:,2]>140)).astype(np.uint8)
        for line in _lines(_characters(ink)):
            x,y,w,h=(line[k] for k in ['x','y','w','h'])
            if not 3<=len(line['chars'])<=12 or h>scale*.7:continue
            hits=[i for i,b in enumerate(boxes) if i not in protected and max(b[2:])<scale*.8 and _intersection(b,(x,y,w,h))>=b[2]*b[3]*.7 and not _closed_frame(dark,b)]
            if not hits:continue
            evidence=_capacity_read(runtime,ink[y:y+h,x:x+w])
            if evidence:
                for i in hits:out[i]=dict(reason='capacity_caption_fragment',label_bounds=[x,y,w,h],**evidence)
    return out


def facility_rejections(image,data,*,architecture=True,labels=True):
    hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);boxes=source_boxes(data)
    anchors=_anchors(hsv,(hsv[:,:,2]<115).astype(np.uint8),boxes,data['booths'])
    if len(anchors)<12 or len(anchors)<len(boxes)*.4:return {}
    scale=float(np.median([min(a['bounds'][2:]) for a in anchors]))
    protected={a['index'] for a in anchors}|{a['finalPredictionIndex'] for a in data['diagnostics'].get('coloredFrameReconciliations',[]) if a['finalPredictionIndex'] is not None}
    out=_architectural(hsv,boxes,protected,scale) if architecture else {}
    if architecture:
        dark=(hsv[:,:,2]<115).astype(np.uint8)
        for i,b in enumerate(boxes):
            if i in protected or i in out or _closed_frame(dark,b):continue
            evidence=_circled_diamond(hsv,b,scale)
            if evidence:out[i]=evidence
    if labels:out.update(_capacity(hsv,boxes,protected,scale))
    return out


def filter_drawing_facilities(image,data,*,architecture=True,labels=True):
    removed=facility_rejections(image,data,architecture=architecture,labels=labels)
    if not removed:return data
    result=deepcopy(data);kept=[i for i in range(len(data['booths'])) if i not in removed];mapping={i:j for j,i in enumerate(kept)}
    result['booths']=[result['booths'][i] for i in kept]
    for values in result['diagnostics'].values():
        if isinstance(values,list):
            for a in values:
                if isinstance(a,dict):
                    for key in ['finalPredictionIndex','adjustedBoothFinalIndex']:
                        if key in a:a[key]=mapping.get(a[key])
    result['diagnostics']['drawingFacilityRejections']=[dict(candidateIndex=i,boothId=data['booths'][i]['id'],**e) for i,e in sorted(removed.items())]
    if 'outlinedBoothAdditions' in result['diagnostics']:
        result['diagnostics']['outlinedBoothsRetained']=sum(a.get('finalPredictionIndex') is not None for a in result['diagnostics']['outlinedBoothAdditions'])
    return result
