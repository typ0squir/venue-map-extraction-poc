"""Check the evaluated bytes, every prior successful JSON and all new error records."""
import argparse
import re

import cv2
import numpy as np

from compare_leadingage_recovery import (AFTER, BEFORE, OLD, NEW, ROOT, TARGET, INDEX, WORK,
                                         artifact, read, save, digest, reference)
from audit_crca_recovery import git_hash, verify_predictions
from venue_map_extraction.triangular_stands import reconcile_triangular_stands


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--git-ref',help='Use : for staged sources or HEAD for committed sources.')
    args = parser.parse_args()
    before,after = read(BEFORE),read(AFTER)
    model = ROOT/'data/models/japan_PP-OCRv4_rec_mobile.onnx'
    verify_predictions(before,OLD,digest(model))
    verify_predictions(after,NEW,digest(model))
    assert digest(AFTER) == digest(NEW/'report.json')
    assert git_hash('38ad9ad',reference(BEFORE)['path'])==digest(BEFORE)
    for path,expected in before['source_hashes'].items():
        assert git_hash('38ad9ad',path)==expected,path
    for path,expected in after['source_hashes'].items():
        assert digest(ROOT/path)==expected,path
        if args.git_ref:
            assert git_hash(args.git_ref,path)==expected,path

    comp = read(artifact('comparison'))
    details = read(artifact('diagnosis'))
    assert comp['source_hashes']==after['source_hashes']==details['source_hashes']
    assert comp['annotation_revision']==details['revision']==reference(INDEX)
    for name,path in [('before_report',BEFORE),('after_report',AFTER)]:
        assert comp[name]==details[name]==reference(path)
    summary = comp['summary']
    assert summary['verified_maps']==30 and summary['added_overlap_pixels']==0
    assert summary['other_maps_all_metrics_identical']==29 and summary['other_maps_complete_json_identical']==28
    assert summary['max_seconds']<90 and not any(summary['lost_truth'].values())
    assert comp['after']['all_development']['execution_status']=={'succeeded':29,'extraction_failed':1}
    target = next(m for m in comp['maps'] if m['map_id']==TARGET)
    assert target['after']['exact_map_pass_at_85'] and target['hall_identical']
    diagnosis = details['diagnosis']
    assert sorted(r['truth_id'] for r in diagnosis['false_negatives'])==target['truth_changes']['0.85']['gained']
    assert [r['prediction_index'] for r in diagnosis['false_positives']]==list(range(5))
    for k in ['pdf','source','annotation','before','after']:
        assert digest(ROOT/details[k]['path'])==details[k]['sha256']
    assert {v['name'] for v in details['variants']}=={'area_0.8','jpeg90'}
    for variant in details['variants']:
        for ref in [variant['source'],variant['before']['prediction'],variant['after']['prediction']]:
            assert digest(ROOT/ref['path'])==ref['sha256']
        assert variant['after']['metrics']['exact_map_pass_at_85']
    errors = read(artifact('errors'))
    assert errors['report_sha256']==digest(AFTER) and errors['revision_index_sha256']==digest(INDEX)
    assert errors['summary']==comp['after'] and len(errors['maps'])==30
    assert all(r['map_id']!=TARGET for k in ['false_positives','false_negatives'] for r in errors[k])

    # Reapply only the new code to the previous successful full predictions.
    replays = []
    for row in before['results']:
        if row['execution_status']!='succeeded':
            continue
        key = row['map_id']
        prior = read(OLD/key/'booths.json')
        image = cv2.imdecode(np.fromfile(ROOT/row['input'],dtype=np.uint8),cv2.IMREAD_COLOR)
        replay = reconcile_triangular_stands(image,prior)
        assert replay==read(NEW/key/'booths.json'),key
        replays.append(key)
    assert len(replays)==29
    logs = [WORK/'python-tests.log',WORK/'node-tests.log']
    py,node = [p.read_text(encoding='utf-8') for p in logs]
    assert re.search(r'Ran 409 tests',py) and re.search(r'\nOK\s*$',py)
    assert '# tests 6' in node and '# fail 0' in node
    paths = [BEFORE,AFTER,INDEX,model,artifact('comparison'),artifact('errors'),artifact('diagnosis'),*logs]
    result = dict(date='2026-12-16',split='development',holdout_executed=False,source_hashes=after['source_hashes'],
                  checks=summary,prior_fn_reviewed=54,prior_fp_reviewed=5,variants_verified=2,
                  final_stage_reproduced_full_run=replays,python_tests=409,node_tests=6,
                  artifacts=[reference(p) for p in paths])
    save(artifact('validation'),result)
    print(summary,'replays',len(replays),'source check',args.git_ref)


if __name__=='__main__':
    main()
