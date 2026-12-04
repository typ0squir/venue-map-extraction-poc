"""Source-color evidence for candidates that geometric text filtering rejects."""
from dataclasses import replace

import cv2
import numpy as np

from .pale_fill_refinement import _internal_enclosure


def source_fill_support(region,hsv,white):
    """Recognize a text-damaged fill without using a map ID or altering geometry.

    All four corners and edges must retain the candidate's source fill, with
    a bright separation outside each side. This does not infer missing bounds.
    Blank voids, contrasting inserts and internal enclosures veto restoration.
    """
    r=region
    if min(r.w,r.h)<8 or r.w<r.h*.45:return False
    patch=hsv[r.y:r.y+r.h,r.x:r.x+r.w]
    selected=(r.mask>0)&(patch[:,:,1]>28)&(patch[:,:,2]>=white*.7)
    if np.count_nonzero(selected)<r.w*r.h*.25:return False
    hue=float(np.median(patch[:,:,0][selected]));saturation=float(np.median(patch[:,:,1][selected]))
    delta=np.abs(patch[:,:,0].astype(float)-hue);delta=np.minimum(delta,180-delta)
    affinity=(delta<15)&(patch[:,:,1]>=max(6,saturation*.4))&(patch[:,:,2]>=white*.7)
    # Dark-colored backgrounds are not lettering: require contrast relative
    # to this fill, as well as the image's estimated white point.
    value=float(np.median(patch[:,:,2][selected]))
    ink=patch[:,:,2]<min(white*.8,value*.7)
    if np.mean(affinity)<.65 or np.mean(ink)<.03:return False
    band=max(1,round(min(r.w,r.h)*.1))
    corners=[affinity[:band,:band],affinity[:band,-band:],affinity[-band:,:band],affinity[-band:,-band:]]
    if min(float(np.mean(p)) for p in corners)<.5:return False
    edges=[np.any(p,axis=axis).mean() for p,axis in [(affinity[:band],0),(affinity[-band:],0),(affinity[:,:band],1),(affinity[:,-band:],1)]]
    missing=r.mask==0
    if min(edges)<.8 or (missing.any() and np.mean((affinity|ink)[missing])<.85):return False
    # A fragment inside a larger fill has no separation on at least one side.
    # Require nearby bright non-fill pixels along most rays on EVERY side;
    # a small band tolerates JPEG edge tint and occasional overprinted letters.
    outer=max(2,band)
    x=max(0,r.x-outer);y=max(0,r.y-outer)
    context=hsv[y:r.y+r.h+outer,x:r.x+r.w+outer]
    distance=np.abs(context[:,:,0].astype(float)-hue)
    same=(np.minimum(distance,180-distance)<15)&(context[:,:,1]>=max(6,saturation*.4))&(context[:,:,2]>=white*.7)
    clear=(~same)&(context[:,:,2]>=white*.9)
    ox=r.x-x;oy=r.y-y
    sides=[(clear[:oy,ox:ox+r.w],0),(clear[oy+r.h:,ox:ox+r.w],0),
           (clear[oy:oy+r.h,:ox],1),(clear[oy:oy+r.h,ox+r.w:],1)]
    if any(not p.size or np.any(p,axis=axis).mean()<.65 for p,axis in sides):return False
    # A through-going divider is structural evidence, even without a closed
    # inner frame. Do not fill across it as if it were a company label.
    if np.any(ink[1:-1].mean(axis=1)>=.9) or np.any(ink[:,1:-1].mean(axis=0)>=.9):return False
    for forbidden in [(patch[:,:,1]<=15)&(patch[:,:,2]>=white*.9),
                      (patch[:,:,1]>28)&(patch[:,:,2]>white*.5)&(delta>=15)]:
        _,_,stats,_=cv2.connectedComponentsWithStats((forbidden&missing).astype(np.uint8),connectivity=4)
        if len(stats)>1 and stats[1:,cv2.CC_STAT_AREA].max()>max(8,r.w*r.h*.002):return False
    neutral=(missing&(patch[:,:,1]<=15)&(patch[:,:,2]<white*.9)).astype(np.uint8)
    _,_,stats,_=cv2.connectedComponentsWithStats(neutral,connectivity=4)
    if any(min(w,h)>=max(3,min(r.w,r.h)*.1) and area>=w*h*.9 for _,_,w,h,area in stats[1:]):return False
    # Text touching a solid gray insert can make its connected component
    # nonrectangular. A thick solid neutral interior must still veto filling.
    if cv2.distanceTransform(np.pad(neutral,1),cv2.DIST_L2,5).max()>=max(3,min(r.w,r.h)*.1):return False
    return not _internal_enclosure(patch,white)


def unoccupied_fill(region,others):
    """Return a fresh rectangle mask only if no other retained mask occupies it."""
    r=region;missing=r.mask==0
    for b in others:
        if b is r:continue
        x=max(r.x,b.x);y=max(r.y,b.y)
        right=min(r.x+r.w,b.x+b.w);bottom=min(r.y+r.h,b.y+b.h)
        if right>x and bottom>y and np.any(
                missing[y-r.y:bottom-r.y,x-r.x:right-r.x]&
                (b.mask[y-b.y:bottom-b.y,x-b.x:right-b.x]>0)):
            return None
    return np.ones_like(r.mask)


def restore_deferred_fills(regions,deferred,hsv,white):
    """Retry blocked fills after normal size filtering and frame consolidation.

    Only previously protected, blocked candidates with unchanged native bounds
    and color are eligible. Recheck source evidence and ALL surviving masks;
    never remove a blocker, add a candidate, or expand a candidate's bounds.
    """
    def key(r):return r.color,r.x,r.y,r.w,r.h
    pending={key(r) for r in deferred}
    result=list(regions);repairs=[]
    for index,r in enumerate(result):
        if key(r) not in pending or not np.any(r.mask==0):continue
        if not source_fill_support(r,hsv,white):continue
        mask=unoccupied_fill(r,result)
        if mask is None:continue
        result[index]=replace(r,mask=mask)
        repairs.append(dict(candidateIndex=index,boundsPixels=[r.x,r.y,r.w,r.h],
                            filledPixels=int(np.count_nonzero(r.mask==0))))
    return result,repairs
