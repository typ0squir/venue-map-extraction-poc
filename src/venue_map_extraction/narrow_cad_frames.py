"""Recover small numbered faces beside neutral structural strips.

Short transverse walls and outward captions define each face. A local lattice
fit removes stroke quantization noise; it never changes the hall scale or old
booths. PDF geometry, reference labels and event names are not inputs.
"""
import cv2
import numpy as np

from . import cad_frames as cad
from . import outlined_booths as outline


def _center(value,axis,position,start,stop,white):
    patch=value[start:stop,position-1:position+2] if axis==0 else value[position-1:position+2,start:stop].T
    weights=(white-patch.astype(float)).clip(0)*(patch<white*.6)
    total=weights.sum(1);usable=total>white*.2
    if not usable.any():return None
    return float(position+np.median((weights[usable]*[-1,0,1]).sum(1)/total[usable])+.5)


def _caption(ink,inner,top,side,font,outer=None):
    reach=int(np.ceil(font*6));height=int(np.ceil(font*2.4))
    left=inner-reach if side<0 else inner
    patch=ink[top:top+height,left:left+reach].copy()
    if patch.shape!=(height,reach):return False
    if outer is not None:
        # A narrow face's side wall crosses the printed row. Remove only that
        # observed wall column, then inspect the source's upper caption band.
        column=outer-left
        patch[:,max(0,column-1):min(reach,column+2)]=0
        patch[int(np.ceil(font*1.6)):]=0
    _,stats,complete=outline._complete_components(patch)
    glyphs=[s for i in complete if (s:=stats[i])[4]>=2 and 1<=s[3]<=font*1.4 and s[1]<=font*.7]
    if not glyphs:return False
    lo=min(s[0] for s in glyphs);hi=max(s[0]+s[2] for s in glyphs)
    if not font*1.5<=hi-lo<=font*5.5:return False
    if (side>0 and lo>font+1) or (side<0 and reach-hi>font+1):return False
    return outline._label_shape(glyphs,reach,height)


def _regularize(notes,font):
    """Fit observed row/column positions, requiring a subpixel residual.

    Each core has its own x/y origin; only the repeated small spacing is
    shared. Irregular or incomplete structures cannot authorize new geometry.
    """
    keys=sorted({tuple(n['core']) for n in notes})
    if not keys:return [],None
    unit=float(np.median([n['measured'][2] for n in notes]))
    if not font*1.4<=unit<=font*3:return [],None
    equations=[];values=[]
    for k,core in enumerate(keys):
        group=[n for n in notes if tuple(n['core'])==core]
        for axis in [0,1]:
            positions=sorted(set(p for n in group for p in [n['measured'][axis],n['measured'][axis]+n['measured'][axis+2]]))
            origin=min(positions)
            for pos in positions:
                index=round((pos-origin)/unit);row=[0.]*(len(keys)*2+1);row[k*2+axis]=1;row[-1]=index
                equations.append(row);values.append(pos)
    fit=np.linalg.lstsq(equations,values,rcond=None)[0]
    residual=float(max(abs(np.asarray(equations)@fit-values)))
    if abs(fit[-1]-unit)>unit*.08 or residual>max(.8,font*.16):return [],dict(reason='irregular_spacing',residual=residual)
    result=[]
    for n in notes:
        k=keys.index(tuple(n['core']));coords=[]
        for axis in [0,1]:
            for pos in [n['measured'][axis],n['measured'][axis]+n['measured'][axis+2]]:
                index=round((pos-fit[k*2+axis])/fit[-1]);coords.append(int(np.floor(fit[k*2+axis]+index*fit[-1]+.5)))
        left,right,top,bottom=coords
        if min(right-left,bottom-top)<=0:return [],dict(reason='empty_fit')
        result.append(dict(n,bounds=[left,top,right-left,bottom-top]))
    return result,dict(spacing=float(fit[-1]),residual=residual,cores=len(keys))


def _long_diagonal(box,ink):
    """On a skinny face, lettering can cross its width but not its height."""
    x,y,w,h=box
    lines=cv2.HoughLinesP(ink[y+1:y+h-1,x+1:x+w-1],1,np.pi/180,
        threshold=max(8,round(h*.2)),minLineLength=h*.75,maxLineGap=1)
    return lines is not None and any(abs(y1-y2)>h*.75 and abs(x1-x2)>w*.25
        for x1,y1,x2,y2 in lines[:,0])


