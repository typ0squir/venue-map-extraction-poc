"""Restore text-damaged colored rectangles from their source fill evidence."""
import cv2
import numpy as np

from .render import booth_mask,rings


def _internal_enclosure(patch,white):
    """Do not erase a separate source rectangle even if it was not detected."""
    h,w=patch.shape[:2];length=max(5,round(min(w,h)*.25))
    dark=(patch[:,:,2]<white*.45).astype(np.uint8)
    horizontal=cv2.morphologyEx(dark,cv2.MORPH_OPEN,np.ones((1,length),np.uint8))
    vertical=cv2.morphologyEx(dark,cv2.MORPH_OPEN,np.ones((length,1),np.uint8))
    contours,hierarchy=cv2.findContours(horizontal|vertical,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
    if hierarchy is None:return False
    band=max(1,round(min(w,h)*.1))
    for i,contour in enumerate(contours):
        if hierarchy[0,i,3]<0:continue
        x,y,bw,bh=cv2.boundingRect(contour)
        if (min(bw,bh)>=length and x>=band and y>=band and x+bw<=w-band and y+bh<=h-band
                and cv2.contourArea(contour)>=bw*bh*.85):return True
    return False


def refine_pale_fills(booths,hsv,white,unit,origin):
    """Fill existing rectangular candidates only when source pixels support it.

    Never expand their native bounds, add detections, or occupy another
    candidate. White voids, contrasting fills and nested frames are protected.
    """
    geometry=[];coverage=np.zeros(hsv.shape[:2],np.int32)
    for booth in booths:
        polygons=[(np.asarray(r)+[booth['x'],booth['y']])*unit+origin for r in rings(booth)]
        points=np.concatenate(polygons);lo=points.min(axis=0);hi=points.max(axis=0)
        left,top=np.maximum(0,np.floor(lo)).astype(int)
        right,bottom=np.minimum([hsv.shape[1],hsv.shape[0]],np.ceil(hi)).astype(int)
        mask=booth_mask(dict(x=0,y=0,polygons=[(p-[left,top]).tolist() for p in polygons]),(bottom-top,right-left),1)>0
        coverage[top:bottom,left:right]+=mask
        geometry.append((lo,hi,left,top,mask))
    result=[];changes=[]
    for index,booth in enumerate(booths):
        lo,hi,mx,my,mask=geometry[index]
        left,top,right,bottom=np.rint(np.r_[lo,hi]).astype(int)
        w=right-left;h=bottom-top
        if min(w,h)<8 or left<0 or top<0 or right>hsv.shape[1] or bottom>hsv.shape[0]:
            result.append(booth);continue
        old_inside=np.zeros((h,w),bool)
        x=max(left,mx);y=max(top,my);rx=min(right,mx+mask.shape[1]);by=min(bottom,my+mask.shape[0])
        if rx>x and by>y:old_inside[y-top:by-top,x-left:rx-left]=mask[y-my:by-my,x-mx:rx-mx]
        missing=~old_inside
        if np.mean(old_inside)<.6 or not missing.any():
            result.append(booth);continue
        patch=hsv[top:bottom,left:right]
        selected=old_inside&(patch[:,:,1]>28)&(patch[:,:,2]>=white*.7)
        if np.count_nonzero(selected)<w*h*.25:
            result.append(booth);continue
        hue=float(np.median(patch[:,:,0][selected]));saturation=float(np.median(patch[:,:,1][selected]))
        delta=np.abs(patch[:,:,0].astype(float)-hue)
        affinity=(np.minimum(delta,180-delta)<15)&(patch[:,:,1]>=max(6,saturation*.4))&(patch[:,:,2]>=white*.7)
        band=max(1,round(min(w,h)*.1))
        corners=[affinity[:band,:band],affinity[:band,-band:],affinity[-band:,:band],affinity[-band:,-band:]]
        if min(float(np.mean(p)) for p in corners)<.5:
            result.append(booth);continue
        edges=[np.any(p,axis=axis).mean() for p,axis in [(affinity[:band],0),(affinity[-band:],0),(affinity[:,:band],1),(affinity[:,-band:],1)]]
        foreground=affinity|(patch[:,:,2]<white*.8)
        if min(edges)<.8 or np.mean(foreground[missing])<.85:
            result.append(booth);continue
        blank=((patch[:,:,1]<=15)&(patch[:,:,2]>=white*.9)&missing).astype(np.uint8)
        _,_,stats,_=cv2.connectedComponentsWithStats(blank,connectivity=4)
        if len(stats)>1 and stats[1:,cv2.CC_STAT_AREA].max()>max(4,w*h*.001):
            result.append(booth);continue
        foreign=(missing&(patch[:,:,1]>28)&(patch[:,:,2]>white*.5)&(np.minimum(delta,180-delta)>=15)).astype(np.uint8)
        _,_,stats,_=cv2.connectedComponentsWithStats(foreign,connectivity=4)
        if len(stats)>1 and stats[1:,cv2.CC_STAT_AREA].max()>max(4,w*h*.001):
            result.append(booth);continue
        # A rectangular neutral block is a void/insert, not lettering evidence.
        neutral=(missing&(patch[:,:,1]<=15)&(patch[:,:,2]<white*.9)).astype(np.uint8)
        _,_,stats,_=cv2.connectedComponentsWithStats(neutral,connectivity=4)
        if any(min(bw,bh)>=max(3,min(w,h)*.1) and area>=bw*bh*.9 for _,_,bw,bh,area in stats[1:]):
            result.append(booth);continue
        if _internal_enclosure(patch,white):
            result.append(booth);continue
        if np.any(missing&(coverage[top:bottom,left:right]>0)):
            result.append(booth);continue
        updated=dict(booth);updated.pop('cells',None)
        uw=round(w/unit,4);uh=round(h/unit,4)
        updated.update(x=round((left-origin[0])/unit,4),y=round((top-origin[1])/unit,4),width=uw,height=uh,
            polygons=[[[0,0],[uw,0],[uw,uh],[0,uh]]],areaUnits=round(w*h/(unit*unit),4))
        result.append(updated)
        coverage[my:my+mask.shape[0],mx:mx+mask.shape[1]]-=mask
        coverage[top:bottom,left:right]+=1
        changes.append(dict(candidateIndex=index,filledPixels=int(np.count_nonzero(missing)),boundsPixels=[int(left),int(top),int(w),int(h)]))
    return result,changes
