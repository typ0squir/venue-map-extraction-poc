"""Reproduce local-frame stage ablations on the two affected development maps."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import cv2
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
from venue_map_extraction import extractor,frames
from venue_map_extraction.evaluation import evaluate


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--id',nargs='+',choices=['klibf-2025','ai-summit-seoul-2025'],
                        default=['klibf-2025','ai-summit-seoul-2025'])
    parser.add_argument('--output-dir',type=Path,default=ROOT/'outputs/local-frames-ablation')
    args=parser.parse_args()
    output=args.output_dir.resolve();output.mkdir(parents=True,exist_ok=True)
    paths={label:ROOT/f'data/evaluations/development-{name}-2026-12-01.json'
           for label,name in [('previous','recall-recovery'),('current','local-frames')]}
    reports={label:json.loads(path.read_text(encoding='utf-8')) for label,path in paths.items()}
    sources={p.relative_to(ROOT).as_posix():digest(p) for p in sorted((ROOT/'src/venue_map_extraction').glob('*.py'))}
    if sources!=reports['current']['source_hashes']:
        raise ValueError('Source differs from the frozen local-frames evaluation')
    original_regions=extractor._regions
    original_framed=extractor._framed_regions
    original_join=frames._join_weak_dividers
    result=dict(date=reports['current']['date'],split='development',holdout_executed=False,
                source_hashes=sources,reports={k:dict(path=p.relative_to(ROOT).as_posix(),sha256=digest(p)) for k,p in paths.items()},
                protocol='Full pinned images and frozen annotations; cache raw color regions; change one stage at a time.',
                variants=dict(current='Unchanged production pipeline.',
                              without_local_frames='Bypass _framed_regions.',
                              without_weak_divider_join='Keep local frames but bypass _join_weak_dividers.'),results=[])
    try:
        for key in args.id:
            previous=next(r for r in reports['previous']['results'] if r['map_id']==key)
            current=next(r for r in reports['current']['results'] if r['map_id']==key)
            annotation_path=ROOT/f'data/annotations/development/{key}.json'
            annotation=json.loads(annotation_path.read_text(encoding='utf-8'))
            if digest(ROOT/current['input'])!=current['input_sha256'] or digest(annotation_path)!=current['annotation_sha256']:
                raise ValueError('Input or annotation changed')
            image=cv2.imdecode(np.fromfile(ROOT/current['input'],np.uint8),cv2.IMREAD_COLOR)
            cached=original_regions(image)
            extractor._regions=lambda image:cached
            record=dict(map_id=key,input_sha256=current['input_sha256'],annotation_sha256=current['annotation_sha256'],variants={})
            for name in result['variants']:
                extractor._framed_regions=original_framed
                frames._join_weak_dividers=original_join
                if name=='without_local_frames':
                    extractor._framed_regions=lambda regions,*args:(regions,0,0)
                if name=='without_weak_divider_join':
                    frames._join_weak_dividers=lambda candidates:(candidates,0)
                data=extractor.extract_map(image)
                metrics=evaluate(data,annotation)
                if name=='current' and metrics!=current['metrics']:
                    raise ValueError('Current output metrics differ from the frozen report')
                if name=='without_local_frames' and metrics!=previous['metrics']:
                    raise ValueError('Bypassing frames does not reproduce previous metrics')
                record['variants'][name]=dict(metrics=metrics,diagnostics=data['diagnostics'])
                target=output/key/name;target.mkdir(parents=True,exist_ok=True)
                (target/'booths.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
                print(key,name,'predicted',metrics['predicted'],'TP85',metrics['thresholds']['0.85']['tp'],flush=True)
            result['results'].append(record)
            (output/'report.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    finally:
        extractor._regions=original_regions
        extractor._framed_regions=original_framed
        frames._join_weak_dividers=original_join


if __name__=='__main__':
    main()
