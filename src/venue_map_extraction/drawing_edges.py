"""Source-connected trim, crossed structural terminals and overhanging label fill."""
from copy import deepcopy
import cv2
import numpy as np
from .colored_frame_reconciliation import _anchors
from .colored_drawing_filter import _closed_frame
from .drawing_clutter import source_boxes
from .drawing_facilities import _door_arcs
from .document_regions import _characters,_intersection


def _palette(hsv,hue):
    delta=np.abs(hsv[:,:,0].astype(np.int16)-hue)
    return ((np.minimum(delta,180-delta)<9)&(hsv[:,:,1]>100)&(hsv[:,:,2]>150)).astype(np.uint8)


def _open_trim(hsv,ink,box,scale):
    x,y,w,h=map(round,box)
    if not scale*.2<min(w,h)<scale*.6 or max(w,h)>scale:return None
    local=ink[y:y+h,x:x+w];pad=max(2,round(min(w,h)*.2))
    if not local.size or not .15<local.mean()<.6:return None
    core=hsv[y+pad:y+h-pad,x+pad:x+w-pad]
    if not core.size or np.mean((core[:,:,1]<60)&(core[:,:,2]>210))<.9:return None
    dark=(core[:,:,2]<115).astype(np.uint8)
    if any(c>=2 and d>=3 and area>=3 for a,b,c,d,area in cv2.connectedComponentsWithStats(dark,8)[2][1:]):return None
    # A scaled source stroke may round just outside the candidate rectangle.
    edges=[ink[max(0,y-pad):y+pad+1,x+pad:x+w-pad],ink[y+h-pad:y+h+pad+1,x+pad:x+w-pad],
           ink[y+pad:y+h-pad,max(0,x-pad):x+pad+1],ink[y+pad:y+h-pad,x+w-pad:x+w+pad+1]]
    if any(not e.size for e in edges):return None
    support=[float(np.any(e,axis=0 if i<2 else 1).mean()) for i,e in enumerate(edges)]
    if sum(v>=.9 for v in support)==3 and min(support)<.2:
        return dict(reason='open_architectural_trim',edge_support=support)
    return None


def _hinge(box,arc):
    x,y,w,h=arc['bounds']
    points=[(x+w-1,y+h-1),(x,y+h-1),(x,y),(x+w-1,y)]
    px,py=points[arc['corner']];a,b,c,d=box
    return [px,py] if a-2<=px<=a+c+2 and b-2<=py<=b+d+2 else None


def _crossed_terminal(hsv,ink,box,scale):
    x,y,w,h=map(round,box)
    if min(w,h)<scale*.15 or max(w,h)>scale*.5:return None
    pad=round(scale*.6);left=max(0,x-pad);top=max(0,y-pad)
    local=ink[top:y+h+pad,left:x+w+pad]
    contours,hierarchy=cv2.findContours(local,cv2.RETR_TREE,cv2.CHAIN_APPROX_SIMPLE)
    if hierarchy is None:return None
    holes=[]
    for i,contour in enumerate(contours):
        if hierarchy[0,i,3]<0:continue
        a,b,c,d=cv2.boundingRect(contour);area=cv2.contourArea(contour)
        if not 3<=min(c,d)<=scale*.25 or max(c,d)>scale*.4 or not .25<area/(c*d)<.7:continue
        core=np.zeros_like(local);cv2.drawContours(core,[contour],-1,1,-1)
        # Holes must be light paper, not contrasting booth numbers or logos.
        p=hsv[top:top+local.shape[0],left:left+local.shape[1]]
        pixels=p[(core>0)&(local==0)]
        if not len(pixels) or np.mean((pixels[:,1]<=100)&(pixels[:,2]>210))<.7:continue
        holes.append((a,b,c,d))
    for a,b,c,d in holes:
        group=[q for q in holes if np.hypot(q[0]+q[2]/2-a-c/2,q[1]+q[3]/2-b-d/2)<min(max(c,d)*3,scale*.65)]
        if len(group)!=4:continue
        lo=np.min([[q[0],q[1]] for q in group],axis=0);hi=np.max([[q[0]+q[2],q[1]+q[3]] for q in group],axis=0)
        gw,gh=hi-lo
        if not .7<gw/gh<1.4 or max(gw,gh)>scale*.7:continue
        center=(lo+hi-1)/2
        centers=np.array([[q[0]+(q[2]-1)/2,q[1]+(q[3]-1)/2] for q in group]);offset=centers-center
        if not all(np.sum((offset[:,axis]*sign>min(gw,gh)*.18)&(np.abs(offset[:,1-axis])<min(gw,gh)*.22))==1 for axis in [0,1] for sign in [-1,1]):continue
        # Verify the two crossing ink diagonals between four triangular holes.
        radius=min(gw,gh)*.45;t=np.linspace(-radius,radius,16)
        support=[]
        for sign in [-1,1]:
            support.append(float(np.mean([local[max(0,round(center[1]+sign*v)-1):round(center[1]+sign*v)+2,max(0,round(center[0]+v)-1):round(center[0]+v)+2].any() for v in t])))
        if min(support)<.9:continue
        bounds=[int(left+lo[0]-2),int(top+lo[1]-2),int(gw+4),int(gh+4)]
        if _intersection(box,bounds)<w*h*.15:continue
        return dict(reason='crossed_structural_terminal',symbol_bounds=bounds,diagonal_support=support)
    return None


