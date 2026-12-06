"""Validate all-map CAD recovery, fixed references and recorded review evidence."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from review_false_positives import digest,load_revision
from rescore_annotation_revision import rescore


def read(p):return json.loads(p.read_text(encoding='utf-8'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ['report','run-dir','comparison','trace','visual-review','python-log','node-log','output']:
        parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();report=read(args.report);comparison=read(args.comparison);trace=read(args.trace);visual=read(args.visual_review)
    old=read(ROOT/comparison['prior_report']);summary=comparison['summary']
    assert len(report['results'])==30 and report['protocol']==old['protocol'] and not report['protocol']['holdout_executed']
    assert comparison['current_report_sha256']==digest(args.report)
    for path,h in report['source_hashes'].items():assert digest(ROOT/path)==h,path
    for path,h in old['source_hashes'].items():
        assert hashlib.sha256(subprocess.check_output(['git','show','f095e03:'+path],cwd=ROOT)).hexdigest()==h,path
    changed=sorted(p for p,h in report['source_hashes'].items() if old['source_hashes'].get(p)!=h)
    assert changed==sorted('src/venue_map_extraction/'+n+'.py' for n in ['drawing_clutter','extractor','facility_labels','cad_frames'])
    assert comparison['replay_executed'] and summary['replay_maps']==1
    assert summary['lost_truth_ids']=={'0.5':0,'0.85':0}
    assert summary['new_false_positives']==0 and summary['added_overlap_pixels']==0
    preserved=0;reconciled=[];same_json=[];iou_changes=[]
    for m in comparison['maps']:
        if m['execution_status']=='succeeded':
            before=read(ROOT/'outputs/development-foodweek-final-guarded-2026-12-05'/m['map_id']/'booths.json')
            after=read(args.run_dir/m['map_id']/'booths.json')
            if before==after:same_json.append(m['map_id'])
            assert before['hall']==after['hall'] and not m['lost_prediction_indices'],m['map_id']
            for pair in m['prediction_correspondence']:
                a=before['booths'][pair['prior']];b=after['booths'][pair['current']]
                if pair['native_mask_equal']:
                    assert a==b,(m['map_id'],pair);preserved+=1
                else:
                    geometry={'x','y','width','height','areaUnits','polygons','cells'}
                    assert {k:v for k,v in a.items() if k not in geometry}=={k:v for k,v in b.items() if k not in geometry}
                    reconciled.append(dict(map_id=m['map_id'],**pair))
        prior_matches={c['truth_id']:c for c in m['before']['thresholds']['0.85']['matches']}
        for c in m['after']['thresholds']['0.85']['matches']:
            p=prior_matches.get(c['truth_id'])
            if p and abs(p['iou']-c['iou'])>1e-12:iou_changes.append(dict(map_id=m['map_id'],truth_id=c['truth_id'],before=p['iou'],after=c['iou']))
        if m['variants']:
            assert set(m['variants'])=={'00','10','01','11'}
            for name,v in m['variants'].items():
                assert digest(ROOT/v['prediction'])==v['prediction_sha256']
                if name in ['00','11']:assert v['complete_json_matches_expected']
    assert len(same_json)==28 and summary['unchanged_all_metrics_maps']==29
    assert preserved+len(reconciled)==4760
    assert trace['summary']['before_missing']==293
    assert trace['comparison_sha256']==visual['comparison_sha256']==digest(args.comparison)
    assert visual['trace_sha256']==digest(args.trace)
    required={(m['map_id'],i) for m in comparison['maps'] for i in m['added_prediction_indices']+m['changed_prediction_indices']}
    assert {(c['map_id'],c['prediction_index']) for c in visual['cases']}==required
    assert all(c['source_visually_reviewed'] for c in visual['cases'])
    assert all(digest(ROOT/c['contact_sheet'])==c['contact_sheet_sha256'] for c in visual['cases'])
    python=args.python_log.read_text(encoding='utf-8-sig');node=args.node_log.read_text(encoding='utf-8-sig')
    count=int(re.search(r'Ran (\d+) tests',python)[1])
    assert count>=193 and '\nOK\n' in python and '\nFAILED' not in python
    assert '# tests 6' in node and '# pass 6' in node and '# fail 0' in node
    from venue_map_extraction.facility_labels import MODEL_SHA256,DEFAULT_MODEL
    assert digest(DEFAULT_MODEL)==MODEL_SHA256
    successful=[r for r in report['results'] if r['execution_status']=='succeeded']
    assert len(successful)==29
    for row in successful:
        assert row['diagnostics']['facilityOcr']==dict(status='enabled',model_sha256=MODEL_SHA256,runtime='1.32.0',provider='CPUExecutionProvider')
    assert sum(len(r['diagnostics'].get('facilityRejections',[])) for r in successful)==2
    for path,h in read(ROOT/'data/evaluations/development-foodweek-final-guarded-validation-2026-12-05.json')['artifacts'].items():
        if not path.startswith('outputs/'):assert digest(ROOT/path)==h,path
    interrupted=ROOT/'data/evaluations/development-ceatec-interrupted-2026-12-05.json';trial=read(interrupted)
    snapshot=read(ROOT/'data/evaluations/development-ceatec-trial-source-2026-12-05.json')
    assert hashlib.sha256(snapshot['text'].encode()).hexdigest()==snapshot['sha256']==trial['source_hashes'][snapshot['source']]
    assert all(h==report['source_hashes'][p] for p,h in trial['source_hashes'].items() if p!=snapshot['source'])
    assert len(trial['results'])==30 and trial['protocol']==report['protocol']
    assert {r['map_id'] for r in trial['results'] if r['execution_status']=='timeout'}=={'kpet-setec-2025','leadingage-2025'}
    trial_v3=rescore(interrupted,ROOT/'outputs/development-ceatec-recovery-2026-12-05',load_revision(ROOT/comparison['annotation_revision_index']))['after']
    artifacts=[args.report,args.comparison,args.trace,args.visual_review,args.python_log,args.node_log,interrupted,
        ROOT/'data/evaluations/development-ceatec-trial-source-2026-12-05.json',ROOT/'data/evaluations/development-ceatec-diagnosis-2026-12-05.json',
        ROOT/trace['errors'],ROOT/'tests/test_cad_frames.py',ROOT/'scripts/experiments/ceatec_recovery_ablation.py',
        ROOT/'scripts/experiments/ceatec_recovery_trace.py',ROOT/'scripts/experiments/ceatec_outline_diagnosis.py',ROOT/'scripts/render_ceatec_recovery_review.py',Path(__file__)]
    result=dict(date=report['date'],split='development',holdout_executed=False,independent_review_completed=False,
        baseline_commit='f095e03',source_hashes=report['source_hashes'],source_files_changed=changed,
        preserved_booth_json=preserved,reconciled_existing_predictions=reconciled,unchanged_complete_json_maps=same_json,
        existing_match_iou_changes=iou_changes,python_tests=count,node_tests=6,
        execution_status=dict(Counter(r['execution_status'] for r in report['results'])),
        max_elapsed_seconds=max(r['elapsed_seconds'] for r in report['results']),model_sha256=MODEL_SHA256,
        interrupted_attempt_v3=trial_v3,artifacts={p.resolve().relative_to(ROOT).as_posix():digest(p) for p in artifacts},
        checks=dict(same_v3=True,all30_executed=True,old_sources_verified_from_git=True,old_artifacts_unchanged=True,
            source_and_input_hashes_checked=True,full_on_off_json_replay=True,no_lost_truth=True,no_new_fp=True,no_new_overlap=True,
            unchanged_native_masks_keep_booth_json=True,all_prior_ids_and_halls_preserved=True,new_and_changed_sources_reviewed=True,
            all_293_omissions_traced=True,prior_timeout_attempt_preserved=True))
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['checks'],indent=2))


if __name__=='__main__':main()
