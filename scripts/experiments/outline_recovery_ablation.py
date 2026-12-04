"""Replay outline recovery on frozen development inputs, comparing the same v3.

Disable outline detection to reproduce the preceding success or failure. Cache
only immutable source proposals and raw colored regions, not final geometry.
"""
import argparse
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
from fragment_recovery_ablation import footprints,same_geometry
from pale_fill_ablation import overlap_mask
from venue_map_extraction import extractor
from venue_map_extraction.evaluation import evaluate,iou_matrix,matching_at


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report',type=Path,default=ROOT/'data/evaluations/development-outline-recovery-2026-12-03.json')
    parser.add_argument('--run-dir',type=Path,default=ROOT/'outputs/development-outline-recovery-2026-12-03')
    parser.add_argument('--output',type=Path,default=ROOT/'data/evaluations/development-outline-recovery-comparison-2026-12-03.json')
    parser.add_argument('--ablation-dir',type=Path,default=ROOT/'outputs/outline-recovery-ablation-2026-12-03')
    args=parser.parse_args()
    args.report=args.report.resolve();args.run_dir=args.run_dir.resolve();args.ablation_dir=args.ablation_dir.resolve()
    prior_path=ROOT/'data/evaluations/development-deferred-fill-2026-12-03.json'
    before_dir=ROOT/'outputs/development-deferred-fill-2026-12-03'
    revision_path=ROOT/'data/annotations/revisions/2026-12-03-pending-review/index.json'
    revision=load_revision(revision_path);prior=read(prior_path);current=read(args.report)
    for path,sha in current['source_hashes'].items():
        if digest(ROOT/path)!=sha:raise ValueError('Evaluated source code changed')
    before=rescore(prior_path,before_dir,revision);after=rescore(args.report,args.run_dir,revision)
    previous={r['map_id']:r for r in prior['results']}
    old_overrides={r['map_id']:r['after'] for r in before['changed_maps']}
    new_overrides={r['map_id']:r['after'] for r in after['changed_maps']}
    legacy={e['id']:e for e in read(ROOT/'data/external/manifest.json')['legacy_development_maps']}
    result=dict(date='2026-12-03',split='development',holdout_executed=False,independent_review_completed=False,
        annotation_revision_index=revision_path.relative_to(ROOT).as_posix(),annotation_revision_sha256=digest(revision_path),
        source_hashes=current['source_hashes'],manifest_sha256=current['manifest_sha256'],
        prior_report=prior_path.relative_to(ROOT).as_posix(),prior_report_sha256=digest(prior_path),
        current_report=args.report.relative_to(ROOT).as_posix(),current_report_sha256=digest(args.report),
        protocol='All 30 full development images, automatic scale/mode, same v3; failed runs are empty predictions. Disable only outline proposals to reproduce the prior run.',
        before=before['after'],after=after['after'],maps=[])
    original_regions=extractor._regions;original_outline=extractor.find_outlined_booths
    for row in current['results']:
        key=row['map_id'];old=previous[key]
        for field in ['input_sha256','annotation_sha256']:
            if row[field]!=old[field]:raise ValueError(f'{field} changed: {key}')
        om=old_overrides.get(key,old['metrics']);nm=new_overrides.get(key,row['metrics'])
        item=dict(map_id=key,execution_status=row['execution_status'],prior_execution_status=old['execution_status'],
                  before=om,after=nm,gained_truth_ids={},lost_truth_ids={},variants={})
        data=read(before_dir/key/'booths.json') if old['execution_status']=='succeeded' else None
        actual=read(args.run_dir/key/'booths.json') if row['execution_status']=='succeeded' else None
        active=bool(row.get('diagnostics',{}).get('outlinedBoothsAdded'))
        if active:
            image=cv2.imdecode(np.fromfile(ROOT/row['input'],np.uint8),cv2.IMREAD_COLOR)
            cached_outline=original_outline(image)
            cached_error=None
            try:cached=original_regions(image)
            except extractor.ExtractionError as error:cached_error=str(error)
            def regions(im):
                if cached_error is not None:raise extractor.ExtractionError(cached_error)
                return cached
            path=revision['overrides'].get(key,{}).get('path',f'data/annotations/development/{key}.json')
            annotation=legacy_annotation(legacy[key]) if key in legacy else read(ROOT/path)
            try:
                extractor._regions=regions
                for name in ['disabled','enabled']:
                    extractor.find_outlined_booths=(lambda im:[]) if name=='disabled' else (lambda im:cached_outline)
                    expected=data if name=='disabled' else actual;failure=None;predicted=None
                    try:predicted=extractor.extract_map(image)
                    except extractor.ExtractionError as error:failure=str(error)
                    if expected is None:
                        if predicted is not None or not failure or failure not in old['stderr']:
                            raise ValueError(f'{key}: control failure differs')
                    elif predicted is None or not same_geometry(predicted,expected):
                        raise ValueError(f'{key}: {name} geometry differs')
                    if name=='enabled' and predicted['diagnostics']!=actual['diagnostics']:
                        raise ValueError(f'{key}: enabled diagnostics differ')
                    metrics=evaluate(predicted,annotation)
                    if metrics!=(om if name=='disabled' else nm):raise ValueError(f'{key}: {name} metrics differ')
                    target=args.ablation_dir/key/name/'booths.json'
                    if predicted is not None:
                        target.parent.mkdir(parents=True,exist_ok=True)
                        target.write_text(json.dumps(predicted,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
                    item['variants'][name]=dict(metrics=metrics,failure=failure,
                        prediction=target.relative_to(ROOT).as_posix() if predicted else None,
                        prediction_sha256=digest(target) if predicted else None)
                    print(key,name,'TP85',metrics['thresholds']['0.85']['tp'],flush=True)
            finally:
                extractor._regions=original_regions;extractor.find_outlined_booths=original_outline
            if data:
                matrix=iou_matrix(footprints(actual,image.shape),footprints(data,image.shape))
                pairs={i:j for i,j,_ in matching_at(matrix,1-1e-12)}
                old_overlap=overlap_mask(data,image.shape)
            else:pairs={};old_overlap=np.zeros(image.shape[:2],bool)
            added=int(np.count_nonzero(overlap_mask(actual,image.shape)&~old_overlap))
        else:
            if row['execution_status']!=old['execution_status'] or om!=nm:
                raise ValueError(f'Inactive execution changed: {key}')
            if data and not same_geometry(data,actual):raise ValueError(f'Inactive geometry changed: {key}')
            pairs={i:i for i in range(len(data['booths']))} if data else {};added=0
        if added:raise ValueError(f'New overlap pixels: {key}')
        if data and set(pairs.values())!=set(range(len(data['booths']))):
            raise ValueError(f'An existing native mask changed: {key}')
        matched={m['prediction'] for m in nm['thresholds']['0.85']['matches']}
        item.update(ablation_executed=active,geometry_verified=True,added_overlap_pixels=added,
            outline_additions=row.get('diagnostics',{}).get('outlinedBoothAdditions',[]),
            unchanged_prediction_correspondence=[dict(current=i,prior=j) for i,j in sorted(pairs.items())],
            new_or_changed_false_positive_indices=sorted(set(range(nm['predicted']))-matched-set(pairs)))
        for threshold in ['0.5','0.85']:
            old_ids={m['truth_id'] for m in om['thresholds'][threshold]['matches']}
            new_ids={m['truth_id'] for m in nm['thresholds'][threshold]['matches']}
            item['lost_truth_ids'][threshold]=sorted(old_ids-new_ids)
            item['gained_truth_ids'][threshold]=sorted(new_ids-old_ids)
        result['maps'].append(item)
    result['summary']=dict(
        outline_additions=sum(len(m['outline_additions']) for m in result['maps']),
        ablation_maps=sum(m['ablation_executed'] for m in result['maps']),
        verified_maps=len(result['maps']),
        unchanged_all_metrics_maps=sum(m['before']==m['after'] for m in result['maps']),
        f1_improved_maps=sum(m['after']['thresholds']['0.85']['f1']>m['before']['thresholds']['0.85']['f1'] for m in result['maps']),
        f1_lower_maps=sum(m['after']['thresholds']['0.85']['f1']<m['before']['thresholds']['0.85']['f1'] for m in result['maps']),
        added_overlap_pixels=sum(m['added_overlap_pixels'] for m in result['maps']),
        lost_truth_ids={t:sum(len(m['lost_truth_ids'][t]) for m in result['maps']) for t in ['0.5','0.85']},
        gained_truth_ids={t:sum(len(m['gained_truth_ids'][t]) for m in result['maps']) for t in ['0.5','0.85']})
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['summary'],indent=2))


if __name__=='__main__':main()
