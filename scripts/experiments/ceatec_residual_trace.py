"""Trace all 104 frozen omissions using the actual detail-stage input."""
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
from review_false_positives import digest
from venue_map_extraction import cad_detail_frames as detail,outlined_booths as outline,open_cad_frames as opened
from venue_map_extraction.drawing_clutter import source_boxes


def read(p):return json.loads(p.read_text(encoding='utf-8'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ['comparison','errors','run-dir','output']:parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();comparison=read(args.comparison);errors=read(args.errors)
    diagnosis_path=ROOT/'data/evaluations/development-ceatec-residual-diagnosis-2026-12-08.json';diagnosis=read(diagnosis_path)
    current=next(m for m in comparison['maps'] if m['map_id']=='ceatec-2025')
    report=read(ROOT/comparison['current_report']);row=next(r for r in report['results'] if r['map_id']=='ceatec-2025')
    stage_path=ROOT/current['detail_stage_input'];assert digest(stage_path)==current['detail_stage_input_sha256']
    stage=read(stage_path);image=cv2.imdecode(np.fromfile(ROOT/row['input'],np.uint8),1)
    anchors=outline.find_outlined_booths(image);notes=[]
    proposals=detail.find_detail_frames(image,anchors,prior_boxes=source_boxes(stage),observations=notes)
    assert proposals==detail.find_detail_frames(image,anchors,prior_boxes=source_boxes(stage))
    final=read(args.run_dir/'ceatec-2025/booths.json');additions=final['diagnostics']['detailCadFrameAdditions']
    matches={m['truth_id']:m for m in current['after']['thresholds']['0.85']['matches']}
    missing={c['truth_id']:c for c in errors['false_negatives'] if c['map_id']=='ceatec-2025'};cases=[]
    for old in diagnosis['cases']:
        tid=old['truth_id'];box=old['reference_bounds']
        n=max(notes,key=lambda n:opened._box_iou(box,n['bounds']));value=opened._box_iou(box,n['bounds'])
        stage_name=n['reason'] if value>.8 else 'no_matching_proposal'
        candidates=[a for a in additions if opened._box_iou(box,a['boundsPixels'])>.8]
        cases.append(dict(truth_id=tid,category=old['category'],baseline_gate=old['baseline_gate'],reference_bounds=box,
            source_decision=old['source_decision'],recovered=tid in matches,matched_prediction=matches.get(tid),
            nearest_proposal=n,proposal_bbox_iou=value,current_candidate_stage=stage_name,
            nearby_stage_additions=candidates,remaining_error=missing.get(tid)))
        if tid not in matches and stage_name=='accepted':
            probe=deepcopy(stage)
            outline.append_outlined_booths(probe,[outline.Outline(*n['output_bounds'],n['peers'])],image,edge_collisions=True)
            cases[-1]['single_candidate_append_probe']=dict(
                input='captured pre-detail stage; no other new detail candidates',
                added=len(probe['booths'])-len(stage['booths']),
                blocked=probe['diagnostics']['outlinedCandidatesBlocked'],
                source_edge_collision_retry=True)
    assert len(cases)==104 and {c['truth_id'] for c in cases if not c['recovered']}==set(missing)
    groups={}
    for group in sorted({c['category'] for c in cases}):
        rows=[c for c in cases if c['category']==group]
        groups[group]=dict(before=len(rows),recovered=sum(c['recovered'] for c in rows),remaining=sum(not c['recovered'] for c in rows))
    result=dict(date=comparison['date'],split='development',holdout_executed=False,independent_review_completed=False,
        baseline_commit='4d3e104',diagnosis=diagnosis_path.relative_to(ROOT).as_posix(),diagnosis_sha256=digest(diagnosis_path),
        comparison=args.comparison.resolve().relative_to(ROOT).as_posix(),comparison_sha256=digest(args.comparison),
        errors=args.errors.resolve().relative_to(ROOT).as_posix(),errors_sha256=digest(args.errors),
        input=row['input'],input_sha256=row['input_sha256'],annotation_sha256=row['annotation_sha256'],
        detail_stage_input=current['detail_stage_input'],detail_stage_input_sha256=digest(stage_path),
        observed_algorithm='src/venue_map_extraction/cad_detail_frames.py',observed_algorithm_sha256=digest(ROOT/'src/venue_map_extraction/cad_detail_frames.py'),
        observations_do_not_change_candidates=True,
        protocol='Actual pre-detail pipeline input captured in enabled complete-JSON replay. Source-only candidate observations; reference IDs and boxes used only to diagnose final results.',
        summary=dict(before_missing=104,recovered=sum(c['recovered'] for c in cases),after_missing=len(missing),groups=groups,
            remaining_spatial_classes=dict(Counter(c['spatial_class'] for c in missing.values())),
            remaining_candidate_stages=dict(Counter(c['current_candidate_stage'] for c in cases if not c['recovered'])),
            proposal_count=len(proposals),proposal_reasons=dict(Counter(n['reason'] for n in notes)),
            clipped_source_edges=sum('originalBoundsPixels' in a for a in additions)),cases=cases)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(result['summary'],indent=2))


if __name__=='__main__':main()
