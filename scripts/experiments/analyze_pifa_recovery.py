"""Trace every PIFA v3 miss through old source gates and new closed faces.

Truth boxes are used only for diagnostic correspondence, never extraction.
Preserve the original PNG and annotation; local review panels are not committed.
"""
from collections import Counter
import argparse
import json
from pathlib import Path
import sys
import cv2
import numpy as np
from PIL import Image,ImageDraw

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from venue_map_extraction import outlined_booths as old
from venue_map_extraction.shadow_frames import find_shadow_frames,append_shadow_frames
from venue_map_extraction.evaluation import evaluate
from venue_map_extraction.drawing_clutter import source_boxes
from review_false_positives import digest

WORK=ROOT/'outputs/pifa-recovery-work-2026-12-10'
EV=ROOT/'data/evaluations'

def read(path):return json.loads(path.read_text(encoding='utf-8'))
def save(path,data):path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')

def box_ious(boxes,truth):
    b=np.array(boxes).reshape(-1,4)
    common=np.maximum(0,np.minimum(b[:,None,:2]+b[:,None,2:],truth[None,:,:2]+truth[None,:,2:])-np.maximum(b[:,None,:2],truth[None,:,:2])).prod(2)
    return common/np.maximum(1,b[:,None,2:].prod(2)+truth[None,:,2:].prod(2)-common)

