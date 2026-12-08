"""Trace the 28 frozen v3 misses, separating ten reviewed nonbooth references."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

import cv2
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from review_false_positives import digest
from venue_map_extraction import cad_neighbor_frames as neighbor,outlined_booths as outline,open_cad_frames as opened
from venue_map_extraction.drawing_clutter import source_boxes


def read(p):return json.loads(p.read_text(encoding='utf-8'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ['comparison','errors','run-dir','output']:parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();comparison=read(args.comparison);errors=read(args.errors)
    prior_path=ROOT/'data/evaluations/development-ceatec-residual-trace-2026-12-08.json'
    reference_path=ROOT/'data/evaluations/ceatec-nonbooth-review-2026-12-08.json'
    prior=read(prior_path);reference=read(reference_path)
    excluded={c['truth_id'] for c in reference['reference_units']}
    current=next(m for m in comparison['maps'] if m['map_id']=='ceatec-2025')
    report=read(ROOT/comparison['current_report']);row=next(r for r in report['results'] if r['map_id']=='ceatec-2025')
    stage_path=ROOT/current['neighbor_stage_input'];assert digest(stage_path)==current['neighbor_stage_input_sha256']
    stage=read(stage_path);image=cv2.imdecode(np.fromfile(ROOT/row['input'],np.uint8),1)
    anchors=outline.find_outlined_booths(image);notes=[]
    proposals,quads=neighbor.find_neighbor_frames(image,anchors,source_boxes(stage),observations=notes)
    other,other_quads=neighbor.find_neighbor_frames(image,anchors,source_boxes(stage))
    assert proposals==other and len(quads)==len(other_quads) and all(np.array_equal(a,b) for a,b in zip(quads,other_quads))
    final=read(args.run_dir/'ceatec-2025/booths.json');additions=final['diagnostics']['neighborCadFrameAdditions']
    added={a['finalPredictionIndex']:a for a in additions if a.get('finalPredictionIndex') is not None}
    matches={m['truth_id']:m for m in current['after']['thresholds']['0.85']['matches']}
    missing={c['truth_id']:c for c in errors['false_negatives'] if c['map_id']=='ceatec-2025'};cases=[]
    for old in prior['cases']:
        if old['recovered']:continue
        tid=old['truth_id'];box=old['reference_bounds'];match=matches.get(tid)
        if tid in excluded:category='reviewed_nonexhibition_reference'
        elif old['category']=='nonrectangular_booth':category='trapezoid'
        elif old['current_candidate_stage']=='accepted':category='occupancy_after_edge_expansion'
        else:category=old['current_candidate_stage']
        n=max(notes,key=lambda n:opened._box_iou(box,n['bounds']));value=opened._box_iou(box,n['bounds'])
        addition=added.get(match['prediction']) if match else None
        cases.append(dict(truth_id=tid,category=category,baseline_gate=old['current_candidate_stage'],reference_bounds=box,
            source_decision='reviewed_nonexhibition_reference' if tid in excluded else 'numbered_exhibition_booth',
            recovered=bool(match),matched_prediction=match,stage_addition=addition,
            nearest_rectangular_proposal=n,proposal_bbox_iou=value,
            current_candidate_stage='added' if addition else n['reason'] if value>.8 else 'no_matching_proposal',
            remaining_error=missing.get(tid)))
    assert len(cases)==28 and {c['truth_id'] for c in cases if not c['recovered']}==set(missing)
    groups={}
    for group in sorted({c['category'] for c in cases}):
        rows=[c for c in cases if c['category']==group]
        groups[group]=dict(before=len(rows),recovered=sum(c['recovered'] for c in rows),remaining=sum(not c['recovered'] for c in rows))
    result=dict(date=comparison['date'],split='development',holdout_executed=False,independent_review_completed=False,
        baseline_commit='0d84ac7',prior_trace=prior_path.relative_to(ROOT).as_posix(),prior_trace_sha256=digest(prior_path),
        reference_review=reference_path.relative_to(ROOT).as_posix(),reference_review_sha256=digest(reference_path),
        comparison=args.comparison.resolve().relative_to(ROOT).as_posix(),comparison_sha256=digest(args.comparison),
        errors=args.errors.resolve().relative_to(ROOT).as_posix(),errors_sha256=digest(args.errors),
        input=row['input'],input_sha256=row['input_sha256'],annotation_sha256=row['annotation_sha256'],
        neighbor_stage_input=current['neighbor_stage_input'],neighbor_stage_input_sha256=digest(stage_path),
        observed_algorithm='src/venue_map_extraction/cad_neighbor_frames.py',observed_algorithm_sha256=digest(ROOT/'src/venue_map_extraction/cad_neighbor_frames.py'),
        observations_do_not_change_candidates=True,
        protocol='Captured actual stage input; source-only proposals. Reference IDs/geometry used only for posthoc error attribution. Ten reviewed nonbooths remain in primary v3 scoring.',
        summary=dict(before_missing=28,actual_booths=18,reviewed_nonbooths=10,recovered=sum(c['recovered'] for c in cases),after_missing=len(missing),groups=groups,
            remaining_spatial_classes=dict(Counter(c['spatial_class'] for c in missing.values())),
            proposal_count=len(proposals),trapezoid_count=len(quads),proposal_reasons=dict(Counter(n['reason'] for n in notes)),
            clipped_source_edges=sum('originalBoundsPixels' in a for a in additions)),cases=cases)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(result['summary'],indent=2))


if __name__=='__main__':main()
