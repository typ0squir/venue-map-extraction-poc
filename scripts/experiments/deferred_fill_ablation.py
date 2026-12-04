"""Compare deferred source-fill restoration on the 30 frozen development maps.

Both runs are scored against v3. Disabling only the deferred restoration
must reproduce the prior geometry; enabling it must reproduce the saved run.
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
    parser.add_argument('--report',type=Path,default=ROOT/'data/evaluations/development-deferred-fill-2026-12-03.json')
    parser.add_argument('--run-dir',type=Path,default=ROOT/'outputs/development-deferred-fill-2026-12-03')
    parser.add_argument('--output',type=Path,default=ROOT/'data/evaluations/development-deferred-fill-comparison-2026-12-03.json')
    parser.add_argument('--ablation-dir',type=Path,default=ROOT/'outputs/deferred-fill-ablation-2026-12-03')
    args=parser.parse_args()
    args.report=args.report.resolve();args.run_dir=args.run_dir.resolve();args.ablation_dir=args.ablation_dir.resolve()
    prior_path=ROOT/'data/evaluations/development-text-candidate-protection-2026-12-03.json'
    before_dir=ROOT/'outputs/development-text-candidate-protection-2026-12-03'
    revision_path=ROOT/'data/annotations/revisions/2026-12-03-pending-review/index.json'
    revision=load_revision(revision_path);prior=read(prior_path);current=read(args.report)
    if any(digest(ROOT/p)!=sha for p,sha in current['source_hashes'].items()):
        raise ValueError('Code differs from the integrated evaluated version')
    before=rescore(prior_path,before_dir,revision);after=rescore(args.report,args.run_dir,revision)
    previous={r['map_id']:r for r in prior['results']}
    old_overrides={r['map_id']:r['after'] for r in before['changed_maps']}
    new_overrides={r['map_id']:r['after'] for r in after['changed_maps']}
    manifest=read(ROOT/'data/external/manifest.json');legacy={e['id']:e for e in manifest['legacy_development_maps']}
    result=dict(date='2026-12-03',split='development',holdout_executed=False,independent_review_completed=False,
        annotation_revision_index=revision_path.relative_to(ROOT).as_posix(),annotation_revision_sha256=digest(revision_path),
        source_hashes=current['source_hashes'],manifest_sha256=current['manifest_sha256'],
        prior_report=prior_path.relative_to(ROOT).as_posix(),prior_report_sha256=digest(prior_path),
        current_report=args.report.relative_to(ROOT).as_posix(),current_report_sha256=digest(args.report),
        protocol='All 30 full development images, auto scale/mode, same v3 references; failures scored as empty. Only raw regions/pitch cached during active-map replay.',
        before=before['after'],after=after['after'],maps=[])
    original_restore=extractor.restore_deferred_fills
    original_regions=extractor._regions;original_pitch=extractor._pitch
    for row in current['results']:
        key=row['map_id'];old=previous[key]
        for field in ['execution_status','input_sha256','annotation_sha256']:
            if row[field]!=old[field]:raise ValueError(f'{field} changed: {key}')
        om=old_overrides.get(key,old['metrics']);nm=new_overrides.get(key,row['metrics'])
        item=dict(map_id=key,execution_status=row['execution_status'],before=om,after=nm,
                  gained_truth_ids={},lost_truth_ids={},variants={})
        if row['execution_status']=='succeeded':
            data=read(before_dir/key/'booths.json');actual=read(args.run_dir/key/'booths.json')
            image=cv2.imdecode(np.fromfile(ROOT/row['input'],np.uint8),cv2.IMREAD_COLOR)
            active=bool(row['diagnostics']['deferredSourceFillRepairs'])
            if active:
                cached=original_regions(image);pitch=original_pitch(cached[0],None)
                path=revision['overrides'].get(key,{}).get('path',f'data/annotations/development/{key}.json')
                annotation=legacy_annotation(legacy[key]) if key in legacy else read(ROOT/path)
                try:
                    extractor._regions=lambda im:cached
                    extractor._pitch=lambda rr,u:pitch
                    for name in ['disabled','enabled']:
                        extractor.restore_deferred_fills=(original_restore if name=='enabled' else
                            lambda regions,*a,**kw:(list(regions),[]))
                        predicted=extractor.extract_map(image)
                        expected=data if name=='disabled' else actual
                        if not same_geometry(predicted,expected):raise ValueError(f'{key}: {name} geometry differs')
                        if name=='enabled' and predicted['diagnostics']!=actual['diagnostics']:
                            raise ValueError(f'{key}: enabled diagnostics differ')
                        metrics=evaluate(predicted,annotation)
                        if metrics!=(om if name=='disabled' else nm):raise ValueError(f'{key}: {name} metrics differ')
                        target=args.ablation_dir/key/name/'booths.json';target.parent.mkdir(parents=True,exist_ok=True)
                        target.write_text(json.dumps(predicted,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
                        item['variants'][name]=dict(metrics=metrics,prediction=target.relative_to(ROOT).as_posix(),prediction_sha256=digest(target))
                        print(key,name,'TP85',metrics['thresholds']['0.85']['tp'],flush=True)
                finally:
                    extractor.restore_deferred_fills=original_restore
                    extractor._regions=original_regions;extractor._pitch=original_pitch
                matrix=iou_matrix(footprints(actual,image.shape),footprints(data,image.shape))
                correspondences={i:j for i,j,_ in matching_at(matrix,1-1e-12)}
                added=int(np.count_nonzero(overlap_mask(actual,image.shape)&~overlap_mask(data,image.shape)))
            else:
                if not same_geometry(data,actual) or om!=nm:raise ValueError(f'Inactive map changed: {key}')
                correspondences={i:i for i in range(len(data['booths']))};added=0
            if added:raise ValueError(f'New overlap pixels: {key}')
            matched={m['prediction'] for m in nm['thresholds']['0.85']['matches']}
            item.update(ablation_executed=active,geometry_verified=True,added_overlap_pixels=added,
                deferred_fill_repairs=row['diagnostics']['deferredTextFillRepairs'],
                unchanged_prediction_correspondence=[dict(current=i,prior=j) for i,j in sorted(correspondences.items())],
                new_or_changed_false_positive_indices=sorted(set(range(len(actual['booths'])))-matched-set(correspondences)))
        for threshold in ['0.5','0.85']:
            old_ids={m['truth_id'] for m in om['thresholds'][threshold]['matches']}
            new_ids={m['truth_id'] for m in nm['thresholds'][threshold]['matches']}
            item['lost_truth_ids'][threshold]=sorted(old_ids-new_ids)
            item['gained_truth_ids'][threshold]=sorted(new_ids-old_ids)
        result['maps'].append(item)
    result['summary']=dict(
        restored_candidates=sum(len(m.get('deferred_fill_repairs',[])) for m in result['maps']),
        filled_pixels=sum(d['filledPixels'] for m in result['maps'] for d in m.get('deferred_fill_repairs',[])),
        ablation_maps=sum(m.get('ablation_executed',False) for m in result['maps']),
        geometry_verified_maps=sum(m.get('geometry_verified',False) for m in result['maps']),
        unchanged_all_metrics_maps=sum(m['before']==m['after'] for m in result['maps']),
        f1_improved_maps=sum(m['after']['thresholds']['0.85']['f1']>m['before']['thresholds']['0.85']['f1'] for m in result['maps']),
        f1_lower_maps=sum(m['after']['thresholds']['0.85']['f1']<m['before']['thresholds']['0.85']['f1'] for m in result['maps']),
        added_overlap_pixels=sum(m.get('added_overlap_pixels',0) for m in result['maps']),
        lost_truth_ids={t:sum(len(m['lost_truth_ids'][t]) for m in result['maps']) for t in ['0.5','0.85']},
        gained_truth_ids={t:sum(len(m['gained_truth_ids'][t]) for m in result['maps']) for t in ['0.5','0.85']})
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['summary'],indent=2))


if __name__=='__main__':main()
