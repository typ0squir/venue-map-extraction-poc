"""Compare frozen development predictions with source-fill refinement off/on.

Only saved development inputs are used. The same explicit annotation revision
and evaluator are applied to both stages; historical labels are carried by ID.
"""
import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys

import cv2
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from review_false_positives import digest,load_revision
from rescore_annotation_revision import rescore
from evaluate_development import legacy_annotation
from venue_map_extraction.pale_fill_refinement import refine_pale_fills
from venue_map_extraction.evaluation import evaluate,footprint
from venue_map_extraction.render import rings


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def replay(data,image):
    result=deepcopy(data);hall=result['hall'];unit=hall['unitSizePixels']
    hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV)
    result['booths'],changes=refine_pale_fills(result['booths'],hsv,
        float(np.percentile(hsv[:,:,2],95)),unit,hall['originPixels'])
    dx=min(0,min(b['x'] for b in result['booths']));dy=min(0,min(b['y'] for b in result['booths']))
    if dx or dy:
        for b in result['booths']:
            b['x']=round(b['x']-dx,4);b['y']=round(b['y']-dy,4)
        hall['originPixels']=[round(v+d*unit,3) for v,d in zip(hall['originPixels'],[dx,dy])]
    hall['cols']=max(hall['cols'],int(np.ceil(max(b['x']+b['width'] for b in result['booths']))))
    hall['rows']=max(hall['rows'],int(np.ceil(max(b['y']+b['height'] for b in result['booths']))))
    return result,changes


