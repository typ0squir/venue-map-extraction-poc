"""Compare all 30 unchanged original inputs against the same frozen v3 truth.

JPEG90 replay is a separate experiment, not a 31st development evaluation map.
"""
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from review_false_positives import digest,load_revision
from rescore_annotation_revision import rescore


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def main():
    old_report=ROOT/'data/evaluations/development-world-dental-registration-2026-12-10.json'
    report_path=ROOT/'data/evaluations/development-world-dental-registration-jpeg90-2026-12-10.json'
    old_dir=ROOT/'outputs/development-world-dental-registration-2026-12-10'
    run_dir=ROOT/'outputs/development-world-dental-registration-jpeg90-2026-12-10'
    index=ROOT/'data/annotations/revisions/2026-12-03-pending-review/index.json'
    revision=load_revision(index);old=read(old_report);report=read(report_path)
    assert len(report['results'])==30 and old['protocol']==report['protocol']
    for p,h in report['source_hashes'].items():assert digest(ROOT/p)==h,p
    before=rescore(old_report,old_dir,revision);after=rescore(report_path,run_dir,revision)
    old_scores={m['map_id']:m['after'] for m in before['changed_maps']}
    new_scores={m['map_id']:m['after'] for m in after['changed_maps']}
    old_rows={r['map_id']:r for r in old['results']};maps=[]
    for row in report['results']:
        key=row['map_id'];previous=old_rows[key]
        for name in ['input_sha256','annotation_sha256','execution_status']:
            assert row[name]==previous[name],(key,name)
        om=old_scores.get(key,previous['metrics']);nm=new_scores.get(key,row['metrics'])
        same_json=None;preserved=0
        if row['execution_status']=='succeeded':
            old_data=read(old_dir/key/'booths.json');new_data=read(run_dir/key/'booths.json')
            assert digest(run_dir/key/'booths.json')==row['prediction_sha256']
            same_json=old_data==new_data
            assert same_json,('Unexpected original-input change',key)
            preserved=len(new_data['booths'])
        assert om==nm,('Unexpected original-input metric change',key)
        maps.append(dict(map_id=key,execution_status=row['execution_status'],before=om,after=nm,
            complete_json_identical=same_json,preserved_booth_json=preserved))
    result=dict(date='2026-12-10',split='development',holdout_executed=False,independent_review_completed=False,
        prior_report=old_report.relative_to(ROOT).as_posix(),prior_report_sha256=digest(old_report),
        current_report=report_path.relative_to(ROOT).as_posix(),current_report_sha256=digest(report_path),
        annotation_revision_index=index.relative_to(ROOT).as_posix(),annotation_revision_sha256=digest(index),
        manifest_sha256=report['manifest_sha256'],source_hashes=report['source_hashes'],
        protocol='All 30 frozen complete original images. Same v3, auto scale/partition, failures scored empty. Full successful prediction JSON equality proves unchanged IDs, hall, geometry, native masks and diagnostics. JPEG90 experiment is separate.',
        before=before['after'],after=after['after'],maps=maps,
        summary=dict(verified_maps=len(maps),unchanged_all_metrics_maps=len(maps),
            unchanged_complete_json_maps=sum(m['complete_json_identical'] is True for m in maps),
            preserved_booth_json=sum(m['preserved_booth_json'] for m in maps),
            lost_truth_at_50_and_85=0,new_false_positives=0,added_overlap_pixels=0))
    target=ROOT/'data/evaluations/development-world-dental-registration-jpeg90-comparison-2026-12-10.json'
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['summary'],indent=2))


if __name__=='__main__':main()
