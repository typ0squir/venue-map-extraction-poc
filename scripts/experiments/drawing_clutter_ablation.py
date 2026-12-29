"""Compare freshly extracted development maps to frozen predictions, same v3.

Replay only the final selection on the preceding predictions and require exact
equality with the fresh full pipeline. Also rerun K-EDU with selection disabled
to reproduce the preceding complete JSON. Reference annotations stay read-only.
"""
import argparse
from collections import Counter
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
from pale_fill_ablation import overlap_mask
from venue_map_extraction import extractor
from venue_map_extraction.drawing_clutter import filter_drawing_clutter


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report',type=Path,default=ROOT/'data/evaluations/development-drawing-clutter-2026-12-04.json')
    parser.add_argument('--run-dir',type=Path,default=ROOT/'outputs/development-drawing-clutter-final-2026-12-04')
    parser.add_argument('--output',type=Path,default=ROOT/'data/evaluations/development-drawing-clutter-comparison-2026-12-04.json')
    args=parser.parse_args()
    args.report=args.report.resolve();args.run_dir=args.run_dir.resolve()
    prior_path=ROOT/'data/evaluations/development-outline-recovery-2026-12-03.json'
    before_dir=ROOT/'outputs/development-outline-recovery-2026-12-03'
    revision_path=ROOT/'data/annotations/revisions/2026-12-03-pending-review/index.json'
    revision=load_revision(revision_path);prior=read(prior_path);current=read(args.report)
    for path,sha in current['source_hashes'].items():
        if digest(ROOT/path)!=sha:raise ValueError(f'Evaluated code changed: {path}')
    before=rescore(prior_path,before_dir,revision);after=rescore(args.report,args.run_dir,revision)
    old_overrides={r['map_id']:r['after'] for r in before['changed_maps']}
    new_overrides={r['map_id']:r['after'] for r in after['changed_maps']}
    previous={r['map_id']:r for r in prior['results']}
    result=dict(date=current['date'],split='development',holdout_executed=False,independent_review_completed=False,
        annotation_revision_index=revision_path.relative_to(ROOT).as_posix(),annotation_revision_sha256=digest(revision_path),
        source_hashes=current['source_hashes'],manifest_sha256=current['manifest_sha256'],
        prior_report=prior_path.relative_to(ROOT).as_posix(),prior_report_sha256=digest(prior_path),
        current_report=args.report.relative_to(ROOT).as_posix(),current_report_sha256=digest(args.report),
        protocol='All 30 full development images, automatic scale/mode, same v3; failed runs score empty. Replay final selection on frozen prior predictions and compare with the fresh full extraction.',
        before=before['after'],after=after['after'],maps=[])
    for row in current['results']:
        key=row['map_id'];old=previous[key]
        for field in ['input_sha256','annotation_sha256','execution_status']:
            if row[field]!=old[field]:raise ValueError(f'{field} changed: {key}')
        om=old_overrides.get(key,old['metrics']);nm=new_overrides.get(key,row['metrics'])
        item=dict(map_id=key,execution_status=row['execution_status'],before=om,after=nm,
                  lost_truth_ids={},gained_truth_ids={},removed=[],unchanged_prediction_correspondence=[])
        if row['execution_status']=='succeeded':
            data=read(before_dir/key/'booths.json');actual=read(args.run_dir/key/'booths.json')
            image=cv2.imdecode(np.fromfile(ROOT/row['input'],np.uint8),cv2.IMREAD_COLOR)
            replay=filter_drawing_clutter(image,data)
            if replay!=actual:raise ValueError(f'Final-stage replay differs from fresh extraction: {key}')
            if data['hall']!=actual['hall']:raise ValueError(f'Hall changed: {key}')
            kept=actual['diagnostics'].get('drawingClutterRetainedIndices',list(range(len(data['booths']))))
            if actual['booths']!=[data['booths'][i] for i in kept]:raise ValueError(f'Surviving geometry changed: {key}')
            item['unchanged_prediction_correspondence']=[dict(current=i,prior=j) for i,j in enumerate(kept)]
            item['removed']=actual['diagnostics'].get('drawingClutterRejections',[])
            removed={r['candidateIndex'] for r in item['removed']}
            if removed!=set(range(len(data['booths'])))-set(kept):raise ValueError(f'Incomplete removal trace: {key}')
            for threshold in ['0.5','0.85']:
                if removed&{m['prediction'] for m in om['thresholds'][threshold]['matches']}:
                    raise ValueError(f'Removed a previously matched prediction: {key} at {threshold}')
            item['added_overlap_pixels']=int(np.count_nonzero(overlap_mask(actual,image.shape)&~overlap_mask(data,image.shape)))
            if item['added_overlap_pixels']:raise ValueError(f'New overlap pixels: {key}')
            item['final_stage_replay_equals_full_extraction']=True
            if key=='k-edu-wave-2025':
                with patch.object(extractor,'filter_drawing_clutter',side_effect=lambda im,d:d):
                    control=extractor.extract_map(image)
                if control!=data:raise ValueError('Disabled-filter control did not reproduce prior full JSON')
                item['disabled_full_extraction_equals_prior_json']=True
        else:
            if om!=nm:raise ValueError(f'Failed-map metrics changed: {key}')
            item['added_overlap_pixels']=0
        for threshold in ['0.5','0.85']:
            old_ids={m['truth_id'] for m in om['thresholds'][threshold]['matches']}
            new_ids={m['truth_id'] for m in nm['thresholds'][threshold]['matches']}
            item['lost_truth_ids'][threshold]=sorted(old_ids-new_ids)
            item['gained_truth_ids'][threshold]=sorted(new_ids-old_ids)
            if item['lost_truth_ids'][threshold]:raise ValueError(f'Lost correspondence: {key}')
        result['maps'].append(item)
        print(key,'removed',len(item['removed']),'TP',nm['thresholds']['0.85']['tp'],flush=True)
    result['summary']=dict(verified_maps=len(result['maps']),
        replay_verified_successful_maps=sum(m.get('final_stage_replay_equals_full_extraction',False) for m in result['maps']),
        unchanged_all_metrics_maps=sum(m['before']==m['after'] for m in result['maps']),
        f1_improved_maps=sum(m['after']['thresholds']['0.85']['f1']>m['before']['thresholds']['0.85']['f1'] for m in result['maps']),
        f1_lower_maps=sum(m['after']['thresholds']['0.85']['f1']<m['before']['thresholds']['0.85']['f1'] for m in result['maps']),
        removal_reasons=dict(Counter(r['reason'] for m in result['maps'] for r in m['removed'])),
        removed_predictions=sum(len(m['removed']) for m in result['maps']),
        preserved_predictions=sum(len(m['unchanged_prediction_correspondence']) for m in result['maps']),
        added_overlap_pixels=sum(m['added_overlap_pixels'] for m in result['maps']),
        lost_truth_ids={t:sum(len(m['lost_truth_ids'][t]) for m in result['maps']) for t in ['0.5','0.85']})
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['summary'],indent=2))


if __name__=='__main__':main()
