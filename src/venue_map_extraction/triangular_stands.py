"""Numbered triangular stands in repeated frames divided by two diagonals."""
from bisect import bisect_left, bisect_right
from copy import deepcopy

import cv2
import numpy as np

from .document_regions import _intersection
from .drawing_clutter import source_boxes


def _frames(ink):
    """Pair top and bottom strokes, allowing side walls to run past the frame."""
    length = max(25, round(min(ink.shape)*.014)) | 1
    horizontal = cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((1,length),np.uint8))
    rows = []
    for c in cv2.findContours(horizontal,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]:
        x,y,w,h = cv2.boundingRect(c)
        if w >= length and h <= max(2,.065*w):
            rows.append((y+h/2,x,w,h))
    rows.sort()
    heights = [r[0] for r in rows]
    for top,x,width,thickness in rows:
        start = bisect_left(heights,top+.81*width)
        stop = bisect_right(heights,top+1.15*width)
        for bottom,bx,bw,bh in rows[start:stop]:
            if max(abs(x-bx),abs(x+width-bx-bw),abs(thickness-bh)) > .045*width:
                continue
            # The strokes must meet two continuous upright edges and both
            # diagonals. Verify them in the original mask, not a filled hull.
            left = (x+bx)/2+(thickness+bh)/4
            right = (x+bx+width+bw)/2-(thickness+bh)/4
            if not .86 <= (right-left)/(bottom-top) <= 1.16:
                continue
            pts = np.array([[left,top],[right,top],[right,bottom],[left,bottom]])
            radius = max(1,round(width*.012))
            patch = ink[int(top):int(bottom)+1, int(left):int(right)+1]
            if not patch.size or not .025 < patch.mean() < .48:
                continue
            dilated = cv2.dilate(patch,np.ones((2*radius+1,)*2,np.uint8))
            lines = [(0,1),(1,2),(2,3),(3,0),(0,2),(1,3)]
            a,b = np.asarray(lines).T
            samples = np.linspace(pts[a],pts[b],81)[2:-2]
            u,v = (np.floor(samples).astype(int)-[int(left),int(top)]).T
            support = dilated[v,u].mean(1)
            if support.min() >= .9:
                yield pts,support.tolist()


def _label(patch, ink, triangle, side):
    # Sample inside the face, clear of the walls and the center intersection.
    inside = np.zeros(ink.shape,np.uint8)
    inner = .8*triangle+.2*triangle.mean(0)
    cv2.fillConvexPoly(inside,np.rint(inner).astype(np.int32),1)
    count = int(inside.sum())
    dark = ink & inside
    if not count or not .01 <= dark.sum()/count <= .35:
        return None
    stats = cv2.connectedComponentsWithStats(dark,8)[2][1:].tolist()
    # A colored cancellation mark can cut the short printed code into pieces.
    chars = [[x,y,w,h] for x,y,w,h,n in stats
             if .04*side <= max(w,h) <= .39*side and n >= .0003*side**2 and n < .95*w*h]
    if not 2 <= len(chars) <= 10:
        return None
    x,y,w,h = cv2.boundingRect(dark)
    if max(w,h) > side*.58 or min(w,h) < side*.06:
        return None
    pixels = patch[inside>0]
    colored = pixels[(pixels[:,1]>=70)&(pixels[:,2]>=145)]
    hue = None
    if len(colored) >= count*.24:
        hue = int(np.bincount(colored[:,0]).argmax())
    return dict(components=len(chars),dark_fraction=float(dark.sum()/count),highlight_hue=hue)


