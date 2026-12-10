"""Audit frozen sources, v3 comparison, JPEG source evidence and regression logs."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import cv2
import numpy as np
from PIL import Image,ImageDraw

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts'),str(Path(__file__).parent)]
from review_false_positives import digest
from venue_map_extraction.drawing_clutter import source_boxes
from venue_map_extraction.drawing_edges import _palette
from venue_map_extraction.drawing_facilities import _door_arcs
from venue_map_extraction.facility_labels import MODEL_SHA256,DEFAULT_MODEL
from world_dental_jpeg90_cleanup import baseline_modules

EV=ROOT/'data/evaluations';WORK=ROOT/'outputs/world-dental-jpeg90-cleanup-work-2026-12-10'
STEM='development-world-dental-jpeg90-cleanup'

def read(path):return json.loads(path.read_text(encoding='utf-8'))
def save(path,data):path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')

def diagnosis(experiment):
    full=experiment['full_pipeline'];before=read(ROOT/full['before']['prediction']);after=read(ROOT/full['after']['prediction'])
    a={b['id']:b for b in before['booths']};b={b['id']:b for b in after['booths']}
    assert sorted(a.keys()-b.keys())==['booth_16','booth_246','booth_388']
    assert [k for k in b if a.get(k)!=b[k]]==['booth_162']
    assert before['hall']==after['hall']
    old_modules=baseline_modules();source=cv2.imdecode(np.fromfile(ROOT/experiment['input'],np.uint8),1)
    jpeg=cv2.imdecode(np.fromfile(ROOT/experiment['transform']['decoded_png'],np.uint8),1)
    change=next(c for c in after['diagnostics']['coloredFrameReconciliations'] if c['retainedId']=='booth_162')
    label=change['sourceEvidence']['caption_inserts'][0];scale=76
    traces={}
    for name,image in [('original',source),('jpeg90',jpeg)]:
        hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);x,y,w,h=label['bounds'];pad=round(scale*.18)
        delta=np.abs(hsv[:,:,0].astype(int)-90)
        # Use exactly the production filled-face mask's palette condition.
        ink=((np.minimum(delta,180-delta)<9)&(hsv[:,:,1]>=160)&(hsv[:,:,2]>80)).astype(np.uint8)
        patch=ink[y-pad:y+h+pad,x-pad:x+w+pad]
        fraction=float((int(patch.sum())-int(ink[y:y+h,x:x+w].sum()))/(patch.size-w*h))
        arcs={}
        for variant,fn in [('before',old_modules[1]._door_arcs),('after',_door_arcs)]:
            arcs[variant]=[v for v in fn(hsv,scale) if 2040<v['bounds'][0]<2200 and 480<v['bounds'][1]<550]
        palette=_palette(hsv,30);_,labs,stats,_=cv2.connectedComponentsWithStats(palette,8)
        wall=[list(map(int,stats[lab])) for lab in np.unique(labs[2494:2513,52:68]) if lab]
        traces[name]=dict(caption_ring_fraction=fraction,flanking_arcs=arcs,wall_components=wall)
    cases=[]
    previous=read(EV/'development-world-dental-registration-jpeg90-diagnosis-2026-12-10.json')
    for case in previous['remaining_false_positives']:
        key=case['booth_id'];updated=dict(case)
        if key=='booth_162':
            match=next(m for m in full['after']['metrics']['thresholds']['0.85']['matches'] if m['truth_id']=='4D')
            updated.update(resolution='shared_source_frame_reconciled',after_match=match,evidence=change)
        elif key=='booth_246':updated.update(resolution='number_panel_merged_into_body',retained_id='booth_162')
        else:
            field='drawingFacilityRejections' if key=='booth_16' else 'drawingEdgeRejections'
            updated.update(resolution='source_architectural_symbol_removed',evidence=next(c for c in after['diagnostics'][field] if c['boothId']==key))
        cases.append(updated)
    # Diagnostic source crops only; references and prediction files are untouched.
    sheet=Image.new('RGB',(900,660),'white');draw=ImageDraw.Draw(sheet)
    boxes=dict(zip([v['id'] for v in before['booths']],source_boxes(before)))
    new_boxes=dict(zip([v['id'] for v in after['booths']],source_boxes(after)))
    for column,key in enumerate(['booth_162','booth_16','booth_388']):
        x,y,w,h=boxes[key];pad=30
        if key=='booth_162':h=240
        lo=[max(0,int(x-pad)),max(0,int(y-pad))];hi=[min(jpeg.shape[1],int(x+w+pad)),min(jpeg.shape[0],int(y+h+pad))]
        for row in [0,1]:
            crop=Image.fromarray(cv2.cvtColor(jpeg[lo[1]:hi[1],lo[0]:hi[0]],cv2.COLOR_BGR2RGB));d=ImageDraw.Draw(crop)
            keys=['booth_162','booth_246'] if key=='booth_162' and row==0 else [key]
            for k in keys:
                table=boxes if row==0 else new_boxes
                if k not in table:continue
                xx,yy,ww,hh=table[k];d.rectangle((xx-lo[0],yy-lo[1],xx+ww-lo[0],yy+hh-lo[1]),outline='magenta' if row==0 else 'blue',width=2)
            crop.thumbnail((290,295));sheet.paste(crop,(column*300,row*330+28));draw.text((column*300+4,row*330+4),('before ' if row==0 else 'after ')+key,fill='black')
    preview=WORK/'jpeg90-cases-before-after.png';sheet.save(preview)
    result=dict(date='2026-12-10',split='development_transformation',holdout_executed=False,independent_review_completed=False,
        scope='JPEG90 source review by implementing agent, not independent semantic adjudication; diagnostic coordinates never enter production rules.',
        experiment='data/evaluations/world-dental-jpeg90-cleanup-experiment-2026-12-10.json',cases=cases,source_traces=traces,
        remaining_false_positives=0,remaining_false_negatives=0,preview=preview.relative_to(ROOT).as_posix(),preview_sha256=digest(preview))
    save(EV/f'{STEM}-diagnosis-2026-12-10.json',result)
    return result

def main():
    paths={k:EV/f'{STEM}{suffix}-2026-12-10.json' for k,suffix in [('report',''),('comparison','-comparison'),('errors','-errors'),('diagnosis','-diagnosis'),('validation','-validation')]}
    exp_path=EV/'world-dental-jpeg90-cleanup-experiment-2026-12-10.json';experiment=read(exp_path)
    report=read(paths['report']);comparison=read(paths['comparison']);old=read(ROOT/comparison['prior_report'])
    assert len(report['results'])==30 and report['protocol']==old['protocol'] and not report['protocol']['holdout_executed']
    assert report['manifest_sha256']==old['manifest_sha256']==digest(ROOT/'data/external/manifest.json')
    assert report['source_hashes']==experiment['source_hashes']
    for p,h in report['source_hashes'].items():assert digest(ROOT/p)==h,p
    for p,h in old['source_hashes'].items():assert hashlib.sha256(subprocess.check_output(['git','show','942d237:'+p],cwd=ROOT)).hexdigest()==h,p
    changed=sorted(p for p,h in report['source_hashes'].items() if old['source_hashes'][p]!=h)
    assert changed==['src/venue_map_extraction/colored_frame_reconciliation.py','src/venue_map_extraction/drawing_edges.py','src/venue_map_extraction/drawing_facilities.py']
    for key in ['current_report','prior_report','annotation_revision_index']:
        sha='annotation_revision_sha256' if key=='annotation_revision_index' else key+'_sha256'
        assert digest(ROOT/comparison[key])==comparison[sha]
    assert comparison['annotation_revision_sha256']==experiment['annotation_revision_sha256']
    for key in ['input','annotation']:assert digest(ROOT/experiment[key])==experiment[key+'_sha256']
    for key in ['jpeg','decoded_png']:assert digest(ROOT/experiment['transform'][key])==experiment['transform'][key+'_sha256']
    expected={'before':[275,4,1],'caption_only':[276,2,0],'drawing_only':[275,2,1],'after':[276,0,0]}
    for name,v in experiment['full_pipeline'].items():
        assert digest(ROOT/v['prediction'])==v['prediction_sha256']
        assert [v['metrics']['thresholds']['0.85'][k] for k in ['tp','fp','fn']]==expected[name]
    previous=read(EV/'world-dental-registration-jpeg90-experiment-2026-12-10.json')
    assert read(ROOT/experiment['full_pipeline']['before']['prediction'])==read(ROOT/previous['full_pipeline']['after']['prediction'])
    for p,h in read(EV/'development-world-dental-registration-jpeg90-validation-2026-12-10.json')['artifacts'].items():
        if not p.startswith('outputs/'):assert digest(ROOT/p)==h,p
    s=comparison['summary']
    assert s['unchanged_all_metrics_maps']==30 and s['unchanged_booths_json_maps']==29 and s['preserved_booth_json']==4837,s
    assert s['lost_truth_at_50_and_85']==s['new_false_positives']==s['added_overlap_pixels']==0
    errors=read(paths['errors']);assert errors['summary']==comparison['after'] and len(errors['maps'])==30
    assert len(errors['false_positives'])==355 and len(errors['false_negatives'])==696
    assert digest(DEFAULT_MODEL)==MODEL_SHA256
    for row in report['results']:
        assert digest(ROOT/row['input'])==row['input_sha256']
        if row['execution_status']=='succeeded':assert row['diagnostics']['facilityOcr']==dict(status='enabled',model_sha256=MODEL_SHA256,runtime='1.32.0',provider='CPUExecutionProvider')
    python=WORK/'python-tests.log';node=WORK/'node-tests.log'
    log=python.read_text(encoding='utf-8-sig');assert 'Ran 339 tests' in log and '\nOK\n' in log and '\nFAILED' not in log
    log=node.read_text(encoding='utf-8-sig');assert '# tests 6' in log and '# pass 6' in log and '# fail 0' in log
    diagnosis(experiment)
    artifacts=[paths[k] for k in ['report','comparison','errors','diagnosis']]+[exp_path,python,node,Path(__file__),
        ROOT/'scripts/experiments/world_dental_jpeg90_cleanup.py',ROOT/'scripts/experiments/compare_world_dental_jpeg90_cleanup.py',ROOT/'tests/test_jpeg_drawing_recovery.py']
    validation=dict(date='2026-12-10',split='development',baseline_commit='942d237',holdout_executed=False,independent_review_completed=False,
        source_hashes=report['source_hashes'],changed_sources=changed,artifacts={p.relative_to(ROOT).as_posix():digest(p) for p in artifacts},
        python_tests=339,node_tests=6,original_comparison=s,
        execution_status=dict(Counter(r['execution_status'] for r in report['results'])),max_elapsed_seconds=max(r['elapsed_seconds'] for r in report['results']),
        checks=dict(same_v3=True,all30_executed=True,all30_metrics_identical=True,all_successful_original_booths_identical=True,
            source_and_input_hashes_verified=True,old_artifacts_unchanged=True,no_annotation_changes=True,
            jpeg90_four_full_pipeline_conditions_executed=True,jpeg90_baseline_complete_json_reproduced=True,
            jpeg90_4d_recovered=True,jpeg90_two_architectural_symbols_removed=True,jpeg90_registration_still_removed=True,
            no_lost_truth=True,no_new_false_positive=True,no_new_overlap=True))
    save(paths['validation'],validation);print(json.dumps(validation['checks'],indent=2))

if __name__=='__main__':main()
