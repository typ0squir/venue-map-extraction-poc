"""Reconcile pale fills and recover embedded, richly labeled rounded frames."""
import cv2
import numpy as np

from . import outlined_booths as outline
from .drawing_clutter import source_boxes
from .render import booth_mask,rings


def reconcile_pale_frames(data,image,established):
    """Contract an existing solid pale fill only to its supported source frame."""
    hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);boxes=source_boxes(data);changes=[]
    unit=data['hall']['unitSizePixels'];origin=np.asarray(data['hall']['originPixels'])
    for index,(booth,box) in enumerate(zip(data['booths'],boxes)):
        x,y,w,h=box;lo=np.array([x,y]);hi=lo+[w,h]
        if min(w,h)<10 or booth['areaUnits']*unit*unit<w*h*.95:continue
        polygons=rings(booth)
        if len(polygons)!=1 or len(polygons[0])!=4:continue
        points=(np.asarray(polygons[0])+[booth['x'],booth['y']])*unit+origin
        if not np.all(np.minimum(np.abs(points-lo),np.abs(points-hi))<1e-5):continue
        px,py=np.maximum(0,np.ceil(lo)).astype(int);rx,by=np.minimum([image.shape[1],image.shape[0]],np.floor(hi)).astype(int)
        core=hsv[py+2:by-2,px+2:rx-2]
        if not core.size:continue
        surface=np.median(core.reshape(-1,3),axis=0)
        if not 10<=surface[1]<=65 or surface[2]<180:continue
        choices=[]
        for r in established:
            if not r.local_background:continue
            a=np.array([r.x,r.y]);b=a+[r.w,r.h];delta=np.r_[a-lo,hi-b]
            if np.any(delta<-.05) or np.any(delta>max(1.5,min(w,h)*.07)):continue
            if not .8<=r.w*r.h/(w*h)<.97:continue
            # The source border is a different vivid ink, not another weak
            # tone within the pale fill; all four sides must confirm it.
            pad=max(2,round(min(r.w,r.h)*.18));edges=[]
            for axis,pos,cross,size in [(0,r.x,r.y,r.h),(1,r.y,r.x,r.w),(0,r.x+r.w,r.y,r.h),(1,r.y+r.h,r.x,r.w)]:
                low=max(0,pos-1);high=min(hsv.shape[1-axis],pos+2)
                strip=hsv[cross+pad:cross+size-pad,low:high] if axis==0 else hsv[low:high,cross+pad:cross+size-pad]
                hue_delta=np.abs(strip[:,:,0].astype(float)-surface[0])
                hue_delta=np.minimum(hue_delta,180-hue_delta)
                # A dark outline in the fill's own hue is part of a colored
                # booth's boundary, not a contrasting frame on a pale field.
                vivid=(strip[:,:,1]>max(80,surface[1]+40))&(hue_delta>=20)
                edges.append(np.any(vivid,axis=1 if axis==0 else 0).mean())
            if min(edges)<.85:continue
            choices.append(r)
        if not choices:continue
        r=max(choices,key=lambda r:r.w*r.h);width=round(r.w/unit,6);height=round(r.h/unit,6)
        updated=dict(booth);updated.pop('cells',None)
        updated.update(x=round((r.x-origin[0])/unit,6),y=round((r.y-origin[1])/unit,6),width=width,height=height,
            areaUnits=round(r.w*r.h/(unit*unit),6),polygons=[[[0,0],[width,0],[width,height],[0,height]]])
        data['booths'][index]=updated
        changes.append(dict(candidateIndex=index,boothId=booth['id'],beforeBoundsPixels=list(map(float,box)),afterBoundsPixels=[r.x,r.y,r.w,r.h]))
    if changes:data['diagnostics']['paleFrameReconciliations']=changes
    return data


def _embedded_support(box,established):
    """A different frame ink needs a shared module and surrounding old stands."""
    x,y,w,h=box;neighbors=[];sides=set()
    for r in established:
        # The contour follows the inner edge of a rounded stroke, whereas old
        # rectangular anchors may use its outer/center edge.
        unit=min(r.w,r.h);tol=max(2,unit*.1)
        if not all(1<=round(d/unit)<=8 and abs(d-round(d/unit)*unit)<=tol*round(d/unit) for d in [w-1,h-1,r.w,r.h]):continue
        dx=max(x-r.x-r.w,r.x-x-w,0);dy=max(y-r.y-r.h,r.y-y-h,0)
        if max(dx,dy)>unit*3:continue
        if min(abs(a-b) for a in [x,x+w-1] for b in [r.x,r.x+r.w])>tol and min(abs(a-b) for a in [y,y+h-1] for b in [r.y,r.y+r.h])>tol:continue
        neighbors.append(r)
        if r.y+r.h<=y+tol:sides.add('above')
        if r.y>=y+h-tol:sides.add('below')
        if r.x+r.w<=x+tol:sides.add('left')
        if r.x>=x+w-tol:sides.add('right')
    # Support must come from more than a single remote row.
    return len(neighbors) if len(neighbors)>=3 and len(sides)>=2 else 0


