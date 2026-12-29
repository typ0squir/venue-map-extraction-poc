"""Verify same-v3 comparison, full replay, preservation and optional OCR assets."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from review_false_positives import digest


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
        assert hashlib.sha256(subprocess.check_output(['git','show','510a8f1:'+path],cwd=ROOT)).hexdigest()==h,path
    changed=sorted(p for p,h in report['source_hashes'].items() if old['source_hashes'].get(p)!=h)
    assert changed==sorted('src/venue_map_extraction/'+n+'.py' for n in ['drawing_clutter','extractor','facility_labels','oriented_booths','precise_frames'])
    assert comparison['replay_executed'] and comparison['summary']['replay_maps']==2
    assert comparison['summary']['lost_truth_ids']=={'0.5':0,'0.85':0}
    assert comparison['summary']['new_false_positives']==0 and comparison['summary']['added_overlap_pixels']==0
    assert comparison['summary']['changed_native_masks']==0
    preserved=0;deleted=[];iou_changes=[]
    for m in comparison['maps']:
        if m['execution_status']=='succeeded':
            before=read(ROOT/'outputs/development-foodweek-residual-final-2026-12-05'/m['map_id']/'booths.json')
            after=read(args.run_dir/m['map_id']/'booths.json')
            assert before['hall']==after['hall'],m['map_id']
            for pair in m['prediction_correspondence']:
                assert before['booths'][pair['prior']]==after['booths'][pair['current']],(m['map_id'],pair)
                preserved+=1
            for i in m['lost_prediction_indices']:deleted.append((m['map_id'],i))
        before_matches={c['truth_id']:c for c in m['before']['thresholds']['0.85']['matches']}
        for c in m['after']['thresholds']['0.85']['matches']:
            previous=before_matches.get(c['truth_id'])
            if previous and abs(previous['iou']-c['iou'])>1e-12:iou_changes.append((m['map_id'],c['truth_id']))
        if m['variants']:
            assert set(m['variants'])=={'000','100','010','001','111'}
            assert m['variants']['000']['complete_json_matches_expected'] and m['variants']['111']['complete_json_matches_expected']
            for variant in m['variants'].values():assert digest(ROOT/variant['prediction'])==variant['prediction_sha256']
    assert deleted==[('ceatec-2025',163),('ceatec-2025',167)] and not iou_changes
    assert preserved==4747 and comparison['summary']['added_predictions']==12
    assert trace['summary']==dict(before_missing=17,recovered=12,after_missing=5,
        remaining_categories={'reference_unit_review':3,'boundary_mismatch':1,'isolated_rounded_frame':1})
    assert len(visual['cases'])==12 and len(visual['remaining_foodweek'])==5 and len(visual['removed_facilities'])==2
    assert all(c['source_visually_reviewed'] for k in ['cases','remaining_foodweek','removed_facilities'] for c in visual[k])
    assert visual['comparison_sha256']==digest(args.comparison) and visual['trace_sha256']==digest(args.trace)
    assert trace['comparison_sha256']==digest(args.comparison)
    python=args.python_log.read_text(encoding='utf-8-sig');node=args.node_log.read_text(encoding='utf-8-sig')
    assert 'Ran 171 tests' in python and '\nOK\n' in python and '\nFAILED' not in python
    assert '# tests 6' in node and '# pass 6' in node and '# fail 0' in node
    manifest=read(ROOT/'data/models/manifest.json');model=manifest['models'][0]
    from venue_map_extraction.facility_labels import MODEL_SHA256,DEFAULT_MODEL
    assert digest(DEFAULT_MODEL)==MODEL_SHA256==model['sha256'] and DEFAULT_MODEL.stat().st_size==model['bytes']
    successful=[r for r in report['results'] if r['execution_status']=='succeeded']
    assert len(successful)==29
    for row in successful:
        assert row['diagnostics']['facilityOcr']==dict(status='enabled',model_sha256=MODEL_SHA256,runtime='1.32.0',provider='CPUExecutionProvider')
    assert sum(len(r['diagnostics'].get('facilityRejections',[])) for r in successful)==2
    prior_validation=read(ROOT/'data/evaluations/development-foodweek-residual-validation-2026-12-05.json')
    for path,h in prior_validation['artifacts'].items():
        if not path.startswith('outputs/'):assert digest(ROOT/path)==h,path
    artifacts=[args.report,args.comparison,args.trace,args.visual_review,args.python_log,args.node_log,
        ROOT/'data/evaluations/development-foodweek-precision-errors-2026-12-05.json',
        ROOT/'data/models/manifest.json',ROOT/'requirements-ocr.txt',ROOT/'tests/test_precision_recovery.py',
        ROOT/'scripts/experiments/foodweek_precision_ablation.py',ROOT/'scripts/experiments/foodweek_precision_trace.py',
        ROOT/'scripts/render_foodweek_precision_review.py',ROOT/'scripts/setup_facility_ocr.py',Path(__file__)]
    ocr_path=ROOT/'data/evaluations/development-foodweek-precision-ocr-2026-12-05.json'
    ocr=read(ocr_path);probe=ROOT/'scripts/experiments/facility_ocr_probe.py'
    assert ocr['script_sha256']==digest(probe)
    assert len(ocr['cases'])==10 and sum(c['recognized'] for c in ocr['cases'])==7
    artifacts.extend([ocr_path,probe])
    result=dict(date='2026-12-05',split='development',holdout_executed=False,independent_review_completed=False,
        baseline_commit='510a8f1',work_start_commit=report['extractor_commit'],source_hashes=report['source_hashes'],
        preserved_booth_json=preserved,removed_prior_predictions=deleted,existing_match_iou_changes=iou_changes,
        source_files_changed=changed,python_tests=171,node_tests=6,
        execution_status=dict(Counter(r['execution_status'] for r in report['results'])),
        max_elapsed_seconds=max(r['elapsed_seconds'] for r in report['results']),
        model_manifest_sha256=digest(ROOT/'data/models/manifest.json'),model_sha256=MODEL_SHA256,
        local_ocr_perturbations=dict(tested=10,recognized=7,unresolved=3),
        artifacts={p.resolve().relative_to(ROOT).as_posix():digest(p) for p in artifacts},
        checks=dict(same_v3=True,all30_executed=True,old_sources_verified_from_git=True,old_artifacts_unchanged=True,
            source_and_input_hashes_checked=True,full_on_off_json_replay=True,no_lost_truth=True,no_new_fp=True,
            no_new_overlap=True,surviving_json_and_hall_unchanged=True,new_and_remaining_sources_reviewed=True))
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['checks'],indent=2))


if __name__=='__main__':main()
