"""Color-region extraction without a fixed hall grid or center-pixel sampling.

Supported inputs have colored booth fills, a neutral background, and a repeated
square cell pitch. White lines join cells; dark separators split booths. Color
alone cannot distinguish touching companies with identical fills and no border.
"""

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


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


def _regions(image):
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    white = float(np.percentile(hsv[:, :, 2], 95))
    eligible = (hsv[:, :, 1] > 28) & (hsv[:, :, 2] > white * 0.5)
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB).astype(np.float32)
    colors = lab[eligible]
    if len(colors) < 16:
        raise ExtractionError("No colored booth regions found; grayscale maps are not supported.")
    # Weighted color modes preserve small booths without fixing a palette size.
    _, inverse, counts = np.unique((colors / 8).astype(np.int16), axis=0,
                                    return_inverse=True, return_counts=True)
    seeds = []
    for index in np.argsort(counts)[::-1]:
        if counts[index] < max(8, len(colors) * 0.001):
            break
        candidate = np.median(colors[inverse == index], axis=0)
        if all(np.linalg.norm(candidate - seed) >= 18 for seed in seeds):
            seeds.append(candidate)
    labels = np.zeros(eligible.shape, np.int32)
    best = np.full(eligible.shape, np.inf, np.float32)
    for index, seed in enumerate(seeds, 1):
        distance = np.linalg.norm(lab - seed, axis=2)
        selected = eligible & (distance < 20) & (distance < best)
        labels[selected] = index
        best[selected] = distance[selected]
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
    regions = [a for a in regions if not any(
        b is not a and b.color == a.color and b.w*b.h > a.w*a.h and
        b.x <= a.x and b.y <= a.y and b.x+b.w >= a.x+a.w and b.y+b.h >= a.y+a.h and
        np.all(b.mask[a.y-b.y:a.y-b.y+a.h,a.x-b.x:a.x-b.x+a.w][a.mask>0])
        for b in regions)]
    if not regions:
        raise ExtractionError("No sufficiently large booth regions found.")
    return regions, hsv, white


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
    candidates = []
    for i, a in enumerate(regions):
        for b in regions[i+1:]:
            for axis in ("x", "y"):
                size = "w" if axis == "x" else "h"
                cross, cross_size = ("y", "h") if axis == "x" else ("x", "w")
                delta = abs(getattr(a, axis) + getattr(a, size)/2 -
                            getattr(b, axis) - getattr(b, size)/2)
                aligned = abs(getattr(a, cross) + getattr(a, cross_size)/2 -
                              getattr(b, cross) - getattr(b, cross_size)/2) < typical * 0.3
                if aligned and typical * 0.85 < delta < typical * 1.4:
                    candidates.append(delta)
    if not candidates:
        # A pair of diagonal cells still carries a pitch in its center differences.
        for a in regions:
            for b in regions:
                dx = abs(a.x + a.w/2 - b.x - b.w/2)
                dy = abs(a.y + a.h/2 - b.y - b.h/2)
                if typical * 0.85 < dx < typical * 1.4 and abs(dx-dy) < typical * 0.1:
                    candidates.extend((dx, dy))
    if not candidates:
        raise ExtractionError("Cannot infer a repeated cell pitch. Supply --unit-pixels.")
    values = np.asarray(candidates)
    support = [np.sum(np.abs(values - v) <= typical * 0.04) for v in values]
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


def extract_map(source, *, unit_pixels=None, unit_meters=3.0):
    """Return JSON-compatible hall metadata and booths with occupied local cells."""
    if not np.isfinite(unit_meters) or unit_meters <= 0:
        raise ExtractionError("unit_meters must be positive and finite.")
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
    regions, hsv, white = _regions(image)
    unit, method = _pitch(regions,unit_pixels)
    # Discard text fringes that are too small to represent a cell.
    regions = [r for r in regions if min(r.w,r.h) >= unit*0.2 and np.count_nonzero(r.mask) >= unit*unit*0.1]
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

    for i,a in enumerate(regions):
        for j in range(i+1,len(regions)):
            if _adjacent(a,regions[j],hsv,white,unit):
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
        occupied_pixels = image[y:y+h,x:x+w][(shape > 0) & (hsv[y:y+h,x:x+w,1] > 28)]
        color = np.median(occupied_pixels,axis=0).astype(int)
        def position(pixel, extent, count, origin):
            value = (pixel-(count*unit-extent)/2-origin)/unit
            if abs(value-round(value)) < 0.025:
                value = float(round(value))
            return round(value,4)
        booth = dict(x=position(x,w,cols,ox), y=position(y,h,rows,oy),
                     width=cols,height=rows,cells=cells,areaUnits=len(cells),
                     color='#{:02x}{:02x}{:02x}'.format(*color[::-1]),name='',description='')
        if abs(w/unit-cols) > 0.2 or abs(h/unit-rows) > 0.2:
            # Fractional cells need not lie on the dominant lattice.
            kernel = max(1,int(round(unit*0.07)))
            closed = cv2.morphologyEx(shape,cv2.MORPH_CLOSE,np.ones((kernel,kernel),np.uint8))
            contours, hierarchy = cv2.findContours(closed,cv2.RETR_TREE,cv2.CHAIN_APPROX_SIMPLE)
            polygons = []; area = 0.0
            for k, contour in enumerate(contours):
                if cv2.contourArea(contour) < unit*unit*0.05:
                    continue
                ring = cv2.approxPolyDP(contour,unit*0.015,True)[:,0,:]
                polygons.append([[round(float(px)/unit,4),round(float(py)/unit,4)] for px,py in ring])
                depth = 0; ancestor = hierarchy[0,k,3]
                while ancestor != -1:
                    depth += 1; ancestor = hierarchy[0,ancestor,3]
                area += (-1)**depth * cv2.contourArea(ring)
            booth.update(x=round((x-ox)/unit,4),y=round((y-oy)/unit,4),
                         width=round(w/unit,4),height=round(h/unit,4),
                         polygons=polygons,areaUnits=round(area/(unit*unit),4))
            del booth['cells']
        booths.append(booth)
    booths.sort(key=lambda b:(b['y'],b['x'],b['color']))
    if not booths:
        raise ExtractionError("No occupied booth cells found.")
    _resolve_edge_rounding(booths)
    # Keep all extracted geometry in the canvas even if the dominant phase is later.
    shift_x = min(0,min(b['x'] for b in booths)); shift_y = min(0,min(b['y'] for b in booths))
    for i,b in enumerate(booths):
        b['id'] = f'booth_{i}'
        b['x'] = round(b['x']-shift_x,4); b['y'] = round(b['y']-shift_y,4)
    ox += shift_x*unit; oy += shift_y*unit
    hall_cols = max(round(hw/unit),int(np.ceil(max(b['x']+b['width'] for b in booths))))
    hall_rows = max(round(hh/unit),int(np.ceil(max(b['y']+b['height'] for b in booths))))
    return dict(schemaVersion=2,
                hall=dict(cols=hall_cols,rows=hall_rows,unitSizePixels=unit,
                          unitSizeMeters=float(unit_meters),originPixels=[round(ox,3),round(oy,3)],
                          boundsPixels=list(map(int,bounds))),
                booths=booths,diagnostics=dict(pitchMethod=method,regions=len(regions),warnings=warnings))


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
