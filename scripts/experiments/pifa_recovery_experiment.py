"""Reproduce the pinned full baseline, final-stage replay and source sensitivity."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch
import cv2
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from venue_map_extraction import extractor
from venue_map_extraction.shadow_frames import append_shadow_frames
from venue_map_extraction.evaluation import evaluate
from review_false_positives import digest

EV=ROOT/'data/evaluations';WORK=ROOT/'outputs/pifa-recovery-work-2026-12-10'
BASE='57d93d4'
def read(path):return json.loads(path.read_text(encoding='utf-8'))
def save(path,data):path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')

def main():
    WORK.mkdir(parents=True,exist_ok=True)
    prior=read(EV/'development-world-dental-jpeg90-cleanup-2026-12-10.json')
    for name,sha in prior['source_hashes'].items():
        raw=subprocess.check_output(['git','show',BASE+':'+name],cwd=ROOT)
        assert hashlib.sha256(raw).hexdigest()==sha
        if name!='src/venue_map_extraction/extractor.py':assert digest(ROOT/name)==sha,name
        else:
            current=(ROOT/name).read_text(encoding='utf-8').replace('from .shadow_frames import append_shadow_frames\n','').replace("    if partition_mode=='auto':data=append_shadow_frames(data,image)\n",'')
            assert current.encode()==raw,'Only the final recovery import/call may differ from baseline'
    source=ROOT/'data/external/rendered/pifa-2025-p02.png';annotation=ROOT/'data/annotations/development/pifa-2025.json'
    image=cv2.imdecode(np.fromfile(source,np.uint8),1);truth=read(annotation)
    before_path=ROOT/'outputs/development-world-dental-jpeg90-cleanup-2026-12-10/pifa-2025/booths.json'
    after_path=ROOT/'outputs/development-pifa-recovery-2026-12-10/pifa-2025/booths.json'
    before=read(before_path);after=read(after_path)
    started=time.perf_counter()
    with patch.object(extractor,'append_shadow_frames',side_effect=lambda data,im:data):
        replay=json.loads(json.dumps(extractor.extract_map(image)))
    seconds=round(time.perf_counter()-started,3);assert replay==before
    save(WORK/'full-baseline-replay.json',replay)
    assert append_shadow_frames(before,image)==after
    assert append_shadow_frames(after,image)==after
    assert before['hall']==after['hall'] and after['booths'][:len(before['booths'])]==before['booths']
    world=read(EV/'world-dental-jpeg90-cleanup-experiment-2026-12-10.json')
    world_path=ROOT/world['full_pipeline']['after']['prediction'];world_input=ROOT/world['transform']['decoded_png']
    world_data=read(world_path);assert append_shadow_frames(world_data,cv2.imdecode(np.fromfile(world_input,np.uint8),1))==world_data
    sensitivities=[]
    for name,scale,brightness,jpeg,dx,dy in [('original',1,1,None,0,0),('translated',1,1,None,29,17),('area_0.8',.8,1,None,0,0),('cubic_1.25',1.25,1,None,0,0),('brightness_0.8',1,.8,None,0,0),('jpeg90',1,1,90,0,0)]:
        im=cv2.resize(image,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA if scale<1 else cv2.INTER_CUBIC) if scale!=1 else image.copy()
        if brightness!=1:im=np.rint(im*brightness).astype(np.uint8)
        if jpeg:
            ok,encoded=cv2.imencode('.jpg',im,[cv2.IMWRITE_JPEG_QUALITY,jpeg]);assert ok
            im=cv2.imdecode(encoded,1)
        im=cv2.copyMakeBorder(im,dy,0,dx,0,cv2.BORDER_CONSTANT,value=(255,255,255))
        base=deepcopy(before);base['hall']['unitSizePixels']*=scale;base['hall']['originPixels']=(np.array(base['hall']['originPixels'])*scale+[dx,dy]).tolist()
        base['hall']['boundsPixels']=[0,0,im.shape[1],im.shape[0]]
        expected=deepcopy(truth);expected['image_size']=[im.shape[1],im.shape[0]]
        for b in expected['booths']:b['polygons']=[(np.array(p)*scale+[dx,dy]).tolist() for p in b['polygons']]
        output=append_shadow_frames(base,im);metrics=evaluate(output,expected)
        sensitivities.append(dict(name=name,scale=scale,brightness=brightness,jpeg_quality=jpeg,translation=[dx,dy],
            added=len(output['booths'])-len(base['booths']),metrics=metrics))
        print(name,{k:metrics['thresholds']['0.85'][k] for k in ['tp','fp','fn']},flush=True)
    result=dict(date='2026-12-10',baseline_commit=BASE,split='development',holdout_executed=False,
        protocol='Full original baseline replay with only the final recovery disabled; all previous source modules pinned. Final-stage replay compared with independently extracted full all30 result. Sensitivity uses transformed full pixels and prior candidates, not full-pipeline extraction. Transformed truth coordinates are in-memory diagnostic projections, not annotation revisions.',
        source=source.relative_to(ROOT).as_posix(),source_sha256=digest(source),annotation=annotation.relative_to(ROOT).as_posix(),annotation_sha256=digest(annotation),
        source_hashes={p.relative_to(ROOT).as_posix():digest(p) for p in sorted((ROOT/'src/venue_map_extraction').glob('*.py'))},
        before_prediction=before_path.relative_to(ROOT).as_posix(),before_prediction_sha256=digest(before_path),
        after_prediction=after_path.relative_to(ROOT).as_posix(),after_prediction_sha256=digest(after_path),
        baseline_replay_seconds=seconds,baseline_replay_sha256=digest(WORK/'full-baseline-replay.json'),
        checks=dict(baseline_complete_json_reproduced=True,final_stage_replay_matches_full_extraction=True,idempotent=True,
            hall_identical=True,all_17_existing_booths_identical=True,world_dental_jpeg90_final_stage_unchanged=True),
        world_dental_jpeg90=dict(input=world_input.relative_to(ROOT).as_posix(),input_sha256=digest(world_input),
            prediction=world_path.relative_to(ROOT).as_posix(),prediction_sha256=digest(world_path),full_extraction_rerun=False),
        before=evaluate(before,truth),after=evaluate(after,truth),filter_only_sensitivity=sensitivities)
    save(EV/'pifa-recovery-experiment-2026-12-10.json',result)

if __name__=='__main__':main()
