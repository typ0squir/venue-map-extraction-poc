"""Audit fixed-v3 caption recovery, all-map preservation and manual review records."""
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
    for name in ['report','run-dir','comparison','trace','visual-review','python-log','node-log','output']:
        parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();report=read(args.report);comparison=read(args.comparison);trace=read(args.trace);visual=read(args.visual_review)
    old=read(ROOT/comparison['prior_report']);summary=comparison['summary']
    assert len(report['results'])==30 and report['protocol']==old['protocol'] and not report['protocol']['holdout_executed']
    assert comparison['current_report_sha256']==digest(args.report)
    assert comparison['prior_report_sha256']==digest(ROOT/comparison['prior_report'])
    assert comparison['annotation_revision_sha256']==digest(ROOT/comparison['annotation_revision_index'])
    assert report['manifest_sha256']==old['manifest_sha256']
    for path,h in report['source_hashes'].items():assert digest(ROOT/path)==h,path
    for path,h in old['source_hashes'].items():
        assert hashlib.sha256(subprocess.check_output(['git','show','0d271d9:'+path],cwd=ROOT)).hexdigest()==h,path
    changed=sorted(p for p,h in report['source_hashes'].items() if old['source_hashes'].get(p)!=h)
    assert changed==sorted('src/venue_map_extraction/'+n+'.py' for n in ['cad_caption_frames','drawing_clutter','extractor','facility_labels'])
    assert comparison['replay_executed'] and summary['replay_maps']==1
    assert summary['lost_truth_ids']=={'0.5':0,'0.85':0}
    assert summary['new_false_positives']==1 and summary['added_overlap_pixels']==0
    assert summary['added_predictions']==41 and summary['changed_native_masks']==0 and summary['lost_prediction_count']==0
    preserved=0;same_json=[];iou_changes=[];old_rows={r['map_id']:r for r in old['results']}
    for row in report['results']:
        for key in ['input_sha256','annotation_sha256','execution_status']:
            assert row[key]==old_rows[row['map_id']][key],(row['map_id'],key)
        assert digest(ROOT/row['input'])==row['input_sha256']
        if row['execution_status']=='succeeded':
            assert digest(args.run_dir/row['map_id']/'booths.json')==row['prediction_sha256']
    for m in comparison['maps']:
        if m['execution_status']=='succeeded':
            before=read(ROOT/'outputs/development-ceatec-open-vertical-2026-12-06'/m['map_id']/'booths.json')
            after=read(args.run_dir/m['map_id']/'booths.json')
            if before==after:same_json.append(m['map_id'])
            assert before['hall']==after['hall'] and not m['lost_prediction_indices'],m['map_id']
            for pair in m['prediction_correspondence']:
                assert pair['native_mask_equal'] and before['booths'][pair['prior']]==after['booths'][pair['current']]
                preserved+=1
        for threshold in ['0.5','0.85']:
            prior_matches={c['truth_id']:c for c in m['before']['thresholds'][threshold]['matches']}
            for c in m['after']['thresholds'][threshold]['matches']:
                p=prior_matches.get(c['truth_id'])
                if p and abs(p['iou']-c['iou'])>1e-12:
                    iou_changes.append(dict(map_id=m['map_id'],threshold=threshold,truth_id=c['truth_id']))
        if m['variants']:
            assert set(m['variants'])=={'0','1'}
            for v in m['variants'].values():
                assert digest(ROOT/v['prediction'])==v['prediction_sha256'] and v['complete_json_matches_expected']
    assert len(same_json)==28 and summary['unchanged_all_metrics_maps']==29 and preserved==4868 and not iou_changes
    assert trace['summary']['before_missing']==182 and trace['summary']['target_before_missing']==84
    assert trace['summary']['groups']=={
        'no_matching_proposal':dict(before=64,recovered=4,remaining=60),
        'corner_caption':dict(before=20,recovered=13,remaining=7),
        'other_prior_omission':dict(before=98,recovered=23,remaining=75)}
    assert trace['comparison_sha256']==visual['comparison_sha256']==digest(args.comparison)
    assert visual['trace_sha256']==digest(args.trace)
    diagnosis_path=ROOT/trace['diagnosis'];diagnosis=read(diagnosis_path)
    assert trace['diagnosis_sha256']==digest(diagnosis_path)
    assert diagnosis['observed_algorithm_sha256']==report['source_hashes'][diagnosis['observed_algorithm']]
    assert diagnosis['original_geometry_gates_reproduced'] and diagnosis['observations_do_not_change_candidates']
    occupancy_path=ROOT/'data/evaluations/development-ceatec-caption-occupancy-2026-12-07.json'
    occupancy=read(occupancy_path)
    assert occupancy['comparison_sha256']==digest(args.comparison) and occupancy['diagnosis_sha256']==digest(diagnosis_path)
    assert occupancy['complete_json_replay_verified'] and len(occupancy['cases'])==1
    oc=occupancy['cases'][0]
    assert oc['truth_id']=='region-202' and not oc['appended'] and sum(i['pixels'] for i in oc['intersections'])==56
    required={(m['map_id'],i) for m in comparison['maps'] for i in m['added_prediction_indices']+m['changed_prediction_indices']}
    new_fp={(m['map_id'],i) for m in comparison['maps'] for i in m['new_false_positive_indices']}
    assert {(c['map_id'],c['prediction_index']) for c in visual['cases']}==required
    assert len(visual['cases'])==41 and len(new_fp)==1
    source_rows={r['map_id']:r for r in report['results']}
    for c in visual['cases']:
        assert c['source_visually_reviewed'] and digest(ROOT/c['contact_sheet'])==c['contact_sheet_sha256']
        row=source_rows[c['map_id']]
        assert c['input_sha256']==row['input_sha256'] and c['prediction_sha256']==row['prediction_sha256']
        assert c['annotation_sha256']==row['annotation_sha256']
        if (c['map_id'],c['prediction_index']) in new_fp:
            assert c['decision']=='pending_reference_unit_review' and c['source_code']=='4H001'
            assert c['kept_as_false_positive'] and c['max_iou']==0
        else:assert c['max_iou']>=.85 and c['decision']=='numbered_booth_boundary'
    targets=visual['target_sources']
    assert len(targets)==84 and {c['truth_id'] for c in targets}=={c['truth_id'] for c in diagnosis['cases']}
    assert all(c['source_visually_reviewed'] and digest(ROOT/c['contact_sheet'])==c['contact_sheet_sha256'] for c in targets)
    assert all(c['input_sha256']==diagnosis['input_sha256'] and c['annotation_sha256']==diagnosis['annotation_sha256'] for c in targets)
    python=args.python_log.read_text(encoding='utf-8-sig');node=args.node_log.read_text(encoding='utf-8-sig')
    count=int(re.search(r'Ran (\d+) tests',python)[1])
    assert count>=213 and '\nOK\n' in python and '\nFAILED' not in python
    assert '# tests 6' in node and '# pass 6' in node and '# fail 0' in node
    from venue_map_extraction.facility_labels import MODEL_SHA256,DEFAULT_MODEL
    assert digest(DEFAULT_MODEL)==MODEL_SHA256
    successful=[r for r in report['results'] if r['execution_status']=='succeeded']
    assert len(successful)==29
    for row in successful:
        assert row['diagnostics']['facilityOcr']==dict(status='enabled',model_sha256=MODEL_SHA256,runtime='1.32.0',provider='CPUExecutionProvider')
    assert sum(len(r['diagnostics'].get('facilityRejections',[])) for r in successful)==2
    for path,h in read(ROOT/'data/evaluations/development-ceatec-open-vertical-validation-2026-12-06.json')['artifacts'].items():
        if not path.startswith('outputs/'):assert digest(ROOT/path)==h,path
    artifacts=[args.report,args.comparison,args.trace,args.visual_review,args.python_log,args.node_log,diagnosis_path,occupancy_path,
        ROOT/trace['errors'],ROOT/'tests/test_cad_caption_frames.py',ROOT/'scripts/experiments/ceatec_caption_ablation.py',
        ROOT/'scripts/experiments/ceatec_caption_trace.py',ROOT/'scripts/experiments/ceatec_caption_diagnosis.py',
        ROOT/'scripts/render_ceatec_caption_review.py',ROOT/'scripts/experiments/ceatec_caption_occupancy.py',Path(__file__)]
    result=dict(date=report['date'],split='development',holdout_executed=False,independent_review_completed=False,
        baseline_commit='0d271d9',source_hashes=report['source_hashes'],source_files_changed=changed,
        preserved_booth_json=preserved,unchanged_complete_json_maps=same_json,existing_match_iou_changes=iou_changes,
        python_tests=count,node_tests=6,new_false_positives=len(new_fp),
        execution_status=dict(Counter(r['execution_status'] for r in report['results'])),
        max_elapsed_seconds=max(r['elapsed_seconds'] for r in report['results']),model_sha256=MODEL_SHA256,
        artifacts={p.resolve().relative_to(ROOT).as_posix():digest(p) for p in artifacts},
        checks=dict(same_v3=True,all30_executed=True,old_sources_verified_from_git=True,old_artifacts_unchanged=True,
            source_and_input_hashes_checked=True,full_on_off_json_replay=True,no_lost_truth=True,no_new_overlap=True,
            new_fp_reviewed_and_retained=True,unchanged_native_masks_keep_booth_json=True,all_prior_ids_and_halls_preserved=True,
            new_and_changed_sources_reviewed=True,all_84_targeted_sources_reviewed=True,all_182_prior_omissions_traced=True,
            accepted_unrecovered_occupancy_replayed=True))
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['checks'],indent=2))


if __name__=='__main__':main()
