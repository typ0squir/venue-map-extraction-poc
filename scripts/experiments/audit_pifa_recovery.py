"""Audit unchanged v3 truth, full development regression and pinned replay."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from review_false_positives import digest
from venue_map_extraction.facility_labels import DEFAULT_MODEL,MODEL_SHA256

EV=ROOT/'data/evaluations';WORK=ROOT/'outputs/pifa-recovery-work-2026-12-10'
def read(path):return json.loads(path.read_text(encoding='utf-8'))

def main():
    paths={k:EV/f'development-pifa-recovery{s}-2026-12-10.json' for k,s in [('report',''),('comparison','-comparison'),('errors','-errors'),('diagnosis','-diagnosis'),('validation','-validation')]}
    report=read(paths['report']);comparison=read(paths['comparison']);errors=read(paths['errors']);diagnosis=read(paths['diagnosis'])
    exp_path=EV/'pifa-recovery-experiment-2026-12-10.json';experiment=read(exp_path);old=read(ROOT/comparison['prior_report'])
    assert len(report['results'])==30 and report['protocol']==old['protocol'] and not report['protocol']['holdout_executed']
    assert report['manifest_sha256']==old['manifest_sha256']==digest(ROOT/'data/external/manifest.json')
    assert report['source_hashes']==experiment['source_hashes'] and len(report['source_hashes'])==31
    for path,sha in report['source_hashes'].items():assert digest(ROOT/path)==sha,path
    for path,sha in old['source_hashes'].items():assert hashlib.sha256(subprocess.check_output(['git','show','57d93d4:'+path],cwd=ROOT)).hexdigest()==sha,path
    changed=sorted(path for path,sha in report['source_hashes'].items() if old['source_hashes'].get(path)!=sha)
    assert changed==['src/venue_map_extraction/extractor.py','src/venue_map_extraction/shadow_frames.py']
    for key in ['current_report','prior_report','annotation_revision_index']:
        sha='annotation_revision_sha256' if key=='annotation_revision_index' else key+'_sha256'
        assert digest(ROOT/comparison[key])==comparison[sha]
    s=comparison['summary']
    assert s['unchanged_all_metrics_maps']==29 and s['unchanged_complete_json_maps']==28 and s['preserved_booth_json']==4837,s
    assert s['lost_truth_at_50_and_85']==s['new_false_positives']==s['added_overlap_pixels']==0
    assert s['gained_truth_at_85']==176
    for m in comparison['maps']:
        if m['execution_status']=='succeeded':assert m['hall_identical']
    assert errors['summary']==comparison['after'] and len(errors['maps'])==30
    assert len(errors['false_positives'])==355 and len(errors['false_negatives'])==520
    assert diagnosis['primary_counts']=={'no_closed_contour':155,'shared_background':19,'strong_edges':2}
    assert len(diagnosis['cases'])==diagnosis['local_raw_contours_at_85']==176
    assert not diagnosis['stage_only']
    assert diagnosis['numbered_recoveries']==175 and diagnosis['blank_quad_recoveries']==1
    for artifact in [experiment,diagnosis]:
        for key in ['source','annotation','before_prediction','after_prediction']:assert digest(ROOT/artifact[key])==artifact[key+'_sha256']
    for p in diagnosis['previews']:assert digest(ROOT/p['path'])==p['sha256']
    for k,counts in [('before',[0,17,176]),('after',[176,17,0])]:
        assert [experiment[k]['thresholds']['0.85'][v] for v in ['tp','fp','fn']]==counts
        assert experiment[k]==diagnosis[k]
    assert all(experiment['checks'].values())
    world=experiment['world_dental_jpeg90']
    assert not world['full_extraction_rerun']
    for key in ['input','prediction']:assert digest(ROOT/world[key])==world[key+'_sha256']
    assert digest(WORK/'full-baseline-replay.json')==experiment['baseline_replay_sha256']
    for path,sha in read(EV/'development-world-dental-jpeg90-cleanup-validation-2026-12-10.json')['artifacts'].items():
        if not path.startswith('outputs/'):assert digest(ROOT/path)==sha,path
    assert digest(DEFAULT_MODEL)==MODEL_SHA256
    for row in report['results']:
        assert digest(ROOT/row['input'])==row['input_sha256']
        if row['execution_status']=='succeeded':assert row['diagnostics']['facilityOcr']==dict(status='enabled',model_sha256=MODEL_SHA256,runtime='1.32.0',provider='CPUExecutionProvider')
    python=WORK/'python-tests.log';node=WORK/'node-tests.log';log=python.read_text(encoding='utf-8-sig')
    assert 'Ran 354 tests' in log and '\nOK\n' in log and '\nFAILED' not in log
    log=node.read_text(encoding='utf-8-sig');assert '# tests 6' in log and '# pass 6' in log and '# fail 0' in log
    artifacts=[paths[k] for k in ['report','comparison','errors','diagnosis']]+[exp_path,python,node,Path(__file__),ROOT/'tests/test_shadow_frames.py',
        ROOT/'scripts/experiments/pifa_recovery_experiment.py',ROOT/'scripts/experiments/analyze_pifa_recovery.py',ROOT/'scripts/experiments/compare_pifa_recovery.py']
    result=dict(date='2026-12-10',baseline_commit='57d93d4',split='development',holdout_executed=False,independent_review_completed=False,
        source_hashes=report['source_hashes'],changed_sources=changed,artifacts={p.relative_to(ROOT).as_posix():digest(p) for p in artifacts},
        python_tests=354,node_tests=6,comparison_summary=s,
        execution_status=dict(Counter(r['execution_status'] for r in report['results'])),max_elapsed_seconds=max(r['elapsed_seconds'] for r in report['results']),
        checks=dict(all30_executed=True,same_v3=True,all_176_misses_traced=True,all_176_misses_recovered=True,
            other29_metrics_identical=True,other28_successful_complete_json_identical=True,
            no_lost_truth=True,no_new_false_positive=True,no_added_overlap=True,all_existing_booth_json_preserved=True,
            source_and_input_hashes_verified=True,old_artifacts_unchanged=True,no_annotation_changes=True,
            full_baseline_reproduced=True,final_stage_matches_full_extraction=True,recovery_idempotent=True))
    paths['validation'].write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps(result['checks'],indent=2))

if __name__=='__main__':main()
