"""Trace the frozen 38 narrow faces and all 142 prior omissions at fixed v3."""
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
from venue_map_extraction import narrow_cad_frames as narrow,outlined_booths as outline


def read(p):return json.loads(p.read_text(encoding='utf-8'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ['comparison','errors','output']:parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();comparison=read(args.comparison);errors=read(args.errors)
    prior_path=ROOT/'data/evaluations/development-ceatec-caption-trace-2026-12-07.json'
    review_path=ROOT/'data/evaluations/ceatec-unit-review-2026-12-07.json'
    prior=read(prior_path);review=read(review_path);targets={c['truth_id']:c for c in review['narrow_units']}
    current=next(m for m in comparison['maps'] if m['map_id']=='ceatec-2025')
    report=read(ROOT/comparison['current_report']);row=next(r for r in report['results'] if r['map_id']=='ceatec-2025')
    image=cv2.imdecode(np.fromfile(ROOT/row['input'],np.uint8),1);anchors=outline.find_outlined_booths(image);observations=[]
    proposals=narrow.find_narrow_cad_frames(image,anchors,observations=observations)
    assert proposals==narrow.find_narrow_cad_frames(image,anchors)
    matched={m['truth_id']:m for m in current['after']['thresholds']['0.85']['matches']}
    missing={c['truth_id']:c for c in errors['false_negatives'] if c['map_id']=='ceatec-2025'};cases=[]
    for old in prior['cases']:
        if old['recovered']:continue
        tid=old['truth_id'];source=targets.get(tid)
        cases.append(dict(truth_id=tid,target_group='narrow_side_face' if source else 'other_prior_omission',
            bounds_pixels=old['bounds_pixels'],source_unit_review=source,
            inherited_candidate_stage=old['candidate_stage'],recovered=tid in matched,
            matched_prediction=matched.get(tid),remaining_error=missing.get(tid)))
    assert len(cases)==142 and len(targets)==38
    assert {c['truth_id'] for c in cases if not c['recovered']}==set(missing)
    groups={}
    for group in ['narrow_side_face','other_prior_omission']:
        rows=[c for c in cases if c['target_group']==group]
        groups[group]=dict(before=len(rows),recovered=sum(c['recovered'] for c in rows),remaining=sum(not c['recovered'] for c in rows))
    result=dict(date=comparison['date'],split='development',holdout_executed=False,independent_review_completed=False,
        baseline_commit='d4ffd21',prior_trace=prior_path.relative_to(ROOT).as_posix(),prior_trace_sha256=digest(prior_path),
        source_unit_review=review_path.relative_to(ROOT).as_posix(),source_unit_review_sha256=digest(review_path),
        comparison=args.comparison.resolve().relative_to(ROOT).as_posix(),comparison_sha256=digest(args.comparison),
        errors=args.errors.resolve().relative_to(ROOT).as_posix(),errors_sha256=digest(args.errors),
        input=row['input'],input_sha256=row['input_sha256'],annotation_sha256=row['annotation_sha256'],
        observed_algorithm='src/venue_map_extraction/narrow_cad_frames.py',observed_algorithm_sha256=digest(ROOT/'src/venue_map_extraction/narrow_cad_frames.py'),
        observations_do_not_change_candidates=True,source_only_observations=observations,
        protocol='Frozen v3 IDs from the preceding diagnosis. Source-only proposal replay uses original outlined anchors; references only label final results. Remaining candidate stages are inherited, not a new exhaustive gate audit.',
        summary=dict(before_missing=142,target_before_missing=38,recovered=sum(c['recovered'] for c in cases),after_missing=len(missing),
            groups=groups,remaining_spatial_classes=dict(Counter(c['spatial_class'] for c in missing.values())),
            remaining_inherited_stages=dict(Counter(c['inherited_candidate_stage'] for c in cases if not c['recovered'])),
            proposal_count=len(proposals),proposal_reasons=dict(Counter(n['reason'] for n in observations))),cases=cases)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(result['summary'],indent=2))


if __name__=='__main__':main()
