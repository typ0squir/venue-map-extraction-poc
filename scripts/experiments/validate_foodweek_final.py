"""Validate final Food Week replay, preservation, references and test evidence."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from review_false_positives import digest,load_revision
from rescore_annotation_revision import rescore


def read(p):return json.loads(p.read_text(encoding='utf-8'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ['report','run-dir','comparison','trace','visual-review','python-log','node-log','output']:
        parser.add_argument('--'+key,type=Path,required=True)
    args=parser.parse_args()
    report=read(args.report);comparison=read(args.comparison);trace=read(args.trace);visual=read(args.visual_review)
    old=read(ROOT/comparison['prior_report'])
    assert len(report['results'])==30 and not report['protocol']['holdout_executed']
    assert report['protocol']==old['protocol']
    for path,h in report['source_hashes'].items():assert digest(ROOT/path)==h,path
    for path,h in old['source_hashes'].items():
        assert hashlib.sha256(subprocess.check_output(['git','show','00409a6:'+path],cwd=ROOT)).hexdigest()==h,path
    changed=sorted(p for p,h in report['source_hashes'].items() if old['source_hashes'].get(p)!=h)
    assert changed==sorted('src/venue_map_extraction/'+n+'.py' for n in ['drawing_clutter','extractor','facility_labels','frame_reconciliation'])
    summary=comparison['summary']
    assert comparison['replay_executed'] and summary['replay_maps']==1
    assert summary['lost_truth_ids']=={'0.5':0,'0.85':0}
    assert summary['new_false_positives']==0 and summary['added_overlap_pixels']==0
    assert summary['changed_native_masks']==7 and summary['added_predictions']==1
    preserved=0;reconciled=[];deleted=[];iou_changes=[];same_json=[]
    for m in comparison['maps']:
        if m['execution_status']=='succeeded':
            before=read(ROOT/'outputs/development-foodweek-precision-full-2026-12-05'/m['map_id']/'booths.json')
            after=read(args.run_dir/m['map_id']/'booths.json')
            if before==after:same_json.append(m['map_id'])
            assert before['hall']==after['hall'],m['map_id']
            for pair in m['prediction_correspondence']:
                a=before['booths'][pair['prior']];b=after['booths'][pair['current']]
                if pair['native_mask_equal']:
                    assert a==b,(m['map_id'],pair);preserved+=1
                else:
                    geometry={'x','y','width','height','areaUnits','polygons','cells'}
                    assert {k:v for k,v in a.items() if k not in geometry}=={k:v for k,v in b.items() if k not in geometry}
                    reconciled.append(dict(map_id=m['map_id'],**pair))
            deleted.extend((m['map_id'],i) for i in m['lost_prediction_indices'])
        before_matches={c['truth_id']:c for c in m['before']['thresholds']['0.85']['matches']}
        for c in m['after']['thresholds']['0.85']['matches']:
            previous=before_matches.get(c['truth_id'])
            if previous and abs(previous['iou']-c['iou'])>1e-12:
                iou_changes.append(dict(map_id=m['map_id'],truth_id=c['truth_id'],before=previous['iou'],after=c['iou']))
        if m['variants']:
            assert set(m['variants'])=={'00','10','01','11'}
            assert m['variants']['00']['complete_json_matches_expected'] and m['variants']['11']['complete_json_matches_expected']
            for variant in m['variants'].values():assert digest(ROOT/variant['prediction'])==variant['prediction_sha256']
    assert not deleted and preserved==4752 and len(reconciled)==7
    assert len(same_json)==28 and 'world-dental-2025' in same_json
    assert len(iou_changes)==5 and sum(c['after']<c['before'] for c in iou_changes)==2
    assert trace['summary']==dict(before_missing=5,recovered=2,after_missing=3,
        remaining_categories={'confirmed_reference_unit_error':1,'confirmed_reference_facility':1,'unresolved_reference_unit':1})
    assert len(visual['cases'])==8 and len(visual['remaining_foodweek'])==3
    assert all(c['source_visually_reviewed'] for k in ['cases','remaining_foodweek'] for c in visual[k])
    assert visual['comparison_sha256']==digest(args.comparison) and visual['trace_sha256']==digest(args.trace)
    assert trace['comparison_sha256']==digest(args.comparison)
    python=args.python_log.read_text(encoding='utf-8-sig');node=args.node_log.read_text(encoding='utf-8-sig')
    assert 'Ran 184 tests' in python and '\nOK\n' in python and '\nFAILED' not in python
    assert '# tests 6' in node and '# pass 6' in node and '# fail 0' in node
    manifest=read(ROOT/'data/models/manifest.json');model=manifest['models'][0]
    from venue_map_extraction.facility_labels import MODEL_SHA256,DEFAULT_MODEL
    assert digest(DEFAULT_MODEL)==MODEL_SHA256==model['sha256'] and DEFAULT_MODEL.stat().st_size==model['bytes']
    successful=[r for r in report['results'] if r['execution_status']=='succeeded']
    assert len(successful)==29
    for row in successful:
        assert row['diagnostics']['facilityOcr']==dict(status='enabled',model_sha256=MODEL_SHA256,runtime='1.32.0',provider='CPUExecutionProvider')
    assert sum(len(r['diagnostics'].get('facilityRejections',[])) for r in successful)==2
    prior_validation=read(ROOT/'data/evaluations/development-foodweek-precision-validation-2026-12-05.json')
    for path,h in prior_validation['artifacts'].items():
        if not path.startswith('outputs/'):assert digest(ROOT/path)==h,path
    interrupted=ROOT/'data/evaluations/development-foodweek-final-interrupted-2026-12-05.json'
    trial=read(interrupted)
    snapshot=read(ROOT/'data/evaluations/development-foodweek-frame-trial-source-2026-12-05.json')
    assert hashlib.sha256(snapshot['text'].encode('utf-8')).hexdigest()==snapshot['sha256']
    assert trial['source_hashes'][snapshot['source']]==snapshot['sha256']
    assert all(h==report['source_hashes'][p] for p,h in trial['source_hashes'].items() if p!=snapshot['source'])
    assert trial['protocol']==report['protocol']
    assert len(trial['results'])==30
    assert {r['map_id'] for r in trial['results'] if r['execution_status']=='timeout'}=={'foodweek-2025','interbattery-europe-2025'}
    trial_v3=rescore(interrupted,ROOT/'outputs/development-foodweek-final-verified-2026-12-05',
        load_revision(ROOT/'data/annotations/revisions/2026-12-03-pending-review/index.json'))['after']
    artifacts=[args.report,args.comparison,args.trace,args.visual_review,args.python_log,args.node_log,
        ROOT/'data/evaluations/development-foodweek-final-guarded-errors-2026-12-05.json',
        ROOT/'data/evaluations/development-foodweek-final-guarded-v5-rescore-2026-12-05.json',
        ROOT/'data/evaluations/development-foodweek-final-2026-12-05.json',
        ROOT/'data/evaluations/development-foodweek-final-comparison-2026-12-05.json',
        ROOT/'data/evaluations/development-foodweek-final-errors-2026-12-05.json',
        ROOT/'data/evaluations/development-foodweek-final-trace-2026-12-05.json',
        ROOT/'data/evaluations/development-foodweek-final-v5-rescore-2026-12-05.json',
        ROOT/'data/evaluations/development-foodweek-frame-trial-source-2026-12-05.json',
        ROOT/'data/evaluations/development-foodweek-final-interrupted-2026-12-05.json',
        ROOT/'data/evaluations/foodweek-unit-review-2026-12-05.json',
        ROOT/'data/annotations/revisions/2026-12-05-foodweek-units/index.json',
        ROOT/'data/annotations/revisions/2026-12-05-foodweek-units/foodweek-2025.json',
        ROOT/'data/models/manifest.json',ROOT/'requirements-ocr.txt',ROOT/'tests/test_frame_reconciliation.py',
        ROOT/'scripts/experiments/foodweek_final_ablation.py',ROOT/'scripts/experiments/foodweek_final_trace.py',
        ROOT/'scripts/render_foodweek_final_review.py',Path(__file__)]
    result=dict(date='2026-12-05',split='development',holdout_executed=False,independent_review_completed=False,
        baseline_commit='00409a6',work_start_commit=report['extractor_commit'],source_hashes=report['source_hashes'],
        preserved_booth_json=preserved,reconciled_existing_predictions=reconciled,removed_prior_predictions=deleted,
        unchanged_complete_json_maps=same_json,
        existing_match_iou_changes=iou_changes,source_files_changed=changed,python_tests=184,node_tests=6,
        interrupted_attempt_v3=trial_v3,
        execution_status=dict(Counter(r['execution_status'] for r in report['results'])),
        max_elapsed_seconds=max(r['elapsed_seconds'] for r in report['results']),
        model_manifest_sha256=digest(ROOT/'data/models/manifest.json'),model_sha256=MODEL_SHA256,
        artifacts={p.resolve().relative_to(ROOT).as_posix():digest(p) for p in artifacts},
        checks=dict(same_v3=True,all30_executed=True,old_sources_verified_from_git=True,old_artifacts_unchanged=True,
            source_and_input_hashes_checked=True,full_on_off_json_replay=True,no_lost_truth=True,no_new_fp=True,
            no_new_overlap=True,unchanged_native_masks_keep_booth_json=True,all_prior_ids_and_halls_preserved=True,
            new_changed_and_remaining_sources_reviewed=True,prior_timeout_attempt_preserved=True))
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['checks'],indent=2))


if __name__=='__main__':main()
