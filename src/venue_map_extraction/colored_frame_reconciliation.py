"""Reconcile fragmented colored cells against source frames and printed inserts.

Source-confirmed repeated pale frames establish the local drawing convention.
References, event names and booth-number values are never extraction inputs.
"""
from copy import deepcopy

import cv2
import numpy as np

from .drawing_clutter import source_boxes
from .render import booth_mask,rings


def _edge_fit(dark,box,margin,occlusions=()):
    x,y,w,h=box;pad=max(3,round(min(w,h)*.2));edges=[];supports=[]
    for axis,pos,cross,extent in [(0,x,y,h),(1,y,x,w),(0,x+w,y,h),(1,y+h,x,w)]:
        lo=max(1,round(pos-margin));hi=min(dark.shape[1-axis]-1,round(pos+margin)+1)
        patch=dark[cross+pad:cross+extent-pad,lo:hi] if axis==0 else dark[lo:hi,cross+pad:cross+extent-pad]
        if not patch.size:return None
        visible=np.ones(patch.shape,bool)
        for ox,oy,ow,oh in occlusions:
            xs=np.arange(lo,hi) if axis==0 else np.arange(cross+pad,cross+extent-pad)
            ys=np.arange(cross+pad,cross+extent-pad) if axis==0 else np.arange(lo,hi)
            visible &= ~(((ys>=oy)&(ys<oy+oh))[:,None]&((xs>=ox)&(xs<ox+ow))[None,:])
        count=visible.sum(axis=0 if axis==0 else 1)
        support=(patch*visible).sum(axis=0 if axis==0 else 1)/np.maximum(1,count)
        support[count<(extent-2*pad)*.5]=0
        selected=np.flatnonzero(support>=.85)
        if not len(selected):return None
        runs=np.split(selected,np.flatnonzero(np.diff(selected)>1)+1)
        run=min(runs,key=lambda a:abs(float(np.median(a))+lo-pos))
        if len(run)>min(w,h)*.12:return None
        edges.append(int(round(float(np.median(run))+lo+.5)));supports.append(float(support[run].mean()))
    left,top,right,bottom=edges
    if right<=left or bottom<=top:return None
    return (left,top,right-left,bottom-top),supports


def _anchors(hsv,dark,boxes,booths):
    result=[]
    for i,(box,b) in enumerate(zip(boxes,booths)):
        x,y,w,h=map(round,box)
        if min(w,h)<16 or not .8<=w/h<=1.25 or b['areaUnits']<b['width']*b['height']*.95:continue
        if min(x,y)<3 or x+w+3>=hsv.shape[1] or y+h+3>=hsv.shape[0]:continue
        patch=hsv[y:y+h,x:x+w];pale=(patch[:,:,1]>25)&(patch[:,:,1]<160)&(patch[:,:,2]>200)
        if pale.mean()<.65:continue
        fitted=_edge_fit(dark,(x,y,w,h),max(3,min(w,h)*.06))
        if fitted:result.append(dict(index=i,bounds=list(fitted[0]),hue=float(np.median(patch[:,:,0][pale]))))
    return result


