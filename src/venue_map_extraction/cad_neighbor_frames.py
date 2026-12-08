"""Complete small CAD faces from existing neighbors and source-supported quads."""
import cv2
import numpy as np

from . import cad_frames as cad, cad_detail_frames as detail, outlined_booths as outline
from . import open_cad_frames as opened
from .drawing_clutter import source_boxes
from .narrow_cad_frames import _center
from .render import booth_mask,rings


def _partitioned(ink,box,font):
    x,y,w,h=box;pad=max(3,round(font*1.6));core=ink[y+pad:y+h-pad,x+2:x+w-2]
    # A thin divider is continuous and isolated from print above/below it.
    def thin_line(values):
        return len(values)>2 and any(values[k].mean()>.97 and max(values[k-1].mean(),values[k+1].mean())<.5
                                    for k in range(1,len(values)-1))
    return thin_line(core) or thin_line(ink[y+2:y+h-2,x+pad:x+w-pad].T)


def _local_cell(box,prior_boxes,font):
    """A small contour retry must fit an independently established square cell."""
    x,y,w,h=box;tolerance=max(1,font*.4)
    for ax,ay,aw,ah in prior_boxes:
        unit=min(aw,ah)
        if abs(w-1-unit)>tolerance or abs(h-1-unit)>tolerance:continue
        if max(ax-x-w,x-ax-aw,ay-y-h,y-ay-ah,0)>font*16:continue
        if all(abs(delta-round(delta/unit)*unit)<=tolerance for delta in [x-ax,y-ay]):return True
    return False


def _snap(hsv,axis,p,start,stop,font):
    options=[]
    for q in range(p-max(1,round(font*.4)),p+max(1,round(font*.4))+1):
        values=hsv[start:stop,q,2] if axis==0 else hsv[q,start:stop,2]
        if values.size:options.append((float(np.mean(255-values)),-abs(q-p),q))
    if not options:return None
    return _center(hsv[:,:,2],axis,max(options)[2],start,stop,255)


