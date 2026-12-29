"""Replay JPEG90 with pinned baseline, caption-only, drawing-only and all fixes.

Full-image extraction, automatic scale and partition, frozen v3 annotations.
Initial color proposals alone are cached identically across the four runs.
"""
from contextlib import ExitStack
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
from venue_map_extraction import extractor, colored_frame_reconciliation, drawing_facilities, drawing_edges
from venue_map_extraction.evaluation import evaluate
from review_false_positives import digest,load_revision

BASE='942d237'
WORK=ROOT/'outputs/world-dental-jpeg90-cleanup-work-2026-12-10'
MODULES=[colored_frame_reconciliation,drawing_facilities,drawing_edges]
FUNCTIONS=['reconcile_colored_frames','filter_drawing_facilities','filter_drawing_edges']

def read(path):return json.loads(path.read_text(encoding='utf-8'))
def save(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')

def baseline_modules():
    prior=read(ROOT/'data/evaluations/development-world-dental-registration-jpeg90-2026-12-10.json')
    baseline=[];changed=set()
    for module in MODULES:
        name=module.__name__.split('.')[-1];path='src/venue_map_extraction/'+name+'.py';changed.add(path)
        raw=subprocess.check_output(['git','show',BASE+':'+path],cwd=ROOT)
        assert hashlib.sha256(raw).hexdigest()==prior['source_hashes'][path]
        old=ModuleType('venue_map_extraction.'+name+'_baseline');old.__package__='venue_map_extraction'
        exec(compile(raw,BASE+':'+path,'exec'),old.__dict__);baseline.append(old)
    # The old edge filter must import the old arc detector too.
    baseline[2]._door_arcs=baseline[1]._door_arcs
    for path,sha in prior['source_hashes'].items():
        if path not in changed:assert digest(ROOT/path)==sha,path
    return baseline

def main():
    WORK.mkdir(parents=True,exist_ok=True);old=baseline_modules()
    previous=read(ROOT/'data/evaluations/world-dental-registration-jpeg90-experiment-2026-12-10.json')
    source=ROOT/previous['input'];image=cv2.imdecode(np.fromfile(source,np.uint8),1)
    ok,encoded=cv2.imencode('.jpg',image,[cv2.IMWRITE_JPEG_QUALITY,90]);assert ok
    jpeg=WORK/'world-dental-q90.jpg';jpeg.write_bytes(encoded.tobytes())
    image=cv2.imdecode(encoded,1);png=WORK/'world-dental-q90.png';cv2.imwrite(str(png),image)
    assert digest(jpeg)==previous['transform']['jpeg_sha256']
    assert digest(png)==previous['transform']['decoded_png_sha256']
    index=ROOT/'data/annotations/revisions/2026-12-03-pending-review/index.json';revision=load_revision(index)
    annotation=ROOT/revision['overrides'].get('world-dental-2025',{}).get('path','data/annotations/development/world-dental-2025.json')
    result=dict(date='2026-12-10',baseline_commit=BASE,split='development_transformation',holdout_executed=False,
        protocol='Four full decoded JPEG90 extractions; automatic unit scale and partition, unit_meters=3; initial color proposals cached. Baseline modules and their arc dependency pinned to git commit. Same frozen v3; not added to original 30-map aggregate.',
        input=source.relative_to(ROOT).as_posix(),input_sha256=digest(source),
        transform=dict(previous['transform'],jpeg=jpeg.relative_to(ROOT).as_posix(),decoded_png=png.relative_to(ROOT).as_posix()),
        source_hashes={p.relative_to(ROOT).as_posix():digest(p) for p in sorted((ROOT/'src/venue_map_extraction').glob('*.py'))},
        annotation_revision_index=index.relative_to(ROOT).as_posix(),annotation_revision_sha256=digest(index),
        annotation=annotation.relative_to(ROOT).as_posix(),annotation_sha256=digest(annotation),full_pipeline={})
    cached=extractor._regions(image);predictions={}
    for name,enabled in [('before',(False,False,False)),('caption_only',(True,False,False)),('drawing_only',(False,True,True)),('after',(True,True,True))]:
        started=time.perf_counter()
        with ExitStack() as stack:
            stack.enter_context(patch.object(extractor,'_regions',side_effect=lambda im:deepcopy(cached)))
            for i,fn in enumerate(FUNCTIONS):stack.enter_context(patch.object(extractor,fn,side_effect=getattr(MODULES[i] if enabled[i] else old[i],fn)))
            output=json.loads(json.dumps(extractor.extract_map(image)))
        elapsed=round(time.perf_counter()-started,3);predictions[name]=output
        target=WORK/('full-jpeg90-'+name)/'booths.json';save(target,output)
        result['full_pipeline'][name]=dict(enabled=dict(zip(FUNCTIONS,enabled)),metrics=evaluate(output,read(annotation)),
            prediction=target.relative_to(ROOT).as_posix(),prediction_sha256=digest(target),extraction_seconds=elapsed)
        score=result['full_pipeline'][name]['metrics']['thresholds']['0.85']
        print(name,{k:score[k] for k in ['tp','fp','fn']},flush=True)
    before=predictions['before'];after=predictions['after'];old_ids={b['id']:b for b in before['booths']};new_ids={b['id']:b for b in after['booths']}
    assert before==read(ROOT/previous['full_pipeline']['after']['prediction'])
    assert before['hall']==after['hall']
    expected={'before':[275,4,1],'caption_only':[276,2,0],'drawing_only':[275,2,1],'after':[276,0,0]}
    for name,counts in expected.items():
        assert [result['full_pipeline'][name]['metrics']['thresholds']['0.85'][k] for k in ['tp','fp','fn']]==counts,name
    lost={}
    for t in ['0.5','0.85']:
        old_t={m['truth_id'] for m in result['full_pipeline']['before']['metrics']['thresholds'][t]['matches']}
        new_t={m['truth_id'] for m in result['full_pipeline']['after']['metrics']['thresholds'][t]['matches']}
        lost[t]=sorted(old_t-new_t);assert not lost[t]
    assert result['full_pipeline']['after']['metrics']['overlap_pixels']==0
    result['verification']=dict(baseline_complete_json_reproduced=True,hall_identical=True,
        removed_ids=sorted(old_ids.keys()-new_ids.keys()),added_ids=sorted(new_ids.keys()-old_ids.keys()),
        modified_ids=sorted(k for k in old_ids.keys()&new_ids.keys() if old_ids[k]!=new_ids[k]),
        unchanged_booth_json=sum(old_ids[k]==new_ids[k] for k in old_ids.keys()&new_ids.keys()),lost_truth=lost,
        registration_counter_rejections=after['diagnostics']['registrationCounterRejections'])
    save(ROOT/'data/evaluations/world-dental-jpeg90-cleanup-experiment-2026-12-10.json',result)
    print(json.dumps(result['verification'],ensure_ascii=False),flush=True)

if __name__=='__main__':main()
