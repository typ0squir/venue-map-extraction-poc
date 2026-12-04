"""Replay the final document filter on frozen development predictions.

The unfiltered saved geometry is the control. Validate the integrated result
against that exact subset, and score text-only, directory-only, and both with
the same explicitly versioned annotations. No holdout or extraction is run.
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
sys.path.insert(0,str(ROOT/'scripts'))
from review_false_positives import digest,load_revision
from rescore_annotation_revision import rescore
from venue_map_extraction.document_regions import document_rejections
from venue_map_extraction.evaluation import evaluate
from venue_map_extraction.render import rings
from evaluate_development import legacy_annotation


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def subset(data,removed):
    selected=deepcopy(data)
    selected['booths']=[b for i,b in enumerate(selected['booths']) if i not in removed]
    for i,b in enumerate(selected['booths']):b['id']=f'booth_{i}'
    return selected


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'data/evaluations/development-document-filter-comparison-2026-12-01.json')
    args=parser.parse_args()
    old_path=ROOT/'data/evaluations/development-local-frames-2026-12-01.json'
    new_path=ROOT/'data/evaluations/development-document-filter-2026-12-01.json'
    old=read(old_path);new=read(new_path)
    before_dir=ROOT/'outputs/development-local-frames-2026-12-01'
    after_dir=ROOT/'outputs/development-document-filter-2026-12-01'
    index_path=ROOT/'data/annotations/revisions/2026-12-01-source-review/index.json'
    revision=load_revision(index_path)
    manifest=read(ROOT/'data/external/manifest.json')
    entries={e['id']:e for e in manifest['maps']+manifest['legacy_development_maps'] if e['split']=='development'}
    if any(digest(ROOT/p)!=sha for p,sha in new['source_hashes'].items()):
        raise ValueError('Code differs from the integrated evaluated version')
    # rescore validates every frozen input, reference, prediction, and evaluator.
    before=rescore(old_path,before_dir,revision)
    after=rescore(new_path,after_dir,revision)
    reviews=read(ROOT/'data/evaluations/development-false-positive-review-2026-12-01.json')
    review={(c['map_id'],c['prediction_index']):c for c in reviews['cases']}
    old_rows={r['map_id']:r for r in old['results']}
    changed_old={r['map_id']:r['after'] for r in before['changed_maps']}
    changed_new={r['map_id']:r['after'] for r in after['changed_maps']}
    result=dict(date='2026-12-01',split='development',holdout_executed=False,
        annotation_revision_index=index_path.relative_to(ROOT).as_posix(),annotation_revision_sha256=digest(index_path),
        source_hashes=new['source_hashes'],prior_report_sha256=digest(old_path),current_report_sha256=digest(new_path),
        protocol='Frozen full inputs, automatic scale and mode. Final selection only; all retained geometry and hall metadata must equal the unfiltered control. Same v2 annotations at both thresholds.',
        before=before['after'],after=after['after'],maps=[],removed_cases=[])
    for current in new['results']:
        key=current['map_id'];prior=old_rows[key]
        previous_metrics=changed_old.get(key,prior['metrics']);current_metrics=changed_new.get(key,current['metrics'])
        if current['execution_status']!=prior['execution_status']:
            raise ValueError(f'Execution status changed: {key}')
        if current['input_sha256']!=prior['input_sha256'] or current['annotation_sha256']!=prior['annotation_sha256']:
            raise ValueError('Input/reference changed between stages')
        row=dict(map_id=key,before=previous_metrics,after=current_metrics,
                 execution_status=current['execution_status'],variants={})
        if current['execution_status']=='succeeded':
            data=read(before_dir/key/'booths.json');actual=read(after_dir/key/'booths.json')
            unit=data['hall']['unitSizePixels'];origin=data['hall']['originPixels'];boxes=[]
            for b in data['booths']:
                points=np.concatenate([np.asarray(r)+[b['x'],b['y']] for r in rings(b)])*unit+origin
                lo=points.min(axis=0);hi=points.max(axis=0);boxes.append([*lo,*(hi-lo)])
            image=cv2.imdecode(np.fromfile(ROOT/prior['input'],np.uint8),cv2.IMREAD_COLOR)
            rejected=document_rejections(image,boxes)
            expected=subset(data,rejected)
            if actual['hall']!=expected['hall'] or actual['booths']!=expected['booths']:
                raise ValueError(f'Geometry or selection differs from control: {key}')
            for index,reason in sorted(rejected.items()):
                c=review.get((key,index))
                result['removed_cases'].append(dict(map_id=key,previous_prediction_index=index,
                    previous_prediction_sha256=prior['prediction_sha256'],reason=reason,
                    bounds_pixels=[round(float(v),3) for v in boxes[index]],
                    previous_spatial_class=c['spatial_class'] if c else 'matched',
                    previous_semantic_category=c['semantic_review']['category'] if c else None))
            if rejected:
                path=revision['overrides'].get(key,{}).get('path',f'data/annotations/development/{key}.json')
                annotation=legacy_annotation(entries[key]) if key=='original-sample' else read(ROOT/path)
                for name,removed in [('text_only',{i for i,r in rejected.items() if r=='text_line'}),
                                     ('directory_only',{i for i,r in rejected.items() if r=='directory_column'}),
                                     ('both',set(rejected))]:
                    row['variants'][name]=evaluate(subset(data,removed),annotation)
                if row['variants']['both']!=current_metrics:
                    raise ValueError('Replay metrics differ from actual extraction')
            row['removed_count']=len(rejected)
            row['retained_geometry_and_hall_unchanged']=True
        for threshold in ['0.5','0.85']:
            old_ids={m['truth_id'] for m in previous_metrics['thresholds'][threshold]['matches']}
            new_ids={m['truth_id'] for m in current_metrics['thresholds'][threshold]['matches']}
            row.setdefault('lost_truth_ids',{})[threshold]=sorted(old_ids-new_ids)
            row.setdefault('gained_truth_ids',{})[threshold]=sorted(new_ids-old_ids)
        result['maps'].append(row)
        print(key,'removed',row.get('removed_count',0),'lost',row['lost_truth_ids'],flush=True)
    result['summary']=dict(removed=len(result['removed_cases']),
        reasons=dict(Counter(c['reason'] for c in result['removed_cases'])),
        reviewed_categories=dict(Counter(c['previous_semantic_category'] or c['previous_spatial_class'] for c in result['removed_cases'])),
        changed_maps=sum(m['before']!=m['after'] for m in result['maps']),
        f1_improved_maps=sum(m['after']['thresholds']['0.85']['f1']>m['before']['thresholds']['0.85']['f1'] for m in result['maps']),
        f1_lower_maps=sum(m['after']['thresholds']['0.85']['f1']<m['before']['thresholds']['0.85']['f1'] for m in result['maps']),
        lost_truth_ids={t:sum(len(m['lost_truth_ids'][t]) for m in result['maps']) for t in ['0.5','0.85']},
        preserved_unresolved_cases=all(not any(c['map_id']==u['map_id'] and c['previous_prediction_index']==u['prediction_index']
                                              for c in result['removed_cases']) for u in reviews['unresolved_cases']))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['summary'],ensure_ascii=False,indent=2))


if __name__=='__main__':main()