def find_narrow_cad_frames(image,established, *, observations=None):
    if len(established)<6:return []
    hsv,ink,horizontal,vertical=cad._source(image)
    anchors=cad._layout_anchors(established,ink,ink&~(horizontal|vertical),hsv)
    if len(anchors)<6:return []
    font=float(np.median([h for _,h in anchors]));value=hsv[:,:,2];white=float(np.percentile(value,95))
    gray=((hsv[:,:,1]<25)&(value>white*.4)&(value<white*.86)).astype(np.uint8)
    _,_,stats,_=cv2.connectedComponentsWithStats(gray,8)
    cores=[tuple(int(v) for v in s[:4]) for s in stats[1:]
           if font*1.2<=s[2]<=font*8 and s[3]>=font*5 and s[4]/(s[2]*s[3])>.85]
    dark=value<white*.6;letters=ink&~(horizontal|vertical)
    strong=((value<white*.7)&(hsv[:,:,1]<25)).astype(np.uint8)
    notes=[];reach=int(np.ceil(font*3.6));margin=int(np.ceil(font*3))
    for gx,gy,gw,gh in cores:
        if min(gx-reach,gy-margin)<2 or gx+gw+reach+2>=value.shape[1] or gy+gh+margin+2>=value.shape[0]:continue
        group=[]
        for side in [-1,1]:
            inner=gx-1 if side<0 else gx+gw;rows=[]
            for y in range(gy-margin,gy+gh+margin):
                vals=dark[y,inner-reach:inner+1][::-1] if side<0 else dark[y,inner:inner+reach+1]
                absent=np.flatnonzero(~vals[1:]);length=int(absent[0]+1) if len(absent) else len(vals)
                if font*1.4<=length<=font*2.6:rows.append((y,inner+side*(length-1)))
            bands=[]
            for y,x in rows:
                if bands and y-bands[-1][-1][0]<=1:bands[-1].append((y,x))
                else:bands.append([(y,x)])
            junctions=[(int(round(np.mean([v[0] for v in b]))),int(round(np.median([v[1] for v in b])))) for b in bands]
            if not junctions:continue
            outer=int(round(float(np.median([x for y,x in junctions]))))
            # Company strokes ending short of the repeated outer wall cannot
            # split a tall face into two shorter proposals.
            junctions=[(y,x) for y,x in junctions if abs(x-outer)<=max(1,font*.2)]
            for (y,x),(bottom,bx) in zip(junctions,junctions[1:]):
                if abs(x-bx)>max(1,font*.2) or not font*3<=bottom-y<=font*10:continue
                outer=int(round((x+bx)/2));lo,hi=sorted((outer,inner));w=hi-lo+1;h=bottom-y+1
                note=dict(raw_bounds=[lo,y,w,h],core=[gx,gy,gw,gh],side=side,font_height=font)
                def record(reason):
                    if observations is not None:observations.append(dict(note,reason=reason))
                if max(0,min(bottom,gy+gh)-max(y,gy))<h*.4:record('core_contact');continue
                edge=dark[y:bottom+1,outer-1:outer+2].any(1);note['outer_support']=float(edge.mean())
                if edge.mean()<.25:record('outer_wall');continue
                if not any(_caption(mask,inner,y,side,font,outer) for mask in [ink,letters,strong]):record('outward_caption');continue
                patch=hsv[y+2:bottom-1,lo+2:hi-1]
                # Printed company names occupy much of a ten-pixel face. Its
                # upper intensity quartile must still be white and neutral.
                if not patch.size or np.mean((patch[:,:,1]<25)&(patch[:,:,2]>white*.94))<.25:record('white_face');continue
                peers=sum(abs(f-font)<=max(1,font*.2) and max(ax-lo-w,lo-ax-aw,ay-y-h,y-ay-ah,0)<=font*32
                          for (ax,ay,aw,ah),f in anchors)
                # Two existing neighbors certify the lettering convention;
                # three independently bounded faces certify the core group.
                if peers<2:record('old_neighbors');continue
                if _long_diagonal((lo,y,w,h),ink):record('diagonal_partition');continue
                left=_center(value,0,lo,y+2,bottom-1,white);right=_center(value,0,hi,y+2,bottom-1,white)
                top=_center(value,1,y,lo+2,hi-1,white);end=_center(value,1,bottom,lo+2,hi-1,white)
                if any(v is None for v in [left,right,top,end]):record('source_strokes');continue
                note.update(measured=[left,top,right-left,end-top],peers=peers);group.append(note)
        if len(group)>=3:notes.extend(group)
        elif observations is not None:observations.extend(dict(n,reason='core_group') for n in group)
    fitted,fit=_regularize(notes,font)
    if not fitted:
        if observations is not None:observations.extend(dict(n,reason='irregular_spacing',fit=fit) for n in notes)
        return []
    if observations is not None:observations.extend(dict(n,reason='accepted',fit=fit) for n in fitted)
    return [outline.Outline(*n['bounds'],n['peers']) for n in fitted]


def append_narrow_cad_frames(data,image,established):
    notes=[];proposals=find_narrow_cad_frames(image,established,observations=notes)
    if not proposals:return data
    evidence={tuple(n['bounds']):n for n in notes if n['reason']=='accepted'}
    keys=['outlinedCandidates','outlinedBoothsAdded','outlinedCandidatesBlocked','outlinedBoothAdditions']
    previous={k:data['diagnostics'].get(k) for k in keys}
    outline.append_outlined_booths(data,proposals,image,edge_collisions=False)
    additions=data['diagnostics']['outlinedBoothAdditions']
    for a in additions:a['sourceEvidence']={k:v for k,v in evidence[tuple(a['boundsPixels'])].items() if k not in ['reason','bounds','peers']}
    for k,v in previous.items():
        if v is None:data['diagnostics'].pop(k,None)
        else:data['diagnostics'][k]=v
    if additions:data['diagnostics'].update(narrowCadFrameCandidates=len(proposals),narrowCadFrameAdditions=additions)
    return data
