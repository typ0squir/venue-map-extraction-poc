"""Render the same occupied geometry used by the web editor."""

import cv2
import numpy as np


def rings(booth):
    if 'polygons' in booth:
        return booth['polygons']
    cells = booth.get('cells')
    if cells is None:
        return [[[0,0],[booth['width'],0],[booth['width'],booth['height']],[0,booth['height']]]]
    return [[[x,y],[x+1,y],[x+1,y+1],[x,y+1]] for x,y in cells]


def booth_mask(booth, shape, unit, origin=(0,0)):
    mask = np.zeros(shape[:2],np.uint8)
    polygons = [(np.asarray(ring)+[booth['x'],booth['y']])*unit+origin
                for ring in rings(booth)]
    # Evaluate pixel centers with a half-open edge convention. Shared edges must
    # not double-count an entire pixel row as cv2.fillPoly's inclusive edges do.
    for polygon in polygons:
        x0=max(0,int(np.floor(polygon[:,0].min()))); x1=min(shape[1],int(np.ceil(polygon[:,0].max())))
        y0=max(0,int(np.floor(polygon[:,1].min()))); y1=min(shape[0],int(np.ceil(polygon[:,1].max())))
        if x0>=x1 or y0>=y1:continue
        ys,xs=np.mgrid[y0:y1,x0:x1]; xs=xs+0.5; ys=ys+0.5
        inside=np.zeros(xs.shape,bool)
        for a,b in zip(polygon,np.roll(polygon,-1,axis=0)):
            if abs(b[1]-a[1]) < 1e-10:continue
            crossing=((a[1]>ys)!=(b[1]>ys)) & (xs < (b[0]-a[0])*(ys-a[1])/(b[1]-a[1])+a[0])
            inside ^= crossing
        if 'polygons' in booth:mask[y0:y1,x0:x1] ^= inside.astype(np.uint8)*255
        else:mask[y0:y1,x0:x1] |= inside.astype(np.uint8)*255
    return mask


def render_map(data):
    unit = float(data['hall']['unitSizePixels'])
    h = int(np.ceil(data['hall']['rows']*unit)); w = int(np.ceil(data['hall']['cols']*unit))
    canvas = np.full((h,w,3),255,np.uint8)
    for booth in data['booths']:
        color = tuple(int(booth['color'][i:i+2],16) for i in (5,3,1))
        canvas[booth_mask(booth,canvas.shape,unit)>0] = color
    return canvas
