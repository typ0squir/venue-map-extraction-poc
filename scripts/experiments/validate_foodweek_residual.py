"""Audit the full residual recovery run, frozen v3, replay and review evidence."""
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


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ['report','run-dir','comparison','trace','visual-review','python-log','node-log','output']:
        parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args()
    for name,value in vars(args).items():setattr(args,name,value.resolve())
    report=read(args.report);comparison=read(args.comparison);trace=read(args.trace)
    previous=read(ROOT/comparison['prior_report']);visual=read(args.visual_review)
    assert len(report['results'])==30 and not report['protocol']['holdout_executed']
    assert comparison['replay_executed'] and trace['instrumented_all_passes_equal_control']
    for path,h in report['source_hashes'].items():assert digest(ROOT/path)==h,path
    for path,h in previous['source_hashes'].items():
        frozen=subprocess.check_output(['git','show','8aa05e0:'+path],cwd=ROOT)
        assert hashlib.sha256(frozen).hexdigest()==h,path
    changed=[p for p,h in report['source_hashes'].items() if previous['source_hashes'][p]!=h]
    assert changed==['src/venue_map_extraction/extractor.py','src/venue_map_extraction/outlined_booths.py']
    assert comparison['summary']['lost_truth_ids']=={'0.5':0,'0.85':0}
    assert comparison['summary']['added_overlap_pixels']==0
    python_log=args.python_log.read_text(encoding='utf-8-sig');node_log=args.node_log.read_text(encoding='utf-8-sig')
    assert 'Ran 159 tests' in python_log and '\nOK\n' in python_log and '\nFAILED' not in python_log
    assert '# tests 6' in node_log and '# pass 6' in node_log and '# fail 0' in node_log
    preserved=0;iou_changes=[]
    for item in comparison['maps']:
        if item['execution_status']=='succeeded':
            old=read(ROOT/'outputs/development-foodweek-layout-accepted-2026-12-05'/item['map_id']/'booths.json')
            new=read(args.run_dir/item['map_id']/'booths.json')
            assert old['hall']==new['hall'],item['map_id']
            assert len(item['prediction_correspondence'])==len(old['booths'])
            for pair in item['prediction_correspondence']:
                assert old['booths'][pair['prior']]==new['booths'][pair['current']],(item['map_id'],pair)
                preserved+=1
        old_matches={m['truth_id']:m for m in item['before']['thresholds']['0.85']['matches']}
        new_matches={m['truth_id']:m for m in item['after']['thresholds']['0.85']['matches']}
        for tid in old_matches.keys()&new_matches.keys():
            if abs(old_matches[tid]['iou']-new_matches[tid]['iou'])>1e-12:
                iou_changes.append(dict(map_id=item['map_id'],truth_id=tid,before=old_matches[tid]['iou'],after=new_matches[tid]['iou']))
    assert not iou_changes
    assert visual['comparison_sha256']==digest(args.comparison) and visual['trace_sha256']==digest(args.trace)
    assert len(visual['cases'])==comparison['summary']['added_predictions']
    assert all(c['source_visually_reviewed'] for c in visual['cases']+visual['remaining_foodweek'])
    assert len(visual['remaining_foodweek'])==trace['summary']['after_missing']
    initial=read(ROOT/'data/evaluations/development-foodweek-residual-initial-2026-12-05.json')
    for path,source in initial['modified_source_snapshot'].items():
        assert hashlib.sha256(source.encode('utf-8')).hexdigest()==initial['source_hashes'][path]
    initial_rows={r['map_id']:r for r in initial['results']}
    same_predictions=all(r.get('prediction_sha256')==initial_rows[r['map_id']].get('prediction_sha256') for r in report['results'])
    ordering_path=ROOT/'data/evaluations/development-foodweek-residual-ordering-2026-12-05.json'
    ordering=read(ordering_path)
    for path,source in ordering['modified_source_snapshot'].items():
        assert hashlib.sha256(source.encode('utf-8')).hexdigest()==ordering['source_hashes'][path]
    ordering_rows={r['map_id']:r for r in ordering['results']}
    for row in report['results']:
        assert row['execution_status']==ordering_rows[row['map_id']]['execution_status']
        for threshold in ['0.5','0.85']:
            for field in ['tp','fp','fn']:
                assert row['metrics']['thresholds'][threshold][field]==ordering_rows[row['map_id']]['metrics']['thresholds'][threshold][field]
    revision_path=ROOT/'data/annotations/revisions/2026-12-05-foodweek-source-review/index.json'
    revision=load_revision(revision_path)
    before_v4=rescore(ROOT/comparison['prior_report'],ROOT/'outputs/development-foodweek-layout-accepted-2026-12-05',revision)
    after_v4=rescore(args.report,args.run_dir,revision)
    artifacts=[args.report,args.comparison,args.trace,args.visual_review,args.python_log,args.node_log,Path(__file__).resolve(),
        ROOT/'tests/test_outline_residual.py',ROOT/'scripts/experiments/foodweek_residual_ablation.py',
        ROOT/'scripts/experiments/foodweek_residual_trace.py',ROOT/'scripts/render_foodweek_residual_review.py',
        ROOT/'data/evaluations/development-foodweek-residual-errors-2026-12-05.json',
        ROOT/'data/evaluations/development-foodweek-residual-initial-2026-12-05.json',
        ordering_path,
        ROOT/'data/evaluations/foodweek-numbered-source-review-2026-12-05.json']
    baseline=read(ROOT/'data/evaluations/development-foodweek-layout-validation-2026-12-05.json')
    prior_checked={p:h for p,h in baseline['artifacts'].items() if not p.startswith('outputs/')}
    for path,h in prior_checked.items():assert digest(ROOT/path)==h,path
    result=dict(date=report['date'],split='development',holdout_executed=False,independent_review_completed=False,
        baseline_commit='8aa05e0',work_start_commit=report['extractor_commit'],source_hashes=report['source_hashes'],
        changed_production_files=changed,manifest_sha256=report['manifest_sha256'],
        revision_index=comparison['annotation_revision_index'],revision_index_sha256=comparison['annotation_revision_sha256'],
        scorer_unchanged=True,prior_tracked_artifacts_verified=prior_checked,
        artifacts={p.resolve().relative_to(ROOT).as_posix():digest(p) for p in artifacts},
        python_tests_passed=159,node_tests_passed=6,
        test_commands=['python -X utf8 -m unittest discover -s tests -v','node --test tests/test_editor.cjs'],
        full_development_rerun_maps=30,execution_status=dict(Counter(r['execution_status'] for r in report['results'])),
        max_elapsed_seconds=max(r['elapsed_seconds'] for r in report['results']),
        before_v3=comparison['before'],after_v3=comparison['after'],geometry=comparison['summary'],
        existing_booth_json_preserved_count=preserved,existing_hall_metadata_unchanged=True,existing_match_iou_changes=iou_changes,
        foodweek_omissions=trace['summary'],visual_review_summary=visual['summary'],
        initial_final_prediction_hashes_identical=same_predictions,
        ordering_fix_preserves_intermediate_tp_fp_fn=True,
        supplemental_v4=dict(index=revision_path.relative_to(ROOT).as_posix(),index_sha256=digest(revision_path),
            before=before_v4['after'],after=after_v4['after'],
            foodweek_before=next(m['after'] for m in before_v4['changed_maps'] if m['map_id']=='foodweek-2025'),
            foodweek_after=next(m['after'] for m in after_v4['changed_maps'] if m['map_id']=='foodweek-2025')),
        limitations=['Development-only tuning; independent review and holdout validation remain pending.',
            'Raw run report is v1. Primary comparisons rescore both stages against the unchanged v3.',
            'Food Week S0901/S0902 remain FP under v3; v4 figures are explicitly supplemental.',
            'CEATEC two numbered lounges are confirmed new non-booth false positives, not missing annotations.',
            'Food Week residual rotated frames, typography and annotation-unit questions remain unresolved.'])
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:result[k] for k in ['execution_status','max_elapsed_seconds','geometry','existing_booth_json_preserved_count']},indent=2))


if __name__=='__main__':main()
