"""Repeated, labeled light booth interiors enclosed by orthogonal source lines."""
from dataclasses import dataclass,replace

import cv2
import numpy as np

from .render import booth_mask,rings


@dataclass(frozen=True)
class Outline:
    x: int
    y: int
    w: int
    h: int
    peers: int
    contrast_label: bool = False
    adaptive_label: bool = False
    mixed_layout: bool = False
    inset_frame: bool = False
    local_background: bool = False
    modular_layout: bool = False
    leading_inset: bool = False
    linked_layout: bool = False
    detail_recovery: bool = False


def _label_shape(complete,w,h):
    glyphs=[s for s in complete if 2<=s[3]<=h*.5 and s[2]<=w*.5 and
            s[4]>=2 and s[4]<s[2]*s[3]*.9]
    connected=any(ww>=hh*1.5 and 3<=hh<=h*.5 and ww<w and
                  6<=area<ww*hh*.8 for _,_,ww,hh,area in complete)
    return len(glyphs)>=2 or connected


def _complete_components(mask):
    _,labels,stats,_=cv2.connectedComponentsWithStats(mask,connectivity=8)
    complete=[i for i,s in enumerate(stats) if i and s[0]>0 and s[1]>0 and
              s[0]+s[2]<mask.shape[1] and s[1]+s[3]<mask.shape[0]]
    return labels,stats,complete


def _contrast_label(core,hsv_core,white,w,h, *, adaptive=False):
    """Recheck blurred lettering without making clipped components complete.

    Pale antialiasing can join a short booth code into a dense solid-looking
    component. Strong ink may expose its strokes and counters again. Restrict
    the retry to components already wholly inside the original frame; lowering
    ink sensitivity must not disconnect a clipped caption from the frame.
    """
    labels,stats,complete=_complete_components(core)
    eligible=[i for i in complete if 3<=stats[i,3]<=h*.5 and stats[i,2]<w and stats[i,4]>=6]
    if not eligible:return False
    supported=np.isin(labels,eligible)
    if adaptive:
        # Estimate a stroke/core threshold from the already complete lettering.
        # A fixed high saturation discards muted teal or gold print entirely.
        strength=np.maximum(np.clip(white-hsv_core[:,:,2].astype(float),0,255),hsv_core[:,:,1]).astype(np.uint8)
        threshold,_=cv2.threshold(strength[supported],0,255,cv2.THRESH_BINARY|cv2.THRESH_OTSU)
        strong=(strength>threshold)&supported
    else:strong=((hsv_core[:,:,2]<white*.65)|(hsv_core[:,:,1]>128))&supported
    _,strong_stats,indices=_complete_components(strong.astype(np.uint8))
    return _label_shape([strong_stats[i] for i in indices],w,h)


def _mixed_support(box,anchors,hsv):
    """Require nearby established faces on the same modular colored layout."""
    x,y,w,h=box;support=[]
    def frame_color(b):
        xx,yy,ww,hh=b
        samples=np.concatenate([hsv[yy,xx:xx+ww],hsv[yy+hh-1,xx:xx+ww],
                                hsv[yy:yy+hh,xx],hsv[yy:yy+hh,xx+ww-1]])
        return np.median(samples,axis=0)
    color=frame_color(box)
    for other in anchors:
        bx,by,bw,bh=other;uw=bw-1;uh=bh-1;tol=max(1.5,min(uw,uh)*.08)
        if not (1<=round((w-1)/uw)<=8 and 1<=round((h-1)/uh)<=8):continue
        if abs((w-1)-round((w-1)/uw)*uw)>tol or abs((h-1)-round((h-1)/uh)*uh)>tol:continue
        if max(bx-x-w,x-bx-bw,0)>uw*4 or max(by-y-h,y-by-bh,0)>uh*4:continue
        aligned_x=min(abs(a-b) for a in [x,x+w-1] for b in [bx,bx+bw-1])<=tol
        aligned_y=min(abs(a-b) for a in [y,y+h-1] for b in [by,by+bh-1])<=tol
        if not (aligned_x or aligned_y):continue
        other_color=frame_color(other);hue=abs(color[0]-other_color[0]);hue=min(hue,180-hue)
        if (color[1]>30)!=(other_color[1]>30) or (color[1]>30 and hue>12):continue
        support.append((aligned_x,aligned_y))
    return len(support) if len(support)>=3 and any(a for a,b in support) and any(b for a,b in support) else 0


