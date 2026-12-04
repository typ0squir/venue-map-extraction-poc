"""Local colored stroke enclosures, independent of the hall's global grid."""
from dataclasses import dataclass

import cv2
import numpy as np


@dataclass
class Frame:
    x: int
    y: int
    w: int
    h: int
    hue_band: int
    widths: list
    strengths: list
    recovered: bool = False

    @property
    def edges(self):
        return self.x, self.y, self.x+self.w, self.y+self.h


def _join_weak_dividers(frames):
    """Join aligned faces only across a thinner, less saturated shared stroke.

    Equally strong neighboring enclosures remain separate, even with the same
    fill. Both parallel outer strokes must be stronger than the shared line.
    """
    frames=list(frames)
    joins=0
    changed=True
    while changed:
        changed=False
        for i,a in enumerate(frames):
            for j in range(i+1,len(frames)):
                b=frames[j]
                if a.hue_band!=b.hue_band:
                    continue
                for axis in (0,1):
                    first,second=sorted((a,b),key=lambda f:f.edges[axis])
                    cross=1-axis
                    tolerance=max(1,min(a.w,a.h,b.w,b.h)*.03)
                    if abs(first.edges[axis+2]-second.edges[axis])>tolerance:
                        continue
                    if any(abs(first.edges[k]-second.edges[k])>tolerance for k in (cross,cross+2)):
                        continue
                    width=max(first.widths[axis+2],second.widths[axis])
                    strength=max(first.strengths[axis+2],second.strengths[axis])
                    if width>min(first.widths[axis],second.widths[axis+2])*.5:
                        continue
                    if strength>min(first.strengths[axis],second.strengths[axis+2])*.9:
                        continue
                    x=min(a.x,b.x);y=min(a.y,b.y)
                    w=max(a.x+a.w,b.x+b.w)-x;h=max(a.y+a.h,b.y+b.h)-y
                    widths=list(first.widths);strengths=list(first.strengths)
                    widths[axis+2]=second.widths[axis+2]
                    strengths[axis+2]=second.strengths[axis+2]
                    joined=Frame(x,y,w,h,a.hue_band,widths,strengths)
                    frames=[f for k,f in enumerate(frames) if k not in (i,j)]+[joined]
                    joins+=1;changed=True
                    break
                if changed:
                    break
            if changed:
                break
    return frames,joins


def _colored_frames(hsv,white,scale,*,relaxed=False):
    """Find thin, closed colored frames around a contrasting occupied interior.

    Hue bands propose contours, but measured Lab contrast rejects rings caused
    merely by quantization within a fill. All four sides require sustained thin
    strokes. White courtyards and sparse page/hall outlines do not qualify.
    """
    hue=((hsv[:,:,0].astype(np.int16)+5)//10)%18
    vivid=(hsv[:,:,1]>80)&(hsv[:,:,2]>white*.5)
    kernel=max(1,round(scale*.025))|1
    found=[]
    for color in range(18):
        mask=(vivid&(hue==color)).astype(np.uint8)
        if np.count_nonzero(mask)<scale:
            continue
        mask=cv2.morphologyEx(mask,cv2.MORPH_CLOSE,np.ones((kernel,kernel),np.uint8))
        contours,hierarchy=cv2.findContours(mask,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
        if hierarchy is None:
            continue
        for i,contour in enumerate(contours):
            if hierarchy[0,i,3]<0:
                continue
            x,y,w,h=cv2.boundingRect(contour)
            if min(w,h)<max(8,scale*.4) or cv2.contourArea(contour)<w*h*(.85 if relaxed else .92):
                continue
            pad=max(2,round(min(w,h)*.08))
            patch=hsv[y+pad:y+h-pad,x+pad:x+w-pad]
            foreground=(patch[:,:,1]>28)|(patch[:,:,2]<white*.8)
            if np.mean(foreground)<.7:
                continue
            samples=hsv[y:y+h,x:x+w][mask[y:y+h,x:x+w]>0]
            core=samples[samples[:,1]>=np.percentile(samples[:,1],95)*.85]
            offsets=(core[:,0].astype(float)-color*10+90)%180-90
            stroke_hue=(color*10+np.median(offsets))%180
            stroke=np.array([[[stroke_hue,np.median(core[:,1]),np.median(core[:,2])]]],np.uint8)
            stroke_lab=cv2.cvtColor(cv2.cvtColor(stroke,cv2.COLOR_HSV2BGR),cv2.COLOR_BGR2LAB)[0,0].astype(float)
            patch_lab=cv2.cvtColor(cv2.cvtColor(patch,cv2.COLOR_HSV2BGR),cv2.COLOR_BGR2LAB).astype(float)
            contrast=np.linalg.norm(patch_lab-stroke_lab,axis=2)>(12 if relaxed else 20)
            if np.mean(foreground&contrast)<.55:
                continue
            edges=[];widths=[];strengths=[]
            for axis,pos,cross,extent in [(0,x,y,h),(1,y,x,w),(0,x+w-1,y,h),(1,y+h-1,x,w)]:
                margin=max(3,round(min(w,h)*(.2 if relaxed else .12)))
                lo=max(0,pos-margin);hi=min(mask.shape[1-axis],pos+margin+1)
                section=(mask[cross+pad:cross+extent-pad,lo:hi] if axis==0
                         else mask[lo:hi,cross+pad:cross+extent-pad])
                support=np.mean(section,axis=0 if axis==0 else 1)
                selected=np.flatnonzero(support>=.75)
                if not len(selected):
                    break
                groups=np.split(selected,np.flatnonzero(np.diff(selected)>1)+1)
                run=min(groups,key=lambda v:abs(np.median(v)+lo-pos))
                if run[0]==0 or run[-1]==hi-lo-1 or len(run)>min(w,h)*(.18 if relaxed else .12):
                    break
                edges.append(int(round(float(np.median(run)+lo)+.5)))
                widths.append(len(run))
                strip=(hsv[cross+pad:cross+extent-pad,lo+run[0]:lo+run[-1]+1,1] if axis==0
                       else hsv[lo+run[0]:lo+run[-1]+1,cross+pad:cross+extent-pad,1])
                strengths.append(float(np.median(strip)))
            if len(edges)==4:
                left,top,right,bottom=edges
                if right>left and bottom>top:
                    found.append(Frame(left,top,right-left,bottom-top,color,widths,strengths))
    found,joins=_join_weak_dividers(found)
    # A surrounding hall/frame must not override smaller independent enclosures.
    found=[a for a in found if not any(
        b is not a and a.w*a.h>b.w*b.h*1.1 and
        a.x<=b.x and a.y<=b.y and a.x+a.w>=b.x+b.w and a.y+a.h>=b.y+b.h
        for b in found)]
    return found,joins


def colored_frames(hsv,white,scale,*,recover_fragments=True):
    """Keep strong enclosures before proposing weaker or thicker outlines.

    A secondary proposal may not overlap any existing enclosure. This keeps
    text-colored rings from replacing an already supported outer boundary.
    Candidate acceptance still checks occupancy, all four strokes, nesting,
    neighboring components and multiple fragments in the extractor.
    """
    primary,joins=_colored_frames(hsv,white,scale)
    if not recover_fragments:return primary,joins
    secondary,_=_colored_frames(hsv,white,scale,relaxed=True)
    additional=[f for f in secondary if not any(
        max(f.x,b.x)<min(f.x+f.w,b.x+b.w) and max(f.y,b.y)<min(f.y+f.h,b.y+b.h)
        for b in primary)]
    for f in additional:f.recovered=True
    return primary+additional,joins
