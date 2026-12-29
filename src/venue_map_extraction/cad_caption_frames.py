"""Retry numbered CAD faces using complete print and original wall evidence.

Merged glyphs and thin solid leading digits are evaluated as a whole row.
Contour area is only a proposal gate: intact source walls certify the face.
"""
import cv2
import numpy as np

from . import cad_frames as cad
from . import open_cad_frames as opened
from . import outlined_booths as outline


def _caption_row(mask,font):
    _,stats,complete=outline._complete_components(mask)
    glyphs=[s for i in complete if (s:=stats[i])[4]>=2 and
            abs(s[3]-font)<=max(1,font*.2) and s[1]<=max(2,font*.8+.5)]
    if not glyphs:return None
    height=float(np.median([s[3] for s in glyphs]))
    left=min(s[0] for s in glyphs);right=max(s[0]+s[2] for s in glyphs)
    if left>max(2,height*.8+.5) or not height*2<=right-left<=height*6:return None
    # A solid narrow leading '1' locates the row, but cannot certify print.
    if not outline._label_shape(glyphs,mask.shape[1],mask.shape[0]):return None
    return height


def _caption(ink,letters,hsv,box,font,white):
    x,y,w,h=box;value=hsv[y:y+h,x:x+w,2]
    for name,mask in [('whole',ink[y:y+h,x:x+w]),('line_separated',letters[y:y+h,x:x+w])]:
        height=_caption_row(mask,font)
        if height is not None:return height,name
        # Do not turn a cropped / frame-connected component into whole print.
        labels,_,complete=outline._complete_components(mask)
        supported=np.isin(labels,complete)
        strong=(value<white*.8)&supported&mask.astype(bool)
        height=_caption_row(strong.astype(np.uint8),font)
        if height is not None:return height,name+'_contrast'
    return None,None


def _junction_boxes(ink,horizontal,font):
    """Pair actual line junctions; do not require an empty contour interior."""
    length=max(8,round(min(ink.shape)*.004))
    if length%2==0:
        # An even opening kernel shifts an endpoint by one source pixel.
        horizontal=cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((1,length+1),np.uint8))
    short=max(3,round(font*.6))
    vertical=cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((short,1),np.uint8))
    _,_,stats,centers=cv2.connectedComponentsWithStats(horizontal&vertical,8)
    points=[(int(round(cx)),int(round(cy))) for (x,y,w,h,a),(cx,cy) in zip(stats[1:],centers[1:])
            if max(w,h)<=max(3,font*.6)]
    def snapped(values):
        groups=[]
        for v in sorted(set(values)):
            if groups and v-groups[-1][0]<=1:groups[-1].append(v)
            else:groups.append([v])
        return {v:int(round(float(np.median(g)))) for g in groups for v in g}
    sx=snapped(x for x,y in points);sy=snapped(y for x,y in points);rows={};cols={}
    for x,y in points:
        x=sx[x];y=sy[y];rows.setdefault(y,set()).add(x);cols.setdefault(x,set()).add(y)
    result=[]
    for x,ys in cols.items():
        ys=sorted(ys)
        for k,y in enumerate(ys):
            for bottom in ys[k+1:]:
                h=bottom-y+1
                if h<12:continue
                for right in rows[y]&rows[bottom]:
                    w=right-x+1
                    if w<12 or max(w,h)>min(w,h)*16:continue
                    if min(horizontal[y,x:right+1].mean(),horizontal[bottom,x:right+1].mean())<.9:continue
                    # Preserve full interior partitions, while ignoring corner
                    # code rows and short dimension ticks at the perimeter.
                    pad=max(3,round(font*1.6))
                    if h>2*pad and np.any(horizontal[y+pad:bottom-pad+1,x:right+1].mean(1)>.85):continue
                    if w>2*pad and np.any(vertical[y:bottom+1,x+pad:right-pad+1].mean(0)>.85):continue
                    result.append((x,y,w,h))
    return result