def _thin_frame_inset(box,ink):
    """Use the open interior of a crisp one-pixel frame, symmetrically.

    A contour includes the left/top stroke while its exclusive end omits the
    right/bottom stroke. Exclude all four strokes only with strong evidence of
    a one-pixel border and a bounded area change; do not erode blurry frames.
    """
    x,y,w,h=box
    if x<1 or y<1 or x+w>=ink.shape[1] or y+h>=ink.shape[0]:return False
    if (w-2)*(h-2)<(w-1)*(h-1)*.9:return False
    trim=max(2,round(min(w,h)*.2))
    bands=[ink[y-1:y+2,x+trim:x+w-trim],ink[y+h-2:y+h+1,x+trim:x+w-trim],
           ink[y+trim:y+h-trim,x-1:x+2].T,ink[y+trim:y+h-trim,x+w-2:x+w+1].T]
    return all(np.mean((b[1]>0)&(b[0]==0)&(b[2]==0))>=.85 for b in bands)


def _modular_support(box,anchors,hsv):
    """Use the short side of rectangular neighbors as a common cell size.

    Raster rounding accumulates when a booth spans several cells. Require
    three established, similarly colored neighbors with aligned edges, but
    allow their long sides and the candidate to span different cell counts.
    New candidates never serve as anchors for another candidate.
    """
    x,y,w,h=box;support=0
    def color(b):
        xx,yy,ww,hh=b
        return np.median(np.concatenate([hsv[yy,xx:xx+ww],hsv[yy+hh-1,xx:xx+ww],
            hsv[yy:yy+hh,xx],hsv[yy:yy+hh,xx+ww-1]]),axis=0)
    target=color(box)
    for other in anchors:
        bx,by,bw,bh=other;unit=min(bw-1,bh-1);tol=max(1.5,unit*.08)
        counts=[round(d/unit) for d in (w-1,h-1,bw-1,bh-1)]
        if any(n<1 or n>8 for n in counts):continue
        if any(abs(d-n*unit)>tol*n for d,n in zip((w-1,h-1,bw-1,bh-1),counts)):continue
        if max(bx-x-w,x-bx-bw,0)>unit*4 or max(by-y-h,y-by-bh,0)>unit*4:continue
        if min(abs(a-b) for a in [x,x+w-1] for b in [bx,bx+bw-1])>tol and min(
            abs(a-b) for a in [y,y+h-1] for b in [by,by+bh-1])>tol:continue
        reference=color(other);hue=abs(target[0]-reference[0]);hue=min(hue,180-hue)
        if (target[1]>30)!=(reference[1]>30) or (target[1]>30 and hue>12):continue
        support+=1
    return support if support>=3 else 0


def _linked_support(raw,eligible,selected,hsv, *, facing_edges=False):
    """Validate a whole mixed-size layout against established cell sizes.

    Every face must already pass frame and label checks. A connected component
    needs three established anchors, one common module, aligned edges and short
    gaps. Membership is computed together, not by promoting proposals in order.
    """
    colors={}
    for i in eligible:
        x,y,w,h=raw[i]
        colors[i]=np.median(np.concatenate([hsv[y,x:x+w],hsv[y+h-1,x:x+w],
            hsv[y:y+h,x],hsv[y:y+h,x+w-1]]),axis=0)
    sizes=sorted(min(raw[i][2]-1,raw[i][3]-1) for i in selected)
    groups=[]
    for size in sizes:
        if not groups or size>groups[-1][0]*1.12:groups.append([size])
        else:groups[-1].append(size)
    supported={};seeds=set(selected)
    for group in groups:
        if len(group)<3:continue
        unit=float(np.median(group));tol=max(1.5,unit*.08)
        def fits(box):
            dims=[box[2]-1,box[3]-1];counts=[round(d/unit) for d in dims]
            return all(1<=n<=(16 if facing_edges else 8) and abs(d-n*unit)<=tol*n for d,n in zip(dims,counts))
        nodes=[i for i in eligible if fits(raw[i])];neighbors={i:[] for i in nodes}
        for position,i in enumerate(nodes):
            x,y,w,h=raw[i];color=colors[i]
            for j in nodes[position+1:]:
                bx,by,bw,bh=raw[j];other=colors[j]
                if max(bx-x-w,x-bx-bw,0)>unit*4 or max(by-y-h,y-by-bh,0)>unit*4:continue
                aligned=min(abs(a-b) for a in [x,x+w-1] for b in [bx,bx+bw-1])<=tol or min(
                    abs(a-b) for a in [y,y+h-1] for b in [by,by+bh-1])<=tol
                # Opposing edges can share a row/column without equal endpoints.
                # Require half of the shorter edge to face the other rectangle;
                # diagonal near misses and overlapping interiors supply no link.
                x_overlap=min(x+w-1,bx+bw-1)-max(x,bx)
                y_overlap=min(y+h-1,by+bh-1)-max(y,by)
                facing=(x_overlap>=min(w-1,bw-1)*.5 and y_overlap<=tol) or (
                    y_overlap>=min(h-1,bh-1)*.5 and x_overlap<=tol)
                if not (aligned or (facing_edges and facing)):continue
                hue=abs(color[0]-other[0]);hue=min(hue,180-hue)
                if (color[1]>30)!=(other[1]>30) or (color[1]>30 and hue>12):continue
                neighbors[i].append(j);neighbors[j].append(i)
        unseen=set(nodes)
        while unseen:
            start=min(unseen);component={start};todo=[start];unseen.remove(start)
            while todo:
                for j in neighbors[todo.pop()]:
                    if j in unseen:unseen.remove(j);component.add(j);todo.append(j)
            count=len(component&seeds)
            if count>=3:
                for i in component-seeds:supported[i]=max(count,supported.get(i,0))
    return supported