def _structure(hsv,boxes,protected,scale):
    out={};dark=(hsv[:,:,2]<115).astype(np.uint8);arcs=_door_arcs(hsv,scale)
    for hue in range(0,180,15):
        ink=_palette(hsv,hue);_,labs,stats,_=cv2.connectedComponentsWithStats(ink,8)
        networks=[];length=max(3,round(scale*2))
        for lab,(x,y,w,h,area) in enumerate(stats[1:],1):
            if max(w,h)<scale*5 or area>w*h*.3:continue
            local=ink[y:y+h,x:x+w]
            lines=cv2.morphologyEx(local,cv2.MORPH_OPEN,np.ones((1,length),np.uint8))|cv2.morphologyEx(local,cv2.MORPH_OPEN,np.ones((length,1),np.uint8))
            if lines.sum()>scale*3:networks.append(lab)
        for i,box in enumerate(boxes):
            if i in protected or i in out or _closed_frame(dark,box):continue
            x,y,w,h=map(round,box)
            if min(w,h)<scale*.15 or max(w,h)>scale:continue
            local=ink[y:y+h,x:x+w]
            if not local.size or local.mean()<.15:continue
            if len(networks)>=2:
                evidence=_open_trim(hsv,ink,box,scale)
                if evidence:
                    out[i]=dict(**evidence,hue=hue,supporting_networks=len(networks));continue
            # A wall-end fragment must contain the actual hinge of a fitted
            # door arc, and its own ink must extend as a narrow wall segment.
            for lab in np.unique(labs[y:y+h,x:x+w]):
                if not lab:continue
                a,b,c,d,area=map(int,stats[lab])
                if max(c,d)<scale*.6 or area>c*d*.65:continue
                if max(c,d)<max(w,h)*1.8:continue
                linear=None
                if max(c,d)<min(c,d)*3:
                    # Compression can join parallel wall strokes and widen
                    # their component. Require a long, narrow SOURCE stroke
                    # touching the candidate rather than widening the ratio gate.
                    region=(labs[b:b+d,a:a+c]==lab).astype(np.uint8)
                    length=max(3,round(scale*.6))
                    for kernel in [(length,1),(1,length)]:
                        lines=cv2.morphologyEx(region,cv2.MORPH_OPEN,np.ones(kernel,np.uint8))
                        _,_,segments,_=cv2.connectedComponentsWithStats(lines,8)
                        for sx,sy,sw,sh,_ in segments[1:]:
                            bounds=[int(a+sx),int(b+sy),int(sw),int(sh)]
                            if max(sw,sh)>=length and max(sw,sh)>=min(sw,sh)*3 and _intersection(box,bounds)>0:
                                linear=bounds;break
                        if linear:break
                    if linear is None:continue
                for arc in arcs:
                    hinge=_hinge(box,arc)
                    if hinge and max(w,h)<scale*.5:
                        out[i]=dict(reason='door_hinge_wall_fragment',wall_hue=hue,wall_bounds=[a,b,c,d],hinge=hinge,arc=arc)
                        if linear:out[i]['wall_linear_bounds']=linear
                        break
                if i in out:break
            if i in out:continue
            # A crossed terminal alone could be a booth logo. It must be part
            # of a sparse source component with long strokes on both axes.
            for lab in np.unique(labs[y:y+h,x:x+w]):
                if not lab:continue
                a,b,c,d,area=map(int,stats[lab])
                if max(c,d)<scale*2 or min(c,d)<scale or area>c*d*.25:continue
                region=(labs[b:b+d,a:a+c]==lab).astype(np.uint8);length=max(3,round(scale*.8))
                hor=cv2.morphologyEx(region,cv2.MORPH_OPEN,np.ones((1,length),np.uint8))
                ver=cv2.morphologyEx(region,cv2.MORPH_OPEN,np.ones((length,1),np.uint8))
                if min(hor.sum(),ver.sum())<scale:continue
                evidence=_crossed_terminal(hsv,ink,box,scale)
                if evidence:out[i]=dict(**evidence,hue=hue,structural_bounds=[a,b,c,d]);break
    return out


