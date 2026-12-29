"""Recover labeled, adjacent oblique booth frames as actual quadrilaterals."""
from dataclasses import dataclass

import cv2
import numpy as np

from . import outlined_booths as base
from .render import booth_mask,rings


@dataclass
class OrientedFrame:
    points: np.ndarray
    center: np.ndarray
    size: np.ndarray
    angle: float
    color: np.ndarray


def find_oriented_frames(image):
    hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);white=float(np.percentile(hsv[:,:,2],95))
    ink=((hsv[:,:,2]<white*.94)|(hsv[:,:,1]>30)).astype(np.uint8)
    contours,hierarchy=cv2.findContours(ink,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
    if hierarchy is None:return []
    candidates=[]
    for i,c in enumerate(contours):
        if hierarchy[0,i,3]<0:continue
        rect=cv2.minAreaRect(c);center,size,angle=rect
        if min(size)<max(12,min(ink.shape)*.004) or max(size)>min(size)*4:continue
        oblique=abs((angle+45)%90-45)
        if oblique<8 or cv2.contourArea(c)<np.prod(size)*.9:continue
        points=cv2.boxPoints(rect);w,h=map(lambda n:max(3,round(n)),size)
        # boxPoints order follows the second axis first; use its own edge lengths.
        w=round(float(np.linalg.norm(points[1]-points[0])));h=round(float(np.linalg.norm(points[2]-points[1])))
        transform=cv2.getPerspectiveTransform(points,np.float32([[0,0],[w,0],[w,h],[0,h]]))
        patch=cv2.warpPerspective(image,transform,(w+1,h+1),borderValue=(255,255,255))
        ph=cv2.cvtColor(patch,cv2.COLOR_BGR2HSV);pi=((ph[:,:,2]<white*.94)|(ph[:,:,1]>30)).astype(np.uint8)
        band=2;core=pi[band:-band,band:-band]
        if not core.size or not .015<=core.mean()<=.35:continue
        label=any(base._source_label(np.rot90(pi,k)[1:-1,1:-1],np.rot90(ph,k)[1:-1,1:-1],white,
            w if k==0 else h,h if k==0 else w) for k in [0,1])
        if not label:continue
        color=np.median(np.concatenate([ph[:2].reshape(-1,3),ph[-2:].reshape(-1,3),ph[:,:2].reshape(-1,3),ph[:,-2:].reshape(-1,3)]),axis=0)
        # Subpixel inset assigns shared source strokes to neither adjacent face.
        points=cv2.boxPoints((center,(size[0]-.6,size[1]-.6),angle))
        candidates.append(OrientedFrame(points,np.asarray(center),np.asarray(size),angle,color))
    graph={i:set() for i in range(len(candidates))}
    for i,a in enumerate(candidates):
        rad=np.deg2rad(a.angle);axes=np.array([[np.cos(rad),np.sin(rad)],[-np.sin(rad),np.cos(rad)]])
        unit=min(a.size)
        for j,b in enumerate(candidates[:i]):
            if abs((a.angle-b.angle+45)%90-45)>3 or abs(min(b.size)-unit)>unit*.12:continue
            hue=abs(a.color[0]-b.color[0])
            if (a.color[1]>30)!=(b.color[1]>30) or (a.color[1]>30 and min(hue,180-hue)>12):continue
            delta=np.abs(axes@(a.center-b.center));span=(a.size+b.size)/2
            if not any(abs(delta[k]-span[k])<unit*.25 and delta[1-k]<unit*.2 for k in [0,1]):continue
            graph[i].add(j);graph[j].add(i)
    accepted=[];unseen=set(graph)
    while unseen:
        start=unseen.pop();seen={start};todo=[start]
        while todo:
            for j in graph[todo.pop()]:
                if j in unseen:unseen.remove(j);seen.add(j);todo.append(j)
        if len(seen)>=4:accepted.extend(candidates[i] for i in sorted(seen))
    return sorted(accepted,key=lambda a:(a.center[1],a.center[0]))


def append_oriented_frames(data,image):
    frames=find_oriented_frames(image)
    if not frames:return data
    unit=data['hall']['unitSizePixels'];origin=np.asarray(data['hall']['originPixels'])
    coverage=np.zeros(image.shape[:2],np.uint8)
    for b in data['booths']:
        polygons=[(np.asarray(p)+[b['x'],b['y']])*unit+origin for p in rings(b)]
        pts=np.concatenate(polygons);lo=np.maximum(0,np.floor(pts.min(0))).astype(int);hi=np.minimum([image.shape[1],image.shape[0]],np.ceil(pts.max(0))).astype(int)
        if np.any(hi<=lo):continue
        native=dict(x=0,y=0,polygons=[(p-lo).tolist() for p in polygons])
        coverage[lo[1]:hi[1],lo[0]:hi[0]]|=booth_mask(native,(hi[1]-lo[1],hi[0]-lo[0]),1)
    hx,hy,hw,hh=data['hall']['boundsPixels'];added=[]
    for f in frames:
        pts=f.points.astype(float);lo=pts.min(0);hi=pts.max(0)
        if np.any(lo<np.maximum([hx,hy],origin)) or np.any(hi>[hx+hw,hy+hh]):continue
        mask=booth_mask(dict(x=0,y=0,polygons=[pts.tolist()]),image.shape,1)
        if np.any((mask>0)&(coverage>0)):continue
        size=(hi-lo)/unit;position=(lo-origin)/unit;polygon=(pts-lo)/unit
        color=np.median(image[mask>0],axis=0).astype(int);index=len(data['booths'])
        data['booths'].append(dict(id=f'booth_{index}',x=round(float(position[0]),6),y=round(float(position[1]),6),width=round(float(size[0]),6),height=round(float(size[1]),6),
            polygons=[np.round(polygon,6).tolist()],areaUnits=round(float(cv2.contourArea(pts.astype(np.float32)))/(unit*unit),6),
            color='#{:02x}{:02x}{:02x}'.format(*color[::-1]),name='',description=''))
        coverage|=mask;added.append(dict(candidateIndex=index,polygonPixels=pts.tolist(),angleDegrees=float(f.angle)))
    data['diagnostics']['orientedFrameCandidates']=len(frames);data['diagnostics']['orientedFrameAdditions']=added
    return data
