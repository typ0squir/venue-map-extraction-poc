"""Repair nearly rectangular colored booths using four visible dark strokes."""
import cv2
import numpy as np

from .render import booth_mask, rings


def dark_frames(hsv, white, scale):
    # A black source stroke blended with a colored CAD fill can retain very
    # high saturation. Darkness, not neutrality, supplies the stroke evidence.
    dark=(hsv[:,:,2]<white*.45).astype(np.uint8)
    length=max(7,round(scale*.7))
    horizontal=cv2.morphologyEx(dark,cv2.MORPH_OPEN,np.ones((1,length),np.uint8))
    vertical=cv2.morphologyEx(dark,cv2.MORPH_OPEN,np.ones((length,1),np.uint8))
    strokes=cv2.morphologyEx(horizontal|vertical,cv2.MORPH_CLOSE,np.ones((3,3),np.uint8))
    contours,hierarchy=cv2.findContours(strokes,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
    frames=[];enclosures=[]
    if hierarchy is None:return frames
    for i,contour in enumerate(contours):
        x,y,w,h=cv2.boundingRect(contour)
        if min(w,h)<length or cv2.contourArea(contour)<w*h*.88:continue
        if hierarchy[0,i,3]>=0 or hierarchy[0,i,2]>=0:
            enclosures.append(((x,y,x+w-1,y+h-1),i))
        if hierarchy[0,i,3]<0:continue
        pad=max(2,round(min(w,h)*.1));edges=[]
        for axis,pos,cross,extent in [(0,x,y,h),(1,y,x,w),(0,x+w-1,y,h),(1,y+h-1,x,w)]:
            margin=max(3,round(min(w,h)*.08))
            lo=max(0,pos-margin);hi=min(dark.shape[1-axis],pos+margin+1)
            patch=dark[cross+pad:cross+extent-pad,lo:hi] if axis==0 else dark[lo:hi,cross+pad:cross+extent-pad]
            support=np.mean(patch,axis=0 if axis==0 else 1)
            selected=np.flatnonzero(support>=.8)
            if not len(selected):break
            runs=np.split(selected,np.flatnonzero(np.diff(selected)>1)+1)
            run=min(runs,key=lambda a:abs(float(np.median(a))+lo-pos))
            if run[0]==0 or run[-1]==hi-lo-1 or len(run)>min(w,h)*.12:break
            edges.append(int(round(float(np.median(run))+lo+.5)))
        if len(edges)!=4:continue
        left,top,right,bottom=edges
        if right<=left or bottom<=top:continue
        core=hsv[top+pad:bottom-pad,left+pad:right-pad]
        if not core.size:continue
        # A dark rectangle alone is not evidence of an occupied booth. Empty
        # outlines and white courtyards must not turn into solid rectangles.
        colored=(core[:,:,1]>28)&(core[:,:,2]>white*.5)
        inner=hsv[top+1:bottom-1,left+1:right-1]
        blank=((inner[:,:,1]<=15)&(inner[:,:,2]>=white*.9)).astype(np.uint8)
        if np.mean(colored)<.55:continue
        _,_,stats,_=cv2.connectedComponentsWithStats(blank,connectivity=4)
        if len(stats)>1 and stats[1:,cv2.CC_STAT_AREA].max()>max(4,inner.shape[0]*inner.shape[1]*.001):continue
        frames.append(((left,top,right,bottom),i))
    # Nested enclosures can be kiosks inside a larger colored background.
    # The enclosing rectangle must not overwrite those independent regions.
    return sorted(set(f for f,index in frames if not any(
        other!=index and f[0]<=g[0] and f[1]<=g[1] and f[2]>=g[2] and f[3]>=g[3]
        for g,other in enclosures)))


def refine_boundaries(booths,hsv,white,unit,origin,scale):
    """Refine existing boxes only; never create new detections or merge booths."""
    frames=dark_frames(hsv,white,scale)
    if not frames:return booths,[]
    geometry=[]
    coverage=np.zeros(hsv.shape[:2],np.int32)
    for booth in booths:
        polygons=[(np.asarray(r)+[booth['x'],booth['y']])*unit+origin for r in rings(booth)]
        points=np.concatenate(polygons);lo=points.min(axis=0);hi=points.max(axis=0)
        left,top=np.maximum(0,np.floor(lo)).astype(int)
        right,bottom=np.minimum([hsv.shape[1],hsv.shape[0]],np.ceil(hi)).astype(int)
        mask=booth_mask(dict(x=0,y=0,polygons=[(p-[left,top]).tolist() for p in polygons]),(bottom-top,right-left),1)>0
        coverage[top:bottom,left:right]+=mask
        geometry.append((lo,hi,left,top,mask))
    result=[];changes=[];used=set()
    for index,booth in enumerate(booths):
        lo,hi,mask_x,mask_y,old_mask=geometry[index];size=hi-lo
        candidates=[]
        for f in frames:
            delta=np.abs(np.array(f)-np.r_[lo,hi])
            if np.any(delta>min(size)*.12):continue
            common=np.prod(np.maximum(0,np.minimum(hi,f[2:])-np.maximum(lo,f[:2])))
            area=(f[2]-f[0])*(f[3]-f[1])
            overlap=common/(np.prod(size)+area-common)
            if overlap>=.8 and f not in used:candidates.append((overlap,f))
        if not candidates:
            result.append(booth);continue
        _,f=max(candidates);left,top,right,bottom=f
        # Do not fill an already modeled white hole or a large L-shaped void.
        if booth['areaUnits']*unit*unit<np.prod(size)*.6:
            result.append(booth);continue
        old_inside=np.zeros((bottom-top,right-left),bool)
        x=max(left,mask_x);y=max(top,mask_y)
        rx=min(right,mask_x+old_mask.shape[1]);by=min(bottom,mask_y+old_mask.shape[0])
        if rx>x and by>y:
            old_inside[y-top:by-top,x-left:rx-left]=old_mask[y-mask_y:by-mask_y,x-mask_x:rx-mask_x]
        # Refuse newly occupied pixels that already belong to any other booth.
        # The running coverage also includes refinements accepted earlier.
        if np.any((~old_inside)&(coverage[top:bottom,left:right]>0)):
            result.append(booth);continue
        updated=dict(booth);w=(right-left)/unit;h=(bottom-top)/unit
        updated.pop('cells',None)
        updated.update(x=round((left-origin[0])/unit,4),y=round((top-origin[1])/unit,4),
            width=round(w,4),height=round(h,4),polygons=[[[0,0],[round(w,4),0],[round(w,4),round(h,4)],[0,round(h,4)]]],
            areaUnits=round(w*h,4))
        result.append(updated);used.add(f)
        coverage[mask_y:mask_y+old_mask.shape[0],mask_x:mask_x+old_mask.shape[1]]-=old_mask
        coverage[top:bottom,left:right]+=1
        changes.append(dict(candidateIndex=index,beforeBoundsPixels=[round(float(v),3) for v in [*lo,*size]],
                            afterBoundsPixels=[left,top,right-left,bottom-top]))
    return result,changes
