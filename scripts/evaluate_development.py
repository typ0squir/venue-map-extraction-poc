"""Evaluate only the frozen development split; holdout IDs are not selectable."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from venue_map_extraction.evaluation import evaluate, validate_annotation
from collect_maps import validate_manifest


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def legacy_annotation(entry):
    raw = json.loads((ROOT / entry['annotation_path']).read_text(encoding='utf-8'))
    with Image.open(ROOT / raw['image']) as image:
        size = list(image.size)
    booths = []
    for b in raw['booths']:
        polygons = [[[x,y],[x+w,y],[x+w,y+h],[x,y+h]] for x,y,w,h in b['rects']]
        booths.append({'id':b['id'], 'polygons':polygons})
    return dict(map_id=entry['id'], split='development', status='reviewed', scope='full_image',
                image=raw['image'], image_size=size, image_sha256=entry['sha256'], booths=booths)


def prepare(entry, legacy=False):
    if entry['split'] != 'development':
        raise ValueError('Holdout execution is not supported')
    if legacy:
        annotation = legacy_annotation(entry)
        annotation_path = ROOT / entry['annotation_path']
        image_path = ROOT / entry['original_path']
        expected_hash = entry['sha256']
    else:
        input_meta = entry['render'] if entry['format']=='pdf' else entry
        image_path = ROOT / 'data/external' / input_meta.get('path', entry['original_path'])
        expected_hash = input_meta['sha256']
        annotation_path = ROOT / 'data/annotations/development' / f"{entry['id']}.json"
        annotation = json.loads(annotation_path.read_text(encoding='utf-8')) if annotation_path.exists() else None
    if digest(image_path) != expected_hash:
        raise ValueError(f"Input hash mismatch: {entry['id']}")
    if annotation is not None:
        if annotation['map_id'] != entry['id'] or annotation['split'] != 'development':
            raise ValueError('Annotation map/split mismatch')
        if annotation['image_sha256'] != expected_hash:
            raise ValueError('Annotation refers to different pixels')
        if (ROOT / annotation['image']).resolve() != image_path.resolve():
            raise ValueError('Annotation input path mismatch')
        if annotation['status']=='reviewed':
            validate_annotation(annotation, ROOT)
    return dict(entry=entry, image_path=image_path, image_sha256=expected_hash, annotation=annotation,
                annotation_sha256=digest(annotation_path) if annotation_path.exists() else None)


def run_one(job, output, timeout):
    entry=job['entry']; target=output/entry['id']; target.mkdir(parents=True,exist_ok=True)
    result=dict(map_id=entry['id'], split='development', group_id=entry['group_id'],
        input=job['image_path'].relative_to(ROOT).as_posix(), input_sha256=job['image_sha256'],
        annotation_sha256=job['annotation_sha256'],
        annotation_status=job['annotation']['status'] if job['annotation'] else 'not_started',
        metrics=None, screening_categories=entry.get('screening_categories',[]))
    started=time.monotonic(); data=None
    command=[sys.executable, str(ROOT/'scripts/export_data.py'), '--input', str(job['image_path']), '--output-dir', str(target)]
    try:
        completed=subprocess.run(command,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=timeout)
        result.update(returncode=completed.returncode, stdout=completed.stdout.strip(), stderr=completed.stderr.strip())
        if completed.returncode==0:
            data=json.loads((target/'booths.json').read_text(encoding='utf-8'))
            result.update(execution_status='succeeded', predicted_count=len(data['booths']),
                          prediction_sha256=digest(target/'booths.json'), diagnostics=data['diagnostics'])
        else:
            result.update(execution_status='extraction_failed', predicted_count=0)
    except subprocess.TimeoutExpired:
        result.update(execution_status='timeout', predicted_count=None, stderr=f'Time limit {timeout}s exceeded')
    result['elapsed_seconds']=round(time.monotonic()-started,3)
    if job['annotation'] and job['annotation']['status']=='reviewed':
        result['metrics']=evaluate(data,job['annotation'])
        result['scoring_status']='scored' if data else 'scored_empty_prediction_after_failure'
    else:
        result['scoring_status']='not_scored_unreviewed_annotation'
    print(f"{entry['id']}: {result['execution_status']}; count={result['predicted_count']}; {result['scoring_status']}",flush=True)
    return result


def main():
    manifest=json.loads((ROOT/'data/external/manifest.json').read_text(encoding='utf-8'))
    validate_manifest(manifest)
    external=[x for x in manifest['maps'] if x['split']=='development']
    legacy=manifest.get('legacy_development_maps',[])
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--id',nargs='+',choices=[x['id'] for x in legacy+external])
    parser.add_argument('--output-dir',type=Path,default=ROOT/'outputs/development-baseline')
    parser.add_argument('--timeout',type=float,default=90)
    parser.add_argument('--workers',type=int,choices=[1,2],default=1)
    parser.add_argument('--date',default=datetime.now(timezone(timedelta(hours=9))).date().isoformat(),
                        help='Report date in Asia/Seoul')
    args=parser.parse_args()
    if args.timeout<=0:parser.error('--timeout must be positive')
    output=args.output_dir.resolve();output.mkdir(parents=True,exist_ok=True)
    # Freeze input/annotation metadata before seeing any production predictions.
    jobs=[prepare(e,e in legacy) for e in legacy+external if not args.id or e['id'] in args.id]
    report=dict(schema_version=1, date=args.date, timezone='Asia/Seoul', split='development',
        extractor_commit=subprocess.run(['git','rev-parse','HEAD'],cwd=ROOT,capture_output=True,text=True,check=True).stdout.strip(),
        source_hashes={p.relative_to(ROOT).as_posix():digest(p) for p in sorted((ROOT/'src/venue_map_extraction').glob('*.py'))},
        manifest_sha256=digest(ROOT/'data/external/manifest.json'),
        environment=dict(python=platform.python_version(),numpy=np.__version__,opencv=cv2.__version__),
        execution=dict(workers=args.workers,opencv_threads=cv2.getNumThreads(),
                       opencv_thread_environment=os.environ.get('OPENCV_FOR_THREADS_NUM')),
        protocol=dict(input='pinned full image, no crops/rescaling',unit_pixels='automatic',unit_meters=3,
                      partition_mode='auto',
                      time_limit_seconds=args.timeout, thresholds=[.5,.85],
                      matching='maximum-cardinality one-to-one at each threshold',
                      failure_scoring='empty predictions for reviewed maps; timeout is a pipeline failure',
                      map_pass='all truth matched at IoU>=0.85; no extras; no overlaps',
                      holdout_executed=False), results=[])
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures=[executor.submit(run_one,job,output,args.timeout) for job in jobs]
        for future in as_completed(futures):
            report['results'].append(future.result())
            report['results'].sort(key=lambda x:x['map_id'])
            (output/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return 0


if __name__=='__main__':
    raise SystemExit(main())
