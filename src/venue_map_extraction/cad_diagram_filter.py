"""Source geometry for banners, crossed facilities and repeated furniture.

Requires an established numbered neutral CAD convention. Colors alone never
reject a booth, and neither event vocabulary nor reference geometry is used.
"""
import cv2
import numpy as np

from . import cad_frames as cad,cad_detail_frames as detail


def _markers(patch,font,hue=None):
    found=[]
    for value in [200,120,45]:
        neutral=(patch[:,:,1]<50)&(patch[:,:,2]>value)
        if hue is not None and value==45:
            delta=np.abs(patch[:,:,0].astype(float)-hue)
            neutral|=(np.minimum(delta,180-delta)>20)&(patch[:,:,1]>60)&(patch[:,:,2]>70)
        _,labels,stats,_=cv2.connectedComponentsWithStats(neutral.astype(np.uint8),8)
        for i,(x,y,w,h,area) in enumerate(stats[1:],1):
            if x<1 or y<1 or x+w>=patch.shape[1]-1 or y+h>=patch.shape[0]-1:continue
            if not font*.3<=min(w,h) or max(w,h)>font*2 or max(w,h)>min(w,h)*3 or area<max(3,w*h*.65):continue
            mask=(labels[y-1:y+h+1,x-1:x+w+1]==i).astype(np.uint8)
            rim=(cv2.dilate(mask,np.ones((3,3),np.uint8))>0)&(mask==0)
            local=patch[y-1:y+h+1,x-1:x+w+1]
            if np.mean(local[:,:,2][rim]<120)<.6:continue
            if any(abs(x+w/2-a-c/2)<=1 and abs(y+h/2-b-d/2)<=1 for a,b,c,d,_ in found):continue
            found.append([int(x),int(y),int(w),int(h),int(area)])
    return found


def _furniture(markers,font,concave):
    # Repeated enclosed chair/table marks have solid interiors and dark rims.
    # Printed glyphs are usually irregular, much taller, or lack these rims.
    regular=[]
    for axis in [0,1]:
        for seed in markers:
            unit=min(seed[2:4]);center=seed[1-axis]+seed[3-axis]/2
            row=[m for m in markers if abs(m[1-axis]+m[3-axis]/2-center)<=max(1,font*.3)
                 and .55*unit<=min(m[2:4])<=unit*1.8]
            positions=sorted(m[axis]+m[axis+2]/2 for m in row)
            if len(positions)>=3:
                gaps=np.diff(positions);pitch=float(np.median(gaps))
                steps=np.maximum(1,np.round(gaps/pitch))
                if pitch>=unit*1.4 and pitch<=font*8 and max(steps)<=4 and np.max(abs(gaps-steps*pitch))<=max(1,pitch*.25):
                    if len(positions)>=4:return dict(kind='repeated_furniture_row',markers=row)
                    indices=frozenset(markers.index(m) for m in row)
                    if indices not in regular:regular.append(indices)
                    for other in markers:
                        offset=other[1-axis]+other[3-axis]/2-center
                        if not unit*1.5<=abs(offset)<=font*6:continue
                        peers=[m for m in markers if abs(m[1-axis]+m[3-axis]/2-center-offset)<=max(1,font*.3)]
                        if sum(any(abs(m[axis]+m[axis+2]/2-pos)<=font*.4 for m in peers) for pos in positions)>=3:
                            return dict(kind='furniture_grid',markers=row+peers)
    if any(not (a&b) for a in regular for b in regular):
        return dict(kind='multiple_furniture_rows',rows=[sorted(g) for g in regular],markers=markers)
    if concave:
        # Split lounge fills can retain one half of each repeated desk symbol.
        # Demand two matching adjacent pairs, with centers separated vertically.
        pairs=[]
        for a in markers:
            if a[3]<a[2]*1.5 or a[3]<font:continue
            for b in markers:
                if b is a or b[3]>a[3]*.65:continue
                if abs(a[1]+a[3]/2-b[1]-b[3]/2)>1.5:continue
                gap=max(b[0]-a[0]-a[2],a[0]-b[0]-b[2],0)
                if .5<=gap<=font and abs(a[0]-b[0])<font*3:pairs.append((a,b))
        if any(abs(a[0]-c[0])<=1.5 and abs(a[1]-c[1])>=font*3 for (a,b) in pairs for (c,d) in pairs):
            return dict(kind='repeated_half_desks',pairs=pairs)
        for a,b in pairs:
            aligned=[c for c in markers if c is not a and c is not b and
                     abs(c[0]+c[2]/2-a[0]-a[2]/2)<=1.5 and abs(c[1]-a[1])>=font*2]
            if len(aligned)>=2 or any(abs(c[3]-a[3])<=1 and abs(c[2]-a[2])<=1 for c in aligned):
                return dict(kind='half_desk_with_aligned_furniture',desk=[a,b],markers=aligned)
        # A complete desk has matching inner halves and smaller side chairs.
        for a,b in pairs:
            for c,d in pairs:
                if a is c or b is d or abs(a[1]-c[1])>1.5 or abs(a[3]-c[3])>1:continue
                if font*.6<=abs(a[0]-c[0])<=font*2:return dict(kind='desk_with_side_chairs',pairs=[(a,b),(c,d)])
    return None


