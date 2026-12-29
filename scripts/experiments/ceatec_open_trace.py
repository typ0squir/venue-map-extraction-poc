"""Separate the 186 targeted omissions from the other 73 frozen CEATEC misses."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'scripts')]
from review_false_positives import digest


def read(p):return json.loads(p.read_text(encoding='utf-8'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ['comparison','errors','output']:parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args()
    diagnosis_path=ROOT/'data/evaluations/development-ceatec-open-vertical-diagnosis-2026-12-06.json'
    prior_path=ROOT/'data/evaluations/development-ceatec-recovery-trace-2026-12-06.json'
    diagnosis=read(diagnosis_path);prior=read(prior_path);comparison=read(args.comparison);errors=read(args.errors)
    current=next(m for m in comparison['maps'] if m['map_id']=='ceatec-2025')
    target={c['truth_id']:c for c in diagnosis['cases']}
    matched={m['truth_id']:m for m in current['after']['thresholds']['0.85']['matches']}
    missing={c['truth_id']:c for c in errors['false_negatives'] if c['map_id']=='ceatec-2025'};cases=[]
    for old in prior['cases']:
        if old['recovered']:continue
        tid=old['truth_id'];d=target.get(tid)
        cases.append(dict(truth_id=tid,targeted_no_closed_contour=bool(d),bounds_pixels=old['bounds_pixels'],
            prior_category=old['baseline_category'],candidate_stage=None if d is None else d['candidate_stage'],
            recovered=tid in matched,matched_prediction=matched.get(tid),remaining_error=missing.get(tid)))
    assert len(cases)==259 and sum(c['targeted_no_closed_contour'] for c in cases)==186
    assert {c['truth_id'] for c in cases if not c['recovered']}==set(missing)
    result=dict(date=comparison['date'],split='development',holdout_executed=False,independent_review_completed=False,
        prior_trace=prior_path.relative_to(ROOT).as_posix(),prior_trace_sha256=digest(prior_path),
        diagnosis=diagnosis_path.relative_to(ROOT).as_posix(),diagnosis_sha256=digest(diagnosis_path),
        comparison=args.comparison.resolve().relative_to(ROOT).as_posix(),comparison_sha256=digest(args.comparison),
        errors=args.errors.resolve().relative_to(ROOT).as_posix(),errors_sha256=digest(args.errors),
        scope='All 259 prior CEATEC omissions, explicitly identifying the 186 targeted no-closed-contour cases. Candidate-stage categories are geometry diagnostics, not semantic source judgments.',
        summary=dict(before_missing=259,target_before_missing=186,recovered=sum(c['recovered'] for c in cases),
            target_recovered=sum(c['recovered'] and c['targeted_no_closed_contour'] for c in cases),
            target_remaining=sum(not c['recovered'] and c['targeted_no_closed_contour'] for c in cases),
            other_recovered=sum(c['recovered'] and not c['targeted_no_closed_contour'] for c in cases),after_missing=len(missing),
            remaining_target_stages=dict(Counter(c['candidate_stage'] for c in cases if c['targeted_no_closed_contour'] and not c['recovered'])),
            remaining_other_categories=dict(Counter(c['prior_category'] for c in cases if not c['targeted_no_closed_contour'] and not c['recovered'])),
            remaining_spatial_classes=dict(Counter(c['spatial_class'] for c in missing.values()))),cases=cases)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['summary'],indent=2))


if __name__=='__main__':main()