def _shared_light_background(image,box):
    """A local-contrast retry must not turn a distinct filled panel into a booth.

    The dominant light surface must continue outside the frame. This permits
    labeled faces printed on a gray floor area while retaining colored-panel
    handling in the original extraction path.
    """
    x,y,w,h=box
    pad=max(3,round(min(w,h)*.05))
    if x<pad+2 or y<pad+2 or x+w+pad+2>image.shape[1] or y+h+pad+2>image.shape[0]:return False
    step=max(1,int(np.ceil(np.sqrt(w*h/4096))))
    inside=image[y+2:y+h-2:step,x+2:x+w-2:step].reshape(-1,3).astype(float)
    outside=[image[y-pad-2:y-pad,x:x+w].reshape(-1,3),
        image[y+h+pad:y+h+pad+2,x:x+w].reshape(-1,3),
        image[y:y+h,x-pad-2:x-pad].reshape(-1,3),image[y:y+h,x+w+pad:x+w+pad+2].reshape(-1,3)]
    background=np.median(inside,axis=0)
    continuing_sides=sum(np.mean(np.linalg.norm(side.astype(float)-background,axis=1)<12)>=.5 for side in outside)
    return (min(background)>=160 and np.mean(np.linalg.norm(inside-background,axis=1)<12)>=.55
            and continuing_sides>=3)


def _leading_stroke_inset(box,ink,hsv):
    """Exclude left/top contour strokes on new faces with a clear inner edge.

    Right/bottom strokes are already excluded by the exclusive endpoint.
    Their exterior may touch a thick wall or a neighboring caption, so it
    cannot decide whether the left/top stroke belongs to this face's interior.
    """
    x,y,w,h=box
    if (w-2)*(h-2)<(w-1)*(h-1)*.85:return False
    trim=max(2,round(min(w,h)*.2))
    # A local threshold can shift the inner edge of a pale colored stroke.
    # Only a crisp, neutral dark source line supplies this extra correction.
    strokes=[hsv[y,x+trim:x+w-trim],hsv[y+trim:y+h-trim,x]]
    if not all(np.mean((s[:,1]<=30)&(s[:,2]<80))>=.85 for s in strokes):return False
    bands=[ink[y:y+2,x+trim:x+w-trim],ink[y+trim:y+h-trim,x:x+2].T]
    return all(np.mean((b[0]>0)&(b[1]==0))>=.85 for b in bands)


