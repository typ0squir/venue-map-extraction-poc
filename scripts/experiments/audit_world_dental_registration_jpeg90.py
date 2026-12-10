"""Audit original-input regression and keep JPEG90-only remaining errors separate."""
import argparse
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
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from review_false_positives import digest
from venue_map_extraction.drawing_clutter import source_boxes
from venue_map_extraction.render import rings
from venue_map_extraction.evaluation import footprint,iou_matrix
from venue_map_extraction.registration_counters import filter_registration_counters
from venue_map_extraction.facility_labels import MODEL_SHA256,DEFAULT_MODEL

EV=ROOT/'data/evaluations';WORK=ROOT/'outputs/world-dental-registration-jpeg90-work-2026-12-10'
STEM='development-world-dental-registration-jpeg90'


def read(path):return json.loads(path.read_text(encoding='utf-8'))
def save(path,data):path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def jpeg_diagnosis(experiment):
    full=experiment['full_pipeline']
    before=read(ROOT/full['before']['prediction']);after=read(ROOT/full['after']['prediction'])
    image=cv2.imdecode(np.fromfile(ROOT/experiment['transform']['decoded_png'],np.uint8),1)
    assert filter_registration_counters(image,before)==after
    assert filter_registration_counters(image,after)==after
    by_id={b['id']:b for b in before['booths']}
    assert all(b==by_id[b['id']] for b in after['booths']) and before['hall']==after['hall']
    old_index=next(i for i,b in enumerate(before['booths']) if b['id']==full['removed_booth_ids'][0])
    bounds=np.array(source_boxes(before)[old_index]);reference=np.array(source_boxes(read(ROOT/experiment['original_candidate_prediction']))[276])
    common=np.maximum(0,np.minimum(bounds[:2]+bounds[2:],reference[:2]+reference[2:])-np.maximum(bounds[:2],reference[:2]))
    intersection=float(np.prod(common));counter_iou=float(intersection/(np.prod(bounds[2:])+np.prod(reference[2:])-intersection))
    assert counter_iou>.95
    annotation=read(ROOT/experiment['annotation']);shape=image.shape[:2]
    polygons=[[((np.asarray(p)+[b['x'],b['y']])*after['hall']['unitSizePixels']+after['hall']['originPixels']).tolist() for p in rings(b)] for b in after['booths']]
    predictions=[footprint(p,shape,xor='polygons' in b) for p,b in zip(polygons,after['booths'])]
    truth=[footprint(b['polygons'],shape,xor=False) for b in annotation['booths']]
    ious=iou_matrix(predictions,truth);metrics=full['after']['metrics']['thresholds']['0.85']
    matched_p={m['prediction'] for m in metrics['matches']};matched_t={m['truth_id'] for m in metrics['matches']}
    fps=[];fns=[];boxes=source_boxes(after)
    for i,b in enumerate(after['booths']):
        if i in matched_p:continue
        j=int(np.argmax(ious[i]));best=float(ious[i,j])
        fps.append(dict(prediction_index=i,booth_id=b['id'],bounds_pixels=list(map(float,boxes[i])),
            best_truth_id=annotation['booths'][j]['id'],max_iou=best,
            spatial_class='boundary_mismatch' if best>=.5 else 'other_extra'))
    for j,t in enumerate(annotation['booths']):
        if t['id'] in matched_t:continue
        i=int(np.argmax(ious[:,j]));points=np.concatenate(t['polygons']);low=points.min(0);high=points.max(0)
        fns.append(dict(truth_id=t['id'],bounds_pixels=[*map(float,low),*map(float,high-low)],best_prediction_index=i,max_iou=float(ious[i,j]),
            spatial_class='boundary_mismatch' if ious[i,j]>=.5 else 'other_miss'))
    assert len(fps)==metrics['fp'] and len(fns)==metrics['fn']
    cases=[('FP',c) for c in fps]+[('FN',c) for c in fns]
    sheet=Image.new('RGB',(360*len(cases),340),'white');draw=ImageDraw.Draw(sheet);source=Image.fromarray(cv2.cvtColor(image,cv2.COLOR_BGR2RGB))
    for slot,(kind,c) in enumerate(cases):
        x,y,w,h=map(round,c['bounds_pixels']);pad=24
        crop=source.crop((max(0,x-pad),max(0,y-pad),min(source.width,x+w+pad),min(source.height,y+h+pad)))
        crop.thumbnail((350,280));sheet.paste(crop,(slot*360,50))
        draw.text((slot*360+4,4),kind+' '+c.get('booth_id',c.get('truth_id'))+' / IoU '+str(round(c['max_iou'],4)),fill='black')
    preview=WORK/'jpeg90-remaining.png';sheet.save(preview)
    result=dict(date='2026-12-10',split='development_transformation',holdout_executed=False,
        scope='JPEG90 only; geometry screening, not independent semantic adjudication. Never included in the original 30-map aggregate.',
        experiment='data/evaluations/world-dental-registration-jpeg90-experiment-2026-12-10.json',
        removed_booth_id=full['removed_booth_ids'][0],removed_source_bounds=bounds.tolist(),counter_bbox_iou=counter_iou,
        rejection=after['diagnostics']['registrationCounterRejections'],
        remaining_false_positives=fps,remaining_false_negatives=fns,
        preview=preview.relative_to(ROOT).as_posix(),preview_sha256=digest(preview),
        filter_idempotent=True,filter_only_replay_matches=True,all_surviving_booth_json_identical=True)
    save(EV/f'{STEM}-diagnosis-2026-12-10.json',result)
    print('JPEG90 removed',result['removed_booth_id'],'remaining',[(c.get('booth_id',c.get('truth_id')),c['max_iou']) for _,c in cases])
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--jpeg-only',action='store_true');args=parser.parse_args()
    experiment_path=EV/'world-dental-registration-jpeg90-experiment-2026-12-10.json';experiment=read(experiment_path)
    diagnosis=jpeg_diagnosis(experiment)
    if args.jpeg_only:return
    paths={k:EV/f'{STEM}{suffix}-2026-12-10.json' for k,suffix in [('report',''),('comparison','-comparison'),('errors','-errors'),('diagnosis','-diagnosis'),('validation','-validation')]}
    report=read(paths['report']);comparison=read(paths['comparison'])
    old=read(ROOT/comparison['prior_report'])
    assert len(report['results'])==30 and comparison['summary']['unchanged_all_metrics_maps']==30
    assert comparison['summary']['unchanged_complete_json_maps']==29
    assert comparison['summary']['preserved_booth_json']==4837
    assert report['protocol']==old['protocol'] and not report['protocol']['holdout_executed']
    assert report['manifest_sha256']==old['manifest_sha256']==digest(ROOT/'data/external/manifest.json')
    assert report['source_hashes']==experiment['source_hashes']
    for p,h in report['source_hashes'].items():assert digest(ROOT/p)==h,p
    for p,h in old['source_hashes'].items():assert hashlib.sha256(subprocess.check_output(['git','show','4a8634a:'+p],cwd=ROOT)).hexdigest()==h,p
    changed=sorted(p for p,h in report['source_hashes'].items() if old['source_hashes'].get(p)!=h)
    assert changed==['src/venue_map_extraction/registration_counters.py']
    for key in ['current_report','prior_report','annotation_revision_index']:
        sha='annotation_revision_sha256' if key=='annotation_revision_index' else key+'_sha256'
        assert digest(ROOT/comparison[key])==comparison[sha]
    assert comparison['annotation_revision_sha256']==experiment['annotation_revision_sha256']
    for key in ['input','annotation','original_candidate_prediction']:
        sha={'input':'input_sha256','annotation':'annotation_sha256','original_candidate_prediction':'original_candidate_sha256'}[key]
        assert digest(ROOT/experiment[key])==experiment[sha]
    for key in ['jpeg','decoded_png']:assert digest(ROOT/experiment['transform'][key])==experiment['transform'][key+'_sha256']
    for c in experiment['crops'].values():assert digest(ROOT/c['path'])==c['sha256']
    for variant in ['before','after']:
        v=experiment['full_pipeline'][variant];assert digest(ROOT/v['prediction'])==v['prediction_sha256']
        expected=[275,5,1] if variant=='before' else [275,4,1]
        assert [v['metrics']['thresholds']['0.85'][k] for k in ['tp','fp','fn']]==expected
    sensitivity=experiment['filter_only_sensitivity'];assert len(sensitivity)==11
    assert sum(bool(s['before']) for s in sensitivity)==10
    assert all(set(s['after'])=={'276'} for s in sensitivity)
    assert len(experiment['filter_only_counterfactuals'])==4 and all(not s['rejections'] for s in experiment['filter_only_counterfactuals'])
    assert experiment['traces']['jpeg90']['thresholds']['115']['desk'] is None
    assert all(experiment['traces']['jpeg90']['thresholds'][t]['desk']['seats']==10 for t in ['100','130'])
    for p,h in read(EV/'development-world-dental-registration-validation-2026-12-10.json')['artifacts'].items():
        if not p.startswith('outputs/'):assert digest(ROOT/p)==h,p
    python=WORK/'python-tests.log';node=WORK/'node-tests.log'
    log=python.read_text(encoding='utf-8-sig');assert 'Ran 327 tests' in log and '\nOK\n' in log and '\nFAILED' not in log
    log=node.read_text(encoding='utf-8-sig');assert '# tests 6' in log and '# pass 6' in log and '# fail 0' in log
    assert digest(DEFAULT_MODEL)==MODEL_SHA256
    for row in report['results']:
        assert digest(ROOT/row['input'])==row['input_sha256']
        if row['execution_status']=='succeeded':assert row['diagnostics']['facilityOcr']==dict(status='enabled',model_sha256=MODEL_SHA256,runtime='1.32.0',provider='CPUExecutionProvider')
    artifacts=[paths[k] for k in ['report','comparison','errors','diagnosis']]+[experiment_path,python,node,Path(__file__),
        ROOT/'scripts/experiments/world_dental_registration_jpeg90_experiment.py',ROOT/'scripts/experiments/compare_world_dental_registration_jpeg90.py',ROOT/'tests/test_registration_counter_jpeg.py']
    validation=dict(date='2026-12-10',split='development',baseline_commit='4a8634a',holdout_executed=False,independent_review_completed=False,
        source_hashes=report['source_hashes'],changed_sources=changed,artifacts={p.relative_to(ROOT).as_posix():digest(p) for p in artifacts},
        python_tests=327,node_tests=6,preserved_original_booth_json=4837,unchanged_original_json_maps=29,
        execution_status=dict(Counter(r['execution_status'] for r in report['results'])),max_elapsed_seconds=max(r['elapsed_seconds'] for r in report['results']),
        checks=dict(same_v3=True,all30_executed=True,all30_metrics_identical=True,all_successful_original_json_identical=True,
            source_and_input_hashes_verified=True,old_artifacts_unchanged=True,no_annotation_changes=True,
            jpeg90_full_pipeline_before_after_executed=True,jpeg90_only_registration_removed=True,
            jpeg90_retained_booth_json_identical=True,no_lost_truth=True,no_new_false_positive=True,no_new_overlap=True,filter_idempotent=True))
    save(paths['validation'],validation);print(json.dumps(validation['checks'],indent=2))


if __name__=='__main__':main()
