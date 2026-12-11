"""Pin the prior implementation, replay full inputs and isolate both fixes."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import types
from unittest.mock import patch
import cv2
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from venue_map_extraction import extractor
from venue_map_extraction.shadow_frames import append_shadow_frames
from venue_map_extraction.page_banners import filter_page_banners
from venue_map_extraction.evaluation import evaluate
from review_false_positives import digest

EV=ROOT/'data/evaluations';WORK=ROOT/'outputs/pifa-cleanup-work-2026-12-11';BASE='b8b4ae9'
SOURCE=ROOT/'data/external/rendered/pifa-2025-p02.png';ANNOTATION=ROOT/'data/annotations/development/pifa-2025.json'
BEFORE=ROOT/'outputs/development-pifa-recovery-2026-12-10/pifa-2025/booths.json'
AFTER=ROOT/'outputs/development-pifa-cleanup-extended-2026-12-11/pifa-2025/booths.json'
def read(path):return json.loads(path.read_text(encoding='utf-8'))
def save(path,data):path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
def relative(path):return path.relative_to(ROOT).as_posix()
def reference(path):return dict(path=relative(path),sha256=digest(path))
def hashes():return {relative(p):digest(p) for p in sorted((ROOT/'src/venue_map_extraction').glob('*.py'))}


def baseline_module():
    prior=read(EV/'development-pifa-recovery-2026-12-10.json');raw_shadow=None
    for name,sha in prior['source_hashes'].items():
        raw=subprocess.check_output(['git','show',BASE+':'+name],cwd=ROOT)
        assert hashlib.sha256(raw).hexdigest()==sha,name
        if name.endswith('/shadow_frames.py'):raw_shadow=raw
        elif name.endswith('/extractor.py'):
            current=(ROOT/name).read_text(encoding='utf-8').replace('from .page_banners import filter_page_banners\n','').replace("    if partition_mode=='auto':data=filter_page_banners(image,data)\n",'')
            assert current.encode()==raw,'Only the final banner import/call may differ in extractor'
        else:assert digest(ROOT/name)==sha,name
    module=types.ModuleType('venue_map_extraction._pinned_shadow_frames')
    module.__package__='venue_map_extraction'
    exec(compile(raw_shadow,'b8b4ae9:shadow_frames.py','exec'),module.__dict__)
    return module


def transformed(image,truth,scale=1,brightness=1,jpeg=None,dx=0,dy=0):
    im=cv2.resize(image,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA if scale<1 else cv2.INTER_CUBIC) if scale!=1 else image.copy()
    if brightness!=1:im=np.rint(im*brightness).astype(np.uint8)
    if jpeg:im=cv2.imdecode(cv2.imencode('.jpg',im,[cv2.IMWRITE_JPEG_QUALITY,jpeg])[1],1)
    im=cv2.copyMakeBorder(im,dy,0,dx,0,cv2.BORDER_CONSTANT,value=(255,255,255))
    expected=deepcopy(truth);expected['image_size']=[im.shape[1],im.shape[0]]
    for b in expected['booths']:b['polygons']=[(np.array(p)*scale+[dx,dy]).tolist() for p in b['polygons']]
    return im,expected


def full_before(image,old):
    captured={}
    def recover(data,im):captured['before_shadow']=deepcopy(data);return old.append_shadow_frames(data,im)
    started=time.perf_counter()
    with patch.object(extractor,'append_shadow_frames',side_effect=recover),patch.object(extractor,'filter_page_banners',side_effect=lambda im,data:data):
        result=json.loads(json.dumps(extractor.extract_map(image)))
    return result,captured['before_shadow'],round(time.perf_counter()-started,3)


def geometry_preservation(before,after,truth):
    a=evaluate(before,truth);b=evaluate(after,truth);left={m['truth_id']:m for m in a['thresholds']['0.85']['matches']};right={m['truth_id']:m for m in b['thresholds']['0.85']['matches']}
    unchanged=[]
    for tid in left.keys()&right.keys():
        x={k:v for k,v in before['booths'][left[tid]['prediction']].items() if k!='id'}
        y={k:v for k,v in after['booths'][right[tid]['prediction']].items() if k!='id'}
        if x==y:unchanged.append(tid)
    return dict(lost_truth=sorted(left.keys()-right.keys()),gained_truth=sorted(right.keys()-left.keys()),preserved_matched_geometry=len(unchanged),hall_identical=before['hall']==after['hall'])


def main():
    WORK.mkdir(parents=True,exist_ok=True);frozen=hashes();old=baseline_module()
    image=cv2.imdecode(np.fromfile(SOURCE,np.uint8),1);truth=read(ANNOTATION);full={};original_base=None
    for name,scale in [('original',1),('area_0.8',.8)]:
        im,expected=transformed(image,truth,scale=scale)
        input_path=SOURCE if scale==1 else WORK/'pifa-area08.png'
        if scale!=1:assert cv2.imwrite(str(input_path),im)
        before,base,seconds=full_before(im,old);before_path=WORK/f'{name}-full-before.json';save(before_path,before)
        if scale==1:
            assert before==read(BEFORE)
            after_path=ROOT/'outputs/development-pifa-cleanup-2026-12-11/pifa-2025/booths.json'
            after=read(after_path);after_seconds=None;original_base=base
        else:
            assert before==read(WORK/'baseline-area08/booths.json')
            started=time.perf_counter();after=json.loads(json.dumps(extractor.extract_map(im)));after_seconds=round(time.perf_counter()-started,3)
            after_path=WORK/f'{name}-full-after.json';save(after_path,after)
        current=append_shadow_frames(base,im);combined=filter_page_banners(im,current)
        assert combined==after
        assert filter_page_banners(im,append_shadow_frames(after,im))==after
        ablations=dict(baseline=evaluate(before,expected),background_only=evaluate(current,expected),banner_only=evaluate(filter_page_banners(im,before),expected),both=evaluate(combined,expected))
        full[name]=dict(input=reference(input_path),scale=scale,interpolation='none' if scale==1 else 'INTER_AREA',
            before_prediction=reference(before_path),after_prediction=reference(after_path),before_seconds=seconds,after_seconds=after_seconds,
            before=ablations['baseline'],after=ablations['both'],ablations=ablations,**geometry_preservation(before,after,expected))
        print(name,{k:full[name]['after']['thresholds']['0.85'][k] for k in ['tp','fp','fn']},flush=True)
    sensitivity=[]
    for name,scale,brightness,jpeg,dx,dy in [('original',1,1,None,0,0),('translated',1,1,None,29,17),('area_0.8',.8,1,None,0,0),('cubic_1.25',1.25,1,None,0,0),('brightness_0.8',1,.8,None,0,0),('jpeg90',1,1,90,0,0)]:
        im,expected=transformed(image,truth,scale,brightness,jpeg,dx,dy);base=deepcopy(original_base)
        base['hall']['unitSizePixels']*=scale;base['hall']['originPixels']=(np.array(base['hall']['originPixels'])*scale+[dx,dy]).tolist();base['hall']['boundsPixels']=[0,0,im.shape[1],im.shape[0]]
        before=old.append_shadow_frames(base,im);after=filter_page_banners(im,append_shadow_frames(base,im))
        sensitivity.append(dict(name=name,scale=scale,brightness=brightness,jpeg_quality=jpeg,translation=[dx,dy],before=evaluate(before,expected),after=evaluate(after,expected)))
        print('stages',name,{k:sensitivity[-1]['after']['thresholds']['0.85'][k] for k in ['tp','fp','fn']},flush=True)
    world=read(EV/'world-dental-jpeg90-cleanup-experiment-2026-12-10.json')
    wp=ROOT/world['full_pipeline']['after']['prediction'];wi=ROOT/world['transform']['decoded_png'];wd=read(wp);wim=cv2.imdecode(np.fromfile(wi,np.uint8),1)
    assert filter_page_banners(wim,append_shadow_frames(wd,wim))==wd
    assert frozen==hashes()
    result=dict(date='2026-12-11',baseline_commit=BASE,split='development',holdout_executed=False,independent_review_completed=False,
        protocol='Full original and INTER_AREA 0.8 before/after extraction. Pinned Git baseline modules; all other original modules unchanged. Original after comes from the initial independent 90s all30 attempt and is checked against the subsequent 180s all30 result by the audit. Ablations and six sensitivities apply only the two final stages to fixed prior candidates. Truth coordinates projected in memory; no annotation revision.',
        source=reference(SOURCE),annotation=reference(ANNOTATION),source_hashes=frozen,opencv_threads=cv2.getNumThreads(),full_pipeline=full,stage_only_sensitivity=sensitivity,
        world_dental_jpeg90=dict(input=reference(wi),prediction=reference(wp),full_extraction_rerun=False),
        checks=dict(pinned_original_json_reproduced=True,pinned_scaled_json_reproduced=True,stages_match_both_full_extractions=True,
            idempotent=True,world_dental_jpeg90_stages_unchanged=True,source_frozen=True))
    save(EV/'pifa-cleanup-experiment-2026-12-11.json',result)


if __name__=='__main__':main()
