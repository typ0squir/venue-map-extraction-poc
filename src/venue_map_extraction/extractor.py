"""Color-region extraction without a fixed hall grid or center-pixel sampling.

Supported inputs have colored booth fills and a repeated spacing for scale.
Predominantly square-cell layouts can use white lines as internal grid lines.
Mixed-size regions retain their boundaries and native pixel geometry.
"""

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .frames import colored_frames
from .document_regions import document_rejections
from .boundary_refinement import refine_boundaries
from .pale_fill_refinement import refine_pale_fills
from .candidate_support import source_fill_support,unoccupied_fill,restore_deferred_fills
from .outlined_booths import find_outlined_booths,append_outlined_booths
from .drawing_clutter import filter_drawing_clutter
from .precise_frames import append_precise_frames
from .oriented_booths import append_oriented_frames
from .facility_labels import filter_facility_labels
from .colored_frame_reconciliation import reconcile_colored_frames
from .colored_drawing_filter import filter_colored_drawing
from .drawing_context import filter_drawing_context
from .drawing_symbols import filter_drawing_symbols
from .drawing_facilities import filter_drawing_facilities
from .drawing_edges import filter_drawing_edges
from .registration_counters import filter_registration_counters
from .frame_reconciliation import reconcile_pale_frames,append_rounded_frames
from .cad_frames import reconcile_cad_edges,append_cad_frames
from .open_cad_frames import append_open_cad_frames
from .cad_caption_frames import append_caption_frames
from .narrow_cad_frames import append_narrow_cad_frames
from .cad_detail_frames import append_detail_frames
from .cad_neighbor_frames import append_neighbor_frames
from .cad_occluded_frames import append_occluded_frames
from .shadow_frames import append_shadow_frames
from .page_banners import filter_page_banners
from .open_partitions import find_open_partitions, reconcile_open_partitions
from .triangular_stands import find_triangular_stands, reconcile_triangular_stands


class ExtractionError(ValueError):
    """An unsupported or invalid map, suitable for display by a CLI or UI."""


@dataclass
class Region:
    color: int
    x: int
    y: int
    w: int
    h: int
    mask: np.ndarray
    framed: bool = False


def _color_labels(eligible, colors, seeds):
    # Ineligible pixels never receive a label. Compute the same float32
    # distances only for eligible colors, preserving seed and tie order.
    color_labels = np.zeros(len(colors), np.int32)
    best = np.full(len(colors), np.inf, np.float32)
    channels = np.ascontiguousarray(colors.T)
    for index, seed in enumerate(seeds, 1):
        distance = np.square(channels[0] - seed[0])
        for i in (1,2):
            distance += np.square(channels[i] - seed[i])
        np.sqrt(distance,out=distance)
        selected = (distance < 20) & (distance < best)
        color_labels[selected] = index
        best[selected] = distance[selected]
    labels = np.zeros(eligible.shape, np.int32)
    labels[eligible] = color_labels
    return labels


def _color_bins(colors):
    """Dense indices and counts for the occupied 8-level bins of 8-bit Lab."""
    # Three 5-bit coordinates in lexicographic order, just like unique(axis=0).
    # Remove empty bins before sorting counts so ties still pick the same seed.
    luma, a, b = (colors.astype(np.uint16) >> 3).T
    keys = (luma << 10) | (a << 5) | b
    counts = np.bincount(keys)
    occupied = counts > 0
    return (occupied.cumsum()-1)[keys], counts[occupied]


def _regions(image):
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    white = float(np.percentile(hsv[:, :, 2], 95))
    eligible = (hsv[:, :, 1] > 28) & (hsv[:, :, 2] > white * 0.5)
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB).astype(np.float32)
    colors = lab[eligible]
    if len(colors) < 16:
        raise ExtractionError("No colored booth regions found; grayscale maps are not supported.")
    # Weighted color modes preserve small booths without fixing a palette size.
    inverse, counts = _color_bins(colors)
    seeds = []
    for index in np.argsort(counts)[::-1]:
        if counts[index] < max(8, len(colors) * 0.001):
            break
        candidate = np.median(colors[inverse == index], axis=0)
        if all(np.linalg.norm(candidate - seed) >= 18 for seed in seeds):
            seeds.append(candidate)
    labels = _color_labels(eligible, colors, seeds)
    regions = []
    min_side = max(3, min(image.shape[:2]) * 0.006)
    for index in range(1, len(seeds) + 1):
        _, components, stats, _ = cv2.connectedComponentsWithStats(
            (labels == index).astype(np.uint8), connectivity=4)
        for component, (x, y, w, h, area) in enumerate(stats[1:], 1):
            if min(w, h) < min_side or area < w * h * 0.35:
                continue
            mask = (components[y:y+h, x:x+w] == component).astype(np.uint8)
            # Fill enclosed dark text, preserving white holes and L-shaped notches.
            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            filled = mask.copy()
            cv2.drawContours(filled, contours, -1, 1, cv2.FILLED)
            holes = ((filled > 0) & (mask == 0)).astype(np.uint8)
            count, hole_labels = cv2.connectedComponents(holes,connectivity=4)
            values = hsv[y:y+h,x:x+w,2]
            for hole in range(1,count):
                pixels = hole_labels == hole
                if np.median(values[pixels]) < white*0.7:
                    mask[pixels] = 1
            regions.append(Region(index, int(x), int(y), int(w), int(h), mask))
    # Colored counters inside letters are already restored by the surrounding cell.
    regions = _without_enclosed_fragments(regions)
    if not regions:
        raise ExtractionError("No sufficiently large booth regions found.")
    return regions, hsv, white


def _without_enclosed_fragments(regions):
    if not regions:
        return []
    # Filter bounding boxes one row at a time, then check the actual mask.
    color,left,top,right,bottom,area = np.asarray([
        (r.color,r.x,r.y,r.x+r.w,r.y+r.h,r.w*r.h) for r in regions
    ],dtype=np.int64).T
    kept = []
    for a in regions:
        enclosing = ((color == a.color) & (area > a.w*a.h) & (left <= a.x) & (top <= a.y) &
                     (right >= a.x+a.w) & (bottom >= a.y+a.h))
        for i in np.flatnonzero(enclosing):
            b = regions[i]
            x,y = a.x-b.x,a.y-b.y
            if np.all(b.mask[y:y+a.h,x:x+a.w][a.mask>0]):
                break
        else:
            kept.append(a)
    return kept


