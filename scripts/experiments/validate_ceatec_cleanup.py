"""Audit fixed-v3 cleanup, four feature variants, source review and separate v7."""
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
from venue_map_extraction.evaluation import evaluate


def read(p):return json.loads(p.read_text(encoding='utf-8'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ['report','run-dir','comparison','diagnosis','visual-review','runtime','attempt-review','python-log','node-log','output']:
        parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();report=read(args.report);comparison=read(args.comparison)
    diagnosis=read(args.diagnosis);visual=read(args.visual_review)
    old=read(ROOT/comparison['prior_report']);summary=comparison['summary']
    assert len(report['results'])==30 and report['protocol']==old['protocol'] and not report['protocol']['holdout_executed']
    for name in ['current_report','prior_report','annotation_revision_index']:
        hash_key='annotation_revision_sha256' if name=='annotation_revision_index' else name+'_sha256'
        assert comparison[hash_key]==digest(ROOT/comparison[name])
    assert report['manifest_sha256']==old['manifest_sha256']
    for path,h in report['source_hashes'].items():assert digest(ROOT/path)==h,path
    for path,h in old['source_hashes'].items():
        assert hashlib.sha256(subprocess.check_output(['git','show','90a2936:'+path],cwd=ROOT)).hexdigest()==h,path
    changed=sorted(p for p,h in report['source_hashes'].items() if old['source_hashes'].get(p)!=h)
    assert changed==sorted('src/venue_map_extraction/'+n+'.py' for n in ['cad_occluded_frames','cad_diagram_filter','drawing_clutter','extractor','facility_labels'])
    assert comparison['replay_executed'] and summary['replay_maps']==1
    assert summary['lost_truth_ids']=={'0.5':0,'0.85':0}
    assert summary['new_false_positives']==summary['added_overlap_pixels']==0
    assert summary['added_predictions']==summary['changed_native_masks']==1
    assert summary['lost_prediction_count']==summary['removed_prior_false_positives']==25
    preserved=0;changed_booths=[];same_json=[];iou_changes=[];old_rows={r['map_id']:r for r in old['results']}
    for row in report['results']:
        for key in ['input_sha256','annotation_sha256','execution_status']:
            assert row[key]==old_rows[row['map_id']][key],(row['map_id'],key)
        assert digest(ROOT/row['input'])==row['input_sha256']
        if row['execution_status']=='succeeded':assert digest(args.run_dir/row['map_id']/'booths.json')==row['prediction_sha256']
    for m in comparison['maps']:
        if m['execution_status']=='succeeded':
            before=read(ROOT/'outputs/development-ceatec-final-2026-12-08'/m['map_id']/'booths.json')
            after=read(args.run_dir/m['map_id']/'booths.json')
            assert len({b['id'] for b in after['booths']})==len(after['booths']),m['map_id']
            if before==after:same_json.append(m['map_id'])
            assert before['hall']==after['hall'],m['map_id']
            for pair in m['prediction_correspondence']:
                a=before['booths'][pair['prior']];b=after['booths'][pair['current']]
                assert a['id']==b['id']
                if pair['native_mask_equal']:assert a==b;preserved+=1
                else:changed_booths.append(dict(map_id=m['map_id'],booth_id=a['id'],pair=pair))
        for threshold in ['0.5','0.85']:
            prior_matches={c['truth_id']:c for c in m['before']['thresholds'][threshold]['matches']}
            for c in m['after']['thresholds'][threshold]['matches']:
                p=prior_matches.get(c['truth_id'])
                if p and abs(p['iou']-c['iou'])>1e-12:
                    assert c['iou']>p['iou']
                    iou_changes.append(dict(map_id=m['map_id'],threshold=threshold,truth_id=c['truth_id'],before=p['iou'],after=c['iou']))
        if m['variants']:
            expected={'00':[432,26,11],'10':[433,26,10],'01':[432,1,11],'11':[433,1,10]}
            assert set(m['variants'])==set(expected)
            for name,v in m['variants'].items():
                assert digest(ROOT/v['prediction'])==v['prediction_sha256']
                assert [v['metrics']['thresholds']['0.85'][k] for k in ['tp','fp','fn']]==expected[name]
                if name in ['00','11']:assert v['complete_json_matches_expected']
    assert len(same_json)==28 and summary['unchanged_all_metrics_maps']==29 and preserved==5014
    assert len(changed_booths)==1 and changed_booths[0]['booth_id']=='booth_453'
    assert len(iou_changes)==2 and all(c['map_id']=='ceatec-2025' and c['truth_id']=='region-318' for c in iou_changes)
    assert diagnosis['comparison_sha256']==visual['comparison_sha256']==digest(args.comparison)
    assert visual['diagnosis_sha256']==digest(args.diagnosis)
    for key in ['prior_errors','prior_trace','reference_review','errors','drawing_stage_input','occluded_stage_input','source_pdf']:
        assert diagnosis[key+'_sha256']==digest(ROOT/diagnosis[key])
    assert diagnosis['observations_do_not_change_rejections'] and diagnosis['summary']['actual_missing_after']==0
    assert diagnosis['summary']['removed_nonbooths']==25 and len(diagnosis['false_positive_cases'])==26
    required={(m['map_id'],i) for m in comparison['maps'] for i in m['added_prediction_indices']+m['changed_prediction_indices']}
    assert {(c['map_id'],c['prediction_index']) for c in visual['cases']}==required and len(required)==2
    assert {c['truth_id'] for c in visual['cases']}=={'region-317','region-318'}
    assert {c['prior_prediction_index'] for c in visual['prior_fp_cases']}==set(range(25))|{318}
    assert {c['truth_id'] for c in visual['remaining_cases']}=={c['truth_id'] for c in diagnosis['remaining_v3_reference_misses']}
    assert len(visual['source_contexts'])==1
    for c in visual['cases']+visual['prior_fp_cases']+visual['remaining_cases']+visual['source_contexts']:
        assert c['source_visually_reviewed'] and digest(ROOT/c['contact_sheet'])==c['contact_sheet_sha256']
    source_rows={r['map_id']:r for r in report['results']}
    for c in visual['cases']+visual['prior_fp_cases']:
        row=source_rows[c['map_id']]
        for key in ['input_sha256','prediction_sha256']:assert c[key]==row[key]
    for c in visual['cases']:assert c['max_iou']>=.85 and c['decision']=='numbered_booth_source_boundary'
    python=args.python_log.read_text(encoding='utf-8-sig');node=args.node_log.read_text(encoding='utf-8-sig')
    count=int(re.search(r'Ran (\d+) tests',python)[1]);assert count>=258 and '\nOK\n' in python and '\nFAILED' not in python
    assert '# tests 6' in node and '# pass 6' in node and '# fail 0' in node
    from venue_map_extraction.facility_labels import MODEL_SHA256,DEFAULT_MODEL
    assert digest(DEFAULT_MODEL)==MODEL_SHA256
    successful=[r for r in report['results'] if r['execution_status']=='succeeded'];assert len(successful)==29
    for row in successful:assert row['diagnostics']['facilityOcr']==dict(status='enabled',model_sha256=MODEL_SHA256,runtime='1.32.0',provider='CPUExecutionProvider')
    assert sum(len(r['diagnostics'].get('facilityRejections',[])) for r in successful)==2
    for path,h in read(ROOT/'data/evaluations/development-ceatec-final-validation-2026-12-08.json')['artifacts'].items():
        if not path.startswith('outputs/'):assert digest(ROOT/path)==h,path
    data=read(args.run_dir/'ceatec-2025/booths.json');supplemental={};annotation_paths=[]
    for version,folder,expected in [('v6','2026-12-07-ceatec-source-review',[434,0,10]),('v7','2026-12-08-ceatec-nonbooths',[434,0,0])]:
        p=ROOT/'data/annotations/revisions'/folder/'ceatec-2025.json';annotation_paths.append(p)
        metrics=evaluate(data,read(p));assert [metrics['thresholds']['0.85'][k] for k in ['tp','fp','fn']]==expected
        assert metrics['overlap_pixels']==metrics['out_of_bounds_predictions']==0
        supplemental[version]=dict(annotation=p.relative_to(ROOT).as_posix(),annotation_sha256=digest(p),metrics=metrics)
    ceatec=next(m for m in comparison['maps'] if m['map_id']=='ceatec-2025')
    assert [ceatec['after']['thresholds']['0.85'][k] for k in ['tp','fp','fn']]==[433,1,10]
    assert len(ceatec['inherited_false_positive_pairs'])==1 and ceatec['inherited_false_positive_pairs'][0]['prior']==318
    for p in [ROOT/diagnosis['reference_review'],annotation_paths[1],annotation_paths[1].with_name('index.json')]:
        assert hashlib.sha256(subprocess.check_output(['git','show','a7e129c:'+p.relative_to(ROOT).as_posix()],cwd=ROOT)).hexdigest()==digest(p)
    runtime=read(args.runtime);attempt=read(args.attempt_review)
    assert runtime['exact_rejection_equality'] and runtime['source_sha256']==report['source_hashes'][runtime['source']]
    for key in ['report','revision_index']:
        assert digest(ROOT/attempt[key])==attempt[key+'_sha256']
    first=read(ROOT/attempt['report'])
    assert first['protocol']==report['protocol'] and len(first['results'])==30
    assert next(r for r in first['results'] if r['map_id']=='world-dental-2025')['execution_status']=='timeout'
    assert attempt['after']['all_development']['execution_status']=={'succeeded':28,'extraction_failed':1,'timeout':1}
    assert digest(ROOT/attempt['interrupted']['report'])==attempt['interrupted']['report_sha256']
    assert not attempt['interrupted']['scored_as_full_evaluation']
    artifacts=[args.report,args.comparison,args.diagnosis,args.visual_review,args.runtime,args.attempt_review,ROOT/attempt['report'],ROOT/attempt['interrupted']['report'],args.python_log,args.node_log,
        ROOT/diagnosis['errors'],ROOT/diagnosis['reference_review'],*annotation_paths,
        ROOT/'tests/test_cad_occluded_frames.py',ROOT/'tests/test_cad_diagram_filter.py',ROOT/'tests/test_drawing_clutter.py',
        ROOT/'scripts/experiments/ceatec_cleanup_ablation.py',ROOT/'scripts/experiments/ceatec_cleanup_diagnosis.py',
        ROOT/'scripts/experiments/ceatec_cleanup_runtime.py',ROOT/'scripts/experiments/ceatec_cleanup_attempts.py',ROOT/'scripts/render_ceatec_cleanup_review.py',Path(__file__)]
    result=dict(date=report['date'],split='development',holdout_executed=False,independent_review_completed=False,
        baseline_commit='90a2936',reference_review_commit='a7e129c',source_hashes=report['source_hashes'],source_files_changed=changed,
        preserved_booth_json=preserved,changed_booths=changed_booths,unchanged_complete_json_maps=same_json,existing_match_iou_changes=iou_changes,
        python_tests=count,node_tests=6,new_false_positives=0,
        execution_status=dict(Counter(r['execution_status'] for r in report['results'])),
        max_elapsed_seconds=max(r['elapsed_seconds'] for r in report['results']),model_sha256=MODEL_SHA256,
        supplemental_ceatec=supplemental,artifacts={p.resolve().relative_to(ROOT).as_posix():digest(p) for p in artifacts},
        checks=dict(same_v3=True,all30_executed=True,old_sources_verified_from_git=True,old_artifacts_unchanged=True,
            source_and_input_hashes_checked=True,four_variant_replay=True,no_lost_truth=True,no_new_overlap=True,
            no_new_false_positive=True,unchanged_native_masks_keep_booth_json=True,retained_ids_and_halls_preserved=True,
            all_final_ids_unique=True,all_two_changed_sources_reviewed=True,all_ten_remaining_sources_reviewed=True,
            all_26_prior_false_positives_reviewed=True,reference_corrections_kept_in_v3=True,v7_kept_separate=True,
            first_timeout_attempt_preserved_and_scored=True,artwork_early_exit_rejection_equivalence=True))
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(result['checks'],indent=2))


if __name__=='__main__':main()
