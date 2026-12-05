"""Trace the five frozen Food Week omissions under unchanged v3 references."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'scripts')]
from review_false_positives import digest


def read(path):return json.loads(path.read_text(encoding='utf-8'))


NOTES={
    'region-288':('boundary_mismatch','A9119: contract only an existing solid pale rectangle to its contained, four-sided vivid source frame.'),
    'B4001-House-of-Sauce':('isolated_rounded_frame','Source B4101, historical GT ID retained: recover rounded outline using established neighboring modules, a large enclosed caption and compact footer; preserve rounded corners.'),
    'region-287':('confirmed_reference_unit_error','v3 combines A9118 and A9117. Source PDF internal divider and two distinct numbers confirm separate units; corrected only in supplemental v5.'),
    'region-382':('confirmed_reference_facility','Source high-resolution label is Ticket box, not Ticket bar. Excluded only in supplemental v5; v3 unchanged.'),
    'region-481':('unresolved_reference_unit','Unnumbered closed C-grid face. No conclusive exhibitor, availability or facility evidence. Retained in both v3 and v5; do not recover speculatively.')
}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ['comparison','errors','output']:parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args()
    prior_path=ROOT/'data/evaluations/development-foodweek-precision-trace-2026-12-05.json'
    prior=read(prior_path);comparison=read(args.comparison);errors=read(args.errors)
    old={c['truth_id']:c for c in prior['cases'] if not c['recovered']}
    assert set(old)==set(NOTES)
    current=next(m for m in comparison['maps'] if m['map_id']=='foodweek-2025')
    matches={m['truth_id']:m for m in current['after']['thresholds']['0.85']['matches']}
    missing={c['truth_id']:c for c in errors['false_negatives'] if c['map_id']=='foodweek-2025'}
    cases=[]
    for tid,case in old.items():
        category,note=NOTES[tid]
        cases.append(dict(truth_id=tid,bounds_pixels=case['bounds_pixels'],category=category,note=note,
            recovered=tid in matches,matched_prediction=matches.get(tid),remaining_error=missing.get(tid),
            prior_category=case['category']))
    source_review=ROOT/'data/evaluations/foodweek-unit-review-2026-12-05.json'
    result=dict(date='2026-12-05',split='development',holdout_executed=False,independent_review_completed=False,
        prior_trace=prior_path.relative_to(ROOT).as_posix(),prior_trace_sha256=digest(prior_path),
        comparison=args.comparison.resolve().relative_to(ROOT).as_posix(),comparison_sha256=digest(args.comparison),
        errors=args.errors.resolve().relative_to(ROOT).as_posix(),errors_sha256=digest(args.errors),
        source_review=source_review.relative_to(ROOT).as_posix(),source_review_sha256=digest(source_review),
        summary=dict(before_missing=5,recovered=sum(c['recovered'] for c in cases),after_missing=len(missing),
            remaining_categories=dict(Counter(c['category'] for c in cases if not c['recovered']))),cases=cases)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(result['summary'])


if __name__=='__main__':main()
