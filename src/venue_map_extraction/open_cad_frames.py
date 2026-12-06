"""Recover caption-interrupted CAD walls after the established extraction.

Collinear bridging proposes rectangles; unchanged source edges, corner print
and old neighbors decide whether they are usable. New faces never set the
scale, certify other faces, or replace existing occupancy.
"""
import cv2
import numpy as np

from . import cad_frames as cad
from . import outlined_booths as outline


def _box_iou(a,b):
    x,y,w,h=a;xx,yy,ww,hh=b
    common=max(0,min(x+w,xx+ww)-max(x,xx))*max(0,min(y+h,yy+hh)-max(y,yy))
    return common/max(1,w*h+ww*hh-common)


def _edge_profiles(ink,box):
    x,y,w,h=box
    return [ink[y-1:y+2,x:x+w].any(0),ink[y+h-2:y+h+1,x:x+w].any(0),
            ink[y:y+h,x-1:x+2].any(1),ink[y:y+h,x+w-2:x+w+1].any(1)]


def _end_runs(profile):
    absent=np.flatnonzero(~profile)
    if not len(absent):return len(profile),len(profile)
    return int(absent[0]),len(profile)-int(absent[-1])-1


def find_open_cad_frames(image,established, *, observations=None):
    """Require original corners and source walls, not just a closed repair mask."""
    if len(established)<6:return []
    hsv,ink,horizontal,vertical=cad._source(image);letters=ink&~(horizontal|vertical)
    anchors=cad._layout_anchors(established,ink,letters,hsv)
    if len(anchors)<6:return []
    font=float(np.median([height for _,height in anchors]))
    main_length=max(8,round(min(ink.shape)*.004))
    short_lengths=sorted({max(3,2*int(font*factor//2)+1) for factor in [1,1.4,1.8]})
    lengths=[main_length]+[n for n in short_lengths if n<main_length]
    gaps=sorted({2*int(font*factor//2)+1 for factor in [2,4,6,8]})
    contours,hierarchy=cv2.findContours(horizontal|vertical,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
    closed=[] if hierarchy is None else [cv2.boundingRect(c) for i,c in enumerate(contours) if hierarchy[0,i,3]>=0]
    candidates={}
    # Preserve the already supported top/bottom walls. Horizontal closing can
    # join company lettering into a new internal divider. Only collinear side
    # gaps are bridged; odd kernels do not shift the native lines.
    for length in lengths:
        v=vertical if length==main_length else cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((length,1),np.uint8))
        for gap in gaps:
            repaired=horizontal|cv2.morphologyEx(v,cv2.MORPH_CLOSE,np.ones((gap,1),np.uint8))
            contours,hierarchy=cv2.findContours(repaired,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
            if hierarchy is None:continue
            for i,c in enumerate(contours):
                if hierarchy[0,i,3]<0:continue
                x,y,w,h=box=cv2.boundingRect(c)
                if min(w,h)<12 or max(w,h)>min(w,h)*16 or cv2.contourArea(c)<w*h*.85:continue
                if box not in candidates:candidates[box]=dict(strong=length==main_length,line_length=length,gap_kernel=gap)
    result=[]
    # Prefer boundaries supported by long original strokes. A shorter retry
    # cannot consume half of a large frame at its interior dimension ticks.
    for box,evidence in sorted(candidates.items(),key=lambda v:(not v[1]['strong'],v[0][2]*v[0][3],v[0])):
        x,y,w,h=box;note=dict(bounds=list(box),**evidence)
        def reject(reason):
            note['reason']=reason
            if observations is not None:observations.append(note)
        if min(x,y)<2 or x+w+2>ink.shape[1] or y+h+2>ink.shape[0]:reject('image_edge');continue
        if any(_box_iou(box,b)>.9 for b in closed):reject('already_closed');continue
        profiles=_edge_profiles(ink,box);scores=[float(p.mean()) for p in profiles]
        note['source_edge_support']=scores
        if min(scores[:2])<.9 or min(scores[2:])<.35:reject('source_edges');continue
        pad=max(3,round(min(w,h)*.12))
        if not all(min(p[:pad].mean(),p[-pad:].mean())>=.8 for p in profiles):reject('source_corners');continue
        height=cad._corner_caption(ink,box)
        if height is None:height=cad._corner_caption(letters,box)
        if height is None:reject('corner_caption');continue
        note['caption_height']=height;runs=[_end_runs(p) for p in profiles[2:]]
        note['vertical_end_runs']=runs
        if not evidence['strong'] and min(v for pair in runs for v in pair)<max(4,int(np.ceil(height*1.5))):reject('short_tick_stems');continue
        if not cad._white_face(hsv,box,minimum=.6):reject('white_surface');continue
        peers=cad._support(box,height,anchors)
        if not peers:reject('old_neighbors');continue
        if outline._diagonal_divider(box,ink):reject('diagonal_partition');continue
        result.append(outline.Outline(x,y,w-1,h-1,peers))
        note['peers']=peers;reject('accepted')
    return result


def append_open_cad_frames(data,image,established):
    observations=[];proposals=find_open_cad_frames(image,established,observations=observations)
    if not proposals:return data
    accepted={tuple(n['bounds']):n for n in observations if n['reason']=='accepted'}
    keys=['outlinedCandidates','outlinedBoothsAdded','outlinedCandidatesBlocked','outlinedBoothAdditions']
    previous={k:data['diagnostics'].get(k) for k in keys}
    outline.append_outlined_booths(data,proposals,image,edge_collisions=False)
    additions=data['diagnostics']['outlinedBoothAdditions']
    for a in additions:
        x,y,w,h=a['boundsPixels'];note=accepted[(x,y,w+1,h+1)]
        a['sourceEvidence']={k:v for k,v in note.items() if k not in ['bounds','reason','peers']}
    for k,v in previous.items():
        if v is None:data['diagnostics'].pop(k,None)
        else:data['diagnostics'][k]=v
    data['diagnostics']['openCadFrameCandidates']=len(proposals)
    data['diagnostics']['openCadFrameAdditions']=additions
    return data
