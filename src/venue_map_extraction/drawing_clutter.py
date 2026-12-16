"""Final source-evidence filtering for drawing text, callouts and page artwork.

No OCR, event identity, reference annotations or fixed page coordinates are used.
The filter selects candidates after both colored and outlined booth recovery;
it never changes the hall, scale, IDs or vertices of surviving booths.
"""
from copy import deepcopy

import cv2
import numpy as np

from .document_regions import _characters, _lines, _intersection
from .render import rings


def source_boxes(data):
    """Bounding boxes in original image pixels (including fractional edges)."""
    boxes=[]
    for b in data['booths']:
        pts=np.concatenate([np.asarray(p)+[b['x'],b['y']] for p in rings(b)])*data['hall']['unitSizePixels']+data['hall']['originPixels']
        low=pts.min(axis=0);high=pts.max(axis=0);boxes.append([*low,*(high-low)])
    return boxes

def _ink_by_hue(hsv,white):
    # Threshold saturation and brightness once. Hue is an 8-bit plane, so
    # compute the circular distance for the lookup table rather than per pixel.
    plane = cv2.extractChannel(hsv,0)
    eligible = ((hsv[:,:,1]>40)&(hsv[:,:,2]>white*.5)).astype(np.uint8)
    for hue in range(0,180,15):
        delta = np.abs(np.arange(256)-hue)
        lut = (np.minimum(delta,180-delta)<=10).astype(np.uint8)
        yield hue, cv2.LUT(plane,lut) & eligible


def _chromatic_text(hsv,white,boxes,booths):
    out={}
    blank=(hsv[:,:,1]<=22)&(hsv[:,:,2]>=white*.85)
    protected={i for i,box in enumerate(boxes) if _internal_label(hsv,white,box)}
    # Separate ink hues so a dimension glyph touching a different-color line
    # is not absorbed into the floorplan component. Connected glyphs are allowed.
    for hue,mask in _ink_by_hue(hsv,white):
        for line in _lines(_characters(mask,words=True),words=True):
            chars=line['chars'];font=line['font']
            if len(chars)<2 or line['letters']<3 or sum(c.w for c in chars if c.irregular)<sum(c.w for c in chars)*.6:continue
            x,y,w,h=(line[k] for k in ('x','y','w','h'))
            if np.mean(blank[y:y+h,x:x+w])<.25:continue
            for i,box in enumerate(boxes):
                if i in protected:continue
                x,y,w,h=box
                if not (font*.35<=h<=font*1.5 and w<=font*2):continue
                booth=booths[i]
                # A small rectangular stand can be connected to adjacent stands
                # by labels or colored outlines. The merged ink component's
                # irregularity must not override the candidate's solid shape.
                if booth['areaUnits']>=booth['width']*booth['height']*.9:continue
                for c in chars:
                    if c.irregular and _intersection(box,(c.x,c.y,c.w,c.h))>=w*h*.7:
                        out[i]=dict(reason='chromatic_text_line',hue=hue,font=font,characters=len(chars));break
    return out

def _internal_label(hsv,white,box):
    """Contrasting printed labels inside a fill are evidence against a glyph."""
    x,y,w,h=map(lambda v:int(round(v)),box)
    patch=hsv[max(0,y):min(hsv.shape[0],y+h),max(0,x):min(hsv.shape[1],x+w)]
    if not patch.size:return False
    colored=(patch[:,:,1]>40)&(patch[:,:,2]>white*.5)
    if not colored.any():return False
    hue=float(np.median(patch[:,:,0][colored]))
    delta=np.abs(patch[:,:,0].astype(float)-hue)
    ink=(patch[:,:,2]<white*.65)|((np.minimum(delta,180-delta)>15)&(patch[:,:,1]>40))
    _,_,stats,_=cv2.connectedComponentsWithStats(ink.astype(np.uint8),8)
    glyphs=[s for s in stats[1:] if s[0]>1 and s[1]>1 and
            s[0]+s[2]<patch.shape[1]-1 and s[1]+s[3]<patch.shape[0]-1 and
            3<=s[3]<=h*.75 and s[4]>=5]
    return len(glyphs)>=2 or any(s[2]>=s[3]*1.5 for s in glyphs)