def overlap_mask(data,shape):
    coverage=np.zeros(shape[:2],np.int32)
    for b in data['booths']:
        polygons=[((np.asarray(p)+[b['x'],b['y']])*data['hall']['unitSizePixels']+data['hall']['originPixels']).tolist() for p in rings(b)]
        f=footprint(polygons,shape[:2],xor='polygons' in b)
        h,w=f.pixels.shape
        coverage[f.y:f.y+h,f.x:f.x+w]+=f.pixels
    return coverage>1


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'data/evaluations/development-pale-fill-comparison-2026-12-02.json')
    args=parser.parse_args()
    prior_path=ROOT/'data/evaluations/development-boundary-refinement-2026-12-01.json'
    current_path=ROOT/'data/evaluations/development-pale-fill-2026-12-02.json'
    before_dir=ROOT/'outputs/development-boundary-refinement-2026-12-01'
    after_dir=ROOT/'outputs/development-pale-fill-2026-12-02'
    revision_path=ROOT/'data/annotations/revisions/2026-12-01-source-review/index.json'
    prior_comparison_path=ROOT/'data/evaluations/development-boundary-refinement-comparison-2026-12-01.json'
    revision=load_revision(revision_path);prior=read(prior_path);current=read(current_path)
    if any(digest(ROOT/p)!=sha for p,sha in current['source_hashes'].items()):
        raise ValueError('Code differs from the integrated evaluated version')
    before=rescore(prior_path,before_dir,revision);after=rescore(current_path,after_dir,revision)
    previous={r['map_id']:r for r in prior['results']}
    old_overrides={r['map_id']:r['after'] for r in before['changed_maps']}
    new_overrides={r['map_id']:r['after'] for r in after['changed_maps']}
    manifest=read(ROOT/'data/external/manifest.json')
    legacy={e['id']:e for e in manifest['legacy_development_maps']}
    prior_comparison=read(prior_comparison_path)
    if prior_comparison['current_report_sha256']!=digest(prior_path):
        raise ValueError('Historical labels refer to a different control')
    historical={(c['map_id'],c['prediction_index']):c for c in prior_comparison['remaining_false_positives']}
    result=dict(date='2026-12-02',split='development',holdout_executed=False,
        annotation_revision_index=revision_path.relative_to(ROOT).as_posix(),
        annotation_revision_sha256=digest(revision_path),source_hashes=current['source_hashes'],
        manifest_sha256=current['manifest_sha256'],prior_report_sha256=digest(prior_path),
        current_report_sha256=digest(current_path),prior_comparison_sha256=digest(prior_comparison_path),
        protocol='Full images; automatic scale/mode; same v2 truth. Disabled is the frozen preceding stage; enabled replay must equal integrated geometry, diagnostics and metrics. No new detections or annotation edits.',
        before=before['after'],after=after['after'],maps=[],remaining_false_positives=[],
        residual_classification_note='Historical labels carried using preserved candidate identity; changed geometry flagged. Not a new semantic or independent review.')
    for row in current['results']:
        key=row['map_id'];old=previous[key]
        for field in ['execution_status','input_sha256','annotation_sha256']:
            if row[field]!=old[field]:raise ValueError(f'{field} changed: {key}')
        old_metrics=old_overrides.get(key,old['metrics']);new_metrics=new_overrides.get(key,row['metrics'])
        item=dict(map_id=key,execution_status=row['execution_status'],before=old_metrics,after=new_metrics,
                  lost_truth_ids={},gained_truth_ids={},repairs=[])
        if row['execution_status']=='succeeded':
            data=read(before_dir/key/'booths.json');actual=read(after_dir/key/'booths.json')
            image=cv2.imdecode(np.fromfile(ROOT/old['input'],np.uint8),cv2.IMREAD_COLOR)
            expected,changes=replay(data,image)
            if actual['hall']!=expected['hall'] or actual['booths']!=expected['booths']:
                raise ValueError(f'Integrated geometry differs from saved-control replay: {key}')
            if actual['diagnostics']['fillRepairs']!=changes or actual['diagnostics']['sourceFillRepairs']!=len(changes):
                raise ValueError(f'Repair diagnostics differ: {key}')
            if [b['id'] for b in data['booths']]!=[b['id'] for b in actual['booths']]:
                raise ValueError('Detection count, identity or order changed')
            if changes:
                path=revision['overrides'].get(key,{}).get('path',f'data/annotations/development/{key}.json')
                annotation=legacy_annotation(legacy[key]) if key in legacy else read(ROOT/path)
                enabled=evaluate(expected,annotation)
                added_overlaps=int(np.count_nonzero(overlap_mask(actual,image.shape)&~overlap_mask(data,image.shape)))
            else:enabled=old_metrics;added_overlaps=0
            if enabled!=new_metrics:raise ValueError(f'Replay metrics differ: {key}')
            if added_overlaps:raise ValueError(f'New overlap locations: {key}')
            item.update(repairs=changes,replay_equals_integrated=True,detection_count_and_ids_preserved=True,
                        added_overlap_pixels=added_overlaps,variants=dict(disabled=old_metrics,enabled=enabled))
            matched={m['prediction'] for m in new_metrics['thresholds']['0.85']['matches']}
            repaired={c['candidateIndex'] for c in changes}
            for index in range(len(actual['booths'])):
                if index in matched:continue
                case=historical.get((key,index))
                if case and case['current_prediction_sha256']!=old['prediction_sha256']:
                    raise ValueError('Historical candidate hash mismatch')
                result['remaining_false_positives'].append(dict(map_id=key,prediction_index=index,
                    historical_prediction_index=case['historical_prediction_index'] if case else None,
                    historical_prediction_sha256=case['historical_prediction_sha256'] if case else None,
                    prior_prediction_sha256=old['prediction_sha256'],current_prediction_sha256=row['prediction_sha256'],
                    historical_category=case['historical_category'] if case else None,
                    historical_spatial_class=case['historical_spatial_class'] if case else None,
                    group=case['group'] if case else 'unclassified',geometry_changed=index in repaired))
        for threshold in ['0.5','0.85']:
            old_ids={m['truth_id'] for m in old_metrics['thresholds'][threshold]['matches']}
            new_ids={m['truth_id'] for m in new_metrics['thresholds'][threshold]['matches']}
            item['lost_truth_ids'][threshold]=sorted(old_ids-new_ids)
            item['gained_truth_ids'][threshold]=sorted(new_ids-old_ids)
        result['maps'].append(item)
        print(key,'repairs',len(item['repairs']),'lost',item['lost_truth_ids'],flush=True)
    result['summary']=dict(
        refined_candidates=sum(len(m['repairs']) for m in result['maps']),
        geometry_changed_maps=sum(bool(m['repairs']) for m in result['maps']),
        replay_equal_maps=sum(m.get('replay_equals_integrated',False) for m in result['maps']),
        unchanged_all_metrics_maps=sum(m['before']==m['after'] for m in result['maps']),
        f1_improved_maps=sum(m['after']['thresholds']['0.85']['f1']>m['before']['thresholds']['0.85']['f1'] for m in result['maps']),
        f1_lower_maps=sum(m['after']['thresholds']['0.85']['f1']<m['before']['thresholds']['0.85']['f1'] for m in result['maps']),
        added_overlap_pixels=sum(m.get('added_overlap_pixels',0) for m in result['maps']),
        lost_truth_ids={t:sum(len(m['lost_truth_ids'][t]) for m in result['maps']) for t in ['0.5','0.85']},
        gained_truth_ids={t:sum(len(m['gained_truth_ids'][t]) for m in result['maps']) for t in ['0.5','0.85']},
        remaining_historical_groups=dict(Counter(c['group'] for c in result['remaining_false_positives'])),
        unresolved_retained=sum(c['group']=='unresolved' for c in result['remaining_false_positives']),
        unresolved_geometry_changed=[dict(map_id=c['map_id'],prediction_index=c['prediction_index']) for c in result['remaining_false_positives'] if c['group']=='unresolved' and c['geometry_changed']])
    if len(result['remaining_false_positives'])!=result['after']['all_development']['thresholds']['0.85']['fp']:
        raise ValueError('Residual FP accounting mismatch')
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['summary'],indent=2))


if __name__=='__main__':main()