def old_paths(image,truth):
    hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);white=float(np.percentile(hsv[:,:,2],95));length=max(8,round(min(hsv.shape[:2])*.004))
    paths={}
    for name in ['global_lines','local_lines','local_raw']:
        ink=((hsv[:,:,2]<white*.94)|(hsv[:,:,1]>30)).astype(np.uint8)
        if name.startswith('local'):ink=cv2.adaptiveThreshold(cv2.cvtColor(image,cv2.COLOR_BGR2GRAY),1,cv2.ADAPTIVE_THRESH_GAUSSIAN_C,cv2.THRESH_BINARY_INV,3*length|1,white*.025)
        contour_ink=ink if name=='local_raw' else cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((1,length),np.uint8))|cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((length,1),np.uint8))
        cs,hierarchy=cv2.findContours(contour_ink,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
        boxes=[cv2.boundingRect(c) for i,c in enumerate(cs) if hierarchy[0,i,3]>=0 and min(cv2.boundingRect(c)[2:])>12]
        scores=box_ious(boxes,truth);rows=[]
        for j in range(len(truth)):
            index=int(scores[:,j].argmax());x,y,w,h=box=boxes[index];iou=float(scores[index,j]);gate='accepted_before_layout';edges=[];density=None;label=None
            if iou<.5:gate='no_closed_contour'
            elif name!='local_raw':
                patch=hsv[y:y+h,x:x+w];strong=(patch[:,:,2]<white*.8)|(patch[:,:,1]>30)
                edges=[float(np.any(s,axis=axis).mean()) for s,axis in [(strong[:2],0),(strong[-2:],0),(strong[:,:2],1),(strong[:,-2:],1)]]
                if min(edges)<.8:gate='strong_edges'
                else:
                    band=max(2,round(min(w,h)*.08));density=float(ink[y+band:y+h-band,x+band:x+w-band].mean())
                    if not .015<=density<=.35:gate='interior_density'
                    else:
                        core=ink[y+1:y+h-1,x+1:x+w-1];_,stats,indices=old._complete_components(core)
                        label=old._label_shape([stats[k] for k in indices],w,h) or old._contrast_label(core,hsv[y+1:y+h-1,x+1:x+w-1],white,w,h) or old._contrast_label(core,hsv[y+1:y+h-1,x+1:x+w-1],white,w,h,adaptive=True)
                        if not label:gate='caption'
                        elif name.startswith('local') and not old._shared_light_background(image,box):gate='shared_background'
            rows.append(dict(box=list(box),bbox_iou=iou,gate=gate,edge_support=edges,interior_density=density,label=label))
        paths[name]=rows
    return paths

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--stage-only',action='store_true');args=parser.parse_args()
    WORK.mkdir(parents=True,exist_ok=True)
    source=ROOT/'data/external/rendered/pifa-2025-p02.png';ann_path=ROOT/'data/annotations/development/pifa-2025.json';ann=read(ann_path)
    image=cv2.imdecode(np.fromfile(source,np.uint8),1);truth=[]
    for t in ann['booths']:
        p=np.concatenate(t['polygons']);lo=p.min(0);hi=p.max(0);truth.append(np.r_[lo,hi-lo])
    truth=np.array(truth);paths=old_paths(image,truth);notes=[];proposals=find_shadow_frames(image,observations=notes)
    before_path=ROOT/'outputs/development-world-dental-jpeg90-cleanup-2026-12-10/pifa-2025/booths.json'
    after_path=ROOT/'outputs/development-pifa-recovery-2026-12-10/pifa-2025/booths.json'
    before=read(before_path)
    if args.stage_only:
        after_path=WORK/'stage-only-prediction.json';save(after_path,append_shadow_frames(before,image))
    after=read(after_path);old_score=evaluate(before,ann);new_score=evaluate(after,ann)
    assert [old_score['thresholds']['0.85'][k] for k in ['tp','fp','fn']]==[0,17,176]
    assert [new_score['thresholds']['0.85'][k] for k in ['tp','fp','fn']]==[176,17,0]
    assert old.find_outlined_booths(image)==[]
    by_prediction={v['finalPredictionIndex']:v for v in after['diagnostics']['shadowFrameAdditions']}
    matches={v['truth_id']:v for v in new_score['thresholds']['0.85']['matches']};cases=[]
    for j,t in enumerate(ann['booths']):
        match=matches[t['id']];addition=by_prediction[match['prediction']]
        case=dict(truth_id=t['id'],truth_bounds=truth[j].tolist(),primary_cause=paths['local_lines'][j]['gate'],
            old_paths={name:values[j] for name,values in paths.items()},after_match=match,
            after_booth_id=after['booths'][match['prediction']]['id'],source_evidence=addition['sourceEvidence'],after_bounds=addition['boundsPixels'])
        cases.append(case)
    previews=[];src=Image.fromarray(cv2.cvtColor(image,cv2.COLOR_BGR2RGB))
    for start in range(0,len(cases),24):
        group=cases[start:start+24];sheet=Image.new('RGB',(1200,840),'white');draw=ImageDraw.Draw(sheet)
        for slot,c in enumerate(group):
            x,y,w,h=c['truth_bounds'];pad=14;lo=[int(x-pad),int(y-pad)];hi=[int(x+w+pad),int(y+h+pad)]
            crop=src.crop((*lo,*hi));d=ImageDraw.Draw(crop);a,b,ww,hh=c['after_bounds']
            d.rectangle((a-lo[0],b-lo[1],a+ww-lo[0],b+hh-lo[1]),outline='blue',width=2)
            crop.thumbnail((195,176));xx=(slot%6)*200;yy=(slot//6)*210;sheet.paste(crop,(xx,yy+30))
            draw.text((xx+3,yy+3),c['truth_id']+' / '+f"{c['after_match']['iou']:.3f}",fill='black')
            draw.text((xx+3,yy+16),c['primary_cause'],fill='black')
        target=WORK/f'review-{start//24+1}.png';sheet.save(target);previews.append(dict(path=target.relative_to(ROOT).as_posix(),sha256=digest(target),truth_ids=[c['truth_id'] for c in group]))
    sheet=Image.new('RGB',(1000,720),'white');draw=ImageDraw.Draw(sheet);existing=[]
    for i,(booth,box) in enumerate(zip(before['booths'],source_boxes(before))):
        x,y,w,h=box;crop=src.crop((max(0,int(x-12)),max(0,int(y-12)),min(src.width,int(x+w+12)),min(src.height,int(y+h+12))))
        crop.thumbnail((190,150));xx=(i%5)*200;yy=(i//5)*180;sheet.paste(crop,(xx,yy+24));draw.text((xx+3,yy+3),booth['id'],fill='black')
        existing.append(dict(booth_id=booth['id'],bounds_pixels=list(map(float,box)),source_class='header_gradient_fragment',
            review='Implementing agent inspected source crop and full-page context; title/logo band, not an exhibition stand. Unchanged in this recovery.'))
    target=WORK/'existing-fp.png';sheet.save(target);previews.append(dict(path=target.relative_to(ROOT).as_posix(),sha256=digest(target),booth_ids=[b['id'] for b in before['booths']]))
    result=dict(date='2026-12-10',split='development',holdout_executed=False,independent_review_completed=False,stage_only=args.stage_only,
        scope='All 176 PIFA v3 misses traced through fixed source pixels. The local-line path supplies mutually exclusive primary categories; global gates and secondary print/blank evidence are retained per case. Implementing-agent visual review, not independent adjudication.',
        source=source.relative_to(ROOT).as_posix(),source_sha256=digest(source),annotation=ann_path.relative_to(ROOT).as_posix(),annotation_sha256=digest(ann_path),
        before_prediction=before_path.relative_to(ROOT).as_posix(),before_prediction_sha256=digest(before_path),
        after_prediction=after_path.relative_to(ROOT).as_posix(),after_prediction_sha256=digest(after_path),
        before=old_score,after=new_score,primary_counts=dict(Counter(c['primary_cause'] for c in cases)),
        global_gate_counts=dict(Counter(c['old_paths']['global_lines']['gate'] for c in cases)),
        local_raw_contours_at_85=sum(v['bbox_iou']>=.85 for v in paths['local_raw']),
        gray_rounded_printed_seeds=sum(v.get('frame',{}).get('rounded_gray_seed',False) and bool(v.get('caption')) for v in notes),
        numbered_recoveries=sum(bool(c['source_evidence']['caption']) for c in cases),blank_quad_recoveries=sum('blank_quad' in c['source_evidence'] for c in cases),
        unchanged_existing_false_positives=existing,cases=cases,source_candidates=notes,previews=previews)
    assert len(cases)==len(proposals)==176
    save(WORK/'stage-only-diagnosis.json' if args.stage_only else EV/'development-pifa-recovery-diagnosis-2026-12-10.json',result)
    print(json.dumps({k:result[k] for k in ['primary_counts','global_gate_counts','local_raw_contours_at_85','gray_rounded_printed_seeds','numbered_recoveries','blank_quad_recoveries']},indent=2))

if __name__=='__main__':main()