def _callout(hsv,white,box):
    x,y,w,h=map(lambda v:int(round(v)),box)
    if min(w,h)<12 or w<h*1.4:return None
    pad=max(3,round(min(w,h)*.07))
    ax=max(0,x-pad);ay=max(0,y-pad)
    local=hsv[ay:y+h+pad,ax:x+w+pad]
    if not local.size:return None
    neutral=(local[:,:,1]<40)&(local[:,:,2]<white*.8)
    xx=x-ax;yy=y-ay
    edges=[neutral[max(0,yy-pad):yy+pad,xx:xx+w],neutral[yy+h-pad:yy+h+pad,xx:xx+w],
           neutral[yy:yy+h,max(0,xx-pad):xx+pad],neutral[yy:yy+h,xx+w-pad:xx+w+pad]]
    if any(not p.size for p in edges):return None
    if min(np.any(p,axis=0 if i<2 else 1).mean() for i,p in enumerate(edges))<.8:return None
    # A pale tinted panel is required. White booth boxes with nearby diagonal
    # drawing strokes must not be classified from a leader alone.
    inner=hsv[y+pad:y+h-pad,x+pad:x+w-pad]
    if not inner.size:return None
    if np.mean((inner[:,:,1]>=12)&(inner[:,:,1]<=65)&(inner[:,:,2]>=white*.85))<.65:return None
    dark=((inner[:,:,1]<40)&(inner[:,:,2]<white*.7)).astype(np.uint8)
    _,_,stats,_=cv2.connectedComponentsWithStats(dark,8)
    chars=[s for s in stats[1:] if .2*h<=s[3]<=h*.7 and s[2]<=w*.6 and s[4]>=5 and s[0]>0 and s[1]>0 and s[0]+s[2]<dark.shape[1] and s[1]+s[3]<dark.shape[0]]
    if len(chars)<2:return None
    # Require a bent leader: an outward diagonal meeting a short horizontal
    # stub beside the panel. A neighboring panel may occlude the far end.
    margin=round(h*1.7);left=max(0,x-margin);top=max(0,y-margin)
    patch=hsv[top:y+h+margin,left:x+w+margin]
    mask=((patch[:,:,1]<40)&(patch[:,:,2]<white*.8)).astype(np.uint8)*255
    xx=x-left;yy=y-top;mask[max(0,yy-pad):yy+h+pad,max(0,xx-pad):xx+w+pad]=0
    lines=cv2.HoughLinesP(mask,1,np.pi/180,threshold=max(6,round(h*.1)),minLineLength=max(6,h*.12),maxLineGap=max(2,h*.04))
    if lines is None:return None
    lines=[l[0]+np.array([left,top,left,top]) for l in lines]
    horizontal=[l for l in lines if abs(l[3]-l[1])<=max(2,h*.08) and h*.1<=abs(l[2]-l[0])<=h*.8]
    for x1,y1,x2,y2 in lines:
        dx=abs(x2-x1);dy=abs(y2-y1)
        if not (h*.25<=np.hypot(dx,dy)<=h*2 and .25<=dx/max(1,dy)<=2.5):continue
        for px,py,qx,qy in [(x1,y1,x2,y2),(x2,y2,x1,y1)]:
            side=-1 if px<x else 1 if px>x+w else 0
            distance=x-px if side<0 else px-x-w
            if not side or distance>h*1.1 or not y-h*.1<=py<=y+h*1.1:continue
            if (qx-px)*side<=0:continue
            for a,b,c,d in horizontal:
                if min(np.hypot(a-px,b-py),np.hypot(c-px,d-py))>h*.15:continue
                end=max(a,c) if side<0 else min(a,c)
                gap=x-end if side<0 else end-x-w
                if 0<=gap<=h*.45:
                    return dict(reason='leader_callout',leader=[int(x1),int(y1),int(x2),int(y2)],stub=[int(a),int(b),int(c),int(d)])
    return None

