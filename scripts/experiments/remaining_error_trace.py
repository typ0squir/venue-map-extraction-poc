"""Observe candidate stages on two development maps without changing extraction."""
import argparse
import json
from pathlib import Path
import sys

import cv2
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from review_false_positives import digest,load_revision
from venue_map_extraction import extractor
from venue_map_extraction.evaluation import footprint,Footprint,intersection

read=lambda p:json.loads(p.read_text(encoding='utf-8'))


def snapshot(regions,truth):
    predicted=[Footprint(r.x,r.y,r.mask.astype(bool)) for r in regions]
    results={}
    for key,t in truth.items():
        union=np.zeros_like(t.pixels);hits=[]
        for i,p in enumerate(predicted):
            common=intersection(p,t)
            if not common:continue
            x=max(p.x,t.x);y=max(p.y,t.y)
            rx=min(p.x+p.pixels.shape[1],t.x+t.pixels.shape[1]);by=min(p.y+p.pixels.shape[0],t.y+t.pixels.shape[0])
            union[y-t.y:by-t.y,x-t.x:rx-t.x]|=p.pixels[y-p.y:by-p.y,x-p.x:rx-p.x]
            hits.append(dict(region_index=i,bounds=[p.x,p.y,p.pixels.shape[1],p.pixels.shape[0]],
                iou=common/(p.area+t.area-common),truth_coverage=common/t.area))
        results[key]=dict(union_coverage=int(np.count_nonzero(union&t.pixels))/t.area,
            max_iou=max([h['iou'] for h in hits],default=0),candidates=hits)
    return dict(region_count=len(regions),truth=results)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'data/evaluations/development-remaining-stage-trace-2026-12-03.json')
    args=parser.parse_args()
    report=read(ROOT/'data/evaluations/development-fragment-recovery-2026-12-02.json')
    analysis_path=ROOT/'data/evaluations/development-remaining-errors-2026-12-03.json';analysis=read(analysis_path)
    revision=load_revision(ROOT/analysis['revision_index'])
    for path,sha in report['source_hashes'].items():
        if digest(ROOT/path)!=sha:raise ValueError('Extractor differs from frozen run')
    result=dict(date='2026-12-03',split='development',holdout_executed=False,
        source_hashes=report['source_hashes'],analysis_sha256=digest(analysis_path),maps=[])
    stages=['_regions','_without_stroke_frames','_join_label_frames','_without_text_rows','_boundary_regions','_framed_regions']
    for key in ['klibf-2025','kpet-setec-2025']:
        row=next(r for r in report['results'] if r['map_id']==key)
        if digest(ROOT/row['input'])!=row['input_sha256']:raise ValueError('Input changed')
        annotation_path=ROOT/revision['overrides'].get(key,{}).get('path',f'data/annotations/development/{key}.json')
        annotation=read(annotation_path);ids={c['truth_id'] for c in analysis['false_negatives'] if c['map_id']==key}
        truth={b['id']:footprint(b['polygons'],annotation['image_size'][::-1],xor=False) for b in annotation['booths'] if b['id'] in ids}
        item=dict(map_id=key,annotation_sha256=digest(annotation_path),input_sha256=row['input_sha256'],stages={})
        originals={name:getattr(extractor,name) for name in stages}
        def wrap(name,original):
            def call(*a,**kw):
                value=original(*a,**kw)
                item['stages'][name]=snapshot(value[0],truth)
                return value
            return call
        try:
            for name,original in originals.items():setattr(extractor,name,wrap(name,original))
            actual=extractor.extract_map(ROOT/row['input'])
        finally:
            for name,original in originals.items():setattr(extractor,name,original)
        expected_path=ROOT/'outputs/development-fragment-recovery-2026-12-02'/key/'booths.json'
        if digest(expected_path)!=row['prediction_sha256']:raise ValueError('Frozen prediction changed')
        expected=read(expected_path)
        assert actual==expected,key
        item.update(final_equals_frozen=True,prediction_sha256=row['prediction_sha256'])
        result['maps'].append(item)
        for tid in sorted(ids):
            print(key,tid,' -> '.join(f'{s}:{item["stages"][s]["truth"][tid]["union_coverage"]:.2f}' for s in stages),flush=True)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':main()
