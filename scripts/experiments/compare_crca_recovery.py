"""Compare complete development runs including empty predictions, using the same v3."""
from pathlib import Path
import argparse
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts'))
from review_false_positives import digest, load_revision
from rescore_annotation_revision import rescore

EV = ROOT/'data/evaluations'
BEFORE = EV/'development-runtime-2026-12-14.json'
OLD = ROOT/'outputs/development-runtime-2026-12-14'
AFTER = EV/'development-crca-recovery-2026-12-16.json'
NEW = ROOT/'outputs/development-crca-recovery-2026-12-16-final'
INDEX = ROOT/'data/annotations/revisions/2026-12-03-pending-review/index.json'
TARGET = 'crca-2024'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def reference(path):
    return dict(path=path.relative_to(ROOT).as_posix(), sha256=digest(path))


def save(path, obj):
    text = json.dumps(obj, ensure_ascii=False, indent=2)+'\n'
    if path.exists():
        if path.read_text(encoding='utf-8') != text:
            raise ValueError(f'Keep prior record: {path}')
    else:
        path.write_text(text,encoding='utf-8',newline='\n')


def scores(report, directory, revision):
    raw = read(report)
    rescored = rescore(report,directory,revision)
    rows = {row['map_id']:row for row in raw['results']}
    for changed in rescored['changed_maps']:
        rows[changed['map_id']]['metrics'] = changed['after']
    return raw, rows, rescored['after']


def compact(metrics):
    return {**metrics, 'thresholds':{
        key:{k:v for k,v in score.items() if k!='matches'}
        for key,score in metrics['thresholds'].items()}}


def compare(report, directory):
    revision = load_revision(INDEX)
    before, old, pre = scores(BEFORE,OLD,revision)
    after, new, post = scores(report,directory,revision)
    assert before['protocol']==after['protocol'] and after['protocol']['time_limit_seconds']==90
    assert before['manifest_sha256']==after['manifest_sha256'] and not after['protocol']['holdout_executed']
    assert after['execution']['workers']==2 and len(new)==30
    hashes = after['source_hashes']
    if report==AFTER:
        assert hashes=={p.relative_to(ROOT).as_posix():digest(p)
                        for p in sorted((ROOT/'src/venue_map_extraction').glob('*.py'))}
    maps = []
    for key, row in new.items():
        prev = old[key]
        assert all(prev[k]==row[k] for k in ['input_sha256','annotation_sha256','split'])
        a, b = prev['metrics'], row['metrics']
        same = hall = None
        if prev['execution_status']==row['execution_status']=='succeeded':
            left = read(OLD/key/'booths.json')
            right = read(directory/key/'booths.json')
            same = left==right
            hall = left['hall']==right['hall']
        changes = {}
        for t in ['0.5','0.85']:
            old_ids, new_ids = [{m['truth_id'] for m in metrics['thresholds'][t]['matches']} for metrics in [a,b]]
            changes[t] = dict(gained=sorted(new_ids-old_ids), lost=sorted(old_ids-new_ids))
        maps.append(dict(map_id=key, input=row['input'],input_sha256=row['input_sha256'],
                         annotation_sha256=revision['overrides'].get(key,{}).get('sha256',row['annotation_sha256']),
                         before=compact(a),after=compact(b),truth_changes=changes,all_metrics_identical=a==b,
                         complete_json_identical=same,hall_identical=hall,
                         before_status=prev['execution_status'],after_status=row['execution_status'],
                         before_seconds=prev['elapsed_seconds'],after_seconds=row['elapsed_seconds']))
    summary = dict(verified_maps=len(maps),
                   other_maps_all_metrics_identical=sum(m['all_metrics_identical'] for m in maps if m['map_id']!=TARGET),
                   other_maps_complete_json_identical=sum(m['complete_json_identical'] is True for m in maps if m['map_id']!=TARGET),
                   max_seconds=max(m['after_seconds'] for m in maps),
                   lost_truth={t:sum(len(m['truth_changes'][t]['lost']) for m in maps) for t in ['0.5','0.85']},
                   added_overlap_pixels=sum(max(0,m['after']['overlap_pixels']-m['before']['overlap_pixels']) for m in maps))
    return dict(date='2026-12-16', split='development',holdout_executed=False,independent_review_completed=False,
                before_report=reference(BEFORE),after_report=reference(report),annotation_revision=reference(INDEX),
                manifest_sha256=after['manifest_sha256'],source_hashes=hashes,
                protocol=after['protocol'],before_execution=before['execution'],after_execution=after['execution'],
                before=pre,after=post,summary=summary,maps=maps)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report',type=Path,default=AFTER)
    parser.add_argument('--run-dir',type=Path,default=NEW)
    parser.add_argument('--output',type=Path,default=EV/'development-crca-recovery-comparison-2026-12-16.json')
    args = parser.parse_args()
    result = compare(args.report.resolve(),args.run_dir.resolve())
    save(args.output,result)
    print(result['summary'],result['after']['all_development'])
    for m in result['maps']:
        if not m['all_metrics_identical'] or m['complete_json_identical'] is False:
            print(m['map_id'],m['after_status'],m['after']['thresholds']['0.85'])
