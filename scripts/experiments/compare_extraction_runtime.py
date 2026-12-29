"""Verify unchanged v3 accuracy and complete JSON after the 90-second runtime fix."""
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from review_false_positives import digest,load_revision
from rescore_annotation_revision import rescore


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def main():
    reports={
        'prior_90s':ROOT/'data/evaluations/development-pifa-cleanup-parallel-attempt-2026-12-11.json',
        'before':ROOT/'data/evaluations/development-pifa-cleanup-2026-12-11.json',
        'after':ROOT/'data/evaluations/development-runtime-2026-12-14.json',
    }
    directories={
        'prior_90s':ROOT/'outputs/development-pifa-cleanup-2026-12-11',
        'before':ROOT/'outputs/development-pifa-cleanup-extended-2026-12-11',
        'after':ROOT/'outputs/development-runtime-2026-12-14',
    }
    index=ROOT/'data/annotations/revisions/2026-12-03-pending-review/index.json'
    revision=load_revision(index)
    raw={key:read(path) for key,path in reports.items()}
    scores={key:rescore(path,directories[key],revision) for key,path in reports.items()}
    assert raw['after']['protocol']==raw['prior_90s']['protocol']
    assert raw['after']['protocol']==dict(raw['before']['protocol'],time_limit_seconds=90.)
    assert raw['after']['execution']==raw['before']['execution']
    assert raw['after']['execution']['workers']==2
    assert raw['after']['execution']['opencv_threads']==22
    for path,expected in raw['after']['source_hashes'].items():assert digest(ROOT/path)==expected,path
    rows={key:{r['map_id']:r for r in report['results']} for key,report in raw.items()}
    metrics={key:{r['map_id']:r['metrics'] for r in report['results']} for key,report in raw.items()}
    for key,rescored in scores.items():
        metrics[key].update({r['map_id']:r['after'] for r in rescored['changed_maps']})
    maps=[]
    for map_id,after in rows['after'].items():
        before=rows['before'][map_id];initial=rows['prior_90s'][map_id]
        for key in ['input_sha256','annotation_sha256','execution_status']:
            assert before[key]==after[key],(map_id,key)
        assert after['execution_status']!='timeout',map_id
        assert metrics['before'][map_id]==metrics['after'][map_id],map_id
        same=None;count=0
        if after['execution_status']=='succeeded':
            a=read(directories['before']/map_id/'booths.json')
            b=read(directories['after']/map_id/'booths.json')
            same=a==b;assert same,map_id;count=len(b['booths'])
        maps.append(dict(map_id=map_id,execution_status=after['execution_status'],
            input_sha256=after['input_sha256'],annotation_sha256=after['annotation_sha256'],
            before_seconds=before['elapsed_seconds'],after_seconds=after['elapsed_seconds'],
            prior_90s_status=initial['execution_status'],prior_90s_seconds=initial['elapsed_seconds'],
            complete_json_identical=same,preserved_booth_json=count,
            all_metrics_identical=True,before=metrics['before'][map_id],after=metrics['after'][map_id]))
    assert scores['before']['after']==scores['after']['after']
    result=dict(date='2026-12-14',split='development',holdout_executed=False,
        protocol='Same 30 full pinned images, v3, automatic scale/partition, OCR enabled, workers=2, OpenCV=22. Previous 180s accuracy baseline and previous failed 90s run are preserved separately. Current full run uses 90s. Failures score empty. Timing variability remains.',
        reports={key:dict(path=path.relative_to(ROOT).as_posix(),sha256=digest(path),
                          run_dir=directories[key].relative_to(ROOT).as_posix(),
                          execution_metadata=raw[key].get('execution')) for key,path in reports.items()},
        annotation_revision_index=index.relative_to(ROOT).as_posix(),annotation_revision_sha256=digest(index),
        source_hashes=raw['after']['source_hashes'],manifest_sha256=raw['after']['manifest_sha256'],
        prior_90s=scores['prior_90s']['after'],before=scores['before']['after'],after=scores['after']['after'],maps=maps,
        summary=dict(verified_maps=len(maps),unchanged_all_metrics_maps=len(maps),
            unchanged_complete_json_maps=sum(m['complete_json_identical'] is True for m in maps),
            preserved_booth_json=sum(m['preserved_booth_json'] for m in maps),
            timeouts=sum(r['execution_status']=='timeout' for r in raw['after']['results']),
            max_elapsed_seconds=max(r['elapsed_seconds'] for r in raw['after']['results'])))
    target=ROOT/'data/evaluations/development-runtime-comparison-2026-12-14.json'
    content=json.dumps(result,ensure_ascii=False,indent=2)+'\n'
    if target.exists():assert target.read_text(encoding='utf-8')==content,'Keep previous reports'
    else:target.write_text(content,encoding='utf-8',newline='\n')
    print(json.dumps(result['summary'],indent=2),flush=True)


if __name__=='__main__':main()
