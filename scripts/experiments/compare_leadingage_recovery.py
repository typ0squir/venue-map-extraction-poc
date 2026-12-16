"""Compare all development maps on v3, preserving unsuccessful extractions."""
import argparse
from pathlib import Path

from compare_crca_recovery import (AFTER as BEFORE, NEW as OLD, EV, ROOT, INDEX,
                                   compact, digest, load_revision, read, reference, save, scores)

TARGET = 'leadingage-2025'
AFTER = EV/'development-leadingage-recovery-2026-12-16.json'
NEW = ROOT/'outputs/development-leadingage-recovery-2026-12-16'
WORK = ROOT/'outputs/leadingage-work-2026-12-16'


def artifact(kind):
    return EV/f'development-leadingage-recovery-{kind}-2026-12-16.json'


def compare(raw,directory):
    revision = load_revision(INDEX)
    before,old,pre = scores(BEFORE,OLD,revision)
    after,new,post = scores(raw,directory,revision)
    assert len(new) == len(old) == 30
    assert before['manifest_sha256'] == after['manifest_sha256'] == digest(ROOT/'data/external/manifest.json')
    assert before['execution'] == after['execution'] and after['execution']['workers'] == 2
    assert before['protocol'] == after['protocol'] and after['protocol']['time_limit_seconds'] == 90
    assert not after['protocol']['holdout_executed']
    assert after['source_hashes'] == {p.relative_to(ROOT).as_posix():digest(p)
        for p in sorted((ROOT/'src/venue_map_extraction').glob('*.py'))}
    records = []
    for key,row in new.items():
        prior = old[key]
        assert all(prior[k] == row[k] for k in ['input_sha256','annotation_sha256','split'])
        a,b = prior['metrics'],row['metrics']
        changes = {}
        for t in ['0.5','0.85']:
            prev,curr = [{m['truth_id'] for m in metrics['thresholds'][t]['matches']} for metrics in [a,b]]
            changes[t] = dict(gained=sorted(curr-prev),lost=sorted(prev-curr))
        identical = hall = None
        if row['execution_status'] == prior['execution_status'] == 'succeeded':
            left,right = read(OLD/key/'booths.json'),read(directory/key/'booths.json')
            identical = left == right
            hall = left['hall'] == right['hall']
        records.append(dict(map_id=key,input=row['input'],input_sha256=row['input_sha256'],
            annotation_sha256=revision['overrides'].get(key,{}).get('sha256',row['annotation_sha256']),
            before=compact(a),after=compact(b),truth_changes=changes,all_metrics_identical=a==b,
            complete_json_identical=identical,hall_identical=hall,
            before_status=prior['execution_status'],after_status=row['execution_status'],
            before_seconds=prior['elapsed_seconds'],after_seconds=row['elapsed_seconds']))
    other = [r for r in records if r['map_id']!=TARGET]
    summary = dict(verified_maps=len(records),max_seconds=max(r['after_seconds'] for r in records),
        other_maps_all_metrics_identical=sum(m['all_metrics_identical'] for m in other),
        other_maps_complete_json_identical=sum(m['complete_json_identical'] is True for m in other),
        other_preserved_booths=sum(m['before']['predicted'] for m in other if m['complete_json_identical']),
        lost_truth={t:sum(len(m['truth_changes'][t]['lost']) for m in records) for t in ('0.5','0.85')},
        added_overlap_pixels=sum(max(0,m['after']['overlap_pixels']-m['before']['overlap_pixels']) for m in records))
    return dict(date='2026-12-16',split='development',holdout_executed=False,independent_review_completed=False,
        before_report=reference(BEFORE),after_report=reference(raw),annotation_revision=reference(INDEX),
        manifest_sha256=after['manifest_sha256'],source_hashes=after['source_hashes'],
        protocol=after['protocol'],before_execution=before['execution'],after_execution=after['execution'],
        before=pre,after=post,summary=summary,maps=records)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report',type=Path,default=AFTER)
    parser.add_argument('--run-dir',type=Path,default=NEW)
    parser.add_argument('--output',type=Path,default=artifact('comparison'))
    args = parser.parse_args()
    result = compare(args.report.resolve(),args.run_dir.resolve())
    save(args.output,result)
    print(result['summary'],result['after']['all_development'])
    print([r['map_id'] for r in result['maps']
           if not r['all_metrics_identical'] or r['complete_json_identical'] is False])
