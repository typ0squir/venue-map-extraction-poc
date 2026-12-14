"""Conservative document-layout evidence for text and exhibitor directories.

No OCR, map identifiers, annotations, or fixed page coordinates are used.
Removal is a final selection step; surviving booth geometry is unchanged.
"""
from dataclasses import dataclass

import cv2
import numpy as np


@dataclass
class Character:
    x: int
    y: int
    w: int
    h: int
    irregular: bool


def _characters(mask, *, words=False):
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    chars=[]
    maximum=max(mask.shape)*.055
    for index,(x,y,w,h,area) in enumerate(stats[1:],1):
        if not (3<=h<=maximum and 1<=w<=h*(20 if words else 2) and area>=5 and area>=w*h*.12):
            continue
        patch=(labels[y:y+h,x:x+w]==index).astype(np.uint8)
        contours,_=cv2.findContours(patch,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
        outer=np.zeros_like(patch);cv2.drawContours(outer,contours,-1,1,cv2.FILLED)
        irregular=bool(np.mean(outer)<.88)
        chars.append(Character(int(x),int(y),int(w),int(h),irregular))
    return sorted(chars,key=lambda c:c.x)


def _lines(chars, *, words=False):
    # _characters returns x-sorted components. Search only the original
    # horizontal interval, then test its candidates in the same index order.
    # Keeping union order also preserves group and diagnostic ordering.
    xs=np.asarray([c.x for c in chars],dtype=np.int64)
    ys=np.asarray([c.y for c in chars],dtype=np.int64)
    heights=np.asarray([c.h for c in chars],dtype=np.int64)
    parent=list(range(len(chars)))
    def find(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]];i=parent[i]
        return i
    for i,a in enumerate(chars):
        start=max(i+1,int(np.searchsorted(xs,a.x+a.w-1,side='left')))
        stop=int(np.searchsorted(xs,a.x+a.w+a.h*1.8,side='right'))
        height=np.maximum(a.h,heights[start:stop])
        compatible=(np.minimum(a.h,heights[start:stop])>=height*.5)&(
            np.abs(a.y+a.h/2-ys[start:stop]-heights[start:stop]/2)<=height*.28)
        for offset in np.flatnonzero(compatible):
            j=start+int(offset)
            parent[find(j)]=find(i)
    groups={}
    for i,c in enumerate(chars):groups.setdefault(find(i),[]).append(c)
    lines=[]
    for group in groups.values():
        letters=sum(max(1,min(12,c.w/(c.h*.6))) for c in group) if words else len(group)
        if letters<3:continue
        x=min(c.x for c in group);y=min(c.y for c in group)
        right=max(c.x+c.w for c in group);bottom=max(c.y+c.h for c in group)
        lines.append(dict(x=x,y=y,w=right-x,h=bottom-y,chars=group,letters=letters,
                          font=float(np.median([c.h for c in group]))))
    return lines


def _intersection(a,b):
    x,y,w,h=a;xx,yy,ww,hh=b
    return max(0,min(x+w,xx+ww)-max(x,xx))*max(0,min(y+h,yy+hh)-max(y,yy))