def _diagonal_divider(box,ink):
    """A diagonal source partition cannot be filled as one rectangle."""
    x,y,w,h=box;t=np.linspace(.12,.88,max(w,h))
    xs=np.rint(x+t*(w-1)).astype(int)
    for ys in [np.rint(y+t*(h-1)).astype(int),np.rint(y+(1-t)*(h-1)).astype(int)]:
        support=np.any(np.stack([ink[ys,xs+d]>0 for d in [-1,0,1]]),axis=0)
        if float(support.mean())>=.85:return True
    # Architectural dividers may join the top/bottom edges away from corners
    # (for example V-shaped shaft symbols). Require a long source segment
    # traversing the face; short slanted lettering and logo strokes do not do so.
    lines=cv2.HoughLinesP(ink[y+1:y+h-1,x+1:x+w-1],1,np.pi/180,
        threshold=max(8,round(min(w,h)*.4)),minLineLength=min(w,h)*.65,
        maxLineGap=max(1,round(min(w,h)*.03)))
    if lines is not None:
        for x1,y1,x2,y2 in lines[:,0]:
            dx=abs(x1-x2);dy=abs(y1-y2)
            if (min(y1,y2)<h*.12 and max(y1,y2)>h*.85 and dx>w*.25) or (
                min(x1,x2)<w*.12 and max(x1,x2)>w*.85 and dy>h*.25):return True
    return False


def _source_label(core,hsv_core,white,w,h):
    """Check whole, source-contained lettering, including near-edge print.

    The full frame is retained: a caption joined to a source border is never
    made complete by cropping or weakening that border. Quantile retries only
    operate inside originally complete components, retaining the glyph checks.
    """
    labels,stats,indices=_complete_components(core)
    complete=[stats[i] for i in indices]
    if _label_shape(complete,w,h):return True
    eligible=[i for i in indices if 3<=stats[i,3]<=h*.5 and stats[i,2]<w and stats[i,4]>=6]
    if not eligible:return False
    supported=np.isin(labels,eligible)
    strength=np.maximum(np.clip(white-hsv_core[:,:,2].astype(float),0,255),hsv_core[:,:,1])
    for quantile in [.5,.65,.8]:
        strong=((strength>np.quantile(strength[supported],quantile))&supported).astype(np.uint8)
        _,ss,ii=_complete_components(strong)
        if _label_shape([ss[i] for i in ii],w,h):return True
    return False


def _printed_interior(ink,box):
    """Allow a dense logo only with separate, complete lettering beside it.

    A large solid component may be a logo, not the whole booth's background.
    Its removal must expose a normal-density caption; blank/solid panels fail.
    """
    x,y,w,h=box;core=ink[y:y+h,x:x+w]
    labels,stats,indices=_complete_components(core)
    blocks=[i for i in indices if stats[i,4]>=w*h*.1 and stats[i,4]>=stats[i,2]*stats[i,3]*.8]
    if not blocks:return False
    letters=[stats[i] for i in indices if i not in blocks]
    band=max(2,round(min(w,h)*.08))
    remainder=core.copy();remainder[np.isin(labels,blocks)]=0
    return _label_shape(letters,w,h) and .015<=float(remainder[band:-band,band:-band].mean())<=.35


