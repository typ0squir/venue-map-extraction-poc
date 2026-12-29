"""Audit fixed-v3 neighbor recovery, preserved predictions and separate v7 review."""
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
    for name in ['report','run-dir','comparison','trace','visual-review','python-log','node-log','output']:
        parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();report=read(args.report);comparison=read(args.comparison);trace=read(args.trace);visual=read(args.visual_review)
    old=read(ROOT/comparison['prior_report']);summary=comparison['summary']
    assert len(report['results'])==30 and report['protocol']==old['protocol'] and not report['protocol']['holdout_executed']
    for name in ['current_report','prior_report','annotation_revision_index']:
        hash_key='annotation_revision_sha256' if name=='annotation_revision_index' else name+'_sha256'
        assert comparison[hash_key]==digest(ROOT/comparison[name])
    assert report['manifest_sha256']==old['manifest_sha256']
    for path,h in report['source_hashes'].items():assert digest(ROOT/path)==h,path
    for path,h in old['source_hashes'].items():
        assert hashlib.sha256(subprocess.check_output(['git','show','0d84ac7:'+path],cwd=ROOT)).hexdigest()==h,path
    changed=sorted(p for p,h in report['source_hashes'].items() if old['source_hashes'].get(p)!=h)
    assert changed==sorted('src/venue_map_extraction/'+n+'.py' for n in ['cad_neighbor_frames','drawing_clutter','extractor','facility_labels'])
    assert comparison['replay_executed'] and summary['replay_maps']==1
    assert summary['lost_truth_ids']=={'0.5':0,'0.85':0}
    assert summary['new_false_positives']==summary['added_overlap_pixels']==0
    assert summary['added_predictions']==17 and summary['changed_native_masks']==summary['lost_prediction_count']==0
    preserved=0;same_json=[];iou_changes=[];old_rows={r['map_id']:r for r in old['results']}
    for row in report['results']:
        for key in ['input_sha256','annotation_sha256','execution_status']:
            assert row[key]==old_rows[row['map_id']][key],(row['map_id'],key)
        assert digest(ROOT/row['input'])==row['input_sha256']
        if row['execution_status']=='succeeded':assert digest(args.run_dir/row['map_id']/'booths.json')==row['prediction_sha256']
    for m in comparison['maps']:
        if m['execution_status']=='succeeded':
            before=read(ROOT/'outputs/development-ceatec-residual-2026-12-08'/m['map_id']/'booths.json')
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
                if p and abs(p['iou']-c['iou'])>1e-12:iou_changes.append(dict(map_id=m['map_id'],threshold=threshold,truth_id=c['truth_id']))
        if m['variants']:
            assert set(m['variants'])=={'0','1'}
            for v in m['variants'].values():assert digest(ROOT/v['prediction'])==v['prediction_sha256'] and v['complete_json_matches_expected']
    assert len(same_json)==28 and summary['unchanged_all_metrics_maps']==29 and preserved==5023 and not iou_changes
    assert trace['summary']['before_missing']==28 and trace['summary']['recovered']==17 and trace['summary']['after_missing']==11
    assert trace['summary']['actual_booths']==18 and trace['summary']['reviewed_nonbooths']==10
    assert trace['comparison_sha256']==visual['comparison_sha256']==digest(args.comparison)
    assert visual['trace_sha256']==digest(args.trace)
    for key in ['prior_trace','reference_review','errors','neighbor_stage_input']:
        assert trace[key+'_sha256']==digest(ROOT/trace[key])
    assert trace['observed_algorithm_sha256']==report['source_hashes'][trace['observed_algorithm']]
    assert trace['observations_do_not_change_candidates'] and len(trace['cases'])==28
    flags={c['truth_id'] for c in trace['cases'] if c['source_decision']=='reviewed_nonexhibition_reference'}
    assert len(flags)==10 and not any(c['recovered'] for c in trace['cases'] if c['truth_id'] in flags)
    assert {c['truth_id'] for c in trace['cases'] if not c['recovered'] and c['truth_id'] not in flags}=={'region-317'}
    required={(m['map_id'],i) for m in comparison['maps'] for i in m['added_prediction_indices']+m['changed_prediction_indices']}
    assert {(c['map_id'],c['prediction_index']) for c in visual['cases']}==required and len(required)==17
    assert {c['truth_id'] for c in visual['cases']}=={c['truth_id'] for c in trace['cases'] if c['recovered']}
    assert {c['truth_id'] for c in visual['remaining_cases']}=={c['truth_id'] for c in trace['cases'] if not c['recovered']}
    source_rows={r['map_id']:r for r in report['results']}
    for c in visual['cases']+visual['remaining_cases']:
        assert c['source_visually_reviewed'] and digest(ROOT/c['contact_sheet'])==c['contact_sheet_sha256']
    for c in visual['cases']:
        row=source_rows[c['map_id']]
        for key in ['input_sha256','prediction_sha256','annotation_sha256']:assert c[key]==row[key]
        assert c['max_iou']>=.85 and c['decision']=='numbered_booth_source_boundary'
    python=args.python_log.read_text(encoding='utf-8-sig');node=args.node_log.read_text(encoding='utf-8-sig')
    count=int(re.search(r'Ran (\d+) tests',python)[1]);assert count>=242 and '\nOK\n' in python and '\nFAILED' not in python
    assert '# tests 6' in node and '# pass 6' in node and '# fail 0' in node
    from venue_map_extraction.facility_labels import MODEL_SHA256,DEFAULT_MODEL
    assert digest(DEFAULT_MODEL)==MODEL_SHA256
    successful=[r for r in report['results'] if r['execution_status']=='succeeded'];assert len(successful)==29
    for row in successful:assert row['diagnostics']['facilityOcr']==dict(status='enabled',model_sha256=MODEL_SHA256,runtime='1.32.0',provider='CPUExecutionProvider')
    assert sum(len(r['diagnostics'].get('facilityRejections',[])) for r in successful)==2
    for path,h in read(ROOT/'data/evaluations/development-ceatec-residual-validation-2026-12-08.json')['artifacts'].items():
        if not path.startswith('outputs/'):assert digest(ROOT/path)==h,path
    data=read(args.run_dir/'ceatec-2025/booths.json');supplemental={};annotation_paths=[]
    for version,folder,expected in [('v6','2026-12-07-ceatec-source-review',[433,25,11]),('v7','2026-12-08-ceatec-nonbooths',[433,25,1])]:
        p=ROOT/'data/annotations/revisions'/folder/'ceatec-2025.json';annotation_paths.append(p)
        metrics=evaluate(data,read(p));assert [metrics['thresholds']['0.85'][k] for k in ['tp','fp','fn']]==expected
        supplemental[version]=dict(annotation=p.relative_to(ROOT).as_posix(),annotation_sha256=digest(p),metrics=metrics)
    ceatec=next(m for m in comparison['maps'] if m['map_id']=='ceatec-2025')
    assert [ceatec['after']['thresholds']['0.85'][k] for k in ['tp','fp','fn']]==[432,26,11]
    assert any(p['prior']==318 for p in ceatec['inherited_false_positive_pairs'])
    for p in [ROOT/trace['reference_review'],annotation_paths[1],annotation_paths[1].with_name('index.json')]:
        assert hashlib.sha256(subprocess.check_output(['git','show','a7e129c:'+p.relative_to(ROOT).as_posix()],cwd=ROOT)).hexdigest()==digest(p)
    artifacts=[args.report,args.comparison,args.trace,args.visual_review,args.python_log,args.node_log,
        ROOT/trace['errors'],ROOT/trace['reference_review'],*annotation_paths,ROOT/'tests/test_cad_neighbor_frames.py',
        ROOT/'scripts/experiments/ceatec_final_ablation.py',ROOT/'scripts/experiments/ceatec_final_trace.py',
        ROOT/'scripts/render_ceatec_final_review.py',Path(__file__)]
    result=dict(date=report['date'],split='development',holdout_executed=False,independent_review_completed=False,
        baseline_commit='0d84ac7',reference_review_commit='a7e129c',source_hashes=report['source_hashes'],source_files_changed=changed,
        preserved_booth_json=preserved,unchanged_complete_json_maps=same_json,existing_match_iou_changes=iou_changes,
        python_tests=count,node_tests=6,new_false_positives=0,
        execution_status=dict(Counter(r['execution_status'] for r in report['results'])),
        max_elapsed_seconds=max(r['elapsed_seconds'] for r in report['results']),model_sha256=MODEL_SHA256,
        supplemental_ceatec=supplemental,artifacts={p.resolve().relative_to(ROOT).as_posix():digest(p) for p in artifacts},
        checks=dict(same_v3=True,all30_executed=True,old_sources_verified_from_git=True,old_artifacts_unchanged=True,
            source_and_input_hashes_checked=True,full_on_off_json_replay=True,no_lost_truth=True,no_new_overlap=True,
            no_new_false_positive=True,unchanged_native_masks_keep_booth_json=True,all_prior_ids_and_halls_preserved=True,
            all_17_new_sources_reviewed=True,all_11_remaining_sources_reviewed=True,
            all_28_prior_omissions_traced=True,reference_corrections_kept_in_v3=True,v7_kept_separate=True))
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(result['checks'],indent=2))


if __name__=='__main__':main()
