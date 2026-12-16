"""Verify evaluated bytes, development replays, regressions and CRCA error coverage."""
import argparse
from hashlib import sha256
import re
import subprocess

from compare_crca_recovery import (AFTER, BEFORE, EV, INDEX, NEW, OLD, ROOT, TARGET,
                                   digest, read, reference, save)

FIRST = ROOT/'outputs/development-crca-recovery-2026-12-16'
SECOND = ROOT/'outputs/development-crca-recovery-2026-12-16-rerun'
LOGS = ROOT/'outputs/crca-work-2026-12-16'


def artifact(tag):
    return EV/f'development-crca-recovery-{tag}-2026-12-16.json'


def git_hash(ref, path):
    spec = f':{path}' if ref == ':' else f'{ref}:{path}'
    return sha256(subprocess.check_output(['git','show',spec],cwd=ROOT)).hexdigest()


def verify_predictions(report, directory, model):
    assert len(report['results']) == 30
    assert report['protocol']['time_limit_seconds'] == 90
    assert not report['protocol']['holdout_executed']
    for row in report['results']:
        assert row['split'] == 'development' and row['metrics']
        assert digest(ROOT/row['input']) == row['input_sha256']
        if row['execution_status'] == 'succeeded':
            ocr = row['diagnostics']['facilityOcr']
            assert ocr['status'] == 'enabled' and ocr['model_sha256'] == model
            assert digest(directory/row['map_id']/'booths.json') == row['prediction_sha256']
        else:
            assert row['scoring_status'] == 'scored_empty_prediction_after_failure'
            assert row['metrics']['thresholds']['0.85']['fn'] == row['metrics']['expected']


def world_dental_probes():
    """Keep both isolated measurements separate from the full runs."""
    records = []
    key = 'world-dental-2025'
    for label in ['world-dental-threads4','world-dental-fast-bins']:
        directory = LOGS/label
        raw = directory/'report.json'
        data = read(raw)
        row, = data['results']
        assert row['map_id'] == key and row['input_sha256'] == digest(ROOT/row['input'])
        assert data['protocol']['time_limit_seconds'] == 90 and not data['protocol']['holdout_executed']
        identical = None
        if row['execution_status'] == 'succeeded':
            output = directory/key/'booths.json'
            assert row['prediction_sha256'] == digest(output)
            identical = read(output) == read(OLD/key/'booths.json')
            assert identical
        records.append(dict(report=reference(raw),source_hashes=data['source_hashes'],
                            execution=data['execution'],input_sha256=row['input_sha256'],
                            prediction_sha256=row.get('prediction_sha256'),elapsed_seconds=row['elapsed_seconds'],
                            status=row['execution_status'],complete_json_identical=identical))
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--git-ref',help='Optional evaluated source check against : (index) or HEAD')
    args = parser.parse_args()
    before, after = read(BEFORE), read(AFTER)
    sources = after['source_hashes']
    for path, expected in before['source_hashes'].items():
        assert git_hash('ac904a7',path) == expected,path
    assert git_hash('ac904a7',reference(BEFORE)['path']) == digest(BEFORE)
    for path, expected in sources.items():
        assert digest(ROOT/path) == expected,path
        if args.git_ref:
            assert git_hash(args.git_ref,path) == expected,path
    model = ROOT/'data/models/japan_PP-OCRv4_rec_mobile.onnx'
    verify_predictions(before,OLD,digest(model))
    files = [BEFORE,INDEX,model,artifact('diagnosis'),artifact('errors')]
    runs = []
    for raw, directory, comparison in [(artifact('attempt1'),FIRST,artifact('attempt1-comparison')),
                                        (artifact('attempt2'),SECOND,artifact('attempt2-comparison')),
                                        (AFTER,NEW,artifact('comparison'))]:
        report, comp = read(raw), read(comparison)
        files.extend([raw,comparison])
        assert digest(directory/'report.json') == digest(raw)
        assert report['source_hashes'] == comp['source_hashes']
        if raw == AFTER:
            assert sources == comp['source_hashes']
        else:
            assert report['source_hashes'] == read(artifact('attempt1'))['source_hashes']
        assert comp['before_report'] == reference(BEFORE) and comp['after_report'] == reference(raw)
        assert comp['annotation_revision'] == reference(INDEX)
        assert comp['manifest_sha256'] == digest(ROOT/'data/external/manifest.json')
        assert report['protocol'] == before['protocol']
        verify_predictions(report,directory,digest(model))
        assert len(comp['maps']) == 30
        preserved = 0
        for row in comp['maps']:
            if row['map_id'] == TARGET:
                assert row['hall_identical'] and row['after']['exact_map_pass_at_85']
                assert len(row['truth_changes']['0.85']['gained']) == 124
                assert digest(directory/TARGET/'booths.json') == digest(NEW/TARGET/'booths.json')
            elif row['after_status'] != 'timeout':
                assert row['all_metrics_identical'] and row['before_status'] == row['after_status']
                if row['after_status'] == 'succeeded':
                    assert row['complete_json_identical']
                    preserved += row['after']['predicted']
        assert comp['summary']['added_overlap_pixels'] == 0
        runs.append(dict(raw=raw.name,preserved_booths=preserved,**comp['summary'],
                         status=comp['after']['all_development']['execution_status']))
    details = read(artifact('diagnosis'))
    assert details['report'] == reference(AFTER) and details['source_hashes'] == sources
    prior = details['last_stage_on_prior_successes']
    assert len(prior) == 29 and sum(r['unchanged'] for r in prior) == 28
    assert sum(r['before_booths'] for r in prior if r['unchanged']) == 4970
    for name in ['source','pdf','annotation','before','after','revision_index']:
        assert reference(ROOT/details[name]['path']) == details[name]
    target = next(m for m in comp['maps'] if m['map_id'] == TARGET)
    diagnosis = details['diagnosis']
    assert sorted(f['truth_id'] for f in diagnosis['false_negatives']) == target['truth_changes']['0.85']['gained']
    assert [f['prediction_index'] for f in diagnosis['false_positives']] == list(range(26))
    assert {v['name'] for v in details['variants']} == {'jpeg90','area_0.8'}
    for variant in details['variants']:
        for ref in [variant['source'],variant['before']['prediction'],variant['after']['prediction']]:
            assert digest(ROOT/ref['path']) == ref['sha256']
        assert variant['after']['metrics']['exact_map_pass_at_85']
    errors = read(artifact('errors'))
    assert errors['report_sha256'] == digest(AFTER) and errors['revision_index_sha256'] == digest(INDEX)
    assert errors['summary'] == comp['after'] and len(errors['maps']) == 30
    assert all(r['map_id'] != TARGET for key in ['false_positives','false_negatives'] for r in errors[key])
    py_log, node_log = LOGS/'python-tests.log', LOGS/'node-tests.log'
    py, node = [p.read_text(encoding='utf-8') for p in (py_log,node_log)]
    assert re.search(r'Ran 397 tests',py) and re.search(r'\nOK\s*$',py)
    assert '# tests 6' in node and '# fail 0' in node
    files.extend([py_log,node_log])
    audit = dict(date='2026-12-16',split='development',holdout_executed=False,source_hashes=sources,
                 python_tests=397,node_tests=6,runs=runs,variants_checked=2,prior_fn_reviewed=124,
                 separate_world_dental_probes=world_dental_probes(),
                 prior_fp_reviewed=26,artifacts=[reference(path) for path in files])
    save(artifact('validation'),audit)
    print(runs)
    if args.git_ref:
        print('Evaluated sources match',args.git_ref)


if __name__=='__main__':
    main()