def _pitch(regions, override):
    if override is not None:
        if not np.isfinite(override) or override < 4:
            raise ExtractionError("unit_pixels must be a finite number of at least 4.")
        return float(override), "provided"
    sizes = np.asarray([min(r.w,r.h) for r in regions])
    order = np.argsort(sizes)
    weights = np.asarray([np.count_nonzero(r.mask) for r in regions])[order]
    typical = float(sizes[order[np.searchsorted(np.cumsum(weights),np.sum(weights)/2)]])
    regions = [r for r in regions if min(r.w,r.h) >= typical*0.4]
    coordinates=np.asarray([[r.x,r.y] for r in regions],dtype=np.float64)
    sizes=np.asarray([[r.w,r.h] for r in regions],dtype=np.float64)
    candidates = []
    for i in range(len(regions)):
        # Retain scalar subtraction order and pair/x/y traversal order.
        delta=np.abs(coordinates[i]+sizes[i]/2-coordinates[i+1:]-sizes[i+1:]/2)
        aligned=delta[:,::-1]<typical*.3
        candidates.extend(delta[aligned&(delta>typical*.85)&(delta<typical*1.4)])
    if not candidates:
        # A pair of diagonal cells still carries a pitch in its center differences.
        for i in range(len(regions)):
            delta=np.abs(coordinates[i]+sizes[i]/2-coordinates-sizes/2)
            dx,dy=delta.T
            selected=(dx>typical*.85)&(dx<typical*1.4)&(np.abs(dx-dy)<typical*.1)
            candidates.extend(delta[selected].ravel())
    if not candidates:
        raise ExtractionError("Cannot infer a repeated cell pitch. Supply --unit-pixels.")
    values = np.asarray(candidates)
    unique,inverse,counts=np.unique(values,return_inverse=True,return_counts=True)
    support=np.asarray([counts[np.abs(unique-v)<=typical*.04].sum() for v in unique])[inverse]
    peak = values[int(np.argmax(support))]
    unit = float(np.median(values[np.abs(values-peak) <= typical*0.04]))
    return unit, "region_pitch"


