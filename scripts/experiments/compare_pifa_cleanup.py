"""Compare all 30 complete original inputs on frozen v3 after gradient-band and small-face cleanup."""
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from review_false_positives import digest,load_revision
from rescore_annotation_revision import rescore

def read(path):return json.loads(path.read_text(encoding='utf-8'))

def main():
    old_report=ROOT/'data/evaluations/development-pifa-recovery-2026-12-10.json'
    report_path=ROOT/'data/evaluations/development-pifa-cleanup-2026-12-11.json'
    old_dir=ROOT/'outputs/development-pifa-recovery-2026-12-10'
    run_dir=ROOT/'outputs/development-pifa-cleanup-extended-2026-12-11'
    index=ROOT/'data/annotations/revisions/2026-12-03-pending-review/index.json'
    revision=load_revision(index);old=read(old_report);report=read(report_path)
    assert len(report['results'])==30 and report['protocol']==dict(old['protocol'],time_limit_seconds=180.)
    assert old['protocol']['time_limit_seconds']==90.
    for p,h in report['source_hashes'].items():assert digest(ROOT/p)==h,p
    before=rescore(old_report,old_dir,revision);after=rescore(report_path,run_dir,revision)
    old_scores={m['map_id']:m['after'] for m in before['changed_maps']}
    new_scores={m['map_id']:m['after'] for m in after['changed_maps']}
    old_rows={r['map_id']:r for r in old['results']};maps=[]
    for row in report['results']:
        key=row['map_id'];previous=old_rows[key]
        for name in ['input_sha256','annotation_sha256','execution_status']:assert row[name]==previous[name],(key,name)
        om=old_scores.get(key,previous['metrics']);nm=new_scores.get(key,row['metrics'])
        details=dict(complete_json_identical=None,booths_json_identical=None,hall_identical=None,preserved_booth_json=0,
            added_ids=[],removed_ids=[],modified_ids=[],new_false_positive_ids=[],removed_false_positive_ids=[])
        if row['execution_status']=='succeeded':
            a=read(old_dir/key/'booths.json');b=read(run_dir/key/'booths.json')
            assert digest(run_dir/key/'booths.json')==row['prediction_sha256']
            ai={v['id']:v for v in a['booths']};bi={v['id']:v for v in b['booths']}
            matched_a={m['prediction'] for m in om['thresholds']['0.85']['matches']}
            matched_b={m['prediction'] for m in nm['thresholds']['0.85']['matches']}
            fp_a={v['id'] for i,v in enumerate(a['booths']) if i not in matched_a}
            fp_b={v['id'] for i,v in enumerate(b['booths']) if i not in matched_b}
            details.update(complete_json_identical=a==b,booths_json_identical=a['booths']==b['booths'],hall_identical=a['hall']==b['hall'],
                preserved_booth_json=sum(ai[k]==bi[k] for k in ai.keys()&bi.keys()),
                added_ids=sorted(bi.keys()-ai.keys()),removed_ids=sorted(ai.keys()-bi.keys()),
                modified_ids=sorted(k for k in ai.keys()&bi.keys() if ai[k]!=bi[k]),new_false_positive_ids=sorted(fp_b-fp_a),removed_false_positive_ids=sorted(fp_a-fp_b))
        lost={t:sorted({m['truth_id'] for m in om['thresholds'][t]['matches']}-{m['truth_id'] for m in nm['thresholds'][t]['matches']}) for t in ['0.5','0.85']}
        gained={t:sorted({m['truth_id'] for m in nm['thresholds'][t]['matches']}-{m['truth_id'] for m in om['thresholds'][t]['matches']}) for t in ['0.5','0.85']}
        maps.append(dict(map_id=key,execution_status=row['execution_status'],before=om,after=nm,all_metrics_identical=om==nm,
            lost_truth=lost,gained_truth=gained,added_overlap_pixels=max(0,nm['overlap_pixels']-om['overlap_pixels']),**details))
    result=dict(date='2026-12-11',split='development',holdout_executed=False,independent_review_completed=False,
        prior_report=old_report.relative_to(ROOT).as_posix(),prior_report_sha256=digest(old_report),
        current_report=report_path.relative_to(ROOT).as_posix(),current_report_sha256=digest(report_path),
        annotation_revision_index=index.relative_to(ROOT).as_posix(),annotation_revision_sha256=digest(index),
        manifest_sha256=report['manifest_sha256'],source_hashes=report['source_hashes'],
        protocol='All 30 frozen complete original images. Same v3 and extraction settings; prior timeout 90s, current extended timeout 180s. Initial current 90s run is preserved separately, including both timeouts. Functional accuracy comparison, not proof of 90s runtime compliance. Failures scored empty. Compare full JSON, booths and hall separately.',
        before=before['after'],after=after['after'],maps=maps,
        summary=dict(verified_maps=len(maps),unchanged_all_metrics_maps=sum(m['all_metrics_identical'] for m in maps),
            unchanged_complete_json_maps=sum(m['complete_json_identical'] is True for m in maps),
            unchanged_booths_json_maps=sum(m['booths_json_identical'] is True for m in maps),
            preserved_booth_json=sum(m['preserved_booth_json'] for m in maps),
            gained_truth_at_85=sum(len(m['gained_truth']['0.85']) for m in maps),
            lost_truth_at_50_and_85=sum(len(ids) for m in maps for ids in m['lost_truth'].values()),
            new_false_positives=sum(len(m['new_false_positive_ids']) for m in maps),
            removed_false_positives=sum(len(m['removed_false_positive_ids']) for m in maps),
            removed_overlap_pixels=sum(max(0,m['before']['overlap_pixels']-m['after']['overlap_pixels']) for m in maps),
            added_overlap_pixels=sum(m['added_overlap_pixels'] for m in maps)))
    target=ROOT/'data/evaluations/development-pifa-cleanup-comparison-2026-12-11.json'
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps(result['summary'],indent=2))
    for m in maps:
        if not m['all_metrics_identical'] or m['complete_json_identical'] is False:
            print(m['map_id'],'metrics equal:',m['all_metrics_identical'],'booths equal:',m['booths_json_identical'])

if __name__=='__main__':main()
