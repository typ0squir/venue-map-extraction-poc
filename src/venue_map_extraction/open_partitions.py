"""Open-front stands along repeated, thin colored partitions on a light plan."""
from copy import deepcopy
from dataclasses import dataclass

import cv2
import numpy as np

from .drawing_clutter import source_boxes
from .document_regions import _intersection


@dataclass(frozen=True)
class Stroke:
    # Position on the normal axis and interval along the stroke.
    at: int
    start: int
    end: int


def _ink(hsv):
    """Choose a shared stroke hue from long, narrow ink in both directions."""
    chroma = cv2.inRange(hsv, (0, 32, 95), (179, 255, 255))
    length = max(11, round(min(chroma.shape)*.008)) | 1
    thick = cv2.morphologyEx(chroma, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    thin = cv2.subtract(chroma, thick)
    histograms = []
    for kernel in [(1, length), (length, 1)]:
        stripe = cv2.morphologyEx(thin, cv2.MORPH_OPEN, np.ones(kernel, np.uint8))
        histograms.append(cv2.calcHist([hsv], [0], stripe, [180], [0, 180]).ravel())
    counts = np.minimum(*histograms)
    if counts.max() < length*10:
        return None
    hue = int(counts.argmax())
    near = np.abs(np.arange(256)-hue)
    lut = np.uint8(np.minimum(near, 180-near) <= 8)*255
    return hue, cv2.bitwise_and(chroma, cv2.LUT(hsv[:, :, 0], lut))


def _strokes(mask, dark):
    length = max(15, round(min(mask.shape)*.021)) | 1
    radius = max(1, round(length*.03))
    straight = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((1, 2*radius+3), np.uint8))
    joined = cv2.dilate(straight, np.ones((2*radius+1, 1), np.uint8))
    # Color subsampling can turn a fine stroke behind a highlighted label
    # nearly black. Only bridge longer interruptions where ink remains.
    extended = cv2.morphologyEx(joined, cv2.MORPH_CLOSE, np.ones((1, length), np.uint8))
    joined |= extended & cv2.dilate(dark, np.ones((2*radius+1, 3),np.uint8))
    joined = cv2.morphologyEx(joined, cv2.MORPH_CLOSE, np.ones((1, round(length*.32) | 1), np.uint8))
    runs = cv2.morphologyEx(joined, cv2.MORPH_OPEN, np.ones((1, length), np.uint8))
    lines = []
    for c in cv2.findContours(runs, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
        x, y, w, h = cv2.boundingRect(c)
        if h > 6*radius+1:
            continue
        patch = mask[y:y+h, x:x+w]
        support = patch.any(0)
        if np.count_nonzero(support) <= w/2 or np.median((patch > 0).sum(0)) > 2*radius:
            continue
        mid = y+h//2
        if np.count_nonzero(support | dark[mid-1:mid+2,x:x+w].any(0)) < .9*w:
            continue
        lines.append(Stroke(mid, x, x+w))
    return sorted(lines, key=lambda s: s.at)


def _module(horizontal, vertical):
    """Find the repeated depth of arms extending from perpendicular rails."""
    lengths = []
    for rails, arms in [(horizontal, vertical), (vertical, horizontal)]:
        for rail in rails:
            for arm in arms:
                if rail.start <= arm.at <= rail.end and arm.start <= rail.at <= arm.end:
                    lengths.extend([rail.at-arm.start, arm.end-rail.at])
    values = np.array([n for n in lengths if n >= 12])
    if len(values) < 12:
        return None
    unique, counts = np.unique(values, return_counts=True)
    best = max(unique, key=lambda n: counts[np.abs(unique-n) < .08*n].sum())
    similar = values[np.abs(values-best) < .08*best]
    if len(similar) < 12:
        return None
    return float(np.median(similar))


def _rows(rails, arms, scale, transpose):
    """Pair consecutive arms on the same side of a rail. Never split at a number."""
    for rail in rails:
        for sign in [-1, 1]:
            stops = []
            nearby = []
            for arm in arms:
                if not arm.start-.18*scale <= rail.at <= arm.end+.18*scale:
                    continue
                depth = arm.end-rail.at if sign > 0 else rail.at-arm.start
                gap = max(rail.start-arm.at, arm.at-rail.end)
                if gap <= .18*scale and .6*scale <= depth <= 1.45*scale:
                    stops.append((arm.at, depth))
                elif .18*scale < gap <= .75*scale and arm.start < rail.at-.7*scale and arm.end > rail.at+.7*scale:
                    nearby.append((gap, arm.at, min(round(scale), depth)))
            if len(stops) < 2:
                continue
            # Recover a broken rail end only against a through-wall, when
            # the surviving rail already extends well beyond its last arm.
            if len(stops) >= 4:
                for gap, point, depth in sorted(nearby):
                    if point < stops[0][0] and stops[0][0]-rail.start >= .8*scale:
                        stops.insert(0, (point, depth))
                    if point > stops[-1][0] and rail.end-stops[-1][0] >= .8*scale:
                        stops.append((point, depth))
            for (a, da), (b, db) in zip(stops, stops[1:]):
                if not .55*scale <= b-a <= 4.3*scale or abs(da-db) > .32*scale:
                    continue
                far = rail.at + sign*round((da+db)/2)
                lo, hi = sorted([rail.at, far])
                # A parallel stripe at the aisle would make this a closed cell.
                if any(abs(s.at-far) < .12*scale and
                       min(s.end,b)-max(s.start,a) > (b-a)*.65 for s in rails):
                    continue
                box = [lo,a,hi-lo,b-a] if transpose else [a,lo,b-a,hi-lo]
                kind = 'short_rail' if a < rail.start-.18*scale or b > rail.end+.18*scale else 'open_row'
                yield dict(bounds=box, kind=kind, rail=rail.at, vertical=transpose,
                           side=sign, stops=len(stops), depths=[da, db])


def _print(dark, box, scale):
    x, y, w, h = box
    patch = dark[y:y+h, x:x+w]
    if patch.shape != (h,w) or not .025 <= patch.mean() <= .55:
        return None
    _, _, stats, _ = cv2.connectedComponentsWithStats(patch, 8)
    letters = []
    corners = []
    for a,b,c,d,area in stats[1:].tolist():
        if not .07*scale <= max(c,d) <= .48*scale or area < scale**2*.001:
            continue
        if area > .94*c*d:
            continue
        letters.append([a,b,c,d])
        short, long = sorted((c,d))
        if (.12*scale <= long <= .28*scale and .22*long <= short <= .95*long and
            min(a,w-a-c) < scale*.18 and min(b,h-b-d) < scale*.18):
            corners.append([a,b,c,d])
    # A short code can be the only print in an otherwise empty slot.
    if len(letters) < 3 and not (len(letters) == 2 and corners and any(
            abs(letters[0][i]-letters[1][i]) < .03*scale and
            abs(letters[0][i+2]-letters[1][i+2]) < .03*scale for i in (0,1))):
        return None
    return dict(glyphs=len(letters), corner_glyphs=len(corners))


def _terminal_blocks(rails, arms, scale, dark, transpose):
    """A terminal stand spanning both sides of a discontinued central rail."""
    for rail in rails:
        if rail.end-rail.start < 2*scale:
            continue
        centered = [a for a in arms if abs(rail.at-a.start-scale) < .16*scale and
                    abs(a.end-rail.at-scale) < .16*scale]
        for edge, sign in [(rail.start, -1), (rail.end, 1)]:
            for near in centered:
                if abs(near.at-edge) > .08*scale:
                    continue
                for far in centered:
                    if abs(sign*(far.at-near.at)-2*scale) > .15*scale:
                        continue
                    a, b = sorted([near.at, far.at])
                    lo = round((near.start+far.start)/2)
                    hi = round((near.end+far.end)/2)
                    if any(a < s.at < b and min(s.end,hi)-max(s.start,lo) > .3*scale for s in arms):
                        continue
                    if any(lo <= s.at <= hi and min(s.end,b)-max(s.start,a) > .3*scale for s in rails):
                        continue
                    # Short labels on both sides of the former divider at
                    # both ends distinguish a combined plot from an aisle.
                    patch = (dark.T if transpose else dark)[lo:hi, a:b]
                    depth = round(scale*.32)
                    if not all(.04 < q.mean() < .55 for p in (patch[:rail.at-lo], patch[rail.at-lo:])
                               for q in (p[:,:depth], p[:,-depth:])):
                        continue
                    box = [lo,a,hi-lo,b-a] if transpose else [a,lo,b-a,hi-lo]
                    yield dict(bounds=box, kind='terminal_block', rail=rail.at,
                               vertical=transpose, side=sign, stops=2)


def _oblique(mask, scale):
    """Use the four measured vertices of an isolated three-sided diagonal wall."""
    for c in cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
        x, y, w, h = cv2.boundingRect(c)
        if min(w,h) < .8*scale or max(w,h) > 1.8*scale:
            continue
        quad = cv2.approxPolyDP(cv2.convexHull(c), scale*.035, True)
        if len(quad) != 4:
            continue
        pts = quad[:,0]
        edges = np.roll(pts, -1, axis=0)-pts
        sizes = np.linalg.norm(edges, axis=1)
        if sizes.min() < .7*scale or sizes.max() > 1.3*scale or np.abs(edges).min() < .25*scale:
            continue
        directions = edges/sizes[:,None]
        if np.abs((directions*np.roll(directions,1,axis=0)).sum(1)).max() > .5:
            continue
        radius = max(1, round(scale*.02))
        patch = cv2.dilate(mask[y:y+h,x:x+w], np.ones((radius*2+1,)*2,np.uint8))
        coverage = []
        for start, delta in zip(pts,edges):
            u,v = np.rint(start-[x,y]+np.linspace(.05,.95,64)[:,None]*delta).astype(int).T
            coverage.append(float((patch[v,u]>0).mean()))
        if min(coverage) < .1 and sorted(coverage)[1] > .9:
            yield dict(bounds=[x,y,w,h], kind='oblique', polygon=pts.tolist(), side_support=coverage)


def find_open_partitions(image, *, observations=None):
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    source = _ink(hsv)
    if source is None:
        return []
    hue, mask = source
    black = cv2.inRange(hsv, (0,0,0), (179,255,110))
    horizontal, vertical = _strokes(mask, black), _strokes(mask.T, black.T)
    scale = _module(horizontal, vertical)
    if not scale:
        return []
    dark = black // 255
    proposals = list(_rows(horizontal, vertical, scale, False))
    proposals.extend(_rows(vertical, horizontal, scale, True))
    proposals.extend(_terminal_blocks(horizontal, vertical, scale, dark, False))
    proposals.extend(_terminal_blocks(vertical, horizontal, scale, dark, True))
    proposals.extend(_oblique(mask, scale))
    for row in proposals:
        x,y,w,h = row['bounds']
        light = hsv[y:y+h,x:x+w,2]
        evidence = _print(dark, row['bounds'], scale) if light.size and (light > 140).mean() > .45 else None
        row.update(print_evidence=evidence, scale=scale, hue=hue)
    if observations is not None:
        observations.extend(proposals)
    printed = [r for r in proposals if r['print_evidence'] and
               (r['print_evidence']['corner_glyphs'] or r.get('stops',0) >= 3 or
                r['kind'] in ('oblique','terminal_block'))]
    anchors = [r for r in printed if r['kind']=='open_row' and r['print_evidence']['corner_glyphs']]
    if len(anchors) < 12 or len({(r['vertical'],r['rail']) for r in anchors}) < 3:
        return []
    # Isolated decorative shapes elsewhere on the page are not supported
    # by a distant group of numbered walls.
    def supported(row):
        x,y,w,h = row['bounds']
        return any(max(x-a-c,a-x-w,y-b-d,b-y-h) <= 3*scale
                   for anchor in anchors for a,b,c,d in [anchor['bounds']] if anchor is not row)
    return [r for r in printed if supported(r)]


def _decoration(hsv, box, scale):
    """Describe ink, not booth metadata. Flat rectangular fills are protected."""
    x,y,w,h = map(round, box)
    patch = hsv[y:y+h, x:x+w]
    if not patch.size or min(w,h) < .12*scale:
        return None
    ink = (patch[:,:,1] > 30) & (patch[:,:,2] > 90)
    if ink.mean() < .25:
        return None
    hue, sat, value = np.median(patch[ink], axis=0)
    pad = max(1, round(.1*min(w,h)))
    corner = np.mean([ink[:pad,:pad], ink[:pad,-pad:], ink[-pad:,:pad], ink[-pad:,-pad:]])
    # Compression can give black print the hue of its bright backdrop.
    dark = (patch[:,:,2] < 110).astype(np.uint8)
    stats = cv2.connectedComponentsWithStats(dark, 8)[2]
    chars = sum(n > .001*scale**2 and max(c,d) > .07*scale for a,b,c,d,n in stats[1:].tolist())
    if value > 180 and chars >= 3 and corner < .75:
        return dict(kind='label', hue=float(hue), letters=chars)
    if chars or max(w,h) > .8*scale:
        return None
    if sat >= 150 and value >= 160 and .25 < ink.mean() < .85:
        # Require an isolated non-solid glyph with multiple separated strokes.
        border = hsv[max(0,y-3):y+h+3, max(0,x-3):x+w+3]
        if border.shape[:2] != (h+6,w+6):
            return None
        rim = np.concatenate([border[0],border[-1],border[:,0],border[:,-1]])
        if (rim[:,1] > 30).mean() > .1:
            return None
        if max(np.count_nonzero(np.diff(np.pad(axis.astype(int), ((0,0),(1,1))),axis=1)==1,axis=1).max()
               for axis in [ink, ink.T]) >= 3:
            return dict(kind='symbol', hue=float(hue),
                        pattern=cv2.resize(ink.astype(np.uint8),(32,32),interpolation=cv2.INTER_NEAREST))
    # Small gradients extracted from within a larger page-corner illustration.
    height,width = hsv.shape[:2]
    if min(x,width-x-w) > 2*scale or min(y,height-y-h) > 2*scale or value >= 215:
        return None
    margin = round(.4*scale)
    surround = hsv[max(0,y-margin):y+h+margin, max(0,x-margin):x+w+margin]
    delta = np.abs(surround[:,:,0].astype(float)-hue)
    same = (np.minimum(delta,180-delta) < 12) & (surround[:,:,1] > 30)
    if same.mean() > .45 and np.ptp(patch[:,:,2][ink]) >= 30 and corner < .65:
        return dict(kind='artwork', hue=float(hue))
    return None


def _rejections(image, boxes, proposals, scale):
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    marks = {i: mark for i,box in enumerate(boxes) if (mark := _decoration(hsv,box,scale))}
    # A highlight may fill most of an already correct stand. If the box
    # follows all four measured edges, keep its identity and diagnostics.
    def fits_wall(box, bounds):
        x,y,w,h = box
        a,b,c,d = bounds
        return max(abs(x-a),abs(y-b),abs(x+w-a-c),abs(y+h-b-d)) <= 1.01

    marks = {i:m for i,m in marks.items()
             if not any(fits_wall(boxes[i],p['bounds']) for p in proposals)}
    owners = {i:{k for k,r in enumerate(proposals)
                 if _intersection(boxes[i],r['bounds']) >= .65*boxes[i][2]*boxes[i][3]}
              for i,mark in marks.items() if mark['kind']=='label'}
    removed = {}
    for i, mark in marks.items():
        x,y,w,h = boxes[i]
        family = []
        for j, other in marks.items():
            delta = abs(mark['hue']-other['hue'])
            if mark['kind']==other['kind'] and min(delta,180-delta) < 8:
                family.append(j)
        if len(family) < 3:
            continue
        if mark['kind']=='symbol':
            peers = [j for j in family if np.mean(mark['pattern'] != marks[j]['pattern']) < .1
                     and abs(w/h-boxes[j][2]/boxes[j][3]) < .1]
            if len(peers) >= 3:
                removed[i] = dict(reason='repeated_glyph', instances=len(peers))
        elif mark['kind']=='artwork':
            if sum(abs(boxes[j][0]-x)+abs(boxes[j][1]-y) < 2*scale for j in family) >= 3:
                removed[i] = dict(reason='corner_illustration')
        else:
            highlighted = set().union(*(owners[j] for j in family))
            if len(highlighted) < 4:
                continue
            if owners[i]:
                removed[i] = dict(reason='caption_highlight', letters=mark['letters'])
            elif (max(w,h) >= min(w,h)*5 and mark['letters'] >= 8 and
                  min(x,y,image.shape[1]-x-w,image.shape[0]-y-h) < scale):
                removed[i] = dict(reason='highlight_legend', letters=mark['letters'])
    return removed


def _booth(image, hall, proposal, identifier):
    x,y,w,h = proposal['bounds']
    unit = hall['unitSizePixels']
    ox,oy = hall['originPixels']
    points = np.asarray(proposal.get('polygon', [[x,y],[x+w,y],[x+w,y+h],[x,y+h]]))
    local = np.round((points-[x,y])/unit, 6)
    color = np.median(image[y:y+h,x:x+w].reshape(-1,3),axis=0).astype(int)
    return dict(id=identifier, x=round((x-ox)/unit,6), y=round((y-oy)/unit,6),
                width=round(float(local[:,0].max()),6), height=round(float(local[:,1].max()),6),
                areaUnits=round(cv2.contourArea(local.astype(np.float32)),6), polygons=[local.tolist()],
                color='#{:02x}{:02x}{:02x}'.format(*color[::-1]), name='', description='')


def reconcile_open_partitions(image, data, proposals=None):
    if proposals is None:
        proposals = find_open_partitions(image)
    if not proposals:
        return data
    boxes = source_boxes(data)
    scale = proposals[0]['scale']
    hall = data['hall']
    hx,hy,hw,hh = hall['boundsPixels']
    ox,oy = hall['originPixels']
    proposals = [p for p in proposals if
                 (p['bounds'][0] >= max(hx, ox) and p['bounds'][1] >= max(hy, oy) and
                  p['bounds'][0]+p['bounds'][2] <= hx+hw and p['bounds'][1]+p['bounds'][3] <= hy+hh)]
    removed = _rejections(image, boxes, proposals, scale)
    occupied = [b for i,b in enumerate(boxes) if i not in removed]
    captions = {i for i,v in removed.items() if v['reason']=='caption_highlight'}
    accepted = []
    for p in sorted(proposals, key=lambda p: (p['bounds'][1],p['bounds'][0])):
        if not any(_intersection(p['bounds'],b) > 0 for b in occupied):
            accepted.append(p)
            occupied.append(p['bounds'])
    if not accepted:
        return data
    # If an existing stand blocks a replacement, keep its original label as
    # well. Do not let an adjacent face touching just its edge erase it.
    while captions:
        blocked = [i for i in captions if not any(_intersection(boxes[i],p['bounds']) >=
                   .65*boxes[i][2]*boxes[i][3] for p in accepted)]
        if not blocked:
            break
        for i in blocked:
            del removed[i]
            captions.remove(i)
        accepted = [p for p in accepted if not any(_intersection(boxes[i],p['bounds']) for i in blocked)]
    if not accepted:
        return data
    result = deepcopy(data)
    kept = [i for i in range(len(boxes)) if i not in removed]
    mapping = {i:j for j,i in enumerate(kept)}
    result['booths'] = [result['booths'][i] for i in kept]
    diag = result['diagnostics']
    for records in diag.values():
        if isinstance(records,list):
            for entry in records:
                if isinstance(entry,dict):
                    for key in ['finalPredictionIndex','adjustedBoothFinalIndex']:
                        if key in entry:
                            entry[key] = mapping.get(entry[key])
    if 'outlinedBoothAdditions' in diag:
        diag['outlinedBoothsRetained'] = sum(a.get('finalPredictionIndex') is not None for a in diag['outlinedBoothAdditions'])
    diag['openPartitionRejections'] = [dict(candidateIndex=i,boothId=data['booths'][i]['id'], **v)
                                       for i,v in sorted(removed.items())]
    used = {b['id'] for b in data['booths']}
    serial = 0
    diag['openPartitionAdditions'] = []
    for p in accepted:
        while f'partition_{serial}' in used:
            serial += 1
        identifier = f'partition_{serial}'
        used.add(identifier)
        diag['openPartitionAdditions'].append(dict(boothId=identifier,finalPredictionIndex=len(result['booths']),**p))
        result['booths'].append(_booth(image,hall,p,identifier))
    for key,pos,size in [('cols','x','width'),('rows','y','height')]:
        result['hall'][key] = max(hall[key],int(np.ceil(max(b[pos]+b[size] for b in result['booths']))))
    return result
