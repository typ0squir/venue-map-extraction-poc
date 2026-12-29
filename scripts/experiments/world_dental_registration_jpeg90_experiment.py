"""Compare fixed-source JPEG sensitivity and two full-image pipeline replays.

The source crops and counter coordinates are diagnostic only. No reference is
changed. Filter-only sensitivity is reported separately from full extraction.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
from types import ModuleType
from unittest.mock import patch
import cv2
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from venue_map_extraction import extractor,registration_counters as current
from venue_map_extraction.drawing_clutter import source_boxes
from venue_map_extraction.evaluation import evaluate
from review_false_positives import digest,load_revision

BASE='4a8634a'
WORK=ROOT/'outputs/world-dental-registration-jpeg90-work-2026-12-10'


def read(path):return json.loads(path.read_text(encoding='utf-8'))
def save(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def baseline_module():
    previous=read(ROOT/'data/evaluations/development-world-dental-registration-2026-12-10.json')
    target='src/venue_map_extraction/registration_counters.py'
    raw=subprocess.check_output(['git','show',BASE+':'+target],cwd=ROOT)
    assert hashlib.sha256(raw).hexdigest()==previous['source_hashes'][target]
    for name,sha in previous['source_hashes'].items():
        if name!=target:assert digest(ROOT/name)==sha,name
    module=ModuleType('venue_map_extraction.registration_counters_baseline')
    module.__package__='venue_map_extraction'
    exec(compile(raw,BASE+':'+target,'exec'),module.__dict__)
    return module


def desk_trace(image,data):
    """Record source shape evidence before any decision, with original gates."""
    box=source_boxes(data)[276];hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV)
    labels=current._captions(hsv,box,76)
    result=dict(captions=labels,thresholds={})
    for cutoff in [100,115,130]:
        if not labels:continue
        label=labels[0];lx,ly,lw,lh=label['bounds'];left=lx-round(lw*.25);top=ly+lh
        bottom=min(hsv.shape[0],top+round(box[3]*1.3));right=lx+lw+round(lw*.25)
        ink=(hsv[top:bottom,left:right,2]<cutoff).astype(np.uint8)
        contours,hierarchy=cv2.findContours(ink,cv2.RETR_TREE,cv2.CHAIN_APPROX_SIMPLE)
        holes=[]
        for i,c in enumerate(contours):
            x,y,w,h=cv2.boundingRect(c)
            if hierarchy[0,i,3]<0 or not box[3]*.08<min(w,h)<box[3]*.3 or not .7<w/h<1.4:continue
            fraction=cv2.contourArea(c)/max(1,(w-1)*(h-1))
            holes.append(dict(bounds=[left+x,top+y,w,h],compactness=fraction,accepted=.8<fraction<.98))
        result['thresholds'][str(cutoff)]=dict(holes=holes,desk=current._desk_at_threshold(hsv,box,label,76,cutoff))
    return result


def main():
    WORK.mkdir(parents=True,exist_ok=True)
    baseline=baseline_module()
    source=ROOT/'data/external/rendered/world-dental-2025-p01.png'
    prior=ROOT/'outputs/development-world-dental-last-five-2026-12-09/world-dental-2025/booths.json'
    data=read(prior);image=cv2.imdecode(np.fromfile(source,np.uint8),1)
    ok,jpeg=cv2.imencode('.jpg',image,[cv2.IMWRITE_JPEG_QUALITY,90]);assert ok
    jpeg_path=WORK/'world-dental-q90.jpg';jpeg_path.write_bytes(jpeg.tobytes())
    transformed=cv2.imdecode(jpeg,1);png_path=WORK/'world-dental-q90.png';cv2.imwrite(str(png_path),transformed)
    crops={}
    for name,im in [('original',image),('jpeg90',transformed)]:
        path=WORK/(name+'-detail.png')
        cv2.imwrite(str(path),cv2.resize(im[2175:2270,1570:1870],None,fx=4,fy=4,interpolation=cv2.INTER_NEAREST))
        crops[name]=dict(path=path.relative_to(ROOT).as_posix(),sha256=digest(path),bounds=[1570,2175,300,95],scale=4)
    sensitivity=[]
    variants=[('original',1,0,1,None,0,0),('translated',1,0,1,None,23,17),
        ('area_0.8',.8,0,1,None,0,0),('cubic_1.25',1.25,0,1,None,0,0),
        ('cubic_1.5',1.5,0,1,None,0,0),('nearest_2',2,0,1,None,0,0),
        ('hue_30',1,30,1,None,0,0),('hue_90',1,90,1,None,0,0),
        ('brightness_0.9',1,0,.9,None,0,0),('jpeg_95',1,0,1,95,0,0),('jpeg_90',1,0,1,90,0,0)]
    for name,scale,hue,brightness,quality,dx,dy in variants:
        interpolation=cv2.INTER_AREA if scale<1 else cv2.INTER_NEAREST if scale==2 else cv2.INTER_CUBIC
        im=cv2.resize(image,None,fx=scale,fy=scale,interpolation=interpolation) if scale!=1 else image.copy()
        if hue or brightness!=1:
            hsv=cv2.cvtColor(im,cv2.COLOR_BGR2HSV);hsv[:,:,0]=(hsv[:,:,0].astype(int)+hue)%180
            hsv[:,:,2]=np.round(hsv[:,:,2]*brightness).astype(np.uint8);im=cv2.cvtColor(hsv,cv2.COLOR_HSV2BGR)
        if quality:
            ok,encoded=cv2.imencode('.jpg',im,[cv2.IMWRITE_JPEG_QUALITY,quality]);assert ok
            im=cv2.imdecode(encoded,1)
        im=cv2.copyMakeBorder(im,dy,0,dx,0,cv2.BORDER_CONSTANT,value=(255,255,255))
        candidates=deepcopy(data);candidates['hall']['unitSizePixels']*=scale
        candidates['hall']['originPixels']=(np.array(candidates['hall']['originPixels'])*scale+[dx,dy]).tolist()
        old=baseline.registration_rejections(im,candidates);new=current.registration_rejections(im,candidates)
        sensitivity.append(dict(name=name,scale=scale,interpolation=int(interpolation),hue_shift=hue,
            brightness=brightness,jpeg_quality=quality,translation=[dx,dy],before=old,after=new))
        assert set(new)=={276},(name,new)
        print('filter sensitivity',name,sorted(old),'->',sorted(new),flush=True)
    counterfactuals=[]
    for kind in ['caption_erased','desk_erased','numbered_counter','confirmed_counter']:
        im=transformed.copy();candidates=deepcopy(data)
        if kind=='caption_erased':im[2191:2200,1613:1825]=255
        elif kind=='desk_erased':im[2205:2270,1580:1860]=255
        elif kind=='numbered_counter':cv2.putText(im,'41',(1700,2165),0,1.2,(0,0,0),2)
        else:candidates['diagnostics'].setdefault('coloredFrameReconciliations',[]).append(dict(finalPredictionIndex=276))
        removed=current.registration_rejections(im,candidates);assert not removed,kind
        counterfactuals.append(dict(name=kind,rejections=removed))
    index=ROOT/'data/annotations/revisions/2026-12-03-pending-review/index.json';revision=load_revision(index)
    annotation=ROOT/revision['overrides'].get('world-dental-2025',{}).get('path','data/annotations/development/world-dental-2025.json')
    result=dict(date='2026-12-10',baseline_commit=BASE,split='development',holdout_executed=False,
        input=source.relative_to(ROOT).as_posix(),input_sha256=digest(source),
        source_hashes={p.relative_to(ROOT).as_posix():digest(p) for p in sorted((ROOT/'src/venue_map_extraction').glob('*.py'))},
        annotation_revision_index=index.relative_to(ROOT).as_posix(),annotation_revision_sha256=digest(index),
        annotation=annotation.relative_to(ROOT).as_posix(),annotation_sha256=digest(annotation),
        original_candidate_prediction=prior.relative_to(ROOT).as_posix(),original_candidate_sha256=digest(prior),
        transform=dict(operation='OpenCV imencode .jpg quality=90 then imdecode color; default subsampling; no rescaling',opencv=cv2.__version__,
            jpeg=jpeg_path.relative_to(ROOT).as_posix(),jpeg_sha256=digest(jpeg_path),
            decoded_png=png_path.relative_to(ROOT).as_posix(),decoded_png_sha256=digest(png_path),shape=list(transformed.shape)),
        crops=crops,traces=dict(original=desk_trace(image,data),jpeg90=desk_trace(transformed,data)),
        filter_only_sensitivity=sensitivity,filter_only_counterfactuals=counterfactuals,full_pipeline={})
    # The same initial colored proposals are reused; every later stage is run
    # independently on the complete decoded JPEG, including automatic scale.
    cached=extractor._regions(transformed)
    predictions={}
    for name,filter_fn in [('before',baseline.filter_registration_counters),('after',current.filter_registration_counters)]:
        started=time.perf_counter()
        with patch.object(extractor,'_regions',side_effect=lambda im:deepcopy(cached)),patch.object(extractor,'filter_registration_counters',side_effect=filter_fn):
            output=json.loads(json.dumps(extractor.extract_map(transformed)))
        elapsed=round(time.perf_counter()-started,3);predictions[name]=output
        target=WORK/('full-jpeg90-'+name)/'booths.json';save(target,output)
        result['full_pipeline'][name]=dict(metrics=evaluate(output,read(annotation)),
            prediction=target.relative_to(ROOT).as_posix(),prediction_sha256=digest(target),extraction_seconds=elapsed)
        m=result['full_pipeline'][name]['metrics']['thresholds']['0.85']
        print('full JPEG90',name,{k:m[k] for k in ['tp','fp','fn']},flush=True)
    before=predictions['before'];after=predictions['after']
    assert current.filter_registration_counters(transformed,before)==after
    assert current.filter_registration_counters(transformed,after)==after
    old_by_id={b['id']:b for b in before['booths']}
    assert before['hall']==after['hall']
    assert all(b==old_by_id[b['id']] for b in after['booths'])
    removed=[b for b in before['booths'] if b['id'] not in {n['id'] for n in after['booths']}]
    assert len(removed)==1
    old_m=result['full_pipeline']['before']['metrics'];new_m=result['full_pipeline']['after']['metrics']
    for t in ['0.5','0.85']:
        assert {m['truth_id'] for m in old_m['thresholds'][t]['matches']}=={m['truth_id'] for m in new_m['thresholds'][t]['matches']}
    assert old_m['overlap_pixels']==new_m['overlap_pixels']
    result['full_pipeline'].update(protocol='Full decoded JPEG90, automatic unit pixels, unit_meters=3, auto partition, initial color proposals cached; baseline filter from pinned git commit and otherwise identical source modules.',
        removed_booth_ids=[b['id'] for b in removed],retained_booth_json_identical=True,hall_identical=True,
        filter_only_replay_matches=True,filter_idempotent=True,lost_truth_at_50_and_85=0,added_overlap_pixels=0)
    save(ROOT/'data/evaluations/world-dental-registration-jpeg90-experiment-2026-12-10.json',result)


if __name__=='__main__':main()