def _artwork(hsv,white,box,booth):
    x,y,w,h=map(lambda v:int(round(v)),box)
    H,W=hsv.shape[:2]
    if min(x,y,W-x-w,H-y-h)>min(H,W)*.16 or booth['areaUnits']>=booth['width']*booth['height']*.9:return None
    patch=hsv[max(0,y):min(H,y+h),max(0,x):min(W,x+w)]
    colored=(patch[:,:,1]>28)&(patch[:,:,2]>white*.65)
    if not colored.size or colored.mean()<.25:return None
    hue=float(np.median(patch[:,:,0][colored]));sat=float(np.median(patch[:,:,1][colored]));value=float(np.median(patch[:,:,2][colored]))
    delta=np.abs(patch[:,:,0].astype(float)-hue)
    different=(np.minimum(delta,180-delta)>15)|(patch[:,:,1]<sat*.35)|(patch[:,:,2]<value*.6)
    _,_,stats,_=cv2.connectedComponentsWithStats(different.astype(np.uint8),8)
    letters=[s for s in stats[1:] if s[0]>1 and s[1]>1 and s[0]+s[2]<patch.shape[1]-1 and s[1]+s[3]<patch.shape[0]-1 and 3<=s[3]<=h*.6 and s[4]>=5]
    # Even one fully enclosed contrasting mark may be a booth number or a
    # courtyard. Do not erase an irregular stand merely because it meets an edge.
    if letters:return None
    # Original affinity ink must touch an image edge in the final test below.
    # Check that necessary condition before labeling the full image per booth.
    border=np.concatenate((hsv[0],hsv[-1],hsv[:,0],hsv[:,-1]))
    delta=np.abs(border[:,0].astype(float)-hue)
    if not np.any((np.minimum(delta,180-delta)<12)&(border[:,1]>=max(20,sat*.5))&(border[:,2]>=white*.65)):return None
    delta=np.abs(hsv[:,:,0].astype(float)-hue)
    affinity=((np.minimum(delta,180-delta)<12)&(hsv[:,:,1]>=max(20,sat*.5))&(hsv[:,:,2]>=white*.65)).astype(np.uint8)
    size=max(3,round(min(min(w,h)*.75,min(H,W)*.025)))|1
    # Small gaps in a decorative stripe may separate its rounded cap. Dilation
    # is used for connectivity only, never for the exported booth geometry.
    mask=cv2.dilate(affinity,np.ones((size,size),np.uint8))
    _,labels,stats,_=cv2.connectedComponentsWithStats(mask,8)
    local=labels[max(0,y):min(H,y+h),max(0,x):min(W,x+w)]
    counts=np.bincount(local[colored].ravel());counts[0]=0
    label=int(np.argmax(counts))
    if label==0:return None
    a,b,c,d,area=stats[label]
    # The original ink itself must reach an image edge; dilation alone cannot
    # turn a near-edge shape into page artwork.
    edge=any(np.any((labs==label)&(ink>0)) for labs,ink in [(labels[0],affinity[0]),(labels[-1],affinity[-1]),(labels[:,0],affinity[:,0]),(labels[:,-1],affinity[:,-1])])
    if edge and counts[label]>=colored.sum()*.8:
        return dict(reason='page_edge_artwork',component_bounds=[int(a),int(b),int(c),int(d)],bridge_pixels=size)
    return None

def drawing_rejections(image,data):
    hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);white=float(np.percentile(hsv[:,:,2],95));boxes=source_boxes(data)
    out=_chromatic_text(hsv,white,boxes,data['booths'])
    for i,box in enumerate(boxes):
        if i not in out:
            evidence=_callout(hsv,white,box) or _artwork(hsv,white,box,data['booths'][i])
            if evidence:out[i]=evidence
    from .cad_diagram_filter import diagram_rejections
    out.update(diagram_rejections(hsv,boxes,data['booths']))
    return out


def filter_drawing_clutter(image, data):
    """Return a selection with auditable stage indices; do not mutate input."""
    removed = drawing_rejections(image, data)
    if not removed:
        return data
    result = deepcopy(data)
    boxes = source_boxes(data)
    kept = [i for i in range(len(data['booths'])) if i not in removed]
    result['booths'] = [result['booths'][i] for i in kept]
    diagnostics = result['diagnostics']
    diagnostics.update(
        drawingClutterRejected=len(removed),
        drawingClutterRejections=[dict(
            candidateIndex=i, boothId=data['booths'][i]['id'],
            boundsPixels=[round(float(v), 3) for v in boxes[i]], **evidence)
            for i, evidence in sorted(removed.items())],
        drawingClutterRetainedIndices=kept)
    final_indices = {old: new for new, old in enumerate(kept)}
    # Existing candidateIndex remains an append-stage index. Provide a separate
    # final index (null for rejected callouts) rather than silently changing it.
    for key in ['outlinedBoothAdditions','precisionFrameAdditions','orientedFrameAdditions','roundedFrameAdditions','paleFrameReconciliations','cadEdgeReconciliations','cadFrameAdditions','openCadFrameAdditions','captionFrameAdditions','narrowCadFrameAdditions','detailCadFrameAdditions','neighborCadFrameAdditions','occludedCadFrameAdditions']:
        for addition in diagnostics.get(key, []):
            addition['finalPredictionIndex'] = final_indices.get(addition['candidateIndex'])
            if 'adjustedBoothIndex' in addition:
                addition['adjustedBoothFinalIndex']=final_indices.get(addition['adjustedBoothIndex'])
    if 'outlinedBoothAdditions' in diagnostics:
        diagnostics['outlinedBoothsRetained'] = sum(
            a['finalPredictionIndex'] is not None for a in diagnostics['outlinedBoothAdditions'])
    return result
