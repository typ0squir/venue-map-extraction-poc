"""Reject color slices of a continuous page-spanning gradient title band.

Connectivity comes from original chromatic pixels, with no closing or bridging.
Individual framed stands have separate components and are never joined here.
"""
from copy import deepcopy
import cv2
import numpy as np
from .drawing_clutter import source_boxes


def banner_rejections(image,data):
    hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);white=float(np.percentile(hsv[:,:,2],95))
    mask=((hsv[:,:,1]>30)&(hsv[:,:,2]>white*.5)).astype(np.uint8)
    _,labels,stats,_=cv2.connectedComponentsWithStats(mask,8)
    H,W=mask.shape;bands={}
    for label,(x,y,w,h,area) in enumerate(stats[1:],1):
        horizontal=w>=W*.95 and h<=H*.18 and w>=h*8 and (y+h<=H*.2 or y>=H*.8)
        vertical=h>=H*.95 and w<=W*.18 and h>=w*8 and (x+w<=W*.2 or x>=W*.8)
        if not (horizontal or vertical):continue
        component=labels[y:y+h,x:x+w]==label;patch=hsv[y:y+h,x:x+w]
        thickness=float(np.median(component.sum(axis=0 if horizontal else 1)))
        if thickness<min(H,W)*.015:continue
        # Require a smooth gradient through uninterrupted source scan lines.
        # Adjacent solid booth colors, separators and narrow connecting lines
        # must not establish the same evidence as a continuous title band.
        comp=component if horizontal else component.T
        hue=patch[:,:,0].astype(float) if horizontal else patch[:,:,0].T.astype(float)
        rows=np.flatnonzero(comp.mean(1)>=.98)
        if len(rows)<max(3,thickness*.1):continue
        center=float(np.median(hue[comp]));delta=(hue-center+90)%180-90
        profile=np.nanmedian(np.where(comp[rows],delta[rows],np.nan),axis=0)
        if not np.all(np.isfinite(profile)):continue
        spread=float(np.percentile(profile,90)-np.percentile(profile,10))
        jump=float(np.max(np.abs(np.diff(profile))));levels=len(set(profile.round()))
        if spread<30 or jump>5 or levels<24:continue
        # The title must be printed as several enclosed light glyphs. This
        # distinguishes decorated page bands from bare colored edge strokes.
        _,_,holes,_=cv2.connectedComponentsWithStats((~component).astype(np.uint8),8)
        glyphs=[]
        for a,b,c,d,n in holes[1:]:
            if a<=0 or b<=0 or a+c>=w or b+d>=h:continue
            font=d if horizontal else c;length=c if horizontal else d
            if not thickness*.2<=font<=thickness*.9 or not 2<=length<=font*1.5 or n<5:continue
            sub=patch[b:b+d,a:a+c]
            if np.mean((sub[:,:,1]<30)&(sub[:,:,2]>white*.85))<.25:continue
            glyphs.append([int(x+a),int(y+b),int(c),int(d)])
        if len(glyphs)<6:continue
        bands[label]=dict(reason='continuous_gradient_title_band',component_bounds=[int(x),int(y),int(w),int(h)],
            orientation='horizontal' if horizontal else 'vertical',thickness=thickness,hue_spread=spread,
            gradient_levels=levels,max_hue_step=jump,continuous_rows=len(rows),title_glyphs=glyphs)
    if not bands:return {}
    rejected={}
    for i,box in enumerate(source_boxes(data)):
        x,y,w,h=map(round,box);left=max(0,x);top=max(0,y);right=min(W,x+w);bottom=min(H,y+h)
        local=labels[top:bottom,left:right]
        if not local.size:continue
        for label,evidence in bands.items():
            coverage=float(np.mean(local==label))
            if coverage>=.75:rejected[i]=dict(evidence,source_coverage=coverage);break
    return rejected


def filter_page_banners(image,data):
    removed=banner_rejections(image,data)
    if not removed:return data
    result=deepcopy(data);kept=[i for i in range(len(data['booths'])) if i not in removed];mapping={i:j for j,i in enumerate(kept)}
    result['booths']=[result['booths'][i] for i in kept]
    for values in result['diagnostics'].values():
        if isinstance(values,list):
            for a in values:
                if isinstance(a,dict):
                    for key in ['finalPredictionIndex','adjustedBoothFinalIndex']:
                        if key in a:a[key]=mapping.get(a[key])
    result['diagnostics']['pageBannerRejections']=[dict(candidateIndex=i,boothId=data['booths'][i]['id'],**e) for i,e in sorted(removed.items())]
    if 'outlinedBoothAdditions' in result['diagnostics']:
        result['diagnostics']['outlinedBoothsRetained']=sum(a.get('finalPredictionIndex') is not None for a in result['diagnostics']['outlinedBoothAdditions'])
    return result