def _find_outlined_booths(image, *, contrast_labels=True, adaptive_labels=True, mixed_sizes=True,
                          inset_frames=True, local_background=False, modular_sizes=False,new_frame_interiors=True,
                          linked_sizes=False,residual_details=False,established=None):
    """Require closed rectangles, interior lettering and repeated nearby sizes.

    Connected lettering is allowed, but blank furniture, solid blocks, nested
    faces and isolated boxes do not establish a booth layout. No OCR or map ID
    is used. The contour's inclusive maximum becomes an exclusive pixel edge,
    so neighboring faces do not both occupy their shared source stroke.
    """
    hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV)
    white=float(np.percentile(hsv[:,:,2],95))
    ink=((hsv[:,:,2]<white*.94)|(hsv[:,:,1]>30)).astype(np.uint8)
    length=max(8,round(min(ink.shape)*.004))
    if local_background:
        gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
        ink=cv2.adaptiveThreshold(gray,1,cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                 cv2.THRESH_BINARY_INV,3*length|1,white*.025)
    horizontal=cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((1,length),np.uint8))
    vertical=cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((length,1),np.uint8))
    contours,hierarchy=cv2.findContours(horizontal|vertical,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
    raw=[];contrast_supported=set();adaptive_supported=set()
    if hierarchy is None:return []
    for index,contour in enumerate(contours):
        if hierarchy[0,index,3]<0:continue
        x,y,w,h=cv2.boundingRect(contour)
        if (min(w,h)<max(10,min(ink.shape)*.003) or max(w,h)>min(w,h)*(16 if residual_details else 8) or
                cv2.contourArea(contour)<w*h*.85):continue
        patch=hsv[y:y+h,x:x+w]
        strong=(patch[:,:,2]<white*.8)|(patch[:,:,1]>30)
        edges=[np.any(p,axis=axis).mean() for p,axis in
               [(strong[:2],0),(strong[-2:],0),(strong[:,:2],1),(strong[:,-2:],1)]]
        if min(edges)<.8:continue
        band=max(2,round(min(w,h)*.08))
        core=ink[y+band:y+h-band,x+band:x+w-band]
        if not .015<=float(core.mean())<=.35:
            if not (residual_details and .35<float(core.mean())<=.55 and _printed_interior(ink,(x,y,w,h))):continue
        # Background grids can cut a large caption into letter-like pieces.
        # Require complete components inside the frame, using only a one-pixel
        # inset so small booth numbers placed near a border are still legible.
        core=ink[y+1:y+h-1,x+1:x+w-1]
        _,stats,indices=_complete_components(core)
        if not _label_shape([stats[i] for i in indices],w,h):
            if contrast_labels and _contrast_label(core,hsv[y+1:y+h-1,x+1:x+w-1],white,w,h):
                contrast_supported.add((int(x),int(y),int(w),int(h)))
            elif contrast_labels and adaptive_labels and _contrast_label(core,hsv[y+1:y+h-1,x+1:x+w-1],white,w,h,adaptive=True):
                adaptive_supported.add((int(x),int(y),int(w),int(h)))
            elif residual_details and contrast_labels and adaptive_labels and _source_label(ink[y:y+h,x:x+w],patch,white,w,h):
                adaptive_supported.add((int(x),int(y),int(w),int(h)))
            else:continue
        if local_background and not _shared_light_background(image,(x,y,w,h)):continue
        raw.append((int(x),int(y),int(w),int(h)))
    adjacency=[]
    for i,(x,y,w,h) in enumerate(raw):
        adjacency.append([j for j,(bx,by,bw,bh) in enumerate(raw) if i!=j and
            abs(w-bw)<=w*.18 and abs(h-bh)<=h*.18 and
            ((abs(x-bx)<=w*.2 and abs(y-by)<h*8) or
             (abs(y-by)<=h*.2 and abs(x-bx)<w*8))])
    selected=[];eligible=[]
    for i,(x,y,w,h) in enumerate(raw):
        if any(bx<=x and by<=y and bx+bw>=x+w and by+bh>=y+h and
               w*h*2<bw*bh<ink.size*.1 for bx,by,bw,bh in raw):continue
        eligible.append(i)
        if max(w,h)>min(w,h)*8:continue
        if len(adjacency[i])<2:continue
        seen={i};todo=[i]
        while todo:
            for j in adjacency[todo.pop()]:
                if j not in seen:seen.add(j);todo.append(j)
        if len(seen)<4:continue
        selected.append(i)
    if established is not None:
        # Recovered labels must not establish a new module or certify another
        # box. In particular, a sparse row of facility captions cannot bootstrap
        # itself into a supported booth layout during the retry.
        seed_boxes={(r.x-int(r.inset_frame),r.y-int(r.inset_frame),
                     r.w+1+int(r.inset_frame),r.h+1+int(r.inset_frame))
                    for r in established if not (r.mixed_layout or r.linked_layout)}
        selected=[i for i in selected if raw[i] in seed_boxes]
    if not selected:return []
    anchors=[raw[i] for i in selected];mixed={};modular=set()
    if mixed_sizes:
        for i in eligible:
            if i in selected:continue
            count=_mixed_support(raw[i],anchors,hsv)
            if not count and modular_sizes:
                count=_modular_support(raw[i],anchors,hsv)
                if count:modular.add(i)
            if count:mixed[i]=count
    linked=_linked_support(raw,eligible,selected,hsv,facing_edges=residual_details) if mixed_sizes and linked_sizes else {}
    linked={i:count for i,count in linked.items() if i not in mixed}
    typical=float(np.median([min(w-1,h-1) for x,y,w,h in anchors]));result=[];extra=[];linked_extra=[]
    for i in selected+list(mixed)+list(linked):
        x,y,w,h=raw[i]
        if min(w-1,h-1)<typical*.4:continue
        if (local_background or i in modular or i in linked) and _diagonal_divider(raw[i],ink):continue
        inset=inset_frames and _thin_frame_inset(raw[i],ink)
        leading=inset_frames and new_frame_interiors and not inset and (local_background or i in modular or i in linked) and _leading_stroke_inset(raw[i],ink,hsv)
        inset=inset or leading
        target=linked_extra if i in linked else extra if i in modular else result
        target.append(Outline(x+int(inset),y+int(inset),w-1-int(inset),h-1-int(inset),
            linked.get(i,mixed.get(i,len(adjacency[i]))),raw[i] in contrast_supported,raw[i] in adaptive_supported,
            i in mixed,bool(inset),local_background,i in modular,bool(leading),i in linked))
    return sorted(result,key=lambda r:(r.y,r.x))+sorted(extra,key=lambda r:(r.y,r.x))+sorted(linked_extra,key=lambda r:(r.y,r.x))


def find_outlined_booths(image, *, contrast_labels=True, adaptive_labels=True, mixed_sizes=True,
                         inset_frames=True, local_background=True, modular_sizes=True,new_frame_interiors=True,
                         linked_sizes=True,residual_details=True):
    """Keep the original faces first; add evidence from missing light interiors."""
    options=dict(contrast_labels=contrast_labels,adaptive_labels=adaptive_labels,
                 mixed_sizes=mixed_sizes,inset_frames=inset_frames,new_frame_interiors=new_frame_interiors,linked_sizes=linked_sizes)
    original=_find_outlined_booths(image,modular_sizes=modular_sizes,**options)
    proposals=[]
    if local_background:
        proposals.extend(_find_outlined_booths(image,local_background=True,modular_sizes=modular_sizes,**options))
    result=[r for r in original if not r.linked_layout]
    pending=[r for r in original+proposals if r.linked_layout]
    def duplicate(candidate,other):
        area=max(0,min(candidate.x+candidate.w,other.x+other.w)-max(candidate.x,other.x))*max(
            0,min(candidate.y+candidate.h,other.y+other.h)-max(candidate.y,other.y))
        return area>.1*min(candidate.w*candidate.h,other.w*other.h)
    for candidate in [r for r in proposals if not r.linked_layout]+pending:
        if not any(duplicate(candidate,r) for r in result):result.append(candidate)
    if residual_details:
        # Retry after every established face so new evidence cannot replace or
        # move old geometry, change the pitch, or win an earlier overlap tie.
        extra=_find_outlined_booths(image,modular_sizes=modular_sizes,residual_details=True,established=original,**options)
        if local_background:
            extra+=_find_outlined_booths(image,local_background=True,modular_sizes=modular_sizes,residual_details=True,established=proposals,**options)
        for candidate in extra:
            if not any(duplicate(candidate,r) for r in result):result.append(replace(candidate,detail_recovery=True))
    return result


def _unoccupied_frame_interior(r,coverage,image):
    """Trim only occupied source strokes at the edge of a new rectangle."""
    occupied=coverage[r.y:r.y+r.h,r.x:r.x+r.w]>0
    limit=max(1,min(3,round(min(r.w,r.h)*.05)))
    if occupied[limit:-limit,limit:-limit].any():return None
    left=right=top=bottom=0
    for n in range(limit):
        if occupied[:,n].any():left=n+1
        if occupied[:,-n-1].any():right=n+1
        if occupied[n,:].any():top=n+1
        if occupied[-n-1,:].any():bottom=n+1
    # Corner pixels must not cause unnecessary trimming of a second side.
    options=[(left,top,right,bottom),(0,top,0,bottom),(left,0,right,0)]
    hsv=cv2.cvtColor(image[r.y:r.y+r.h,r.x:r.x+r.w],cv2.COLOR_BGR2HSV)
    ink=(hsv[:,:,1]>30)|(hsv[:,:,2]<np.percentile(hsv[:,:,2],95)*.8)
    choices=[]
    for l,t,rr,b in options:
        w=r.w-l-rr;h=r.h-t-b
        if w*h<r.w*r.h*.9 or occupied[t:r.h-b,l:r.w-rr].any():continue
        bands=[ink[:, :l],ink[:,r.w-rr:],ink[:t,:],ink[r.h-b:,:]]
        if any(size and np.mean(band)<.8 for size,band in zip([l,rr,t,b],bands)):continue
        choices.append(replace(r,x=r.x+l,y=r.y+t,w=w,h=h))
    return max(choices,key=lambda p:p.w*p.h,default=None)


def append_outlined_booths(data,outlines,image, *, edge_collisions=True):
    """Add only unoccupied faces, preserving all previous booth geometry/IDs."""
    unit=data['hall']['unitSizePixels'];origin=data['hall']['originPixels']
    coverage=np.zeros(image.shape[:2],np.uint8)
    for booth in data['booths']:
        polygons=[(np.asarray(p)+[booth['x'],booth['y']])*unit+origin for p in rings(booth)]
        points=np.concatenate(polygons)
        left,top=np.maximum(0,np.floor(points.min(axis=0))).astype(int)
        right,bottom=np.minimum([image.shape[1],image.shape[0]],np.ceil(points.max(axis=0))).astype(int)
        if right<=left or bottom<=top:continue
        mask=booth_mask(dict(x=0,y=0,polygons=[(p-[left,top]).tolist() for p in polygons]),
                        (bottom-top,right-left),1)
        coverage[top:bottom,left:right]|=mask
    added=[];blocked=0
    hx,hy,hw,hh=data['hall']['boundsPixels']
    def add(r,clipped_from=None):
        # Native integer edges stay away from pixel centers after serialization.
        w=round(r.w/unit,4);h=round(r.h/unit,4)
        color=np.median(image[r.y:r.y+r.h,r.x:r.x+r.w].reshape(-1,3),axis=0).astype(int)
        index=len(data['booths'])
        data['booths'].append(dict(id=f'booth_{index}',x=round((r.x-origin[0])/unit,4),
            y=round((r.y-origin[1])/unit,4),width=w,height=h,polygons=[[[0,0],[w,0],[w,h],[0,h]]],
            areaUnits=round(r.w*r.h/(unit*unit),4),color='#{:02x}{:02x}{:02x}'.format(*color[::-1]),
            name='',description=''))
        coverage[r.y:r.y+r.h,r.x:r.x+r.w]=255
        added.append(dict(candidateIndex=index,boundsPixels=[r.x,r.y,r.w,r.h],peerCount=r.peers))
        if r.contrast_label:added[-1]['labelEvidence']='contrast_retry'
        if r.adaptive_label:added[-1]['labelEvidence']='adaptive_contrast'
        if r.mixed_layout:added[-1]['layoutEvidence']='mixed_size_neighbors'
        if r.inset_frame:added[-1]['boundaryEvidence']='thin_frame_interior'
        if r.leading_inset:added[-1]['boundaryEvidence']='leading_stroke_interior'
        if r.local_background:added[-1]['backgroundEvidence']='shared_light_surface'
        if r.modular_layout:added[-1]['layoutEvidence']='modular_rectangular_neighbors'
        if r.linked_layout:added[-1]['layoutEvidence']='anchored_modular_component'
        if r.detail_recovery:added[-1]['detailEvidence']='source_label_or_facing_layout'
        if clipped_from is not None:
            added[-1]['boundaryEvidence']='occupied_source_edge_interior'
            added[-1]['originalBoundsPixels']=[clipped_from.x,clipped_from.y,clipped_from.w,clipped_from.h]
    # Finish the old collision recovery before any new detail can consume its
    # pixels or shift its ID. The second phase uses the resulting coverage.
    for details in [False,True]:
        collisions=[]
        for r in outlines:
            if r.detail_recovery!=details:continue
            if (r.x<max(hx,origin[0]) or r.y<max(hy,origin[1]) or r.x+r.w>hx+hw or r.y+r.h>hy+hh):
                blocked+=1;continue
            if coverage[r.y:r.y+r.h,r.x:r.x+r.w].any():
                blocked+=1;collisions.append(r);continue
            add(r)
        if edge_collisions:
            for r in collisions:
                clipped=_unoccupied_frame_interior(r,coverage,image)
                if clipped is not None:add(clipped,r);blocked-=1
    data['hall']['cols']=max(data['hall']['cols'],int(np.ceil(max(b['x']+b['width'] for b in data['booths']))))
    data['hall']['rows']=max(data['hall']['rows'],int(np.ceil(max(b['y']+b['height'] for b in data['booths']))))
    data['diagnostics'].update(outlinedCandidates=len(outlines),outlinedBoothsAdded=len(added),
                               outlinedCandidatesBlocked=blocked,outlinedBoothAdditions=added)
    return data
