"""Audit fixed-v3 regression, exact preserved geometry and the remaining registration source case."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import cv2
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from review_false_positives import digest
from venue_map_extraction.registration_counters import filter_registration_counters


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir',type=Path,default=ROOT/'outputs/development-world-dental-registration-2026-12-10')
    args=parser.parse_args();ev=ROOT/'data/evaluations';stem='development-world-dental-registration'
    paths={k:ev/f'{stem}{suffix}-2026-12-10.json' for k,suffix in [('report',''),('comparison','-comparison'),('errors','-errors'),('diagnosis','-diagnosis'),('validation','-validation')]}
    report=read(paths['report']);comparison=read(paths['comparison']);old=read(ROOT/comparison['prior_report'])
    source_path=ev/'world-dental-registration-source-review-2026-12-10.json';source=read(source_path)
    prior_dir=ROOT/'outputs/development-world-dental-last-five-2026-12-09'
    assert len(report['results'])==30 and report['protocol']==old['protocol'] and not report['protocol']['holdout_executed']
    for key in ['current_report','prior_report','annotation_revision_index']:
        hkey='annotation_revision_sha256' if key=='annotation_revision_index' else key+'_sha256'
        assert digest(ROOT/comparison[key])==comparison[hkey]
    assert report['manifest_sha256']==old['manifest_sha256']==digest(ROOT/'data/external/manifest.json')
    for p,h in report['source_hashes'].items():assert digest(ROOT/p)==h,p
    for p,h in old['source_hashes'].items():assert hashlib.sha256(subprocess.check_output(['git','show','92e93e5:'+p],cwd=ROOT)).hexdigest()==h,p
    changed=sorted(p for p,h in report['source_hashes'].items() if old['source_hashes'].get(p)!=h)
    assert changed==['src/venue_map_extraction/extractor.py','src/venue_map_extraction/registration_counters.py']
    summary=comparison['summary']
    assert comparison['replay_executed'] and summary['replay_maps']==1
    assert summary['unchanged_all_metrics_maps']==29
    assert summary['lost_truth_ids']=={'0.5':0,'0.85':0}
    assert summary['changed_native_masks']==summary['added_predictions']==summary['new_false_positives']==summary['added_overlap_pixels']==0
    assert summary['removed_prior_false_positives']==1
    same=[];preserved=0;old_rows={r['map_id']:r for r in old['results']}
    for row,m in zip(report['results'],comparison['maps']):
        assert row['map_id']==m['map_id']
        for key in ['input_sha256','annotation_sha256','execution_status']:assert row[key]==old_rows[row['map_id']][key]
        assert digest(ROOT/row['input'])==row['input_sha256']
        assert not m['changed_booth_json_indices'] if row['execution_status']=='succeeded' else True
        if row['execution_status']=='succeeded':
            before=read(prior_dir/row['map_id']/'booths.json');after=read(args.run_dir/row['map_id']/'booths.json')
            assert digest(args.run_dir/row['map_id']/'booths.json')==row['prediction_sha256']
            assert before['hall']==after['hall']
            if before==after:same.append(row['map_id'])
            assert len({b['id'] for b in after['booths']})==len(after['booths'])
            for pair in m['prediction_correspondence']:
                assert before['booths'][pair['prior']]==after['booths'][pair['current']]
                preserved+=1
        for v in m['variants'].values():assert digest(ROOT/v['prediction'])==v['prediction_sha256']
    assert len(same)==28
    world=next(m for m in comparison['maps'] if m['map_id']=='world-dental-2025')
    for variant,counts in [('disabled',[276,1,0]),('enabled',[276,0,0])]:
        assert [world['variants'][variant]['metrics']['thresholds']['0.85'][k] for k in ['tp','fp','fn']]==counts
    assert world['variants']['disabled']['complete_json_matches_expected'] and world['variants']['enabled']['complete_json_matches_expected']
    assert digest(ROOT/source['input'])==source['input_sha256']
    assert digest(prior_dir/'world-dental-2025/booths.json')==source['prior_prediction_sha256']
    assert digest(ROOT/source['prior_diagnosis'])==source['prior_diagnosis_sha256']
    assert len(source['cases'])==1 and all(c['source_visually_reviewed'] for c in source['cases'])
    prior_fp=set(range(world['before']['predicted']))-{a['prediction'] for a in world['before']['thresholds']['0.85']['matches']}
    assert {c['prediction_index'] for c in source['cases']}==prior_fp
    for c in source['cases']:
        assert digest(ROOT/c['contact_sheet'])==c['contact_sheet_sha256']
        assert digest(ROOT/c['enlarged_crop'])==c['enlarged_crop_sha256']
    evidence=source['evidence']
    assert evidence['input_sha256']==source['input_sha256']
    assert len(evidence['ocr_probes'])==4 and evidence['qualified_complete_registration_reads']==0
    assert all(p['read']['confidence']<.94 for p in evidence['ocr_probes'])
    assert len(evidence['sensitivity'])==11
    assert sum(v['target_removed'] for v in evidence['sensitivity'])==10
    assert all(not v['other_removed'] for v in evidence['sensitivity'])
    assert len(evidence['counterfactuals'])==4 and all(not v['rejections'] for v in evidence['counterfactuals'])
    before=read(prior_dir/'world-dental-2025/booths.json');after=read(args.run_dir/'world-dental-2025/booths.json')
    image=cv2.imdecode(np.fromfile(ROOT/source['input'],np.uint8),1)
    assert filter_registration_counters(image,before)==after
    assert filter_registration_counters(image,after)==after
    removed={a['candidateIndex']:a for a in after['diagnostics']['registrationCounterRejections']}
    assert set(removed)==set(world['removed_prior_false_positive_indices'])
    ids={b['id']:i for i,b in enumerate(after['booths'])}
    cases=[]
    for c in source['cases']:
        i=c['prediction_index'];assert before['booths'][i]['id']==c['booth_id']
        cases.append(dict(source=c,rejection=removed.get(i),removed=i in removed,current_prediction_index=ids.get(c['booth_id'])))
    diagnosis=dict(date='2026-12-10',split='development',holdout_executed=False,independent_review_completed=False,
        comparison_sha256=digest(paths['comparison']),errors_sha256=digest(paths['errors']),source_review=source_path.relative_to(ROOT).as_posix(),source_review_sha256=digest(source_path),
        source_only_replay_matches=True,filter_idempotent=True,cases=cases,
        summary=dict(reviewed=1,removed=len(removed),retained=1-len(removed),
            removed_reasons=dict(Counter(a['reason'] for a in removed.values())),
            remaining_categories=dict(Counter(c['source']['source_category'] for c in cases if not c['removed']))),
        remaining_causes={})
    paths['diagnosis'].write_text(json.dumps(diagnosis,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    for p,h in read(ev/'development-world-dental-last-five-validation-2026-12-09.json')['artifacts'].items():
        if not p.startswith('outputs/'):assert digest(ROOT/p)==h,p
    logdir=ROOT/'outputs/world-dental-registration-work-2026-12-10';python=logdir/'python-tests.log';node=logdir/'node-tests.log'
    assert read(logdir/'evidence.json')==evidence
    text=python.read_text(encoding='utf-8-sig');assert 'Ran 320 tests' in text and '\nOK\n' in text and '\nFAILED' not in text
    text=node.read_text(encoding='utf-8-sig');assert '# tests 6' in text and '# pass 6' in text and '# fail 0' in text
    from venue_map_extraction.facility_labels import MODEL_SHA256,DEFAULT_MODEL
    assert digest(DEFAULT_MODEL)==MODEL_SHA256
    for row in report['results']:
        if row['execution_status']=='succeeded':assert row['diagnostics']['facilityOcr']==dict(status='enabled',model_sha256=MODEL_SHA256,runtime='1.32.0',provider='CPUExecutionProvider')
    artifacts=[paths[k] for k in ['report','comparison','errors','diagnosis']]+[source_path,python,node,Path(__file__),ROOT/'scripts/experiments/world_dental_registration_ablation.py',ROOT/'scripts/experiments/world_dental_registration_evidence.py',ROOT/'tests/test_registration_counters.py']
    validation=dict(date='2026-12-10',split='development',holdout_executed=False,independent_review_completed=False,baseline_commit='92e93e5',
        source_hashes=report['source_hashes'],changed_sources=changed,artifacts={p.relative_to(ROOT).as_posix():digest(p) for p in artifacts},
        python_tests=320,node_tests=6,preserved_booth_json=preserved,unchanged_complete_json_maps=same,
        execution_status=dict(Counter(r['execution_status'] for r in report['results'])),max_elapsed_seconds=max(r['elapsed_seconds'] for r in report['results']),
        checks=dict(same_v3=True,all30_executed=True,source_and_input_hashes_verified=True,old_artifacts_unchanged=True,
            enabled_disabled_replay=True,registration_source_reviewed=True,ocr_failure_and_sensitivity_recorded=True,only_prior_false_positives_removed=True,all_surviving_booth_json_identical=True,
            no_lost_truth=True,no_new_false_positive=True,no_new_overlap=True,filter_idempotent=True,no_annotation_changes=True))
    paths['validation'].write_text(json.dumps(validation,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(diagnosis['summary'],indent=2));print(json.dumps(validation['checks'],indent=2))


if __name__=='__main__':main()
