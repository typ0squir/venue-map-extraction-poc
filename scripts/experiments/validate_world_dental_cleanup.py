"""Validate frozen source/input/reference hashes, regression and source review."""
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
from review_false_positives import digest


def read(p):return json.loads(p.read_text(encoding='utf-8'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ['report','run-dir','comparison','diagnosis','visual-review','python-log','node-log','output']:
        parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();report=read(args.report);comparison=read(args.comparison)
    diagnosis=read(args.diagnosis);visual=read(args.visual_review);old=read(ROOT/comparison['prior_report'])
    assert len(report['results'])==30 and report['protocol']==old['protocol']
    assert not report['protocol']['holdout_executed']
    for name in ['current_report','prior_report','annotation_revision_index']:
        key='annotation_revision_sha256' if name=='annotation_revision_index' else name+'_sha256'
        assert comparison[key]==digest(ROOT/comparison[name])
    assert report['manifest_sha256']==old['manifest_sha256']==digest(ROOT/'data/external/manifest.json')
    for path,h in report['source_hashes'].items():assert digest(ROOT/path)==h,path
    for path,h in old['source_hashes'].items():
        assert hashlib.sha256(subprocess.check_output(['git','show','094b752:'+path],cwd=ROOT)).hexdigest()==h,path
    changed=sorted(p for p,h in report['source_hashes'].items() if old['source_hashes'].get(p)!=h)
    assert changed==['src/venue_map_extraction/colored_drawing_filter.py','src/venue_map_extraction/colored_frame_reconciliation.py','src/venue_map_extraction/extractor.py']
    summary=comparison['summary'];assert comparison['replay_executed'] and summary['replay_maps']==1
    assert summary['lost_truth_ids']=={'0.5':0,'0.85':0}
    assert summary['new_false_positives']==summary['added_overlap_pixels']==summary['added_predictions']==0
    assert summary['unchanged_all_metrics_maps']==29
    old_rows={r['map_id']:r for r in old['results']};same=[];preserved=0;ious=[];representation_changes=[]
    for row in report['results']:
        for key in ['input_sha256','annotation_sha256','execution_status']:assert row[key]==old_rows[row['map_id']][key]
        assert digest(ROOT/row['input'])==row['input_sha256']
        if row['execution_status']=='succeeded':assert digest(args.run_dir/row['map_id']/'booths.json')==row['prediction_sha256']
    for m in comparison['maps']:
        if m['execution_status']=='succeeded':
            before=read(ROOT/'outputs/development-world-dental-final-2026-12-08'/m['map_id']/'booths.json')
            after=read(args.run_dir/m['map_id']/'booths.json')
            assert before['hall']==after['hall']
            assert len({b['id'] for b in after['booths']})==len(after['booths'])
            if before==after:same.append(m['map_id'])
            for pair in m['prediction_correspondence']:
                a=before['booths'][pair['prior']];b=after['booths'][pair['current']]
                assert a['id']==b['id']
                if a==b:preserved+=1
                elif pair['native_mask_equal']:
                    representation_changes.append(dict(map_id=m['map_id'],booth_id=b['id'],pair=pair))
        for threshold in ['0.5','0.85']:
            previous={a['truth_id']:a for a in m['before']['thresholds'][threshold]['matches']}
            for a in m['after']['thresholds'][threshold]['matches']:
                p=previous.get(a['truth_id'])
                if p and abs(p['iou']-a['iou'])>1e-12:
                    ious.append(dict(map_id=m['map_id'],truth_id=a['truth_id'],threshold=threshold,before=p['iou'],after=a['iou']))
        for name,v in m['variants'].items():
            assert digest(ROOT/v['prediction'])==v['prediction_sha256']
            if name in ['00','11']:assert v['complete_json_matches_expected']
    assert len(same)==28
    assert summary['changed_native_masks']==2 and summary['removed_prior_false_positives']==72
    assert not representation_changes
    world=next(m for m in comparison['maps'] if m['map_id']=='world-dental-2025')
    assert set(world['variants'])=={'00','10','01','11'}
    assert [world['after']['thresholds']['0.85'][k] for k in ['tp','fp','fn']]==[276,39,0]
    assert world['after']['out_of_bounds_predictions']==0
    assert diagnosis['summary']['reviewed']==111 and diagnosis['summary']['removed']==72 and diagnosis['summary']['retained']==39
    assert diagnosis['source_only_replay_matches'] and diagnosis['filter_idempotent'] and diagnosis['precision_stage_idempotent']
    repeat=diagnosis['combined_reapplication']
    assert not repeat['complete_json_equal'] and repeat['changed_booth_ids']==['booth_126']
    assert digest(ROOT/repeat['prediction'])==repeat['prediction_sha256']
    assert [repeat['metrics']['thresholds']['0.85'][k] for k in ['tp','fp','fn']]==[276,39,0]
    repeated_match=next(a for a in repeat['metrics']['thresholds']['0.85']['matches'] if a['truth_id']=='region-217')
    original_match=next(a for a in world['after']['thresholds']['0.85']['matches'] if a['truth_id']=='region-217')
    assert repeated_match['iou']>original_match['iou']
    assert diagnosis['comparison_sha256']==visual['comparison_sha256']==digest(args.comparison)
    assert visual['diagnosis_sha256']==digest(args.diagnosis)
    for name in ['errors','source_review','input']:
        assert diagnosis[name+'_sha256']==digest(ROOT/diagnosis[name])
    reviewed=read(ROOT/diagnosis['source_review'])
    for c in reviewed['cases']:
        assert c['source_visually_reviewed'] and digest(ROOT/c['contact_sheet'])==c['contact_sheet_sha256']
    assert len(reviewed['cases'])==111
    assert {a['truth_id'] for a in diagnosis['precision_changes']}=={'2A','13A'}
    assert all(a['after']['iou']>a['before']['iou'] for a in diagnosis['precision_changes'])
    required={(m['map_id'],i) for m in comparison['maps'] for i in m.get('changed_booth_json_indices',[])+m['added_prediction_indices']}
    assert {(c['map_id'],c['prediction_index']) for c in visual['cases']}==required
    for c in visual['cases']:
        assert c['source_visually_reviewed'] and c['max_iou']>=.85
        assert digest(ROOT/c['contact_sheet'])==c['contact_sheet_sha256']
    for path,h in read(ROOT/'data/evaluations/development-world-dental-validation-2026-12-08.json')['artifacts'].items():
        if not path.startswith('outputs/'):assert digest(ROOT/path)==h,path
    python=args.python_log.read_text(encoding='utf-8-sig');node=args.node_log.read_text(encoding='utf-8-sig')
    count=int(re.search(r'Ran (\d+) tests',python)[1]);assert count==279 and '\nOK\n' in python and '\nFAILED' not in python
    assert '# tests 6' in node and '# pass 6' in node and '# fail 0' in node
    from venue_map_extraction.facility_labels import MODEL_SHA256,DEFAULT_MODEL
    assert digest(DEFAULT_MODEL)==MODEL_SHA256
    successful=[r for r in report['results'] if r['execution_status']=='succeeded'];assert len(successful)==29
    for row in successful:assert row['diagnostics']['facilityOcr']==dict(status='enabled',model_sha256=MODEL_SHA256,runtime='1.32.0',provider='CPUExecutionProvider')
    artifacts=[args.report,args.comparison,args.diagnosis,args.visual_review,args.python_log,args.node_log,ROOT/diagnosis['errors'],
        ROOT/'tests/test_colored_drawing_filter.py',ROOT/'tests/test_colored_frame_precision.py',ROOT/diagnosis['source_review'],ROOT/'scripts/experiments/world_dental_cleanup_ablation.py',
        ROOT/'scripts/experiments/world_dental_cleanup_diagnosis.py',ROOT/'scripts/render_world_dental_cleanup_review.py',Path(__file__)]
    result=dict(date=report['date'],split='development',holdout_executed=False,independent_review_completed=False,
        baseline_commit='094b752',source_hashes=report['source_hashes'],source_files_changed=changed,
        preserved_booth_json=preserved,unchanged_complete_json_maps=same,existing_match_iou_changes=ious,unchanged_mask_representation_changes=representation_changes,
        python_tests=count,node_tests=6,execution_status=dict(Counter(r['execution_status'] for r in report['results'])),
        max_elapsed_seconds=max(r['elapsed_seconds'] for r in report['results']),model_sha256=MODEL_SHA256,
        artifacts={p.resolve().relative_to(ROOT).as_posix():digest(p) for p in artifacts},
        limitations=dict(combined_reapplication_not_idempotent=repeat['changed_booth_ids']),
        checks=dict(same_v3=True,all30_executed=True,old_sources_verified_from_git=True,old_artifacts_unchanged=True,
            source_and_input_hashes_checked=True,four_variant_replay=True,no_lost_truth=True,no_new_overlap=True,
            no_new_false_positive=True,unchanged_mask_representation_changes_recorded=True,retained_ids_and_halls_preserved=True,
            all_final_ids_unique=True,all_changed_sources_reviewed=True,both_imprecise_boundaries_improved=True,
            all_111_prior_extras_accounted=True,no_annotation_changes=True,individual_stages_idempotent=True,
            combined_reapplication_difference_recorded=True))
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['checks'],indent=2))


if __name__=='__main__':main()
