"""Reproduce fragment recovery with text-seam and secondary-frame ablations.

Only frozen development inputs are selectable. Disabling both mechanisms must
reproduce the saved preceding geometry; all-enabled must reproduce the new run.
"""
import argparse
from collections import Counter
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
from pale_fill_ablation import overlap_mask
from venue_map_extraction import extractor,frames
from venue_map_extraction.evaluation import evaluate,footprint,iou_matrix,matching_at
from venue_map_extraction.render import rings


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def footprints(data,shape):
    return [footprint([((np.asarray(p)+[b['x'],b['y']])*data['hall']['unitSizePixels']+data['hall']['originPixels']).tolist()
        for p in rings(b)],shape[:2],xor='polygons' in b) for b in data['booths']]


def same_geometry(a,b):return a['hall']==b['hall'] and a['booths']==b['booths']


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'data/evaluations/development-fragment-recovery-comparison-2026-12-02.json')
    parser.add_argument('--ablation-output-dir',type=Path,default=ROOT/'outputs/fragment-recovery-ablation-2026-12-02')
    args=parser.parse_args()
    ablation_dir=ROOT/args.ablation_output_dir
    prior_path=ROOT/'data/evaluations/development-pale-fill-2026-12-02.json'
    current_path=ROOT/'data/evaluations/development-fragment-recovery-2026-12-02.json'
    before_dir=ROOT/'outputs/development-pale-fill-2026-12-02'
    after_dir=ROOT/'outputs/development-fragment-recovery-2026-12-02'
    revision_path=ROOT/'data/annotations/revisions/2026-12-01-source-review/index.json'
    history_path=ROOT/'data/evaluations/development-pale-fill-comparison-2026-12-02.json'
    rejected_path=ROOT/'data/evaluations/development-fragment-recovery-rejected-2026-12-02.json'
    revision=load_revision(revision_path);prior=read(prior_path);current=read(current_path)
    if any(digest(ROOT/p)!=sha for p,sha in current['source_hashes'].items()):
        raise ValueError('Code differs from the integrated evaluated version')
    before=rescore(prior_path,before_dir,revision);after=rescore(current_path,after_dir,revision)
    rejected=rescore(rejected_path,ROOT/'outputs/fragment-recovery-rejected-seam-2026-12-02',revision)
    previous={r['map_id']:r for r in prior['results']}
    old_overrides={r['map_id']:r['after'] for r in before['changed_maps']}
    new_overrides={r['map_id']:r['after'] for r in after['changed_maps']}
    manifest=read(ROOT/'data/external/manifest.json');legacy={e['id']:e for e in manifest['legacy_development_maps']}
    history=read(history_path)
    if history['current_report_sha256']!=digest(prior_path):raise ValueError('Historical labels target a different run')
    historical={(c['map_id'],c['prediction_index']):c for c in history['remaining_false_positives']}
    result=dict(date='2026-12-02',split='development',holdout_executed=False,
        annotation_revision_index=revision_path.relative_to(ROOT).as_posix(),annotation_revision_sha256=digest(revision_path),
        source_hashes=current['source_hashes'],manifest_sha256=current['manifest_sha256'],
        prior_report_sha256=digest(prior_path),current_report_sha256=digest(current_path),prior_comparison_sha256=digest(history_path),
        protocol='Full images, auto scale/mode, same v2 annotations. Disable both new mechanisms to reproduce preceding geometry; enable both to reproduce current geometry. Cache only raw regions and pitch.',
        before=before['after'],after=after['after'],maps=[],remaining_false_positives=[],
        residual_classification_note='Historical labels carried only through identical native pixel masks with one-to-one matching. Changed unmatched geometry remains unclassified; IDs can be renumbered after merging.')
    result['rejected_experiment']=dict(report=rejected_path.relative_to(ROOT).as_posix(),sha256=digest(rejected_path),
        summary=rejected['after'],reason='Ink near a JPEG-tinted aisle caused false joins; now every actual gap row must contain dark ink.',lost_truth_ids={})
    for rr in read(rejected_path)['results']:
        old=previous[rr['map_id']]
        lost=sorted({m['truth_id'] for m in old['metrics']['thresholds']['0.85']['matches']}-
                    {m['truth_id'] for m in rr['metrics']['thresholds']['0.85']['matches']})
        if lost:result['rejected_experiment']['lost_truth_ids'][rr['map_id']]=lost
    original_regions=extractor._regions;original_pitch=extractor._pitch
    original_seam=extractor._text_seam;original_frames=extractor.colored_frames
    for row in current['results']:
        key=row['map_id'];old=previous[key]
        for field in ['execution_status','input_sha256','annotation_sha256']:
            if row[field]!=old[field]:raise ValueError(f'{field} changed: {key}')
        om=old_overrides.get(key,old['metrics']);nm=new_overrides.get(key,row['metrics'])
        item=dict(map_id=key,execution_status=row['execution_status'],before=om,after=nm,variants={},
            lost_truth_ids={},gained_truth_ids={})
        if row['execution_status']=='succeeded':
            data=read(before_dir/key/'booths.json');actual=read(after_dir/key/'booths.json')
            image=cv2.imdecode(np.fromfile(ROOT/row['input'],np.uint8),cv2.IMREAD_COLOR)
            active=bool(row['diagnostics']['textSeamJoins'] or row['diagnostics']['recoveredColorFrames'])
            if active:
                cached=original_regions(image);pitch=original_pitch(cached[0],None)
                path=revision['overrides'].get(key,{}).get('path',f'data/annotations/development/{key}.json')
                annotation=legacy_annotation(legacy[key]) if key in legacy else read(ROOT/path)
                try:
                    extractor._regions=lambda im:cached
                    extractor._pitch=lambda rr,u:pitch
                    for name,seam,recovery in [('disabled',False,False),('seam_only',True,False),('frames_only',False,True),('enabled',True,True)]:
                        extractor._text_seam=original_seam if seam else lambda *a:None
                        extractor.colored_frames=lambda hsv,white,scale:frames.colored_frames(hsv,white,scale,recover_fragments=recovery)
                        predicted=extractor.extract_map(image)
                        expected=data if name=='disabled' else actual if name=='enabled' else None
                        if expected is not None and not same_geometry(predicted,expected):
                            raise ValueError(f'{key}: {name} does not reproduce saved geometry')
                        if name=='enabled' and predicted['diagnostics']!=actual['diagnostics']:
                            raise ValueError(f'{key}: enabled diagnostics differ')
                        metrics=evaluate(predicted,annotation)
                        if name=='disabled' and metrics!=om:raise ValueError('Control metrics differ')
                        if name=='enabled' and metrics!=nm:raise ValueError('Enabled metrics differ')
                        target=ablation_dir/key/name/'booths.json'
                        target.parent.mkdir(parents=True,exist_ok=True)
                        target.write_text(json.dumps(predicted,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
                        item['variants'][name]=dict(metrics=metrics,prediction_sha256=digest(target),prediction=target.relative_to(ROOT).as_posix())
                        print(key,name,'pred',metrics['predicted'],'TP85',metrics['thresholds']['0.85']['tp'],flush=True)
                finally:
                    extractor._regions=original_regions;extractor._pitch=original_pitch
                    extractor._text_seam=original_seam;extractor.colored_frames=original_frames
                matrix=iou_matrix(footprints(actual,image.shape),footprints(data,image.shape))
                old_index_for_new={i:j for i,j,_ in matching_at(matrix,1-1e-12)}
                added_overlaps=int(np.count_nonzero(overlap_mask(actual,image.shape)&~overlap_mask(data,image.shape)))
            else:
                if not same_geometry(data,actual) or om!=nm:raise ValueError(f'Inactive map changed: {key}')
                old_index_for_new={i:i for i in range(len(data['booths']))};added_overlaps=0
            if added_overlaps:raise ValueError(f'New overlap pixels: {key}')
            item.update(ablation_executed=active,replay_equals_integrated=True,added_overlap_pixels=added_overlaps,
                text_seam_repairs=row['diagnostics']['textSeamRepairs'],frame_recoveries=row['diagnostics']['frameRecoveries'])
            matched={m['prediction'] for m in nm['thresholds']['0.85']['matches']}
            for index in range(len(actual['booths'])):
                if index in matched:continue
                previous_index=old_index_for_new.get(index);case=historical.get((key,previous_index))
                if case and case['current_prediction_sha256']!=old['prediction_sha256']:raise ValueError('Historical candidate hash mismatch')
                result['remaining_false_positives'].append(dict(map_id=key,prediction_index=index,previous_prediction_index=previous_index,
                    historical_prediction_index=case['historical_prediction_index'] if case else None,
                    historical_prediction_sha256=case['historical_prediction_sha256'] if case else None,
                    prior_prediction_sha256=old['prediction_sha256'],current_prediction_sha256=row['prediction_sha256'],
                    historical_category=case['historical_category'] if case else None,
                    historical_spatial_class=case['historical_spatial_class'] if case else None,
                    group=case['group'] if case else 'needs_review_after_geometry_change',geometry_unchanged=previous_index is not None))
        for threshold in ['0.5','0.85']:
            old_ids={m['truth_id'] for m in om['thresholds'][threshold]['matches']}
            new_ids={m['truth_id'] for m in nm['thresholds'][threshold]['matches']}
            item['lost_truth_ids'][threshold]=sorted(old_ids-new_ids);item['gained_truth_ids'][threshold]=sorted(new_ids-old_ids)
        result['maps'].append(item)
    result['summary']=dict(
        text_seam_joins=sum(len(m.get('text_seam_repairs',[])) for m in result['maps']),
        recovered_color_frames=sum(len(m.get('frame_recoveries',[])) for m in result['maps']),
        ablation_maps=sum(m.get('ablation_executed',False) for m in result['maps']),
        replay_equal_maps=sum(m.get('replay_equals_integrated',False) for m in result['maps']),
        unchanged_all_metrics_maps=sum(m['before']==m['after'] for m in result['maps']),
        f1_improved_maps=sum(m['after']['thresholds']['0.85']['f1']>m['before']['thresholds']['0.85']['f1'] for m in result['maps']),
        f1_lower_maps=sum(m['after']['thresholds']['0.85']['f1']<m['before']['thresholds']['0.85']['f1'] for m in result['maps']),
        added_overlap_pixels=sum(m.get('added_overlap_pixels',0) for m in result['maps']),
        lost_truth_ids={t:sum(len(m['lost_truth_ids'][t]) for m in result['maps']) for t in ['0.5','0.85']},
        gained_truth_ids={t:sum(len(m['gained_truth_ids'][t]) for m in result['maps']) for t in ['0.5','0.85']},
        remaining_historical_groups=dict(Counter(c['group'] for c in result['remaining_false_positives'])),
        unresolved_retained=sum(c['group']=='unresolved' for c in result['remaining_false_positives']))
    if len(result['remaining_false_positives'])!=result['after']['all_development']['thresholds']['0.85']['fp']:raise ValueError('Residual FP accounting mismatch')
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['summary'],indent=2))


if __name__=='__main__':main()