def _pale_faces(hsv,dark,anchors,scale,notes):
    proposals=[];hues=sorted({int(round(a['hue']/10)*10)%180 for a in anchors})
    for hue in hues:
        delta=np.abs(hsv[:,:,0].astype(np.int16)-hue)
        affinity=((np.minimum(delta,180-delta)<9)&(hsv[:,:,1]>25)&(hsv[:,:,1]<160)&(hsv[:,:,2]>80)).astype(np.uint8)
        contours,_=cv2.findContours(affinity,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            x,y,w,h=cv2.boundingRect(contour)
            if not scale*.55<=min(w,h) or max(w,h)>scale*1.3 or cv2.contourArea(contour)<w*h*.6:continue
            note=dict(kind='pale_cell',source_component=[x,y,w,h],hue=hue);notes.append(note)
            fit=_edge_fit(dark,(x,y,w,h),scale*.24)
            if fit is None:note['gate']='source_edges';continue
            (x,y,w,h),supports=fit;note.update(bounds=[x,y,w,h],edge_support=supports)
            if not scale*.82<=min(w,h) or max(w,h)>scale*1.18:note['gate']='repeated_size';continue
            patch=hsv[y:y+h,x:x+w];delta=np.abs(patch[:,:,0].astype(float)-hue)
            filled=(np.minimum(delta,180-delta)<10)&(patch[:,:,1]>25)&(patch[:,:,2]>80)
            if filled.mean()<.55:note['gate']='source_fill';continue
            blank=((patch[:,:,1]<20)&(patch[:,:,2]>230)).astype(np.uint8)
            _,_,stats,_=cv2.connectedComponentsWithStats(blank,4)
            if any(a>scale**2*.03 and xx>2 and yy>2 and xx+ww<w-2 and yy+hh<h-2 for xx,yy,ww,hh,a in stats[1:]):
                note['gate']='enclosed_white_void';continue
            note['gate']='proposed';proposals.append((np.array([[x,y],[x+w,y],[x+w,y+h],[x,y+h]],float),note))
    return proposals


def _geometry(data,shape):
    result=[]
    unit=data['hall']['unitSizePixels'];origin=np.asarray(data['hall']['originPixels'])
    for booth in data['booths']:
        ps=[(np.asarray(p)+[booth['x'],booth['y']])*unit+origin for p in rings(booth)]
        xy=np.concatenate(ps);lo=np.maximum(0,np.floor(xy.min(axis=0))).astype(int);hi=np.minimum(shape[1::-1],np.ceil(xy.max(axis=0))).astype(int)
        mask=booth_mask(dict(x=0,y=0,polygons=[(p-lo).tolist() for p in ps]),(hi[1]-lo[1],hi[0]-lo[0]),1)>0
        result.append((int(lo[0]),int(lo[1]),mask))
    return result


def _caption_inserts(hsv,masks,scale):
    labels=[]
    for hue,mask in masks.items():
        contours,_=cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            x,y,w,h=cv2.boundingRect(contour)
            if min(w,h)<scale*.22 or h>scale*1.05 or w>scale*2.4 or not .7<=w/h<=4:continue
            if cv2.contourArea(contour)<w*h*.75:continue
            patch=hsv[y+2:y+h-2,x+2:x+w-2]
            delta=np.abs(patch[:,:,0].astype(float)-hue)
            ink=((patch[:,:,2]<120)|((np.minimum(delta,180-delta)>15)&(patch[:,:,1]>60))).astype(np.uint8)
            _,_,stats,_=cv2.connectedComponentsWithStats(ink,8)
            glyphs=[s for s in stats[1:] if h*.3<=s[3]<=h*.95 and 2<=s[2]<=h*1.3 and 3<=s[4]<s[2]*s[3]*.85]
            if len(glyphs)>=2:labels.append(dict(hue=hue,bounds=[x,y,w,h],glyphs=len(glyphs)))
    return labels


def _concave_enclosures(hsv,dark,polygon,hue,scale):
    """Use separately closed source faces to refine an already concave unit."""
    low=np.maximum(0,np.floor(polygon.min(0)-scale*.25)).astype(int)
    high=np.minimum(dark.shape[1::-1],np.ceil(polygon.max(0)+scale*.25)).astype(int)
    local=dark[low[1]:high[1],low[0]:high[0]]
    contours,hierarchy=cv2.findContours(local,cv2.RETR_TREE,cv2.CHAIN_APPROX_SIMPLE)
    if hierarchy is None:return None
    original=np.zeros(local.shape,np.uint8);cv2.fillPoly(original,[np.rint(polygon-low).astype(np.int32)],1)
    faces=[];evidence=[];union=np.zeros_like(original)
    for contour,relation in zip(contours,hierarchy[0]):
        x,y,w,h=cv2.boundingRect(contour)
        if relation[3]<0 or min(w,h)<scale*.55 or cv2.contourArea(contour)<w*h*.9:continue
        if original[y:y+h,x:x+w].mean()<.75:continue
        patch=hsv[low[1]+y:low[1]+y+h,low[0]+x:low[0]+x+w]
        delta=np.abs(patch[:,:,0].astype(float)-hue)
        if ((np.minimum(delta,180-delta)<9)&(patch[:,:,1]>160)&(patch[:,:,2]>80)).mean()<.5:continue
        box=(int(low[0]+x),int(low[1]+y),w,h)
        fit=_edge_fit(dark,box,scale*.16)
        # A closed inner face is itself a conservative boundary when a side
        # is too thick to estimate its center reliably.
        if fit:box=fit[0]
        xx,yy,ww,hh=box;face=np.array([[xx,yy],[xx+ww,yy],[xx+ww,yy+hh],[xx,yy+hh]],float)
        faces.append(face);evidence.append(list(box));cv2.fillPoly(union,[np.rint(face-low).astype(np.int32)],1)
    if len(faces)<2 or union.sum()<original.sum()*.9 or union.sum()>original.sum()*1.3:return None
    if (union&original).sum()<original.sum()*.9:return None
    # The recovered unit must remain concave, including its blank quadrant.
    x,y,w,h=cv2.boundingRect(np.concatenate([p-low for p in faces]).astype(np.int32))
    if union.sum()>w*h*.85:return None
    return faces,evidence


def _caption_neighbor(dark,label,bodies,scale):
    """A broad aligned body and a shared physical frame can support an inset.

    Thin same-color strips beside an inset may vanish during compression. Only
    the colored caption may mask the frame; a divider between units still vetoes
    the association. No missing source boundary is synthesized.
    """
    x,y,w,h=label['bounds'];gap=max(3,round(scale*.18));rim=max(2,round(scale*.04))
    for bx,by,bw,bh in bodies:
        if not .7<w/bw<1.3 or bh<h*1.5:continue
        overlap=min(x+w,bx+bw)-max(x,bx)
        if overlap<min(w,bw)*.85:continue
        if 0<=y-by-bh<=gap:lo,hi=by+bh,y
        elif 0<=by-y-h<=gap:lo,hi=y+h,by
        else:continue
        left=max(x,bx)+rim;right=min(x+w,bx+bw)-rim
        separator=dark[max(0,lo-rim):hi+rim,left:right]
        if not separator.size or np.any(separator.mean(axis=1)>.85):continue
        xx=min(x,bx);yy=min(y,by);ww=max(x+w,bx+bw)-xx;hh=max(y+h,by+bh)-yy
        # A number panel can cover the edge of its own enclosing frame. Its
        # short occlusion cannot stand in for the remaining long physical edges.
        fit=_edge_fit(dark,(xx,yy,ww,hh),scale*.25,[(x-rim,y-rim,w+2*rim,h+2*rim)])
        if fit:
            return dict(adjacent_body=[bx,by,bw,bh],shared_frame=list(fit[0]),edge_support=fit[1])
    return None


def _filled_faces(hsv,dark,data,scale,notes,precision=True):
    colors=np.array([list(bytes.fromhex(b['color'].lstrip('#')))[::-1] for b in data['booths']],np.uint8).reshape(-1,1,3)
    palette=cv2.cvtColor(colors,cv2.COLOR_BGR2HSV)[:,0,:]
    hues=sorted({int(round(int(h)/10)*10)%180 for h,s,v in palette if s>=160 and v>120})
    masks={}
    for hue in hues:
        delta=np.abs(hsv[:,:,0].astype(np.int16)-hue)
        masks[hue]=((np.minimum(delta,180-delta)<9)&(hsv[:,:,1]>=160)&(hsv[:,:,2]>80)).astype(np.uint8)
    labels=_caption_inserts(hsv,masks,scale)
    if len(labels)<6:return []
    proposals=[];gap=max(3,round(scale*.18))|1;stroke=max(3,round(scale*.1))|1
    for hue,affinity in masks.items():
        augmented=affinity.copy();associated=[];company_panels=[];bodies=None
        # A printed company panel can occlude a filled face. Fill only a hole
        # enclosed by this hue, with several glyphs and an adjoining broad fill.
        # A dark physical divider between the panel and body keeps it separate.
        holes,hierarchy=cv2.findContours(affinity,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
        for hole,relation in zip(holes,hierarchy[0] if hierarchy is not None else []):
            x,y,w,h=cv2.boundingRect(hole)
            if relation[3]<0 or not scale*.3<h<scale*1.2 or not 1.5<w/h<6 or cv2.contourArea(hole)<scale**2*.4:continue
            patch=hsv[y+2:y+h-2,x+2:x+w-2]
            if ((patch[:,:,1]<25)&(patch[:,:,2]>230)).mean()<.5:continue
            ink=(patch[:,:,1]>60).astype(np.uint8)
            _,_,stats,_=cv2.connectedComponentsWithStats(ink,8)
            if sum(h*.3<s[3]<h and s[4]>5 for s in stats[1:])<3:continue
            pad=max(3,round(scale*.18));lx=x+round(w*.15);rx=x+round(w*.85)
            above=affinity[max(0,y-pad):y,lx:rx]
            edge=dark[max(0,y-pad):y+2,lx:rx]
            below=dark[y+h:y+h+pad,lx:rx]
            if not above.size or above.mean()<.6 or edge.mean(axis=1).max()>.8 or not below.size or below.mean(axis=1).max()<.8:continue
            company_panels.append([x,y,w,h])
            cv2.drawContours(augmented,[hole],-1,1,-1)
        for label in labels:
            if label['hue']==hue:continue
            x,y,w,h=label['bounds'];pad=max(3,round(scale*.18));lx=max(0,x-pad);ly=max(0,y-pad)
            patch=affinity[ly:y+h+pad,lx:x+w+pad].copy();inner=patch[y-ly:y-ly+h,x-lx:x-lx+w].sum()
            ring_area=patch.size-w*h
            if ring_area<=0:continue
            evidence=None
            if (patch.sum()-inner)/ring_area<.15:
                if bodies is None:
                    opened=cv2.morphologyEx(affinity,cv2.MORPH_OPEN,np.ones((stroke,stroke),np.uint8))
                    contours,_=cv2.findContours(opened,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
                    bodies=[]
                    for contour in contours:
                        bx,by,bw,bh=cv2.boundingRect(contour)
                        if min(bw,bh)>=scale*.65 and cv2.contourArea(contour)>bw*bh*.9:
                            bodies.append((bx,by,bw,bh))
                evidence=_caption_neighbor(dark,label,bodies,scale)
                if evidence is None:continue
            augmented[y:y+h,x:x+w]=1
            associated.append(dict(label,frame_supported_adjacency=evidence) if evidence else label)
        # Remove thin leaders/letter strokes before bridging fill gaps. Closing
        # first could turn a nearby hollow symbol into a solid attached lobe.
        joined=cv2.morphologyEx(augmented,cv2.MORPH_OPEN,np.ones((stroke,stroke),np.uint8))
        joined=cv2.morphologyEx(joined,cv2.MORPH_CLOSE,np.ones((gap,gap),np.uint8))
        contours,_=cv2.findContours(joined,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            x,y,w,h=cv2.boundingRect(contour)
            if min(w,h)<scale*.65 or cv2.contourArea(contour)<w*h*.9:continue
            pad=max(3,round(min(w,h)*.1));local=dark[y:y+h,x:x+w]
            # A strong full-height/width partition inside a rectangular fill
            # separates units. Concave extensions are not flattened or cut.
            columns=np.flatnonzero(local[pad:-pad].mean(axis=0)>.9)
            rows=np.flatnonzero(local[:,pad:-pad].mean(axis=1)>.9)
            for xx in columns:
                if scale*.6<xx<w-scale*.6:joined[y:y+h,x+xx]=0
            for yy in rows:
                if scale*.6<yy<h-scale*.6:joined[y+yy,x:x+w]=0
        contours,_=cv2.findContours(joined,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            x,y,w,h=cv2.boundingRect(contour);area=cv2.contourArea(contour)
            if min(w,h)<scale*.65 or max(w,h)>scale*10 or max(w,h)>min(w,h)*5 or area<scale**2*.7 or area<w*h*.45:continue
            note=dict(kind='inset_filled_booth',hue=hue,source_component=[x,y,w,h]);notes.append(note)
            enclosed=[a for a in associated if x<=a['bounds'][0]+a['bounds'][2]/2<x+w and y<=a['bounds'][1]+a['bounds'][3]/2<y+h and a['bounds'][2]*a['bounds'][3]<area*.4]
            raw=affinity[y:y+h,x:x+w];face=np.zeros((h,w),np.uint8)
            cv2.drawContours(face,[contour-[x,y]],-1,1,-1)
            if raw[face>0].mean()<.5:note['gate']='dominant_source_fill';continue
            panel_inserts=[p for p in company_panels if x<=p[0]+p[2]/2<x+w and y<=p[1]+p[3]/2<y+h]
            fit=_edge_fit(dark,(x,y,w,h),scale*.25,panel_inserts)
            if precision and fit is None and panel_inserts:
                # Semi-transparent fill can tint the original dark frame.
                # Saturation and value contrast are measured from this face.
                pixels=hsv[y:y+h,x:x+w][raw>0]
                sat=float(np.median(pixels[:,1]));value=float(np.median(pixels[:,2]))
                delta=np.abs(hsv[:,:,0].astype(float)-hue)
                tinted=dark|((np.minimum(delta,180-delta)<9)&(hsv[:,:,1]>sat+24)&(hsv[:,:,2]<value*.96)).astype(np.uint8)
                fit=_edge_fit(tinted,(x,y,w,h),scale*.25,panel_inserts)
                if fit:note['tinted_frame']=True
            if not enclosed and fit is None:note['gate']='caption_or_closed_frame';continue
            # Full dark dividers represent separate units. Thin colored grids
            # under a saturated fill do not have this source evidence.
            core=dark[y+stroke:y+h-stroke,x+stroke:x+w-stroke]
            if not core.size:continue
            if area>w*h*.9 and max(core.mean(axis=0).max(),core.mean(axis=1).max())>.9:note['gate']='internal_dark_divider';continue
            polygon=cv2.approxPolyDP(contour,scale*.02,True)[:,0,:].astype(float)
            if area>w*h*.92 or (fit is not None and area>w*h*.8):
                if fit:(x,y,w,h),support=fit;note['edge_support']=support
                polygon=np.array([[x,y],[x+w,y],[x+w,y+h],[x,y+h]],float)
            elif not all(min(abs(q-p))<=2 for p,q in zip(polygon,np.roll(polygon,1,axis=0))):
                note['gate']='nonorthogonal_boundary';continue
            face=np.zeros((h,w),np.uint8);cv2.fillPoly(face,[np.rint(polygon-[x,y]).astype(np.int32)],1)
            patch=hsv[y:y+h,x:x+w];blank=((patch[:,:,1]<20)&(patch[:,:,2]>230)).astype(np.uint8)
            _,_,stats,_=cv2.connectedComponentsWithStats(blank,4);void=False
            for xx,yy,ww,hh,a in stats[1:]:
                if a<area*.03 or min(xx,yy)<2 or xx+ww>=w-2 or yy+hh>=h-2:continue
                # White space outside a concave face is not an internal void.
                if not all(0<=v<lim for v,lim in [(xx,face.shape[1]),(yy,face.shape[0])]) or face[yy:yy+hh,xx:xx+ww].mean()<.9:continue
                panel=patch[yy:yy+hh,xx:xx+ww];ink=((panel[:,:,1]>60)|(panel[:,:,2]<150)).astype(np.uint8)
                _,_,letters,_=cv2.connectedComponentsWithStats(ink,8)
                if sum(.3*hh<=s[3]<=hh and s[4]>=3 for s in letters[1:])<2:void=True;break
            if void:note['gate']='enclosed_white_void';continue
            if precision and area<w*h*.85:
                bounded=_concave_enclosures(hsv,dark,polygon,hue,scale)
                if bounded:
                    polygon,frames=bounded;note['concave_source_frames']=frames
            note.update(gate='proposed',bounds=[x,y,w,h],caption_inserts=enclosed,company_panels=panel_inserts)
            proposals.append((polygon,note))
    return proposals


def _local(g,box):
    x,y,w,h=box;xx,yy,mask=g;out=np.zeros((h,w),bool)
    lx=max(x,xx);ly=max(y,yy);rx=min(x+w,xx+mask.shape[1]);by=min(y+h,yy+mask.shape[0])
    if rx>lx and by>ly:out[ly-y:by-y,lx-x:rx-x]=mask[ly-yy:by-yy,lx-xx:rx-xx]
    return out


def reconcile_colored_frames(data,image,*,pale=True,inserts=True,precision=True,observations=None):
    hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);dark=(hsv[:,:,2]<115).astype(np.uint8)
    boxes=source_boxes(data);anchors=_anchors(hsv,dark,boxes,data['booths'])
    if len(anchors)<6:return data
    scale=float(np.median([min(a['bounds'][2:]) for a in anchors]));notes=[]
    proposals=_pale_faces(hsv,dark,anchors,scale,notes) if pale else []
    if inserts:proposals+=_filled_faces(hsv,dark,data,scale,notes,precision)
    geometry=_geometry(data,image.shape);areas=[int(g[2].sum()) for g in geometry];replaced={};removed=set();changes=[];accepted=[]
    for polygon,note in proposals:
        pieces=[polygon] if isinstance(polygon,np.ndarray) else polygon
        vertices=np.concatenate(pieces)
        lo=np.floor(vertices.min(axis=0)).astype(int);hi=np.ceil(vertices.max(axis=0)).astype(int);x,y=map(int,lo);w,h=map(int,hi-lo)
        mask=booth_mask(dict(x=0,y=0,polygons=[(p-lo).tolist() for p in pieces]),(h,w),1)>0
        inside=[];union=np.zeros((h,w),bool);outside=np.zeros_like(union)
        for i,g in enumerate(geometry):
            if g[0]>=x+w or g[1]>=y+h or g[0]+g[2].shape[1]<=x or g[1]+g[2].shape[0]<=y:continue
            part=_local(g,(x,y,w,h));common=int(np.count_nonzero(part&mask));area=areas[i]
            if common>=area*.9 and common>0:inside.append((common,i));union|=part
            elif common:outside|=part
        note['input_indices']=[i for _,i in inside]
        coverage_target=mask.copy()
        for px,py,pw,ph in note.get('company_panels',[]):
            coverage_target[max(0,py-y):min(h,py+ph-y),max(0,px-x):min(w,px+pw-x)]=False
        if not inside or not coverage_target.any() or np.mean(union[coverage_target])<.5:note['gate']='existing_coverage';continue
        if any(i in removed or i in replaced for _,i in inside):note['gate']='already_reconciled';continue
        primary=max(inside)[1];old=_local(geometry[primary],(x,y,w,h))
        # Keep pre-existing occupancy belonging to other units. Only tiny border
        # conflicts may trim a proposed face; never erase another booth's core.
        conflict=mask&outside&~union
        for previous in accepted:conflict |= mask&_local(previous,(x,y,w,h))
        if conflict.sum()>mask.sum()*.03:note['gate']='other_booth_occupancy';continue
        mask &= ~conflict
        common=np.count_nonzero(mask&old);value=common/max(1,mask.sum()+geometry[primary][2].sum()-common)
        if len(inside)==1 and value>=.98:note['gate']='already_complete';continue
        updated=deepcopy(data['booths'][primary]);unit=data['hall']['unitSizePixels'];origin=data['hall']['originPixels']
        contours,_=cv2.findContours(cv2.resize(mask.astype(np.uint8),None,fx=2,fy=2,interpolation=cv2.INTER_NEAREST),cv2.RETR_TREE,cv2.CHAIN_APPROX_SIMPLE)
        ps=[]
        for c in contours:
            p=cv2.approxPolyDP(c.astype(np.float32)/2+.25,.25,True)[:,0,:]
            if len(p)>=3:ps.append((p/unit).round(6).tolist())
        updated.pop('cells',None);updated.update(x=round((x-origin[0])/unit,6),y=round((y-origin[1])/unit,6),width=round(w/unit,6),height=round(h/unit,6),polygons=ps,areaUnits=round(float(mask.sum())/unit**2,6))
        accepted.append((x,y,mask.copy()))
        replaced[primary]=updated;removed.update(i for _,i in inside if i!=primary);note['gate']='reconciled'
        changes.append(dict(kind=note['kind'],inputIndices=[i for _,i in inside],retainedId=updated['id'],boundsPixels=[x,y,w,h],
            beforeBooths=[deepcopy(data['booths'][i]) for _,i in inside],afterBooth=deepcopy(updated),sourceEvidence=deepcopy(note),clippedConflictPixels=int(conflict.sum())))
    if observations is not None:observations.extend(notes)
    if not changes:return data
    result=deepcopy(data);kept=[i for i in range(len(data['booths'])) if i not in removed];mapping={i:j for j,i in enumerate(kept)}
    result['booths']=[replaced.get(i,result['booths'][i]) for i in kept]
    for values in result['diagnostics'].values():
        if not isinstance(values,list):continue
        for a in values:
            if isinstance(a,dict):
                for key in ['finalPredictionIndex','adjustedBoothFinalIndex']:
                    if key in a:a[key]=mapping.get(a[key])
    id_to_index={b['id']:i for i,b in enumerate(result['booths'])}
    if 'outlinedBoothAdditions' in result['diagnostics']:
        result['diagnostics']['outlinedBoothsRetained']=sum(
            a.get('finalPredictionIndex') is not None for a in result['diagnostics']['outlinedBoothAdditions'])
    for c in changes:c['finalPredictionIndex']=id_to_index[c['retainedId']]
    result['diagnostics']['coloredFrameReconciliations']=changes
    result['diagnostics']['coloredFrameConvention']=dict(anchorCount=len(anchors),scalePixels=scale,anchorIndices=[a['index'] for a in anchors])
    return result
