"""Same-v3 all30 comparison, native-mask audit and contrast-label ablation."""
import argparse
from collections import defaultdict
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import patch

import cv2
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from review_false_positives import digest,load_revision
from rescore_annotation_revision import rescore
from fragment_recovery_ablation import footprints
from pale_fill_ablation import overlap_mask
from venue_map_extraction import extractor
from venue_map_extraction.evaluation import evaluate


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def signature(p):
    # Fractional serialization can change an enclosing zero-padding row while
    # retaining exactly the same occupied source pixels. Canonicalize padding.
    yy,xx=np.nonzero(p.pixels)
    if not len(xx):return ('empty',)
    x=int(xx.min());y=int(yy.min());right=int(xx.max())+1;bottom=int(yy.max())+1
    occupied=p.pixels[y:bottom,x:right]
    return p.x+x,p.y+y,occupied.shape,hashlib.sha256(occupied.tobytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report',type=Path,default=ROOT/'data/evaluations/development-outline-label-2026-12-04.json')
    parser.add_argument('--run-dir',type=Path,default=ROOT/'outputs/development-outline-label-2026-12-04')
    parser.add_argument('--output',type=Path,default=ROOT/'data/evaluations/development-outline-label-comparison-2026-12-04.json')
    parser.add_argument('--ablation-dir',type=Path,default=ROOT/'outputs/outline-label-ablation-2026-12-04')
    args=parser.parse_args()
    args.report=args.report.resolve();args.run_dir=args.run_dir.resolve();args.ablation_dir=args.ablation_dir.resolve()
    prior_path=ROOT/'data/evaluations/development-drawing-clutter-2026-12-04.json'
    before_dir=ROOT/'outputs/development-drawing-clutter-final-2026-12-04'
    revision_path=ROOT/'data/annotations/revisions/2026-12-03-pending-review/index.json'
    revision=load_revision(revision_path);prior=read(prior_path);current=read(args.report)
    for p,sha in current['source_hashes'].items():
        if digest(ROOT/p)!=sha:raise ValueError('Evaluated source changed: '+p)
    before=rescore(prior_path,before_dir,revision);after=rescore(args.report,args.run_dir,revision)
    old_overrides={r['map_id']:r['after'] for r in before['changed_maps']}
    new_overrides={r['map_id']:r['after'] for r in after['changed_maps']}
    previous={r['map_id']:r for r in prior['results']}
    result=dict(date=current['date'],split='development',holdout_executed=False,independent_review_completed=False,
        annotation_revision_index=revision_path.relative_to(ROOT).as_posix(),annotation_revision_sha256=digest(revision_path),
        source_hashes=current['source_hashes'],manifest_sha256=current['manifest_sha256'],
        prior_report=prior_path.relative_to(ROOT).as_posix(),prior_report_sha256=digest(prior_path),
        current_report=args.report.relative_to(ROOT).as_posix(),current_report_sha256=digest(args.report),
        protocol='All 30 full development images, automatic scale/mode, same v3. Empty failure scoring. Exact native-mask correspondence for all saved predictions. Disabled/enabled full-pipeline replay on maps with changed metrics; only immutable initial colored proposals and source outline proposals are cached.',
        before=before['after'],after=after['after'],maps=[])
    original_regions=extractor._regions;original_outlines=extractor.find_outlined_booths
    for row in current['results']:
        key=row['map_id'];old=previous[key]
        for field in ['input_sha256','annotation_sha256','execution_status']:
            if row[field]!=old[field]:raise ValueError(f'{field} changed: {key}')
        om=old_overrides.get(key,old['metrics']);nm=new_overrides.get(key,row['metrics'])
        item=dict(map_id=key,execution_status=row['execution_status'],before=om,after=nm,
                  lost_truth_ids={},gained_truth_ids={},variants={})
        pairs={};added_overlap=0;old_fp_kept=0
        if row['execution_status']=='succeeded':
            data=read(before_dir/key/'booths.json');actual=read(args.run_dir/key/'booths.json')
            image=cv2.imdecode(np.fromfile(ROOT/row['input'],np.uint8),cv2.IMREAD_COLOR)
            lookup=defaultdict(list)
            for j,p in enumerate(footprints(data,image.shape)):lookup[signature(p)].append(j)
            for i,p in enumerate(footprints(actual,image.shape)):
                options=lookup[signature(p)]
                if options:pairs[i]=options.pop(0)
            if set(pairs.values())!=set(range(len(data['booths']))):raise ValueError('An old native mask changed: '+key)
            added_overlap=int(np.count_nonzero(overlap_mask(actual,image.shape)&~overlap_mask(data,image.shape)))
            if added_overlap:raise ValueError('New overlap pixels: '+key)
            old_fp=set(range(om['predicted']))-{m['prediction'] for m in om['thresholds']['0.85']['matches']}
            current_fp=set(range(nm['predicted']))-{m['prediction'] for m in nm['thresholds']['0.85']['matches']}
            old_fp_kept=sum(j in old_fp and i in current_fp for i,j in pairs.items())
            if old_fp_kept!=len(old_fp):raise ValueError('Old false-positive classification changed: '+key)
            item['hall_metadata_equal']=data['hall']==actual['hall']
            if om!=nm:
                cached=original_regions(image)
                annotation=read(ROOT/revision['overrides'].get(key,{}).get('path',f'data/annotations/development/{key}.json'))
                for enabled in [False,True]:
                    name='enabled' if enabled else 'disabled'
                    outlines=original_outlines(image,contrast_labels=enabled)
                    with patch.object(extractor,'_regions',side_effect=lambda im:deepcopy(cached)),patch.object(extractor,'find_outlined_booths',return_value=outlines):
                        predicted=extractor.extract_map(image)
                    expected=actual if enabled else data
                    if predicted!=expected:raise ValueError(f'{key}: {name} JSON differs')
                    metrics=evaluate(predicted,annotation)
                    if metrics!=(nm if enabled else om):raise ValueError(f'{key}: {name} v3 metrics differ')
                    target=args.ablation_dir/key/name/'booths.json';target.parent.mkdir(parents=True,exist_ok=True)
                    target.write_text(json.dumps(predicted,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
                    item['variants'][name]=dict(complete_json_matches_expected=True,metrics=metrics,
                        prediction=target.relative_to(ROOT).as_posix(),prediction_sha256=digest(target))
                    print(key,name,metrics['thresholds']['0.85']['tp'],flush=True)
        matched={m['prediction'] for m in nm['thresholds']['0.85']['matches']}
        item.update(added_overlap_pixels=added_overlap,old_false_positives_preserved=old_fp_kept,
            unchanged_prediction_correspondence=[dict(current=i,prior=j) for i,j in sorted(pairs.items())],
            added_prediction_indices=sorted(set(range(nm['predicted']))-set(pairs)),
            new_false_positive_indices=sorted(set(range(nm['predicted']))-matched-set(pairs)))
        for threshold in ['0.5','0.85']:
            old_ids={m['truth_id'] for m in om['thresholds'][threshold]['matches']}
            new_ids={m['truth_id'] for m in nm['thresholds'][threshold]['matches']}
            item['lost_truth_ids'][threshold]=sorted(old_ids-new_ids)
            item['gained_truth_ids'][threshold]=sorted(new_ids-old_ids)
            if item['lost_truth_ids'][threshold]:raise ValueError('Lost a correspondence: '+key)
        result['maps'].append(item)
        print(key,'added',len(item['added_prediction_indices']),'new FP',len(item['new_false_positive_indices']),flush=True)
    result['summary']=dict(verified_maps=len(result['maps']),ablation_maps=sum(bool(m['variants']) for m in result['maps']),
        unchanged_all_metrics_maps=sum(m['before']==m['after'] for m in result['maps']),
        f1_improved_maps=sum(m['after']['thresholds']['0.85']['f1']>m['before']['thresholds']['0.85']['f1'] for m in result['maps']),
        f1_lower_maps=sum(m['after']['thresholds']['0.85']['f1']<m['before']['thresholds']['0.85']['f1'] for m in result['maps']),
        preserved_prediction_masks=sum(len(m['unchanged_prediction_correspondence']) for m in result['maps']),
        added_predictions=sum(len(m['added_prediction_indices']) for m in result['maps']),
        new_false_positives=sum(len(m['new_false_positive_indices']) for m in result['maps']),
        old_false_positives_preserved=sum(m['old_false_positives_preserved'] for m in result['maps']),
        added_overlap_pixels=sum(m['added_overlap_pixels'] for m in result['maps']),
        lost_truth_ids={t:sum(len(m['lost_truth_ids'][t]) for m in result['maps']) for t in ['0.5','0.85']},
        gained_truth_ids={t:sum(len(m['gained_truth_ids'][t]) for m in result['maps']) for t in ['0.5','0.85']})
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['summary'],indent=2))


if __name__=='__main__':main()