def find_triangular_stands(image):
    """Require a family of matching, labeled frames. Ignore blank wedges."""
    ink = cv2.inRange(image,(0,0,0),(135,135,135))//255
    frames = []
    for pts,support in _frames(ink):
        x,y = pts[0].astype(int).tolist()
        w,h = (np.ceil(pts[2]).astype(int)-[x,y]).tolist()
        patch = cv2.cvtColor(image[y:y+h,x:x+w],cv2.COLOR_BGR2HSV)
        side = float(np.mean(pts[2]-pts[0]))
        faces = []
        for i in range(4):
            triangle = np.array([pts[i],pts[(i+1)%4],pts.mean(0)])
            label = _label(patch,ink[y:y+h,x:x+w],triangle-[x,y],side)
            if label:
                faces.append(dict(side=i,polygon=triangle.tolist(),**label))
        if len(faces) >= 3:
            frames.append(dict(bounds=[x,y,w,h],size=side,support=support,faces=faces))
    if len(frames)<3:
        return []
    return [f for f in frames if sum(abs(f['size']-g['size']) <= f['size']*.12
                                     and not _intersection(f['bounds'],g['bounds'])
                                     for g in frames) >= 2]


def _matching_color(patch,hue):
    hsv = cv2.cvtColor(patch,cv2.COLOR_BGR2HSV)
    delta = np.abs(hsv[:,:,0].astype(np.int16)-hue)
    return (np.minimum(delta,180-delta)<8)&(hsv[:,:,1]>=70)&(hsv[:,:,2]>=145)


def _caption(image,box,frame):
    x,y,w,h = map(round,box)
    if min(w,h)<=0 or max(w,h)>.72*frame['size']:
        return None
    if _intersection(box,frame['bounds']) < .98*box[2]*box[3]:
        return None
    patch = image[y:y+h,x:x+w]
    for face in frame['faces']:
        hue = face['highlight_hue']
        if hue is None or cv2.pointPolygonTest(np.float32(face['polygon']),(x+w/2,y+h/2),False)<=0:
            continue
        mask = _matching_color(patch,hue)
        if .22 <= mask.mean() <= .8 and np.mean(patch.max(2)<135) > .01:
            return dict(reason='inset_highlight',side=face['side'],bounds=frame['bounds'],hue=hue)
    return None


def _key_sample(image,box,frames):
    """A solid triangle outside the layout must have matching labels and a text row."""
    x,y,w,h = map(round,box)
    H,W = image.shape[:2]
    if min(w,h)<8 or min(x,y)<0 or x+w>W or y+h>H:
        return None
    if not (x+w <= min(f['bounds'][0] for f in frames) or
            y+h <= min(f['bounds'][1] for f in frames) or
            x >= max(f['bounds'][0]+f['bounds'][2] for f in frames) or
            y >= max(f['bounds'][1]+f['bounds'][3] for f in frames)):
        return None
    patch = image[y:y+h,x:x+w]
    if np.mean(patch.max(2)<135) > .01:
        return None
    hues = {p['highlight_hue'] for f in frames for p in f['faces']} - {None}
    for hue in sorted(hues):
        family = [f for f in frames if .25*f['size']<=min(w,h) and max(w,h)<.85*f['size']
                  and any(p['highlight_hue']==hue for p in f['faces'])]
        if len(family)<3:
            continue
        mask = _matching_color(patch,hue)
        if not .4 <= mask.mean() <= .6:
            continue
        hull = cv2.convexHull(cv2.findNonZero(mask.astype(np.uint8)))
        if len(cv2.approxPolyDP(hull,.04*max(w,h),True))!=3 or mask.sum()<.9*cv2.contourArea(hull):
            continue
        for lo,hi in [(max(0,x-w*4),x),(x+w,min(W,x+5*w))]:
            if hi<=lo:
                continue
            dark = cv2.inRange(image[y:y+h,lo:hi],(0,0,0),(135,135,135))
            chars = cv2.connectedComponentsWithStats(dark,8)[2][1:].tolist()
            count = sum(.18*h<d<.65*h and .02*w<c<w and abs(b+d/2-h/2)<.2*h
                        for a,b,c,d,n in chars)
            if count>=5:
                return dict(reason='highlight_key',hue=hue,text_components=count)
    return None


