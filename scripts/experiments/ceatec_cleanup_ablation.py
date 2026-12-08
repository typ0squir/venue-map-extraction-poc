"""Same-v3 occluded CAD cell recovery and diagram rejection comparison and complete on/off replay."""
import argparse
from collections import defaultdict
from copy import deepcopy
import json
from pathlib import Path
import sys
import time
from unittest.mock import patch

import cv2
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts'),str(Path(__file__).resolve().parent)]
from review_false_positives import digest,load_revision
from rescore_annotation_revision import rescore
from fragment_recovery_ablation import footprints
from pale_fill_ablation import overlap_mask
from outline_label_ablation import signature
from venue_map_extraction import extractor,cad_diagram_filter as diagram
from venue_map_extraction.evaluation import evaluate,iou_matrix


def read(p):return json.loads(p.read_text(encoding='utf-8'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report',type=Path,required=True)
    parser.add_argument('--run-dir',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--ablation-dir',type=Path,default=ROOT/'outputs/ceatec-cleanup-ablation-2026-12-08')
    parser.add_argument('--skip-replay',action='store_true',help='Geometry/metrics diagnostic only; never claim an executed ablation')
    args=parser.parse_args()
    for field in ['report','run_dir','output','ablation_dir']:setattr(args,field,getattr(args,field).resolve())
    old_report=ROOT/'data/evaluations/development-ceatec-final-2026-12-08.json'
    old_dir=ROOT/'outputs/development-ceatec-final-2026-12-08'
    revision_path=ROOT/'data/annotations/revisions/2026-12-03-pending-review/index.json'
    prior=read(old_report);report=read(args.report);revision=load_revision(revision_path)
    for p,h in report['source_hashes'].items():assert digest(ROOT/p)==h,p
    before=rescore(old_report,old_dir,revision);after=rescore(args.report,args.run_dir,revision)
    before_overrides={m['map_id']:m['after'] for m in before['changed_maps']}
    after_overrides={m['map_id']:m['after'] for m in after['changed_maps']}
    old_rows={r['map_id']:r for r in prior['results']}
    result=dict(date=report['date'],split='development',holdout_executed=False,independent_review_completed=False,
        prior_report=old_report.relative_to(ROOT).as_posix(),prior_report_sha256=digest(old_report),
        current_report=args.report.relative_to(ROOT).as_posix(),current_report_sha256=digest(args.report),
        annotation_revision_index=revision_path.relative_to(ROOT).as_posix(),annotation_revision_sha256=digest(revision_path),
        source_hashes=report['source_hashes'],manifest_sha256=report['manifest_sha256'],before=before['after'],after=after['after'],maps=[],
        replay_executed=not args.skip_replay,
        protocol='All30 full images, auto, same v3, failures scored empty. Exact occupied-pixel mapping first, then one-to-one changed-mask IoU >= 0.7. Existing and new matches/FP/overlap reported separately. Four full-pipeline variants independently toggle occluded recovery and diagram rejection on changed maps, with initial colored proposals cached.')
    original_regions=extractor._regions
    original_occluded=extractor.append_occluded_frames
    original_filter=diagram.diagram_rejections
    original_drawing=extractor.filter_drawing_clutter
    for row in report['results']:
        key=row['map_id'];old=old_rows[key]
        for field in ['input_sha256','annotation_sha256','execution_status']:assert old[field]==row[field],(key,field)
        om=before_overrides.get(key,old['metrics']);nm=after_overrides.get(key,row['metrics'])
        item=dict(map_id=key,execution_status=row['execution_status'],before=om,after=nm,lost_truth_ids={},gained_truth_ids={},variants={})
        pairs={};changed=[];added_overlap=0
        if row['execution_status']=='succeeded':
            prior_data=read(old_dir/key/'booths.json');current=read(args.run_dir/key/'booths.json')
            image=cv2.imdecode(np.fromfile(ROOT/row['input'],np.uint8),1)
            old_masks=footprints(prior_data,image.shape);new_masks=footprints(current,image.shape)
            lookup=defaultdict(list)
            for j,p in enumerate(old_masks):lookup[signature(p)].append(j)
            for i,p in enumerate(new_masks):
                values=lookup[signature(p)]
                if values:pairs[i]=dict(current=i,prior=values.pop(0),native_mask_equal=True,iou=1.)
            unmatched_old=sorted(set(range(len(old_masks)))-{p['prior'] for p in pairs.values()})
            unmatched_new=sorted(set(range(len(new_masks)))-set(pairs))
            matrix=iou_matrix([new_masks[i] for i in unmatched_new],[old_masks[j] for j in unmatched_old])
            ii,jj=np.nonzero(matrix>=.7)
            options=sorted([(float(matrix[i,j]),unmatched_new[i],unmatched_old[j]) for i,j in zip(ii,jj)],reverse=True)
            used_old={p['prior'] for p in pairs.values()}
            for value,i,j in options:
                if i in pairs or j in used_old:continue
                pairs[i]=dict(current=i,prior=j,native_mask_equal=False,iou=value);used_old.add(j);changed.append(i)
            item['lost_prediction_indices']=sorted(set(range(len(old_masks)))-used_old)
            item['hall_metadata_equal']=prior_data['hall']==current['hall']
            added_overlap=int(np.count_nonzero(overlap_mask(current,image.shape)&~overlap_mask(prior_data,image.shape)))
            if om!=nm and not args.skip_replay:
                try:cached=original_regions(image);cached_error=None
                except extractor.ExtractionError as error:cached=None;cached_error=str(error)
                def cached_regions(im):
                    if cached_error is not None:raise extractor.ExtractionError(cached_error)
                    return deepcopy(cached)
                annotation=read(ROOT/revision['overrides'].get(key,{}).get('path',f'data/annotations/development/{key}.json'))
                variants=[(False,False),(True,False),(False,True),(True,True)]
                for enabled,filtered in variants:
                    name=str(int(enabled))+str(int(filtered))
                    def occluded_with_input(data,im,rs):
                        target=args.ablation_dir/key/'occluded-input.json';target.parent.mkdir(parents=True,exist_ok=True)
                        target.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
                        item['occluded_stage_input']=target.relative_to(ROOT).as_posix()
                        item['occluded_stage_input_sha256']=digest(target)
                        return original_occluded(data,im,rs)
                    def drawing_with_input(im,data):
                        if name=='11':
                            target=args.ablation_dir/key/'drawing-input.json'
                            target.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
                            item['drawing_stage_input']=target.relative_to(ROOT).as_posix()
                            item['drawing_stage_input_sha256']=digest(target)
                        return original_drawing(im,data)
                    started=time.perf_counter()
                    with patch.object(extractor,'_regions',side_effect=cached_regions),patch.object(extractor,'append_occluded_frames',side_effect=occluded_with_input if enabled else lambda data,im,rs:data),patch.object(diagram,'diagram_rejections',side_effect=original_filter if filtered else lambda hsv,boxes,booths:{}),patch.object(extractor,'filter_drawing_clutter',side_effect=drawing_with_input):
                        # Compare the persisted JSON representation: diagnostic
                        # end-run tuples serialize as JSON arrays, just as CLI output.
                        data=json.loads(json.dumps(extractor.extract_map(image)))
                    extraction_seconds=round(time.perf_counter()-started,3)
                    if name=='00':assert data==prior_data,('disabled baseline JSON',key)
                    if name=='11':assert data==current,('enabled final JSON',key)
                    metrics=evaluate(data,annotation)
                    target=args.ablation_dir/key/name/'booths.json';target.parent.mkdir(parents=True,exist_ok=True)
                    target.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
                    item['variants'][name]=dict(occluded_recovery=enabled,diagram_filter=filtered,
                        complete_json_matches_expected=True if name in ['00','11'] else None,metrics=metrics,
                        extraction_seconds=extraction_seconds,
                        prediction=target.relative_to(ROOT).as_posix(),prediction_sha256=digest(target))
                    print(key,name,{k:metrics['thresholds']['0.85'][k] for k in ['tp','fp','fn']},flush=True)
        old_fp=set(range(om['predicted']))-{m['prediction'] for m in om['thresholds']['0.85']['matches']}
        new_fp=set(range(nm['predicted']))-{m['prediction'] for m in nm['thresholds']['0.85']['matches']}
        item.update(prediction_correspondence=[pairs[i] for i in sorted(pairs)],changed_prediction_indices=sorted(changed),
            added_prediction_indices=sorted(set(range(nm['predicted']))-set(pairs)),
            new_false_positive_indices=sorted(i for i in new_fp if i not in pairs or pairs[i]['prior'] not in old_fp),
            removed_prior_false_positive_indices=sorted(i for i in item.get('lost_prediction_indices',[]) if i in old_fp),
            resolved_prior_false_positive_indices=sorted(p['prior'] for i,p in pairs.items() if p['prior'] in old_fp and i not in new_fp),
            inherited_false_positive_pairs=[p for i,p in pairs.items() if i in new_fp and p['prior'] in old_fp],
            added_overlap_pixels=added_overlap)
        for t in ['0.5','0.85']:
            old_ids={m['truth_id'] for m in om['thresholds'][t]['matches']};new_ids={m['truth_id'] for m in nm['thresholds'][t]['matches']}
            item['lost_truth_ids'][t]=sorted(old_ids-new_ids);item['gained_truth_ids'][t]=sorted(new_ids-old_ids)
        result['maps'].append(item)
        print(key,'gained/lost',len(item['gained_truth_ids']['0.85']),len(item['lost_truth_ids']['0.85']),'new FP',len(item['new_false_positive_indices']),'overlap+',added_overlap,flush=True)
    result['summary']=dict(verified_maps=len(result['maps']),replay_maps=sum(bool(m['variants']) for m in result['maps']),
        unchanged_all_metrics_maps=sum(m['before']==m['after'] for m in result['maps']),
        f1_improved_maps=sum(m['after']['thresholds']['0.85']['f1']>m['before']['thresholds']['0.85']['f1'] for m in result['maps']),
        f1_lower_maps=sum(m['after']['thresholds']['0.85']['f1']<m['before']['thresholds']['0.85']['f1'] for m in result['maps']),
        preserved_native_masks=sum(sum(p['native_mask_equal'] for p in m['prediction_correspondence']) for m in result['maps']),
        changed_native_masks=sum(len(m['changed_prediction_indices']) for m in result['maps']),
        lost_prediction_count=sum(len(m.get('lost_prediction_indices',[])) for m in result['maps']),
        added_predictions=sum(len(m['added_prediction_indices']) for m in result['maps']),
        new_false_positives=sum(len(m['new_false_positive_indices']) for m in result['maps']),
        removed_prior_false_positives=sum(len(m['removed_prior_false_positive_indices']) for m in result['maps']),
        resolved_prior_false_positives=sum(len(m['resolved_prior_false_positive_indices']) for m in result['maps']),
        added_overlap_pixels=sum(m['added_overlap_pixels'] for m in result['maps']),
        lost_truth_ids={t:sum(len(m['lost_truth_ids'][t]) for m in result['maps']) for t in ['0.5','0.85']},
        gained_truth_ids={t:sum(len(m['gained_truth_ids'][t]) for m in result['maps']) for t in ['0.5','0.85']})
    args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['summary'],indent=2))


if __name__=='__main__':main()