def _banner(hsv,box,font):
    x,y,w,h=box
    if w<h*3.5 or h<font*2 or h>font*5:return None
    # Expanded source components can reach the image margin. Never let a
    # negative slice wrap around and send an empty crop to OpenCV.
    if min(x,y)<1 or x+w>=hsv.shape[1] or y+h>=hsv.shape[0]:return None
    crop=hsv[y:y+h,x:x+w]
    mask=((crop[:,:,1]<40)&(crop[:,:,2]>200)).astype(np.uint8)
    # Inspect either light-on-dark or dark-on-light print. A title fills most
    # of a very shallow colored strip, with no neutral source frame around it.
    dark=(crop[:,:,2]<100).astype(np.uint8)
    for ink in [mask,dark]:
        _,_,stats,_=cv2.connectedComponentsWithStats(ink,8)
        glyphs=[s for s in stats[1:] if .45*h<=s[3]<=.95*h and 1<=s[2]<=h*1.3 and s[4]>=3 and s[4]<s[2]*s[3]*.8]
        if len(glyphs)<4:continue
        if max(s[0]+s[2] for s in glyphs)-min(s[0] for s in glyphs)<w*.65:continue
        centers=[s[1]+s[3]/2 for s in glyphs]
        if max(centers)-min(centers)>h*.25:continue
        pad=max(2,round(font));top=hsv[y-pad:y,x:x+w];bottom=hsv[y+h:y+h+pad,x:x+w]
        if any(not p.size for p in [top,bottom]):continue
        blank=[float(np.mean((p[:,:,1]<25)&(p[:,:,2]>240))) for p in [top,bottom]]
        if min(blank)<.4 or max(blank)<.85:continue
        edges=[hsv[y-1:y+2,x:x+w],hsv[y+h-2:y+h+1,x:x+w]]
        if max(np.any((p[:,:,1]<30)&(p[:,:,2]<120),axis=0).mean() for p in edges)>.3:continue
        return dict(reason='cad_title_strip',glyphs=len(glyphs),font_height=float(np.median([s[3] for s in glyphs])))
    return None


def _crossed_parent(hsv,box):
    x,y,w,h=box;patch=hsv[y:y+h,x:x+w]
    dark=((patch[:,:,1]<40)&(patch[:,:,2]<120)).astype(np.uint8)
    dark=cv2.dilate(dark,np.ones((3,3),np.uint8));ys=np.linspace(1,h-2,max(w,h)).round().astype(int)
    xs=np.linspace(1,w-2,len(ys)).round().astype(int)
    return bool(min(dark[ys,xs].mean(),dark[ys,w-1-xs].mean())>=.8)


def _ruled_legend(ink,box,font):
    x,y,w,h=box
    if max(w,h)>font*10:return None
    pad=round(font*60);lx=max(0,x-pad);ly=max(0,y-pad)
    patch=ink[ly:y+h+pad,lx:x+w+pad];length=max(10,round(font*4))
    lines=cv2.morphologyEx(patch,cv2.MORPH_OPEN,np.ones((1,length),np.uint8))|cv2.morphologyEx(patch,cv2.MORPH_OPEN,np.ones((length,1),np.uint8))
    cs,hs=cv2.findContours(lines,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE);cells=[]
    if hs is None:return None
    for k,c in enumerate(cs):
        if hs[0,k,3]<0:continue
        a,b,ww,hh=cv2.boundingRect(c)
        if ww<w*2 or hh<h*1.5 or cv2.contourArea(c)<ww*hh*.9:continue
        cells.append((lx+a,ly+b,ww,hh))
    for a,b,ww,hh in cells:
        if not (a+font<x and b+font<y and x+w<a+ww-font and y+h<b+hh-font):continue
        column=sorted([c for c in cells if abs(c[0]-a)<=2 and abs(c[2]-ww)<=2 and abs(c[3]-hh)<=2],key=lambda c:c[1])
        if len(column)<3 or max(np.diff([c[1] for c in column]))>hh+3:continue
        text_rows=0
        for xx,yy,cw,ch in column:
            left=next((c for c in cells if abs(c[0]+c[2]-xx)<=3 and abs(c[1]-yy)<=2 and abs(c[3]-ch)<=2),None)
            if left is None:continue
            ax,ay,aw,ah=left;content=ink[ay+3:ay+ah-3,ax+3:ax+aw-3]
            _,_,stats,_=cv2.connectedComponentsWithStats(content,8)
            glyphs=[s for s in stats[1:] if 3<=s[3]<=ah*.4 and 1<=s[2]<=ah*.4 and s[4]>=3]
            if len(glyphs)<8:continue
            heights=[s[3] for s in glyphs];centers=[s[1]+s[3]/2 for s in glyphs]
            if max(centers)-min(centers)>=np.median(heights)*1.2:text_rows+=1
        if text_rows>=3:return dict(reason='cad_ruled_legend',icon_cell=[a,b,ww,hh],aligned_cells=len(column),bilingual_text_cells=text_rows)
    return None


