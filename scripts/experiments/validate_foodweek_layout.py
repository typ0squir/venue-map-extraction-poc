"""Verify frozen inputs, both-threshold regressions and saved test evidence."""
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


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report',type=Path,required=True)
    parser.add_argument('--run-dir',type=Path,required=True)
    parser.add_argument('--comparison',type=Path,required=True)
    parser.add_argument('--trace',type=Path,required=True)
    parser.add_argument('--visual-review',type=Path,required=True)
    parser.add_argument('--python-log',type=Path,required=True)
    parser.add_argument('--node-log',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();report=read(args.report);comparison=read(args.comparison);trace=read(args.trace)
    previous=read(ROOT/comparison['prior_report'])
    assert len(report['results'])==30 and report['protocol']['holdout_executed'] is False
    assert comparison['replay_executed'] and trace['instrumented_all_passes_equal_control']
    for path,h in report['source_hashes'].items():assert digest(ROOT/path)==h,path
    for path,h in previous['source_hashes'].items():
        frozen=subprocess.check_output(['git','show','98a31c0:'+path],cwd=ROOT)
        assert hashlib.sha256(frozen).hexdigest()==h,path
    changed=[p for p,h in report['source_hashes'].items() if previous['source_hashes'][p]!=h]
    assert changed==['src/venue_map_extraction/outlined_booths.py']
    assert comparison['summary']['lost_truth_ids']=={'0.5':0,'0.85':0}
    assert comparison['summary']['added_overlap_pixels']==0
    python_log=args.python_log.read_text(encoding='utf-8-sig');node_log=args.node_log.read_text(encoding='utf-8-sig')
    assert 'Ran 148 tests' in python_log and '\nOK\n' in python_log and '\nFAILED' not in python_log
    assert '# tests 6' in node_log and '# pass 6' in node_log and '# fail 0' in node_log
    iou_changes=[];preserved_json=0;pending=None
    for row in comparison['maps']:
        if row['execution_status']=='succeeded':
            key=row['map_id'];prior=read(ROOT/'outputs/development-foodweek-layout-accepted-2026-12-05'/key/'booths.json')
            current=read(args.run_dir/key/'booths.json')
            assert prior['hall']==current['hall'],key
            for pair in row['prediction_correspondence']:
                assert current['booths'][pair['current']]==prior['booths'][pair['prior']],(key,pair)
                preserved_json+=1
            if key=='foodweek-2025':
                assert prior['booths'][59]==current['booths'][59] and current['booths'][59]['id']=='booth_60'
                pending=dict(candidate_index=59,booth_id='booth_60',complete_json_unchanged=True,adjudication='still_unresolved')
        old={m['truth_id']:m for m in row['before']['thresholds']['0.85']['matches']}
        new={m['truth_id']:m for m in row['after']['thresholds']['0.85']['matches']}
        for tid in old.keys()&new.keys():
            if abs(old[tid]['iou']-new[tid]['iou'])>1e-12:
                iou_changes.append(dict(map_id=row['map_id'],truth_id=tid,before=old[tid]['iou'],after=new[tid]['iou']))
    artifacts=[args.report,args.comparison,args.trace,args.visual_review,args.python_log,args.node_log,
        ROOT/'tests/test_outline_layout.py',ROOT/'scripts/experiments/foodweek_layout_ablation.py',
        ROOT/'scripts/experiments/foodweek_layout_trace.py',Path(__file__).resolve(),
        ROOT/'scripts/render_foodweek_layout_review.py',
        ROOT/'data/evaluations/development-foodweek-layout-errors-2026-12-05.json',
        ROOT/'data/evaluations/development-foodweek-layout-initial-2026-12-05.json',
        ROOT/'data/evaluations/development-foodweek-layout-diagnosis-2026-12-05.json',
        ROOT/'scripts/experiments/foodweek_layout_diagnosis.py']
    prior_validation=read(ROOT/'data/evaluations/development-foodweek-background-validation-2026-12-05.json')
    prior_checked={p:h for p,h in prior_validation['artifacts'].items() if not p.startswith('outputs/')}
    for path,h in prior_checked.items():assert digest(ROOT/path)==h,path
    visual=read(args.visual_review)
    assert visual['comparison_sha256']==digest(args.comparison)
    assert visual['trace_sha256']==digest(args.trace)
    assert len(visual['cases'])==comparison['summary']['added_predictions']==63
    assert all(c['source_visually_reviewed'] for c in visual['cases']+visual['remaining_foodweek'])
    diagnosis=read(ROOT/'data/evaluations/development-foodweek-layout-diagnosis-2026-12-05.json')
    assert diagnosis['comparison_sha256']==digest(args.comparison)
    assert diagnosis['summary']=={'repetition_or_size_gate':{'before':43,'recovered':31},
        'selected_outline_blocked_or_mismatched':{'before':8,'recovered':8}}
    initial=read(ROOT/'data/evaluations/development-foodweek-layout-initial-2026-12-05.json')
    for path,source in initial['modified_source_snapshot'].items():
        assert hashlib.sha256(source.encode('utf-8')).hexdigest()==initial['source_hashes'][path]
    initial_rows={m['map_id']:m for m in initial['results']}
    for row in report['results']:
        assert row['execution_status']==initial_rows[row['map_id']]['execution_status']
        assert row.get('prediction_sha256')==initial_rows[row['map_id']].get('prediction_sha256')
    result=dict(date=report['date'],split='development',holdout_executed=False,independent_review_completed=False,
        work_start_commit=report['extractor_commit'],evaluated_source_hashes=report['source_hashes'],changed_production_files=changed,
        manifest_sha256=report['manifest_sha256'],revision_index=comparison['annotation_revision_index'],
        revision_index_sha256=comparison['annotation_revision_sha256'],scorer_unchanged=True,
        prior_sources_verified_against_git_commit='98a31c0',prior_tracked_artifacts_verified=prior_checked,
        artifacts={p.resolve().relative_to(ROOT).as_posix():digest(p) for p in artifacts},
        python_tests_passed=148,node_tests_passed=6,
        test_commands=['python -X utf8 -m unittest discover -s tests -v','node --test tests/test_editor.cjs'],
        full_development_rerun_maps=len(report['results']),
        full_development_execution_status=dict(Counter(r['execution_status'] for r in report['results'])),
        full_development_max_elapsed_seconds=max(r['elapsed_seconds'] for r in report['results']),
        before_v3=comparison['before'],after_v3=comparison['after'],geometry=comparison['summary'],
        existing_booth_json_preserved_count=preserved_json,existing_hall_metadata_unchanged=True,foodweek_pending=pending,
        existing_match_iou_changes=iou_changes,existing_match_iou_lower_count=sum(c['after']<c['before'] for c in iou_changes),
        foodweek_omissions=trace['summary'],visual_review_summary=visual['summary'],
        targeted_foodweek_cases=diagnosis['summary'],initial_final_prediction_hashes_identical=True,
        limitations=['Development-only tuning; independent annotations/holdout validation remain pending.',
            'The raw execution report scores v1; this comparison and validation rescore both stages against v3.',
            'The initial full run is retained with its source; no map is excluded and the timeout remains 90 seconds.',
            'Two newly detected Food Week numbered regions have no v3 reference and remain scored as FP, with source/annotation review pending.'])
    args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:result[k] for k in ['full_development_execution_status','full_development_max_elapsed_seconds','geometry','existing_match_iou_lower_count']},indent=2))


if __name__=='__main__':main()