def _overhang(hsv,boxes,protected,anchors,scale):
    dark=(hsv[:,:,2]<160).astype(np.uint8);length=max(3,round(scale*1.3))
    lines=cv2.morphologyEx(dark,cv2.MORPH_OPEN,np.ones((1,length),np.uint8))|cv2.morphologyEx(dark,cv2.MORPH_OPEN,np.ones((length,1),np.uint8))
    chars=[c for c in _characters(dark&~lines) if scale*.3<c.h<scale*.8 and c.w<c.h]
    out={}
    for i,box in enumerate(boxes):
        if i in protected or max(box[2:])>scale*.4 or _closed_frame(dark,box):continue
        x,y,w,h=map(round,box);p=hsv[y:y+h,x:x+w]
        pale=(p[:,:,1]>25)&(p[:,:,1]<100)&(p[:,:,2]>210)
        if not pale.size or pale.mean()<.7:continue
        for c in chars:
            if not c.y+c.h*.8<=y<=c.y+c.h*1.1 or y+h>c.y+c.h*1.6 or h>c.h*.6:continue
            if abs(x-c.x)>c.h*.15 or w>c.w*1.2 or w<c.w*.7:continue
            for anchor in anchors:
                a,b,aw,ah=anchor['bounds']
                if not 0<=x-a-aw<=scale*.12 or not (b<=y and y+h<=b+ah):continue
                peers=[q for q in chars if q is not c and a<=q.x and q.x+q.w<=a+aw and b<=q.y and q.y+q.h<=b+ah and abs(q.y+q.h/2-c.y-c.h/2)<c.h*.2 and .8*c.h<q.h<1.2*c.h]
                if len(peers)<2:continue
                delta=abs(float(np.median(p[:,:,0][pale]))-anchor['hue'])
                if min(delta,180-delta)>10:continue
                out[i]=dict(reason='label_overhang_fill',glyph_bounds=[c.x,c.y,c.w,c.h],parent_bounds=[float(v) for v in anchor['bounds']],aligned_inside_characters=len(peers));break
            if i in out:break
    return out


def edge_rejections(image,data,*,structural=True,overhang=True):
    hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);boxes=source_boxes(data)
    anchors=_anchors(hsv,(hsv[:,:,2]<115).astype(np.uint8),boxes,data['booths'])
    if len(anchors)<12 or len(anchors)<len(boxes)*.4:return {}
    scale=float(np.median([min(a['bounds'][2:]) for a in anchors]))
    protected={a['index'] for a in anchors}|{a['finalPredictionIndex'] for a in data['diagnostics'].get('coloredFrameReconciliations',[]) if a['finalPredictionIndex'] is not None}
    out=_structure(hsv,boxes,protected,scale) if structural else {}
    if overhang:out.update(_overhang(hsv,boxes,protected,anchors,scale))
    return out


def filter_drawing_edges(image,data,*,structural=True,overhang=True):
    removed=edge_rejections(image,data,structural=structural,overhang=overhang)
    if not removed:return data
    result=deepcopy(data);kept=[i for i in range(len(data['booths'])) if i not in removed];mapping={i:j for j,i in enumerate(kept)}
    result['booths']=[result['booths'][i] for i in kept]
    for values in result['diagnostics'].values():
        if isinstance(values,list):
            for a in values:
                if isinstance(a,dict):
                    for key in ['finalPredictionIndex','adjustedBoothFinalIndex']:
                        if key in a:a[key]=mapping.get(a[key])
    result['diagnostics']['drawingEdgeRejections']=[dict(candidateIndex=i,boothId=data['booths'][i]['id'],**e) for i,e in sorted(removed.items())]
    if 'outlinedBoothAdditions' in result['diagnostics']:
        result['diagnostics']['outlinedBoothsRetained']=sum(a.get('finalPredictionIndex') is not None for a in result['diagnostics']['outlinedBoothAdditions'])
    return result