def _caption_structure(ink):
    """A large caption and separate compact footer must be wholly enclosed."""
    h,w=ink.shape;labels,stats,complete=outline._complete_components(ink)
    complete=[i for i in complete if stats[i,4]>=2]
    clean=np.isin(labels,complete).astype(np.uint8)
    active=clean.sum(1)>=2;edges=np.diff(np.r_[False,active,False].astype(int));rows=[]
    for a,b in zip(np.flatnonzero(edges==1),np.flatnonzero(edges==-1)):
        if b-a<3:continue
        xs=np.flatnonzero(clean[a:b].any(0));left,right=xs[0],xs[-1]+1
        components=[stats[i] for i in complete if a<=stats[i,1] and stats[i,1]+stats[i,3]<=b]
        if not outline._label_shape(components,w,h):continue
        rows.append((a,b,left,right,components))
    headers=[r for r in rows if r[1]<=h*.5 and r[3]-r[2]>=w*.55]
    footers=[r for r in rows if r[0]>=h*.6 and .1*w<=r[3]-r[2]<=w*.35 and abs((r[2]+r[3])/2-w/2)<=w*.15 and len(r[4])>=2]
    return bool(headers and footers and len(rows)>=3)


def find_rounded_frames(image,established):
    if not established:return []
    hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);white=float(np.percentile(hsv[:,:,2],95))
    ink=((hsv[:,:,1]>30)|(hsv[:,:,2]<white*.94)).astype(np.uint8)
    contours,hierarchy=cv2.findContours(ink,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
    if hierarchy is None:return []
    result=[]
    for i,c in enumerate(contours):
        if hierarchy[0,i,3]<0:continue
        x,y,w,h=box=cv2.boundingRect(c)
        if min(w,h)<max(18,min(ink.shape)*.005) or not 1.5<=w/h<=6 or cv2.contourArea(c)<w*h*.85:continue
        if not _embedded_support(box,established):continue
        shape=np.zeros((h,w),np.uint8);cv2.drawContours(shape,[c-[x,y]],-1,1,cv2.FILLED)
        # Each corner must be genuinely rounded, not a clipped rectangular edge.
        corner=max(2,round(h*.12))
        if not all(.15<float(a.mean())<.85 for a in [shape[:corner,:corner],shape[:corner,-corner:],shape[-corner:,:corner],shape[-corner:,-corner:]]):continue
        patch=hsv[y:y+h,x:x+w];band=max(2,round(h*.2))
        if min(x,y)<2 or x+w+2>=hsv.shape[1] or y+h+2>=hsv.shape[0]:continue
        # Hole contours follow the inner stroke edge. The saturated core may
        # lie just outside that contour on the right or bottom.
        edges=[hsv[y-1:y+3,x+band:x+w-band,1]>80,hsv[y+h-3:y+h+1,x+band:x+w-band,1]>80,
               hsv[y+band:y+h-band,x-1:x+3,1]>80,hsv[y+band:y+h-band,x+w-3:x+w+1,1]>80]
        if min(np.any(a,axis=0 if k<2 else 1).mean() for k,a in enumerate(edges))<.85:continue
        surface=np.median(image[y+3:y+h-3,x+3:x+w-3].reshape(-1,3),axis=0)
        if min(surface)<160:continue
        if not _caption_structure(((patch[:,:,1]>80)|(patch[:,:,2]<white*.65)).astype(np.uint8)):continue
        polygon=cv2.approxPolyDP(c, max(.4,min(w,h)*.01),True)[:,0,:].astype(float)
        center=np.array([x+(w-1)/2,y+(h-1)/2]);polygon=center+(polygon-center)*np.array([(w-1.6)/(w-1),(h-1.6)/(h-1)])
        result.append((polygon,box))
    return sorted(result,key=lambda v:(v[1][1],v[1][0]))


def append_rounded_frames(data,image,established):
    proposals=find_rounded_frames(image,established)
    if not proposals:return data
    unit=data['hall']['unitSizePixels'];origin=np.asarray(data['hall']['originPixels']);coverage=np.zeros(image.shape[:2],np.uint8)
    for booth in data['booths']:
        polygons=[(np.asarray(r)+[booth['x'],booth['y']])*unit+origin for r in rings(booth)];points=np.concatenate(polygons)
        low=np.maximum(0,np.floor(points.min(0))).astype(int);high=np.minimum([image.shape[1],image.shape[0]],np.ceil(points.max(0))).astype(int)
        if np.any(high<=low):continue
        coverage[low[1]:high[1],low[0]:high[0]]|=booth_mask(dict(x=0,y=0,polygons=[(p-low).tolist() for p in polygons]),(high[1]-low[1],high[0]-low[0]),1)
    added=[];hx,hy,hw,hh=data['hall']['boundsPixels']
    for polygon,box in proposals:
        low=polygon.min(0);high=polygon.max(0)
        if np.any(low<np.maximum([hx,hy],origin)) or np.any(high>[hx+hw,hy+hh]):continue
        x,y,w,h=box;local=booth_mask(dict(x=0,y=0,polygons=[(polygon-[x,y]).tolist()]),(h,w),1)
        if np.any((local>0)&(coverage[y:y+h,x:x+w]>0)):continue
        index=len(data['booths']);position=(low-origin)/unit;size=(high-low)/unit
        color=np.median(image[y:y+h,x:x+w][local>0],axis=0).astype(int)
        data['booths'].append(dict(id=f'booth_{index}',x=round(float(position[0]),6),y=round(float(position[1]),6),width=round(float(size[0]),6),height=round(float(size[1]),6),
            polygons=[np.round((polygon-low)/unit,6).tolist()],areaUnits=round(float(cv2.contourArea(polygon.astype(np.float32)))/(unit*unit),6),
            color='#{:02x}{:02x}{:02x}'.format(*color[::-1]),name='',description=''))
        coverage[y:y+h,x:x+w]|=local;added.append(dict(candidateIndex=index,polygonPixels=polygon.tolist(),boundsPixels=list(box)))
    data['diagnostics']['roundedFrameCandidates']=len(proposals);data['diagnostics']['roundedFrameAdditions']=added
    return data
