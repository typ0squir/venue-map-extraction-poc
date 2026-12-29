"""Audit frozen v3, full 30-map regression, source bytes and both target fixes."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from review_false_positives import digest
from review_false_positives import load_revision
from rescore_annotation_revision import rescore
from venue_map_extraction.facility_labels import DEFAULT_MODEL,MODEL_SHA256

EV=ROOT/'data/evaluations';WORK=ROOT/'outputs/pifa-cleanup-work-2026-12-11'
def read(path):return json.loads(path.read_text(encoding='utf-8'))
def verify(ref):assert digest(ROOT/ref['path'])==ref['sha256'],ref['path']
def counts(metrics):return [metrics['thresholds']['0.85'][k] for k in ['tp','fp','fn']]


def main():
    paths={k:EV/f'development-pifa-cleanup{s}-2026-12-11.json' for k,s in [('report',''),('comparison','-comparison'),('errors','-errors'),('diagnosis','-diagnosis'),('validation','-validation')]}
    report=read(paths['report']);comparison=read(paths['comparison']);errors=read(paths['errors']);diagnosis=read(paths['diagnosis'])
    exp_path=EV/'pifa-cleanup-experiment-2026-12-11.json';experiment=read(exp_path);old=read(ROOT/comparison['prior_report'])
    assert len(report['results'])==30 and report['protocol']==dict(old['protocol'],time_limit_seconds=180.) and not report['protocol']['holdout_executed']
    assert old['protocol']['time_limit_seconds']==90.
    assert report['execution']==dict(workers=2,opencv_threads=22,opencv_thread_environment=None)
    assert experiment['opencv_threads']==22
    assert report['manifest_sha256']==old['manifest_sha256']==digest(ROOT/'data/external/manifest.json')
    assert report['source_hashes']==experiment['source_hashes'] and len(report['source_hashes'])==32
    parallel_path=EV/'development-pifa-cleanup-parallel-attempt-2026-12-11.json';parallel=read(parallel_path)
    assert len(parallel['results'])==30 and parallel['source_hashes']==report['source_hashes'] and parallel['protocol']==old['protocol']
    parallel_v3=rescore(parallel_path,ROOT/'outputs/development-pifa-cleanup-2026-12-11',load_revision(ROOT/'data/annotations/revisions/2026-12-03-pending-review/index.json'))['after']
    for path,sha in report['source_hashes'].items():assert digest(ROOT/path)==sha,path
    for path,sha in old['source_hashes'].items():assert hashlib.sha256(subprocess.check_output(['git','show','b8b4ae9:'+path],cwd=ROOT)).hexdigest()==sha,path
    changed=sorted(path for path,sha in report['source_hashes'].items() if old['source_hashes'].get(path)!=sha)
    assert changed==['src/venue_map_extraction/extractor.py','src/venue_map_extraction/page_banners.py','src/venue_map_extraction/shadow_frames.py']
    for key in ['current_report','prior_report','annotation_revision_index']:
        sha='annotation_revision_sha256' if key=='annotation_revision_index' else key+'_sha256'
        assert digest(ROOT/comparison[key])==comparison[sha]
    s=comparison['summary']
    assert s['unchanged_all_metrics_maps']==29 and s['unchanged_complete_json_maps']==28 and s['preserved_booth_json']==4996,s
    assert s['lost_truth_at_50_and_85']==s['new_false_positives']==s['added_overlap_pixels']==s['gained_truth_at_85']==0
    assert s['removed_false_positives']==17 and s['removed_overlap_pixels']==133
    for row in comparison['maps']:
        if row['execution_status']=='succeeded':assert row['hall_identical']
        assert not row['added_ids'] and not row['modified_ids']
    assert errors['summary']==comparison['after'] and len(errors['maps'])==30
    assert len(errors['false_positives'])==338 and len(errors['false_negatives'])==520
    assert len(diagnosis['false_positives'])==17 and len(diagnosis['scaled_misses'])==2 and diagnosis['preserved_original_booth_json']==176
    for key in ['source','annotation','before_prediction','after_prediction','scaled_input','scaled_before_prediction','scaled_after_prediction']:verify(diagnosis[key])
    for ref in diagnosis['previews']:verify(ref)
    assert {c['truth_id'] for c in diagnosis['scaled_misses']}=={'1824','2032'}
    for case in diagnosis['scaled_misses']:
        assert case['before_source_candidate']['light_surface']<.65
        assert case['after_source_candidate']['caption_background']['light_fraction']>=.9
        assert case['after_match']['iou']>=.85
    for name,full in experiment['full_pipeline'].items():
        for key in ['input','before_prediction','after_prediction']:verify(full[key])
        assert counts(full['before'])==([176,17,0] if name=='original' else [174,17,2])
        assert counts(full['after'])==[176,0,0] and full['after']['overlap_pixels']==0
        assert full['hall_identical'] and not full['lost_truth']
        assert full['preserved_matched_geometry']==(176 if name=='original' else 174)
        assert counts(full['ablations']['background_only'])==[176,17,0]
        assert counts(full['ablations']['banner_only'])==([176,0,0] if name=='original' else [174,0,2])
    original_path=ROOT/'outputs/development-pifa-cleanup-extended-2026-12-11/pifa-2025/booths.json'
    assert read(original_path)==read(ROOT/experiment['full_pipeline']['original']['after_prediction']['path'])
    assert all(experiment['checks'].values())
    for case in experiment['stage_only_sensitivity']:assert counts(case['after'])==[176,0,0],case['name']
    for key in ['source','annotation']:verify(experiment[key])
    world=experiment['world_dental_jpeg90'];assert not world['full_extraction_rerun']
    for key in ['input','prediction']:verify(world[key])
    runtime_path=EV/'pifa-cleanup-runtime-2026-12-11.json';runtime=read(runtime_path)
    assert runtime['source_hashes']==report['source_hashes'] and runtime['complete_json_identical']
    assert all(runtime['within_90_seconds'].values())
    for key in ['source','reference_prediction']:verify(runtime[key])
    thread_path=EV/'pifa-cleanup-runtime-thread1-2026-12-11.json';thread=read(thread_path)
    assert thread['source_hashes']==report['source_hashes'] and thread['complete_json_identical'] and thread['opencv_threads']==1
    assert thread['within_90_seconds']['current']
    for key in ['source','reference_prediction']:verify(thread[key])
    prior_validation=read(EV/'development-pifa-recovery-validation-2026-12-10.json')
    for path,sha in prior_validation['artifacts'].items():
        if path.startswith(('data/evaluations/','scripts/experiments/')):assert digest(ROOT/path)==sha,path
    assert digest(DEFAULT_MODEL)==MODEL_SHA256
    for row in report['results']:
        assert digest(ROOT/row['input'])==row['input_sha256']
        if row['execution_status']=='succeeded':assert row['diagnostics']['facilityOcr']==dict(status='enabled',model_sha256=MODEL_SHA256,runtime='1.32.0',provider='CPUExecutionProvider')
    python=WORK/'python-tests.log';node=WORK/'node-tests.log';log=python.read_text(encoding='utf-8-sig')
    assert 'Ran 367 tests' in log and '\nOK\n' in log and '\nFAILED' not in log
    log=node.read_text(encoding='utf-8-sig');assert '# tests 6' in log and '# pass 6' in log and '# fail 0' in log
    artifacts=[paths[k] for k in ['report','comparison','errors','diagnosis']]+[exp_path,parallel_path,runtime_path,thread_path,python,node,Path(__file__),ROOT/'scripts/evaluate_development.py',
        ROOT/'tests/test_shadow_frames.py',ROOT/'tests/test_page_banners.py',
        ROOT/'scripts/experiments/pifa_cleanup_experiment.py',ROOT/'scripts/experiments/pifa_cleanup_runtime.py',ROOT/'scripts/experiments/analyze_pifa_cleanup.py',ROOT/'scripts/experiments/compare_pifa_cleanup.py']
    result=dict(date='2026-12-11',baseline_commit='b8b4ae9',split='development',holdout_executed=False,independent_review_completed=False,
        source_hashes=report['source_hashes'],changed_sources=changed,artifacts={p.relative_to(ROOT).as_posix():digest(p) for p in artifacts},
        python_tests=367,node_tests=6,comparison_summary=s,
        execution_workers=2,opencv_threads=22,extended_timeout_seconds=180,parallel_attempt=dict(report=parallel_path.relative_to(ROOT).as_posix(),sha256=digest(parallel_path),workers=2,
            summary_v3=parallel_v3,statuses=dict(Counter(r['execution_status'] for r in parallel['results'])),
            note='Preserved initial 90-second run including both timeouts. Functional accuracy rerun retains two workers/default OpenCV threads, frozen extraction code, inputs and v3, but extends the deadline to 180 seconds. No map excluded; not evidence of 90-second compliance.'),
        serial_foodweek_runtime=runtime,single_thread_foodweek_runtime=thread,
        execution_status=dict(Counter(r['execution_status'] for r in report['results'])),max_elapsed_seconds=max(r['elapsed_seconds'] for r in report['results']),
        checks=dict(all30_executed=True,same_v3=True,all17_source_fragments_removed=True,both_scaled_misses_recovered=True,
            other29_metrics_identical=True,other28_successful_complete_json_identical=True,
            no_lost_truth=True,no_new_false_positive=True,no_added_overlap=True,all4996_retained_booth_json_preserved=True,
            source_and_input_hashes_verified=True,old_reports_and_experiments_unchanged=True,no_annotation_changes=True,
            full_baselines_reproduced=True,stages_match_full_extraction=True,idempotent=True))
    paths['validation'].write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps(result['checks'],indent=2))


if __name__=='__main__':main()