def find_neighbor_frames(image,established,prior_boxes,*,observations=None):
    if len(established)<6:return [],[]
    hsv,ink,h,v=cad._source(image);anchors=cad._layout_anchors(established,ink,ink&~(h|v),hsv)
    if len(anchors)<6:return [],[]
    font=float(np.median([f for _,f in anchors]));seeds=[]
    # Old predictions only propose locations; they cannot certify a new face.
    grid_boxes=list(prior_boxes)
    for x,y,w,hh in prior_boxes:
        cell=min(w,hh);count=round(max(w,hh)/cell)
        if cell<font*3 or not 2<=count<=4 or abs(max(w,hh)-count*cell)>max(1,font*.4):continue
        grid_boxes.extend((x+k*cell if w>hh else x,y if w>hh else y+k*cell,cell,cell) for k in range(count))
    for prior in grid_boxes:
        x,y,w,hh=[int(round(z)) for z in prior]
        if not font*3<=min(w,hh)<=max(w,hh)<=font*8:continue
        for xx,yy in [(x-w,y),(x+w,y),(x,y-hh),(x,y+hh)]:
            if min(xx,yy)<font or xx+w+font>=ink.shape[1] or yy+hh+font>=ink.shape[0]:continue
            values=[_snap(hsv,axis,p,start,stop,font) for axis,p,start,stop in
                [(0,xx,yy+2,yy+hh-2),(0,xx+w,yy+2,yy+hh-2),(1,yy,xx+2,xx+w-2),(1,yy+hh,xx+2,xx+w-2)]]
            if any(z is None for z in values):continue
            l,r,t,b=[int(np.floor(z+.5)) for z in values]
            if abs(r-l-w)>max(1,font*.4) or abs(b-t-hh)>max(1,font*.4):continue
            seeds.append(((l,t,r-l+1,b-t+1),'neighbor',list(prior)))
    # Dense company print can imitate an interior divider in the earlier pass.
    # Limit this retry to small source rectangles, not large multi-unit parents.
    for box in sorted(detail._boxes(ink,font)):
        if font*3<=min(box[2:]) and max(box[2:])<=font*6.5 and _local_cell(box,prior_boxes,font):
            seeds.append((box,'small_source_contour',None))
    result=[];seen=set()
    for box,kind,seed in seeds:
        if box in seen:continue
        seen.add(box);x,y,w,hh=box;note=dict(bounds=list(box),proposal=kind,seed=seed)
        def record(reason):
            if observations is not None:observations.append(dict(note,reason=reason))
        ps=opened._edge_profiles(ink,box);scores=[float(p.mean()) for p in ps];note['source_edge_support']=scores
        if min(scores[:2])<.8 or min(scores[2:])<.35:record('source_edges');continue
        if not all(p[:2].any() and p[-2:].any() for p in ps):record('source_corners');continue
        label=detail._printed_row(ink,hsv,box,font)
        if label is None:record('caption_row');continue
        core=hsv[y+2:y+hh-2,x+2:x+w-2]
        if not core.size or np.mean((core[:,:,1]<25)&(core[:,:,2]>240))<.3:record('white_surface');continue
        if detail._long_diagonal(box,ink) or detail._crossed_frame(box,ink):record('diagonal_partition');continue
        if _partitioned(ink,box,font):record('interior_partition');continue
        peers=int(sum(max(ax-x-w,x-ax-aw,ay-y-hh,y-ay-ah,0)<=font*48 for ax,ay,aw,ah in prior_boxes))
        if peers<2:record('old_neighbors');continue
        # Neighbor edges were already centered; contour endpoints retain the
        # source's exclusive right/bottom edge, avoiding a second expansion.
        bounds=(x,y,w-1,hh-1);result.append(outline.Outline(*bounds,peers));note['output_bounds']=list(bounds);record('accepted')
    quads=[];cs,hs=cv2.findContours(ink,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
    if hs is not None:
        for i,c in enumerate(cs):
            if hs[0,i,3]<0:continue
            p=cv2.approxPolyDP(cv2.convexHull(c),max(1,font*.4),True)[:,0]
            if len(p)!=4 or not cv2.isContourConvex(p):continue
            x,y,w,hh=cv2.boundingRect(p)
            if min(w,hh)<font*6 or max(w,hh)>font*50:continue
            area=cv2.contourArea(p)
            if cv2.contourArea(c)<area*.97:continue
            edges=np.roll(p,-1,0)-p;axis=[min(abs(e))<max(2,font*.6) for e in edges]
            if sum(axis)!=3 or not any(min(abs(e))>font*3 for e in edges):continue
            top=sorted(p,key=lambda q:(q[1],q[0]))[:2];left=min(top,key=lambda q:q[0]);right=max(top,key=lambda q:q[0])
            if abs(left[1]-right[1])>max(2,font*.6):continue
            label_box=(int(left[0]),int(left[1]),int(right[0]-left[0]+1),hh)
            if detail._printed_row(ink,hsv,label_box,font) is None:continue
            mask=np.zeros((hh,w),np.uint8);cv2.fillPoly(mask,[p-[x,y]],1);mask=cv2.erode(mask,np.ones((5,5),np.uint8))
            patch=hsv[y:y+hh,x:x+w];inside=mask>0
            if not inside.any() or np.mean((patch[:,:,1][inside]<25)&(patch[:,:,2][inside]>240))<.75:continue
            if sum(max(ax-x-w,x-ax-aw,ay-y-hh,y-ay-ah,0)<=font*48 for ax,ay,aw,ah in prior_boxes)<2:continue
            quads.append(p.astype(float)+.5)
    return result,quads


def append_neighbor_frames(data,image,established):
    notes=[];rs,quads=find_neighbor_frames(image,established,source_boxes(data),observations=notes)
    if not rs and not quads:return data
    keys=['outlinedCandidates','outlinedBoothsAdded','outlinedCandidatesBlocked','outlinedBoothAdditions']
    old={k:data['diagnostics'].get(k) for k in keys};outline.append_outlined_booths(data,rs,image,edge_collisions=True)
    additions=data['diagnostics']['outlinedBoothAdditions'];evidence={tuple(n['output_bounds']):n for n in notes if n['reason']=='accepted'}
    for a in additions:a['sourceEvidence']=evidence[tuple(a.get('originalBoundsPixels',a['boundsPixels']))]
    for k,value in old.items():
        if value is None:data['diagnostics'].pop(k,None)
        else:data['diagnostics'][k]=value
    unit=data['hall']['unitSizePixels'];origin=np.asarray(data['hall']['originPixels']);coverage=np.zeros(image.shape[:2],np.uint8)
    for b in data['booths']:
        polygons=[(np.asarray(p)+[b['x'],b['y']])*unit+origin for p in rings(b)]
        pts=np.concatenate(polygons);lo=np.maximum(0,np.floor(pts.min(0))).astype(int)
        hi=np.minimum([image.shape[1],image.shape[0]],np.ceil(pts.max(0))).astype(int)
        if np.any(hi<=lo):continue
        native=dict(x=0,y=0,polygons=[(p-lo).tolist() for p in polygons])
        coverage[lo[1]:hi[1],lo[0]:hi[0]]|=booth_mask(native,(hi[1]-lo[1],hi[0]-lo[0]),1)
    hx,hy,hw,hh=data['hall']['boundsPixels']
    for points in quads:
        lo=points.min(0);hi=points.max(0)
        if np.any(lo<np.maximum([hx,hy],origin)) or np.any(hi>[hx+hw,hy+hh]):continue
        mask=booth_mask(dict(x=0,y=0,polygons=[points.tolist()]),image.shape,1)
        if np.any(mask&coverage):continue
        index=len(data['booths']);pos=(lo-origin)/unit;size=(hi-lo)/unit;polygon=(points-lo)/unit
        color=np.median(image[mask>0],axis=0).astype(int)
        data['booths'].append(dict(id=f'booth_{index}',x=round(float(pos[0]),6),y=round(float(pos[1]),6),width=round(float(size[0]),6),height=round(float(size[1]),6),
            polygons=[np.round(polygon,6).tolist()],areaUnits=round(float(cv2.contourArea(points.astype(np.float32)))/(unit*unit),6),color='#{:02x}{:02x}{:02x}'.format(*color[::-1]),name='',description=''))
        coverage|=mask;additions.append(dict(candidateIndex=index,polygonPixels=points.tolist(),sourceEvidence='convex_source_trapezoid_with_caption'))
    if additions:data['diagnostics'].update(neighborCadFrameAdditions=additions,neighborCadFrameCandidates=len(rs),trapezoidCandidates=len(quads))
    return data