def find_caption_frames(image,established, *, observations=None):
    if len(established)<6:return []
    hsv,ink,horizontal,vertical=cad._source(image);letters=ink&~(horizontal|vertical)
    anchors=cad._layout_anchors(established,ink,letters,hsv)
    if len(anchors)<6:return []
    white=float(np.percentile(hsv[:,:,2],95));font=float(np.median([h for _,h in anchors]))
    main=max(8,round(min(ink.shape)*.004))
    lengths=[main]+sorted({max(3,2*int(font*f//2)+1) for f in [1,1.4,1.8] if max(3,2*int(font*f//2)+1)<main})
    gaps=sorted({2*int(font*f//2)+1 for f in [2,4,6,8,12]});candidates={}
    for length in lengths:
        v=vertical if length==main else cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((length,1),np.uint8))
        for gap in gaps:
            repaired=horizontal|cv2.morphologyEx(v,cv2.MORPH_CLOSE,np.ones((gap,1),np.uint8))
            contours,hierarchy=cv2.findContours(repaired,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
            if hierarchy is None:continue
            for i,c in enumerate(contours):
                if hierarchy[0,i,3]<0:continue
                x,y,w,h=box=cv2.boundingRect(c);fraction=cv2.contourArea(c)/(w*h)
                if min(w,h)<12 or max(w,h)>min(w,h)*16 or fraction<.5:continue
                if box not in candidates:candidates[box]=dict(strong=length==main,line_length=length,gap_kernel=gap,contour_fraction=fraction)
    for box in _junction_boxes(ink,horizontal,font):
        if box not in candidates:candidates[box]=dict(strong=False,line_length=0,gap_kernel=0,proposal='source_junctions')
    result=[]
    for box,evidence in sorted(candidates.items(),key=lambda v:(not v[1]['strong'],v[0][2]*v[0][3],v[0])):
        x,y,w,h=box;note=dict(bounds=list(box),**evidence)
        def record(reason):
            note['reason']=reason
            if observations is not None:observations.append(note)
        if min(x,y)<2 or x+w+2>ink.shape[1] or y+h+2>ink.shape[0]:record('image_edge');continue
        profiles=opened._edge_profiles(ink,box);scores=[float(p.mean()) for p in profiles];note['source_edge_support']=scores
        if min(scores[:2])<.9 or min(scores[2:])<.35:record('source_edges');continue
        pad=max(3,round(min(w,h)*.12))
        if not all(min(p[:pad].mean(),p[-pad:].mean())>=.8 for p in profiles):record('source_corners');continue
        height,kind=_caption(ink,letters,hsv,box,font,white)
        if height is None:record('caption_row');continue
        note.update(caption_height=height,caption_evidence=kind)
        runs=[opened._end_runs(p) for p in profiles[2:]];note['vertical_end_runs']=runs
        long_stems=min(v for pair in runs for v in pair)>=max(4,int(np.ceil(height*1.5)))
        # Short terminal strokes can still be real small-booth walls when the
        # opposite wall is continuous. Paired internal ticks have no such side.
        one_full_side=(min(w,h)<=height*6 and max(scores[2:])>=.95 and min(scores[2:])>=.6
                       and min(v for pair in runs for v in pair)>=3)
        if not evidence['strong'] and not (long_stems or one_full_side):record('short_tick_stems');continue
        note['short_side_evidence']='long_stems' if long_stems else 'continuous_opposite_wall' if one_full_side else 'long_line_proposal'
        if not cad._white_face(hsv,box,minimum=.6):record('white_surface');continue
        peers=cad._support(box,height,anchors)
        if not peers:record('old_neighbors');continue
        if outline._diagonal_divider(box,ink):record('diagonal_partition');continue
        bounds=cad._stroke_edges(hsv,box) if min(w,h)<=height*6 else None
        if bounds is None:bounds=(x,y,w-1,h-1)
        note['output_bounds']=list(bounds)
        result.append(outline.Outline(*bounds,peers));record('accepted')
        raw=(x,y,w-1,h-1)
        if bounds!=raw:
            result.append(outline.Outline(*raw,peers))
            if observations is not None:observations.append(dict(note,output_bounds=list(raw),boundary_fallback='unoccupied_source_rectangle'))
    return result


def append_caption_frames(data,image,established):
    notes=[];proposals=find_caption_frames(image,established,observations=notes)
    if not proposals:return data
    accepted={tuple(n['output_bounds']):n for n in notes if n['reason']=='accepted'}
    keys=['outlinedCandidates','outlinedBoothsAdded','outlinedCandidatesBlocked','outlinedBoothAdditions']
    old={k:data['diagnostics'].get(k) for k in keys}
    outline.append_outlined_booths(data,proposals,image,edge_collisions=False)
    additions=data['diagnostics']['outlinedBoothAdditions']
    for a in additions:
        x,y,w,h=a['boundsPixels'];n=accepted[(x,y,w,h)]
        a['sourceEvidence']={k:v for k,v in n.items() if k not in ['bounds','reason']}
    for k,v in old.items():
        if v is None:data['diagnostics'].pop(k,None)
        else:data['diagnostics'][k]=v
    if additions:
        data['diagnostics']['captionFrameCandidates']=len(proposals)
        data['diagnostics']['captionFrameAdditions']=additions
    return data