def diagram_rejections(hsv,boxes,booths,*,observations=None):
    ink=((hsv[:,:,1]<30)&(hsv[:,:,2]<240)).astype(np.uint8);fonts=[]
    for b in boxes:
        x,y,w,h=map(round,b)
        if min(x,y)<2 or x+w+2>=hsv.shape[1] or y+h+2>=hsv.shape[0]:continue
        box=(x,y,w+1,h+1)
        if cad._white_face(hsv,box):
            font=cad._corner_caption(ink,box)
            if font:fonts.append(font)
    if len(fonts)<6:return {}
    font=float(np.median(fonts));out={}
    for i,b in enumerate(boxes):
        x,y,w,h=map(round,b)
        if min(x,y)<font*2 or x+w+font*2>=hsv.shape[1] or y+h+font*2>=hsv.shape[0]:continue
        core=hsv[y:y+h,x:x+w];colored=(core[:,:,1]>25)&(core[:,:,2]>80)
        if not core.size or colored.mean()<.2:continue
        note=dict(candidateIndex=i,bounds=[x,y,w,h],font=font)
        if observations is not None:observations.append(note)
        if booths[i]['areaUnits']<booths[i]['width']*booths[i]['height']*.7:
            legend=_ruled_legend(ink,(x,y,w,h),font)
            if legend:out[i]=legend;note.update(legend);continue
        title=_banner(hsv,(x,y,w,h),font) or _banner(hsv,(x-2,y-2,w+4,h+4),font)
        if title:out[i]=title;note.update(title);continue
        hue=float(np.median(core[:,:,0][colored]));sat=float(np.median(core[:,:,1][colored]))
        pad=max(round(font*8),min(100,max(w,h)))
        lx=max(1,x-pad);ly=max(1,y-pad);patch=hsv[ly:y+h+pad,lx:x+w+pad]
        delta=np.abs(patch[:,:,0].astype(float)-hue)
        affinity=((np.minimum(delta,180-delta)<10)&(patch[:,:,1]>max(20,sat*.6))&(patch[:,:,2]>100)).astype(np.uint8)
        size=max(3,2*round(font)+1);joined=cv2.morphologyEx(affinity,cv2.MORPH_CLOSE,np.ones((size,size),np.uint8))
        _,labels,stats,_=cv2.connectedComponentsWithStats(joined,8)
        local=labels[y-ly:y-ly+h,x-lx:x-lx+w];counts=np.bincount(local[colored].ravel());counts[0]=0
        k=int(counts.argmax())
        if not k:continue
        a,b,c,d,area=map(int,stats[k]);gx=lx+a;gy=ly+b
        if c*d>w*h*12 or c>font*60 or d>font*60:continue
        full=(gx,gy,c,d)
        title=_banner(hsv,full,font) or _banner(hsv,(gx-2,gy-2,c+4,d+4),font)
        if title:out[i]=title;note.update(title);continue
        note.update(parent_bounds=list(full),parent_fill=area/(c*d),crossed=_crossed_parent(hsv,full))
        if area>=c*d*.85 and min(c,d)>=font*3 and _crossed_parent(hsv,full):
            if detail._printed_row(ink,hsv,full,font) is None:
                out[i]=dict(reason='cad_crossed_facility',parent_bounds=list(full));continue
        margin=max(3,round(font*2));context=hsv[max(0,gy-margin):gy+d+margin,max(0,gx-margin):gx+c+margin]
        marks=_markers(context,font,hue);concave=booths[i]['areaUnits']<booths[i]['width']*booths[i]['height']*.85
        note.update(markers=marks,concave=concave)
        evidence=_furniture(marks,font,concave)
        if evidence:out[i]=dict(reason='cad_furniture_symbols',parent_bounds=list(full),**evidence)
    return out