def _hall(hsv, white, regions, unit):
    neutral = ((hsv[:, :, 1] <= 28) & (hsv[:, :, 2] < white * 0.88) &
               (hsv[:, :, 2] > white * 0.2)).astype(np.uint8)
    contours, _ = cv2.findContours(neutral, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    candidates = [cv2.boundingRect(c) for c in contours]
    candidates = [(x,y,w,h) for x,y,w,h in candidates
                  if w > unit*2 and h > unit*2 and
                  all(x <= r.x and y <= r.y and x+w >= r.x+r.w and y+h >= r.y+r.h
                      for r in regions)]
    if candidates:
        return max(candidates, key=lambda box: box[2]*box[3]), []
    h, w = hsv.shape[:2]
    return (0,0,w,h), ["No enclosing neutral hall border; using image bounds."]


def _origin(regions, unit, lower, axis):
    size = "w" if axis == "x" else "h"
    # Use primitive single-cell regions so a multi-cell center cannot shift phase.
    values = [getattr(r, axis) + getattr(r, size)/2 - unit/2 for r in regions
              if abs(getattr(r, size)-unit) < unit*0.25]
    if not values:
        return float(lower)
    phases = np.mod(np.asarray(values)-lower, unit)
    distances = np.abs(phases[:, None]-phases[None, :])
    distances = np.minimum(distances, unit-distances)
    phase = phases[np.argmax(np.sum(distances < unit*0.08, axis=1))]
    offsets = (phases-phase+unit/2) % unit-unit/2
    return float(lower + (phase+np.median(offsets[np.abs(offsets) < unit*0.08])) % unit)


def _partition_mode(regions, unit, requested):
    """Require both count and area evidence before joining white grid lines.

    A few small squares cannot establish a grid for much larger mixed booths;
    conversely a large field of colored lettering cannot establish one either.
    This is a layout heuristic, not a semantic reading of booth numbers.
    """
    evidence = [r for r in regions if min(r.w,r.h) >= unit*0.2 and
                np.count_nonzero(r.mask) >= unit*unit*0.1]
    squares = [r for r in evidence if abs(r.w/unit-1) < 0.15 and abs(r.h/unit-1) < 0.15]
    # Downsampling can erase a thin internal line and connect two or more cells.
    # Such regions still support the grid if both dimensions are whole cells.
    integer_sized = [r for r in evidence if
                     abs(r.w/unit-max(1,round(r.w/unit))) < 0.15 and
                     abs(r.h/unit-max(1,round(r.h/unit))) < 0.15]
    count_support = len(squares)/max(1,len(evidence))
    area = max(1,sum(np.count_nonzero(r.mask) for r in evidence))
    area_support = sum(np.count_nonzero(r.mask) for r in squares)/area
    integer_support = sum(np.count_nonzero(r.mask) for r in integer_sized)/area
    automatic = 'grid' if count_support >= 0.75 and integer_support >= 0.5 else 'boundaries'
    return (automatic if requested == 'auto' else requested), {
        'squareCountFraction': round(count_support, 4),
        'squareAreaFraction': round(area_support, 4),
        'integerSizeAreaFraction': round(integer_support, 4),
    }


def _corner_support(mask):
    band = max(1, round(min(mask.shape)*0.1))
    return min(float(np.mean(p)) for p in
               (mask[:band,:band],mask[:band,-band:],mask[-band:,:band],mask[-band:,-band:]))


def _outer_fill(mask, *, bridge_small_breaks=False):
    """Measure the exterior independently of text holes and small raster gaps.

    Optional bridging is used only for text-filter shape evidence, never for
    output geometry. Hole restoration separately checks the enclosed content.
    """
    filled=mask.copy()
    if bridge_small_breaks:
        size=max(1,round(min(mask.shape)*0.1))|1
        filled=cv2.morphologyEx(filled,cv2.MORPH_CLOSE,np.ones((size,size),np.uint8))
    contours,_=cv2.findContours(filled,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(filled,contours,-1,1,cv2.FILLED)
    return filled


def _without_text_rows(regions,hsv=None,white=None,*,protection_diagnostics=None,deferred_regions=None):
    """Reject thin irregular glyphs and their aligned same-color text neighbors.

    Rectangular frames and rectilinear L shapes are not glyph seeds. A lone
    narrow rectangle is retained; it needs several glyph neighbors to be text.
    """
    glyphs = [];frames=[]
    for r in regions:
        # JPEG damage to a corner and large white lettering do not turn a
        # rectangular stand into a glyph. Thin I/l strokes remain eligible for
        # text-row rejection, while isolated narrow stands still survive.
        frame=r.w>=r.h*0.45 and np.mean(_outer_fill(r.mask,bridge_small_breaks=True))>=0.9
        frames.append(frame)
        contours, _ = cv2.findContours(r.mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
        contour = max(contours,key=cv2.contourArea)
        ring = cv2.approxPolyDP(contour,max(1,min(r.w,r.h)*0.025),True)[:,0,:]
        edges = np.abs(ring-np.roll(ring,1,axis=0))
        lengths = np.linalg.norm(edges,axis=1)
        axial = float(lengths[edges.min(axis=1)<=1].sum()/max(1,lengths.sum()))
        radius = cv2.distanceTransform(np.pad(r.mask,1),cv2.DIST_L2,5).max()/min(r.w,r.h)
        glyphs.append(not frame and _corner_support(r.mask)<0.5 and radius<0.28 and
                      axial<0.9 and np.mean(r.mask)<0.8)
    parent = list(range(len(regions)))
    def find(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]];i=parent[i]
        return i
    for i,a in enumerate(regions):
        for j in range(i+1,len(regions)):
            b=regions[j]
            if a.color!=b.color or min(a.h,b.h)<max(a.h,b.h)*0.65:
                continue
            height=max(a.h,b.h)
            left,right=sorted((a,b),key=lambda r:r.x)
            gap=right.x-left.x-left.w
            if (0<=gap<=height*0.8 and abs(a.y+a.h/2-b.y-b.h/2)<=height*0.25):
                parent[find(j)]=find(i)
    rows={}
    for i in range(len(regions)):rows.setdefault(find(i),[]).append(i)
    rejected={i for i,glyph in enumerate(glyphs) if glyph}
    for row in rows.values():
        if len(row)>=3 and sum(glyphs[i] for i in row)>=len(row)*0.5:
            rejected.update(i for i in row if not frames[i])
    protected=set()
    if hsv is not None:
        protected={i for i in rejected if source_fill_support(regions[i],hsv,white)}
        rejected-=protected
    kept=[r for i,r in enumerate(regions) if i not in rejected]
    for position,index in enumerate(i for i in range(len(regions)) if i not in rejected):
        if index not in protected:continue
        r=regions[index]
        mask=unoccupied_fill(r,kept)
        if mask is not None:
            kept[position]=Region(r.color,r.x,r.y,r.w,r.h,mask,r.framed)
        elif deferred_regions is not None:
            deferred_regions.append(r)
        if protection_diagnostics is not None:
            protection_diagnostics.append(dict(candidateIndex=index,boundsPixels=[r.x,r.y,r.w,r.h],
                filledPixels=int(np.count_nonzero(r.mask==0)) if mask is not None else 0,
                restorationBlockedByOtherCandidate=mask is None))
    return kept,len(rejected)


def _without_stroke_frames(regions):
    """Do not emit a thin colored outline as a second booth around its fill."""
    kept=[]
    for r in regions:
        radius=cv2.distanceTransform(np.pad(r.mask,1),cv2.DIST_L2,5).max()
        if np.mean(r.mask)>=0.55 or radius>=min(r.w,r.h)*0.12:
            kept.append(r);continue
        contours,_=cv2.findContours(r.mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
        filled=r.mask.copy();cv2.drawContours(filled,contours,-1,1,cv2.FILLED)
        hole=(filled>0)&(r.mask==0)
        contains_fill=False
        for b in regions:
            if b is r or b.color==r.color or b.w*b.h<r.w*r.h*0.35:continue
            if r.x<=b.x and r.y<=b.y and r.x+r.w>=b.x+b.w and r.y+r.h>=b.y+b.h:
                inside=hole[b.y-r.y:b.y-r.y+b.h,b.x-r.x:b.x-r.x+b.w]
                if np.mean(inside[b.mask>0])>=0.8:
                    contains_fill=True;break
        if not contains_fill:kept.append(r)
    return kept,len(regions)-len(kept)


def _text_seam(a,b,hsv,white,vertical,band):
    """Bridge near-touching fragments only through continuous fill side edges.

    A single blank row or a traversing contrasting divider vetoes a join. The
    original masks survive; only same-fill pixels at the text seam are added.
    """
    start,size,cross,extent=('y','h','x','w') if vertical else ('x','w','y','h')
    first,last=sorted((a,b),key=lambda r:getattr(r,start))
    lo=getattr(first,start)+getattr(first,size);hi=getattr(last,start)
    if not -band<=hi-lo<=band:return None
    cross_lo=min(getattr(a,cross),getattr(b,cross))
    cross_hi=max(getattr(a,cross)+getattr(a,extent),getattr(b,cross)+getattr(b,extent))
    seam_lo=max(getattr(first,start),min(lo,hi)-band)
    seam_hi=min(getattr(last,start)+getattr(last,size),max(lo,hi)+band)
    patch=hsv[seam_lo:seam_hi,cross_lo:cross_hi] if vertical else hsv[cross_lo:cross_hi,seam_lo:seam_hi].transpose(1,0,2)
    if min(patch.shape[:2])<1 or patch.shape[1]<=band*2:return None
    sample=hsv[a.y:a.y+a.h,a.x:a.x+a.w][a.mask>0]
    hue=float(np.median(sample[:,0]));saturation=float(np.median(sample[:,1]))
    delta=np.abs(patch[:,:,0].astype(float)-hue);delta=np.minimum(delta,180-delta)
    same=(delta<15)&(patch[:,:,1]>=max(6,saturation*.4))&(patch[:,:,2]>=white*.7)
    edge_band=max(band,round(patch.shape[1]*.15))
    # JPEG-tinted dark lettering retains the fill hue at a damaged edge.
    side_color=(delta<15)&(patch[:,:,1]>=max(6,saturation*.4))&(patch[:,:,2]>=white*.15)
    if not np.all(np.any(side_color[:,:edge_band],axis=1)&np.any(side_color[:,-edge_band:],axis=1)):return None
    ink=patch[:,:,2]<white*.8
    contrasting=ink|((patch[:,:,1]>28)&(delta>=15))|(
        np.abs(patch[:,:,1].astype(float)-saturation)>max(30,saturation*.5))
    if np.any(np.mean(contrasting,axis=1)>=.9) or np.mean(ink)<.03:return None
    # Ink near a gap does not make the gap a label. Every actual missing row
    # must contain ink; JPEG-tinted white aisles otherwise resemble the fill.
    if hi>lo and np.any(np.mean(ink[lo-seam_lo:hi-seam_lo],axis=1)<.03):return None
    x=min(a.x,b.x);y=min(a.y,b.y)
    w=max(a.x+a.w,b.x+b.w)-x;h=max(a.y+a.h,b.y+b.h)-y
    if (np.count_nonzero(a.mask)+np.count_nonzero(b.mask))/(w*h)<.6:return None
    mask=np.zeros((h,w),np.uint8)
    for r in (a,b):mask[r.y-y:r.y-y+r.h,r.x-x:r.x-x+r.w]|=r.mask
    if vertical:mask[seam_lo-y:seam_hi-y,cross_lo-x:cross_hi-x]|=same.astype(np.uint8)
    else:mask[cross_lo-y:cross_hi-y,seam_lo-x:seam_hi-x]|=same.T.astype(np.uint8)
    return Region(a.color,x,y,w,h,mask)


def _join_label_frames(regions, hsv, white, *, seam_diagnostics=None):
    """Join fill fragments only when both sides of a text band have a color frame.

    A white aisle or a booth divider lacks these continuous side edges. This
    repairs a logo crossing a colored rectangle without merging nearby stands.
    """
    regions=list(regions);joins=0
    changed=True
    while changed:
        changed=False
        for i,a in enumerate(regions):
            for j in range(i+1,len(regions)):
                b=regions[j]
                if a.color!=b.color:continue
                joined=False
                for vertical in (True,False):
                    start,size,cross,extent=('y','h','x','w') if vertical else ('x','w','y','h')
                    first,last=sorted((a,b),key=lambda r:getattr(r,start))
                    lo=getattr(first,start)+getattr(first,size);hi=getattr(last,start)
                    cross_lo=min(getattr(a,cross),getattr(b,cross))
                    cross_hi=max(getattr(a,cross)+getattr(a,extent),getattr(b,cross)+getattr(b,extent))
                    width=cross_hi-cross_lo;band=max(2,round(width*0.05))
                    if abs(getattr(a,cross)-getattr(b,cross))>band or abs(getattr(a,extent)-getattr(b,extent))>band:
                        continue
                    repaired=_text_seam(a,b,hsv,white,vertical,band)
                    if repaired is not None:
                        if seam_diagnostics is not None:
                            seam_diagnostics.append(dict(beforeBoundsPixels=[[r.x,r.y,r.w,r.h] for r in (a,b)],
                                afterBoundsPixels=[repaired.x,repaired.y,repaired.w,repaired.h]))
                        regions[i]=repaired;regions.pop(j);joins+=1;changed=joined=True
                        break
                    if not (2<=hi-lo<=width*1.5):continue
                    patch=hsv[lo:hi,cross_lo:cross_hi] if vertical else hsv[cross_lo:cross_hi,lo:hi].transpose(1,0,2)
                    if patch.shape[1]<=band*2:continue
                    hue=float(np.median(hsv[a.y:a.y+a.h,a.x:a.x+a.w,0][a.mask>0]))
                    delta=np.abs(patch[:,:,0].astype(float)-hue)
                    same=(np.minimum(delta,180-delta)<10)&(patch[:,:,1]>28)&(patch[:,:,2]>white*0.5)
                    if min(np.any(same[:,:band],axis=1).mean(),np.any(same[:,-band:],axis=1).mean())<0.7:
                        continue
                    inside=patch[:,band:-band]
                    blank=(inside[:,:,1]<=28)&(inside[:,:,2]>=white*0.8)
                    ink=(inside[:,:,2]<white*0.7)|(inside[:,:,1]>28)
                    if (np.mean(blank)<0.4 or np.mean(ink)<0.03 or
                            np.mean(same[:,band:-band])>=0.3):continue
                    x=min(a.x,b.x);y=min(a.y,b.y)
                    w=max(a.x+a.w,b.x+b.w)-x;h=max(a.y+a.h,b.y+b.h)-y
                    regions[i]=Region(a.color,x,y,w,h,np.ones((h,w),np.uint8))
                    regions.pop(j);joins+=1;changed=joined=True
                    break
                if joined:break
            if changed:break
    return regions,joins


def _fit_stroke_frame(region, hsv, white, neighbors):
    """Fit a fill to nearby contrasting stroke centers, stopping at white.

    Both neighbors choose the same stroke center. No pitch-based padding is
    applied, and blank gaps cannot be crossed to reach another booth's frame.
    """
    r=region
    if _corner_support(r.mask)<0.5:return r
    margin=max(2,round(min(r.w,r.h)*0.35))
    patch=hsv[r.y:r.y+r.h,r.x:r.x+r.w]
    value=float(np.median(patch[:,:,2][r.mask>0]))
    hue=float(np.median(patch[:,:,0][r.mask>0]))
    edges=[r.x,r.y,r.x+r.w,r.y+r.h]
    for edge in range(4):
        horizontal=edge%2==0
        start=r.x if horizontal else r.y
        end=start+(r.w if horizontal else r.h)
        cross=r.y if horizontal else r.x
        extent=r.h if horizontal else r.w
        pad=max(1,round(extent*0.1))
        samples=[];closed=False
        positions=range(start-1,max(-1,start-margin-1),-1) if edge<2 else range(end,min(hsv.shape[1 if horizontal else 0],end+margin))
        for pos in positions:
            strip=hsv[cross+pad:cross+extent-pad,pos] if horizontal else hsv[pos,cross+pad:cross+extent-pad]
            blank=(strip[:,1]<=28)&(strip[:,2]>=white*0.9)
            if np.mean(blank)>0.5:
                closed=True;break
            dark=strip[:,2]<min(white*0.75,value*0.8)
            delta=np.abs(strip[:,0].astype(float)-hue)
            delta=np.minimum(delta,180-delta)
            colored=(strip[:,1]>28)&(delta>12)
            if np.mean(dark|colored)>=0.6:
                contrast=np.maximum(value-strip[:,2].astype(float),np.where(colored,delta*2,0))
                samples.append((pos,float(np.median(contrast))))
            elif samples:
                closed=True;break
        # A contrasting neighbor extending to the search limit is a fill, not
        # a bounded stroke. Expanding into it would overlap adjacent stands.
        if samples and closed:
            strongest=max(v for _,v in samples)
            selected=[p for p,v in samples if v>=strongest-10]
            edges[edge]=int(round(float(np.median(selected))+0.5))
    x,y,end_x,end_y=edges
    # Even a narrow contrasting stand can look like a stroke. Its existing
    # colored component is positive evidence that fitting must stop there.
    for b in neighbors:
        if max(r.y,b.y)<min(r.y+r.h,b.y+b.h):
            if b.x+b.w<=r.x:x=max(x,b.x+b.w)
            if b.x>=r.x+r.w:end_x=min(end_x,b.x)
        if max(r.x,b.x)<min(r.x+r.w,b.x+b.w):
            if b.y+b.h<=r.y:y=max(y,b.y+b.h)
            if b.y>=r.y+r.h:end_y=min(end_y,b.y)
    mask=np.pad(r.mask,((r.y-y,end_y-r.y-r.h),(r.x-x,end_x-r.x-r.w)),constant_values=1)
    return Region(r.color,x,y,end_x-x,end_y-y,mask)


def _boundary_regions(regions, unit, hsv, white):
    """Use native rectangle sizes to reject tiny fragments on mixed layouts.

    Center-to-center spacing can exceed a small booth by several times. Solid
    exterior rectangles supply an independent, unweighted native size estimate.
    Restore lettering and logo cutouts when supported by a rectangular frame;
    empty courtyards and unframed white notches remain empty.
    """
    exteriors=[_outer_fill(r.mask) for r in regions]
    solid_sizes=[min(r.w,r.h) for r,filled in zip(regions,exteriors) if np.mean(filled)>=0.9]
    scale=min(unit,float(np.median(solid_sizes))) if solid_sizes else unit
    enclosed_candidates=[r for r,filled in zip(regions,exteriors) if np.mean(filled)>=0.9 and
                         np.count_nonzero(r.mask)>=scale*scale*0.25]
    restored = []
    for r,filled in zip(regions,exteriors):
        holes = ((filled > 0) & (r.mask == 0)).astype(np.uint8)
        count, labels, stats, _ = cv2.connectedComponentsWithStats(holes, connectivity=4)
        mask = r.mask.copy()
        patch = hsv[r.y:r.y+r.h,r.x:r.x+r.w]
        framed = _corner_support(mask)>=0.5
        fill_saturation = float(np.median(patch[:,:,1][mask > 0]))
        fill_hue = float(np.median(patch[:,:,0][mask > 0]))
        for k in range(1, count):
            _, _, w, h, area = stats[k]
            pixels = labels == k
            values = patch[pixels]
            # JPEG blends white lettering with the fill, so compare saturation
            # with the surrounding region rather than requiring pure white.
            white_letter = (area < r.w*r.h*0.4 and area < w*h*0.9 and
                    np.median(values[:,1]) < fill_saturation*0.85 and
                    np.median(values[:,2]) >= white*0.7)
            blank = (values[:,1]<=28)&(values[:,2]>=white*0.8)
            ink = (values[:,2]<white*0.7)|(values[:,1]>28)
            delta=np.abs(values[:,0].astype(float)-fill_hue)
            counter=(np.minimum(delta,180-delta)<8)&(np.abs(values[:,1].astype(float)-fill_saturation)<30)
            # Separate rectangular fills occupying most of this cutout are
            # stands enclosed by the surrounding background, not logo ink.
            nested_fill=np.zeros_like(pixels)
            for b in enclosed_candidates:
                if b is r:continue
                if r.x<=b.x and r.y<=b.y and r.x+r.w>=b.x+b.w and r.y+r.h>=b.y+b.h:
                    inside=pixels[b.y-r.y:b.y-r.y+b.h,b.x-r.x:b.x-r.x+b.w]
                    if np.mean(inside[b.mask>0])>=0.9:
                        nested_fill[b.y-r.y:b.y-r.y+b.h,b.x-r.x:b.x-r.x+b.w] |= b.mask>0
            nested_stand=np.count_nonzero(nested_fill & pixels)>=area*0.5
            label = framed and area<r.w*r.h*0.65 and np.mean(ink)>=0.05 and (
                area<w*h*0.9 or np.mean(blank)>=0.15 or
                (area<r.w*r.h*0.3 and np.mean(counter)>=0.05)) and not nested_stand
            if white_letter or label:
                mask[pixels] = 1
        # Repair small text/antialiasing notches only when all four outer edges
        # have support. L-shaped notches and enclosed courtyards remain intact.
        band = max(1, round(min(r.w,r.h)*0.1))
        edge_support = [np.any(edge,axis=axis).mean() for edge,axis in (
            (mask[:band],0),(mask[-band:],0),(mask[:,:band],1),(mask[:,-band:],1))]
        remaining_holes = (filled > 0) & (mask == 0)
        notches = filled==0
        foreground = (patch[:,:,1]>28)|(patch[:,:,2]<white*0.8)
        text_notches = framed and min(edge_support)>=0.6 and (
            not np.any(notches) or np.mean(foreground[notches])>=0.6)
        if (min(edge_support)>=0.8 or text_notches) and np.mean(mask)>=0.65 and not np.any(remaining_holes):
            mask[:] = 1
        restored.append(_fit_stroke_frame(Region(r.color,r.x,r.y,r.w,r.h,mask),hsv,white,regions))
    filtered = [r for r in restored if min(r.w,r.h) >= scale*0.2 and
                np.count_nonzero(r.mask) >= scale*scale*0.25]
    return _without_enclosed_fragments(filtered), scale


def _framed_regions(regions, hsv, white, scale, *, recovery_diagnostics=None):
    """Replace fragments covered by a closed contrasting frame with one lot."""
    frames,joins=colored_frames(hsv,white,scale)
    accepted=[]
    replaced=set()
    for frame in sorted(frames,key=lambda f:f.w*f.h):
        inside=[];conflict=False
        for i,r in enumerate(regions):
            x=max(frame.x,r.x);y=max(frame.y,r.y)
            right=min(frame.x+frame.w,r.x+r.w);bottom=min(frame.y+frame.h,r.y+r.h)
            if right<=x or bottom<=y:
                continue
            common=np.count_nonzero(r.mask[y-r.y:bottom-r.y,x-r.x:right-r.x])
            area=np.count_nonzero(r.mask)
            if common>=area*.75:
                inside.append(i)
            elif common>0:
                # Do not carve an existing stand to force a proposed enclosure.
                conflict=True;break
        # A single existing region already has a native boundary. Colored text
        # fringes can resemble a smaller frame inside it; do not replace it.
        if len(inside)==1:
            continue
        if frame.recovered and len(inside)<2:
            continue
        if conflict or any(max(frame.x,r.x)<min(frame.x+frame.w,r.x+r.w) and
                           max(frame.y,r.y)<min(frame.y+frame.h,r.y+r.h) for r in accepted):
            continue
        replaced.update(inside)
        accepted.append(Region(-frame.hue_band-1,frame.x,frame.y,frame.w,frame.h,
                               np.ones((frame.h,frame.w),np.uint8),framed=True))
        if frame.recovered and recovery_diagnostics is not None:
            recovery_diagnostics.append(dict(boundsPixels=[frame.x,frame.y,frame.w,frame.h],
                componentCount=len(inside),componentBoundsPixels=[[regions[i].x,regions[i].y,regions[i].w,regions[i].h] for i in inside]))
    return [r for i,r in enumerate(regions) if i not in replaced]+accepted,len(accepted),joins


def _neighbor_pairs(regions, unit):
    """Ordered superset of pairs that can pass _adjacent's geometry checks."""
    coordinates=np.asarray([[r.x,r.y] for r in regions])
    ends=coordinates+np.asarray([[r.w,r.h] for r in regions])
    colors=np.asarray([r.color for r in regions])
    reach=max(2,unit*.13)
    for i in range(len(regions)):
        gaps=np.maximum(coordinates[i],coordinates[i+1:])-np.minimum(ends[i],ends[i+1:])
        selected=(colors[i+1:]==colors[i])&np.all(gaps<=reach,axis=1)
        for offset in np.flatnonzero(selected):yield i,i+1+int(offset)


def _adjacent(a, b, hsv, white, unit):
    if a.color != b.color:
        return False
    if max(a.x,b.x) < min(a.x+a.w,b.x+b.w) and max(a.y,b.y) < min(a.y+a.h,b.y+b.h):
        # Text can split a cell into interlocking components with overlapping boxes.
        x=min(a.x,b.x); y=min(a.y,b.y)
        w=max(a.x+a.w,b.x+b.w)-x; h=max(a.y+a.h,b.y+b.h)-y
        first=np.zeros((h,w),np.uint8); second=first.copy()
        first[a.y-y:a.y-y+a.h,a.x-x:a.x-x+a.w]=a.mask
        second[b.y-y:b.y-y+b.h,b.x-x:b.x-x+b.w]=b.mask
        reach=max(1,round(unit*0.13))
        kernel=cv2.getStructuringElement(cv2.MORPH_CROSS,(2*reach+1,2*reach+1))
        if np.any(cv2.dilate(first,kernel) & second):
            return True
    for axis in ("x", "y"):
        start, size, cross, cross_size = ("x","w","y","h") if axis == "x" else ("y","h","x","w")
        left, right = sorted((a,b), key=lambda r: getattr(r,start))
        gap_start = getattr(left,start)+getattr(left,size)
        gap_end = getattr(right,start)
        overlap_start = max(getattr(a,cross),getattr(b,cross))
        overlap_end = min(getattr(a,cross)+getattr(a,cross_size),getattr(b,cross)+getattr(b,cross_size))
        gap = gap_end-gap_start
        if not (0 <= gap <= max(2, unit*0.13) and overlap_end-overlap_start >= unit*0.35):
            continue
        if gap:
            patch = (hsv[overlap_start:overlap_end,gap_start:gap_end] if axis=="x"
                     else hsv[gap_start:gap_end,overlap_start:overlap_end])
            dark = patch[:,:,2] < white*0.45
            # A dark separator traversing most of the shared edge is a boundary.
            traversal = np.any(dark,axis=1 if axis=="x" else 0)
            if np.mean(traversal) > 0.6:
                continue
        return True
    return False


def extract_map(source, *, unit_pixels=None, unit_meters=3.0, partition_mode='auto'):
    """Return JSON-compatible hall metadata and booths with occupied local cells."""
    if not np.isfinite(unit_meters) or unit_meters <= 0:
        raise ExtractionError("unit_meters must be positive and finite.")
    if partition_mode not in ('auto', 'grid', 'boundaries'):
        raise ExtractionError("partition_mode must be auto, grid, or boundaries.")
    if isinstance(source, (str, Path)):
        path = Path(source)
        if not path.is_file():
            raise ExtractionError(f"Input image does not exist: {path}")
        encoded = np.fromfile(path,dtype=np.uint8)
        if not len(encoded):
            raise ExtractionError("Input image is empty.")
        try:
            image = cv2.imdecode(encoded,cv2.IMREAD_COLOR)
        except cv2.error as exc:
            raise ExtractionError("Input image could not be decoded.") from exc
    else:
        image = source
    if image is None or image.ndim != 3 or image.shape[2] != 3 or image.dtype != np.uint8:
        raise ExtractionError("Input must be a readable 8-bit color image.")
    if unit_pixels is not None and (not np.isfinite(unit_pixels) or unit_pixels<4):
        raise ExtractionError("unit_pixels must be a finite number of at least 4.")
    outlines=find_outlined_booths(image) if partition_mode=='auto' else []
    # Detail retries may add booths, but cannot redefine the established scale.
    outline_regions=[Region(0,r.x,r.y,r.w,r.h,np.ones((r.h,r.w),np.uint8)) for r in outlines if not r.detail_recovery]
    partitions = None
    triangles = None
    try:
        data=_extract_colored_map(image,unit_pixels,unit_meters,partition_mode,outline_regions)
    except ExtractionError as error:
        if partition_mode!='auto':raise
        unit = None
        if outline_regions:
            try:
                unit,method=_pitch(outline_regions,unit_pixels)
            except ExtractionError:
                # Isolated crossed frames may be spaced many units apart.
                triangles=find_triangular_stands(image)
                if not triangles:raise
            else:
                if unit_pixels is None:
                    method='outline_pitch'
        else:
            partitions=find_open_partitions(image)
            if partitions:
                unit,method=partitions[0]['scale'],'partition_pitch'
        if unit is None:
            if triangles is None:
                triangles=find_triangular_stands(image)
            if not triangles:raise
            unit=float(np.median([f['size'] for f in triangles]))
            method='triangle_frame_pitch'
        if unit_pixels is not None:
            unit,method=float(unit_pixels),'provided'
        data=dict(schemaVersion=2,hall=dict(cols=int(np.ceil(image.shape[1]/unit)),
            rows=int(np.ceil(image.shape[0]/unit)),unitSizePixels=unit,unitSizeMeters=float(unit_meters),
            originPixels=[0,0],boundsPixels=[0,0,image.shape[1],image.shape[0]]),booths=[],
            diagnostics=dict(pitchMethod=method,
                partitionMode='boundaries',partitionModeRequested=partition_mode,regions=0,
                candidateScalePixels=unit,warnings=[str(error)],colorExtractionFailure=str(error)))
    if outlines:data=append_outlined_booths(data,outlines,image)
    if partition_mode=='auto':
        data=append_precise_frames(data,image,outlines)
        data=append_oriented_frames(data,image)
        data=reconcile_pale_frames(data,image,outlines)
        data=append_rounded_frames(data,image,outlines)
        data=reconcile_cad_edges(data,image,outlines)
        data=append_cad_frames(data,image,outlines)
        data=append_open_cad_frames(data,image,outlines)
        data=append_caption_frames(data,image,outlines)
        data=append_narrow_cad_frames(data,image,outlines)
        data=append_detail_frames(data,image,outlines)
        data=append_neighbor_frames(data,image,outlines)
        data=append_occluded_frames(data,image,outlines)
    data=filter_drawing_clutter(image,data)
    data=filter_facility_labels(image,data)
    if partition_mode=='auto':data=reconcile_colored_frames(data,image)
    if partition_mode=='auto':data=filter_colored_drawing(image,data)
    if partition_mode=='auto':data=filter_drawing_context(image,data)
    if partition_mode=='auto':data=filter_drawing_symbols(image,data)
    if partition_mode=='auto':data=filter_drawing_facilities(image,data)
    if partition_mode=='auto':data=filter_drawing_edges(image,data)
    if partition_mode=='auto':data=filter_registration_counters(image,data)
    if partition_mode=='auto':data=append_shadow_frames(data,image)
    if partition_mode=='auto':data=filter_page_banners(image,data)
    if partition_mode=='auto':data=reconcile_open_partitions(image,data,partitions)
    if partition_mode=='auto':data=reconcile_triangular_stands(image,data,triangles)
    if not data['booths']:
        raise ExtractionError('No booths remain after drawing clutter filtering.')
    return data


def _extract_colored_map(image,unit_pixels,unit_meters,partition_mode,outline_regions):
    """Existing colored extraction, with outline pitch only if inference fails."""
    regions, hsv, white = _regions(image)
    try:
        unit, method = _pitch(regions,unit_pixels)
    except ExtractionError:
        if not outline_regions:raise
        unit,_ = _pitch(outline_regions,unit_pixels)
        method='outline_pitch'
    mode, grid_support = _partition_mode(regions, unit, partition_mode)
    text_rejected=0;label_joins=0;stroke_rejected=0;frame_count=0;divider_joins=0
    seam_repairs=[];frame_recoveries=[];text_protections=[];deferred=[];deferred_repairs=[]
    # Only a confirmed cell layout may use the inferred pitch as a size filter.
    # On mixed layouts it can describe aisle/center spacing and exceed a booth.
    if mode == 'grid':
        regions = [r for r in regions if min(r.w,r.h) >= unit*0.2 and np.count_nonzero(r.mask) >= unit*unit*0.1]
        candidate_scale = unit
    else:
        regions,stroke_rejected = _without_stroke_frames(regions)
        regions,label_joins = _join_label_frames(regions,hsv,white,seam_diagnostics=seam_repairs)
        regions,text_rejected = _without_text_rows(regions,hsv,white,
            protection_diagnostics=text_protections,deferred_regions=deferred)
        regions, candidate_scale = _boundary_regions(regions, unit, hsv, white)
        regions,frame_count,divider_joins = _framed_regions(regions,hsv,white,candidate_scale,recovery_diagnostics=frame_recoveries)
        regions,deferred_repairs = restore_deferred_fills(regions,deferred,hsv,white)
    if not regions:
        raise ExtractionError("No booth cells at the selected pitch.")
    bounds, warnings = _hall(hsv,white,regions,unit)
    hx,hy,hw,hh = bounds
    ox = _origin(regions,unit,hx,"x")
    oy = _origin(regions,unit,hy,"y")
    parent = list(range(len(regions)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    if mode == 'grid':
        for i,j in _neighbor_pairs(regions,unit):
            if _adjacent(regions[i],regions[j],hsv,white,unit):
                parent[find(j)] = find(i)
    groups = {}
    for i,r in enumerate(regions):
        groups.setdefault(find(i),[]).append(r)
    booths = []
    for group in groups.values():
        x = min(r.x for r in group); y = min(r.y for r in group)
        w = max(r.x+r.w for r in group)-x; h = max(r.y+r.h for r in group)-y
        cols = max(1,round(w/unit)); rows = max(1,round(h/unit))
        shape = np.zeros((h,w),np.uint8)
        for r in group:
            shape[r.y-y:r.y-y+r.h,r.x-x:r.x-x+r.w] |= r.mask
        cells = []
        for j in range(rows):
            for i in range(cols):
                patch = shape[round(j*h/rows):round((j+1)*h/rows),
                              round(i*w/cols):round((i+1)*w/cols)]
                if np.mean(patch) >= 0.4:
                    cells.append([i,j])
        if not cells:
            continue
        color_pixels=shape>0
        if not any(r.framed for r in group):
            color_pixels &= hsv[y:y+h,x:x+w,1]>28
        occupied_pixels = image[y:y+h,x:x+w][color_pixels]
        color = np.median(occupied_pixels,axis=0).astype(int)
        def position(pixel, extent, count, origin):
            value = (pixel-(count*unit-extent)/2-origin)/unit
            if abs(value-round(value)) < 0.025:
                value = float(round(value))
            return round(value,4)
        booth = dict(x=position(x,w,cols,ox), y=position(y,h,rows,oy),
                     width=cols,height=rows,cells=cells,areaUnits=len(cells),
                     color='#{:02x}{:02x}{:02x}'.format(*color[::-1]),name='',description='')
        if mode == 'boundaries' or abs(w/unit-cols) > 0.2 or abs(h/unit-rows) > 0.2:
            # Fractional cells need not lie on the dominant lattice.
            detail = min(unit,w,h) if mode == 'boundaries' else unit
            kernel = max(1,int(round(detail*0.07)))
            if mode == 'boundaries' and kernel % 2 == 0:
                kernel += 1  # A centered odd kernel does not shift native edges.
            closed = cv2.morphologyEx(shape,cv2.MORPH_CLOSE,np.ones((kernel,kernel),np.uint8))
            # A 2x nearest-neighbor contour follows pixel edges to within 1/4
            # pixel instead of losing an entire right/bottom row of small booths.
            traced = cv2.resize(closed,None,fx=2,fy=2,interpolation=cv2.INTER_NEAREST) if mode == 'boundaries' else closed
            contours, hierarchy = cv2.findContours(traced,cv2.RETR_TREE,cv2.CHAIN_APPROX_SIMPLE)
            polygons = []; area = 0.0
            for k, contour in enumerate(contours):
                if mode == 'boundaries':
                    contour = contour.astype(np.float32)/2 + 0.25
                minimum_area = 0 if mode == 'boundaries' else detail*detail*0.05
                if cv2.contourArea(contour) <= minimum_area:
                    continue
                ring = cv2.approxPolyDP(contour,detail*0.015,True)[:,0,:]
                if len(ring) < 3 or cv2.contourArea(ring) <= 0:
                    continue
                polygons.append([[round(float(px)/unit,4),round(float(py)/unit,4)] for px,py in ring])
                depth = 0; ancestor = hierarchy[0,k,3]
                while ancestor != -1:
                    depth += 1; ancestor = hierarchy[0,ancestor,3]
                area += (-1)**depth * cv2.contourArea(ring)
            if not polygons or area <= 0:
                continue
            booth.update(x=round((x-ox)/unit,4),y=round((y-oy)/unit,4),
                         width=round(w/unit,4),height=round(h/unit,4),
                         polygons=polygons,areaUnits=round(area/(unit*unit),4))
            del booth['cells']
        booths.append(booth)
    booths.sort(key=lambda b:(b['y'],b['x'],b['color']))
    if not booths:
        raise ExtractionError("No occupied booth cells found.")
    if mode == 'grid':
        _resolve_edge_rounding(booths)
    # Keep all extracted geometry in the canvas even if the dominant phase is later.
    shift_x = min(0,min(b['x'] for b in booths)); shift_y = min(0,min(b['y'] for b in booths))
    for i,b in enumerate(booths):
        b['id'] = f'booth_{i}'
        b['x'] = round(b['x']-shift_x,4); b['y'] = round(b['y']-shift_y,4)
    ox += shift_x*unit; oy += shift_y*unit
    hall_cols = max(round(hw/unit),int(np.ceil(max(b['x']+b['width'] for b in booths))))
    hall_rows = max(round(hh/unit),int(np.ceil(max(b['y']+b['height'] for b in booths))))
    # Select document clutter after geometry and hall coordinates are finalized.
    # Both grid and boundary modes use the same evidence, and surviving shapes
    # retain exactly their previous coordinates, scale, and polygon vertices.
    from .render import rings
    boxes=[]
    for booth in booths:
        vertices=np.concatenate([np.asarray(r)+[booth['x'],booth['y']] for r in rings(booth)])*unit+[round(ox,3),round(oy,3)]
        lower=vertices.min(axis=0);upper=vertices.max(axis=0)
        boxes.append([*lower,*(upper-lower)])
    document_removed=document_rejections(image,boxes)
    booths=[booth for index,booth in enumerate(booths) if index not in document_removed]
    for index,booth in enumerate(booths):booth['id']=f'booth_{index}'
    if not booths:
        raise ExtractionError('No booths remain after document text and directory filtering.')
    booths,boundary_repairs=refine_boundaries(booths,hsv,white,unit,
                                            [round(ox,3),round(oy,3)],candidate_scale)
    booths,fill_repairs=refine_pale_fills(booths,hsv,white,unit,[round(ox,3),round(oy,3)])
    # A physical stroke may extend slightly past the previous fill. Keep native
    # source pixels while ensuring the editor still receives nonnegative units.
    dx=min(0,min(b['x'] for b in booths));dy=min(0,min(b['y'] for b in booths))
    if dx or dy:
        for b in booths:
            b['x']=round(b['x']-dx,4);b['y']=round(b['y']-dy,4)
        ox=round(ox,3)+dx*unit;oy=round(oy,3)+dy*unit
    hall_cols=max(hall_cols,int(np.ceil(max(b['x']+b['width'] for b in booths))))
    hall_rows=max(hall_rows,int(np.ceil(max(b['y']+b['height'] for b in booths))))
    return dict(schemaVersion=2,
                hall=dict(cols=hall_cols,rows=hall_rows,unitSizePixels=unit,
                          unitSizeMeters=float(unit_meters),originPixels=[round(ox,3),round(oy,3)],
                          boundsPixels=list(map(int,bounds))),
                booths=booths,diagnostics=dict(pitchMethod=method,regions=len(regions),warnings=warnings,
                    partitionMode=mode,partitionModeRequested=partition_mode,gridSupport=grid_support,
                    candidateScalePixels=round(candidate_scale,3),
                    textRegionsRejected=text_rejected,labelFrameJoins=label_joins,
                    strokeFramesRejected=stroke_rejected,closedColorFrames=frame_count,
                    weakFrameDividersJoined=divider_joins,
                    documentRegionsRejected=len(document_removed),
                    documentTextRejected=sum(reason=='text_line' for reason in document_removed.values()),
                    documentDirectoryRejected=sum(reason=='directory_column' for reason in document_removed.values()),
                    documentRejections=[dict(candidateIndex=i,reason=reason,boundsPixels=[round(float(v),3) for v in boxes[i]])
                                        for i,reason in sorted(document_removed.items())],
                    darkFrameBoundaryRepairs=len(boundary_repairs),boundaryRepairs=boundary_repairs,
                    sourceFillRepairs=len(fill_repairs),fillRepairs=fill_repairs,
                    textSeamJoins=len(seam_repairs),textSeamRepairs=seam_repairs,
                    recoveredColorFrames=len(frame_recoveries),frameRecoveries=frame_recoveries,
                    sourceProtectedTextCandidates=len(text_protections),textCandidateProtections=text_protections,
                    deferredSourceFillRepairs=len(deferred_repairs),deferredTextFillRepairs=deferred_repairs))


def _resolve_edge_rounding(booths):
    """Share near-touching rectangle edges instead of overlapping after pitch fitting."""
    from .render import rings

    def rectangle(b):
        return abs(b['areaUnits']-b['width']*b['height']) < 1e-5

    def fit(b,x,y,w,h):
        old_area=b['areaUnits']; old_w=b['width']; old_h=b['height']
        b['polygons']=[[[px*w/old_w,py*h/old_h] for px,py in ring] for ring in rings(b)]
        b.pop('cells',None)
        b.update(x=x,y=y,width=w,height=h,areaUnits=old_area*w*h/(old_w*old_h))

    for i,a in enumerate(booths):
        for b in booths[i+1:]:
            if not rectangle(a) or not rectangle(b):
                continue
            dx=min(a['x']+a['width'],b['x']+b['width'])-max(a['x'],b['x'])
            dy=min(a['y']+a['height'],b['y']+b['height'])-max(a['y'],b['y'])
            if 1e-7 < dx < 0.08 and dy > 0.5:
                left,right=sorted((a,b),key=lambda v:v['x'])
                boundary=(left['x']+left['width']+right['x'])/2
                end=right['x']+right['width']
                fit(left,left['x'],left['y'],boundary-left['x'],left['height'])
                fit(right,boundary,right['y'],end-boundary,right['height'])
            elif 1e-7 < dy < 0.08 and dx > 0.5:
                top,bottom=sorted((a,b),key=lambda v:v['y'])
                boundary=(top['y']+top['height']+bottom['y'])/2
                end=bottom['y']+bottom['height']
                fit(top,top['x'],top['y'],top['width'],boundary-top['y'])
                fit(bottom,bottom['x'],boundary,bottom['width'],end-boundary)