def _booth(image,hall,face,identifier):
    pixels = np.asarray(face['polygon'])
    # Put shared corners on one binary grid before converting to local axes.
    # This keeps the two copies of a sloping edge coincident after JSON export.
    points = (pixels-hall['originPixels'])/hall['unitSizePixels']
    points = np.rint(points*65536)/65536
    x,y = points.min(0).tolist()
    w,h = np.ptp(points,axis=0).tolist()
    px,py,pw,ph = cv2.boundingRect(pixels.astype(np.float32))
    mask = np.zeros((ph,pw),np.uint8)
    cv2.fillConvexPoly(mask,np.int32(pixels-[px,py]),1)
    color = np.median(image[py:py+ph,px:px+pw][mask>0],axis=0).astype(int)
    return dict(id=identifier,x=x,y=y,width=w,height=h,areaUnits=w*h/2,
                polygons=[(points-[x,y]).tolist()],color='#{:02x}{:02x}{:02x}'.format(*color[::-1]),
                name='',description='')


def reconcile_triangular_stands(image,data,frames=None):
    if frames is None:
        frames = find_triangular_stands(image)
    if not frames:
        return data
    hall = data['hall']
    hx,hy,hw,hh = hall['boundsPixels']
    ox,oy = hall['originPixels']
    boxes = source_boxes(data)
    outlined = {entry.get('finalPredictionIndex') for entry in
                data['diagnostics'].get('outlinedBoothAdditions',[])}
    accepted,removed = [],{}
    for frame in frames:
        rect = frame['bounds']
        x,y,w,h = rect
        if x<max(hx,ox) or y<max(hy,oy) or x+w>hx+hw or y+h>hy+hh:
            continue
        if any(_intersection(other['bounds'],rect) for other in accepted):
            continue
        # Replace inset swatches only if the whole frame can be restored.
        conflicts = {}
        for i,box in enumerate(boxes):
            if not _intersection(rect,box):
                continue
            # The closed-frame detector may have kept the entire square as
            # one stand. Only replace a recorded outline with matching edges.
            if i in outlined and np.max(np.abs(np.subtract(box,rect))) <= .06*frame['size']:
                conflicts[i] = dict(reason='undivided_outline',bounds=rect)
            else:
                conflicts[i] = _caption(image,box,frame)
        if all(conflicts.values()):
            accepted.append(frame)
            removed.update(conflicts)
    if not accepted:
        return data
    for i,box in enumerate(boxes):
        if i not in removed and not any(_intersection(box,f['bounds']) for f in frames):
            evidence = _key_sample(image,box,accepted)
            if evidence:
                removed[i] = evidence

    result = deepcopy(data)
    diag = result['diagnostics']
    kept = [i for i in range(len(boxes)) if i not in removed]
    mapping = {old:new for new,old in enumerate(kept)}
    result['booths'] = [result['booths'][i] for i in kept]
    for records in diag.values():
        if isinstance(records,list):
            for entry in records:
                if isinstance(entry,dict):
                    for key in ('finalPredictionIndex','adjustedBoothFinalIndex'):
                        if key in entry:
                            entry[key] = mapping.get(entry[key])
    if 'outlinedBoothAdditions' in diag:
        diag['outlinedBoothsRetained'] = sum(a.get('finalPredictionIndex') is not None
                                            for a in diag['outlinedBoothAdditions'])
    diag['triangleRejections'] = [dict(candidateIndex=i,boothId=data['booths'][i]['id'],**v)
                                  for i,v in sorted(removed.items())]
    diag['triangleFrames'] = deepcopy(accepted)
    used = {b['id'] for b in data['booths']}
    serial = 0
    for frame in diag['triangleFrames']:
        for face in frame['faces']:
            while f'triangle_{serial}' in used:
                serial += 1
            identifier = f'triangle_{serial}'
            used.add(identifier)
            face.update(boothId=identifier,finalPredictionIndex=len(result['booths']))
            result['booths'].append(_booth(image,hall,face,identifier))
    for key,pos,size in [('cols','x','width'),('rows','y','height')]:
        result['hall'][key] = max(hall[key],int(np.ceil(max(b[pos]+b[size] for b in result['booths']))))
    return result