def document_rejections(image, boxes):
    """Return {candidate index: evidence kind} for strong document-only cases."""
    hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV)
    white=float(np.percentile(hsv[:,:,2],95))
    ink=((hsv[:,:,1]>28)&(hsv[:,:,2]>white*.5))|(hsv[:,:,2]<white*.65)
    lines=_lines(_characters(ink.astype(np.uint8)))
    rejected={}
    blank=(hsv[:,:,1]<=22)&(hsv[:,:,2]>=white*.85)
    colored=(hsv[:,:,1]>28)&(hsv[:,:,2]>white*.5)
    protected=set()
    for index,(x,y,w,h) in enumerate(boxes):
        left=max(0,int(np.floor(x)));top=max(0,int(np.floor(y)))
        right=min(image.shape[1],int(np.ceil(x+w)));bottom=min(image.shape[0],int(np.ceil(y+h)))
        patch=colored[top:bottom,left:right]
        if not patch.size or w<h*.4:continue
        band=max(1,round(min(patch.shape)*.12))
        corners=min(float(p.mean()) for p in (patch[:band,:band],patch[:band,-band:],patch[-band:,:band],patch[-band:,-band:]))
        # Compression and printed labels can connect a booth to the text row.
        # Preserve its solid rectangular fill even when the raw component's
        # outer contour is no longer perfectly rectangular.
        if corners>=.25 and np.mean(patch)>=.65:protected.add(index)
    # A text line must contain several non-rectangular characters. Rectangular
    # stands and long/large outlines do not become glyphs merely by alignment.
    for line in lines:
        chars=line['chars'];font=line['font']
        if len(chars)<4 or sum(c.irregular for c in chars)<len(chars)*.6:continue
        x,y,w,h=(line[k] for k in ('x','y','w','h'))
        if np.mean(blank[y:y+h,x:x+w])<.25:continue
        for index,box in enumerate(boxes):
            if index in protected:continue
            x,y,w,h=box
            if h<font*.5 or h>font*1.5 or w>font*2:continue
            for c in chars:
                if not c.irregular and c.w>c.h*.4:continue
                if _intersection(box,(c.x,c.y,c.w,c.h))>=w*h*.75:
                    rejected[index]='text_line';break
    # Dark lettering over a light background supplies the rows of a directory.
    # Colored booth fills are excluded from this separate text-row detector.
    dark=((hsv[:,:,2]<white*.65)&((hsv[:,:,1]<80)|(hsv[:,:,2]<white*.25))).astype(np.uint8)
    light=(hsv[:,:,2]>=white*.65)&(hsv[:,:,1]<65)
    rows=[]
    for line in _lines(_characters(dark,words=True),words=True):
        x,y,w,h=(line[k] for k in ('x','y','w','h'))
        if line['letters']<4 or w<line['font']*2.5:continue
        background=dark[y:y+h,x:x+w]==0
        if np.mean(background)<.25 or np.mean(light[y:y+h,x:x+w][background])<.9:continue
        rows.append(line)
    rows.sort(key=lambda r:r['y'])
    # Build aligned consecutive column runs, never infer a whole page ROI.
    runs=[]
    for row in rows:
        compatible=[]
        for run in runs:
            last=run[-1];font=max(last['font'],row['font'])
            gap=row['y']-last['y']-last['h']
            if (min(last['font'],row['font'])>=font*.65 and
                    abs(row['x']-last['x'])<=font*.7 and -.1*font<=gap<=font*1.8):
                compatible.append(run)
        if compatible:
            min(compatible,key=lambda r:abs(r[-1]['x']-row['x'])).append(row)
        else:runs.append([row])
    for run in runs:
        if len(run)<5:continue
        font=float(np.median([r['font'] for r in run]));pitch=float(np.median(np.diff([r['y'] for r in run])))
        if np.max(np.abs(np.diff([r['y'] for r in run])-pitch))>pitch*.4:continue
        left=float(np.median([r['x'] for r in run]));top=run[0]['y'];bottom=run[-1]['y']+run[-1]['h']
        right=max(r['x']+r['w'] for r in run)
        for index,(x,y,w,h) in enumerate(boxes):
            # Repeated small colored keys (or a continuous key column) beside
            # the printed rows, with whitespace between key and label.
            beside=abs(x+w-left)<=font*1.5 and w<=font*4.5
            row_hits=sum(y<=r['y']+r['h']/2<=y+h for r in run)
            key=beside and y>=top-pitch and y+h<=bottom+pitch and row_hits>=1
            # A colored heading immediately above the same text column.
            header=(0<=top-y-h<=pitch*1.5 and h<=pitch*2 and
                    x<=left and x+w>=left+font and x+w<=right+font*5)
            # A thin border connected to a key column can enclose the entire
            # directory. Require a long text run and mostly light interior.
            enclosure=(len(run)>=12 and row_hits>=12 and x<=left and x+w>=right and
                       y<=top and y+h>=bottom and h>=w and
                       np.mean(light[max(0,int(y)):min(image.shape[0],int(y+h)),max(0,int(x)):min(image.shape[1],int(x+w))])>=.65)
            if key or header or enclosure:rejected[index]='directory_column'
    return rejected
