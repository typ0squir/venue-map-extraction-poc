"""Track all 182 prior misses, separating the requested 64+20 from other cases."""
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
    args=parser.parse_args();comparison=read(args.comparison);errors=read(args.errors)
    prior_path=ROOT/'data/evaluations/development-ceatec-open-vertical-trace-2026-12-06.json'
    diagnosis_path=ROOT/'data/evaluations/development-ceatec-caption-diagnosis-2026-12-07.json'
    prior=read(prior_path);diagnosis=read(diagnosis_path);targets={c['truth_id']:c for c in diagnosis['cases']}
    current=next(m for m in comparison['maps'] if m['map_id']=='ceatec-2025')
    matched={m['truth_id']:m for m in current['after']['thresholds']['0.85']['matches']}
    missing={c['truth_id']:c for c in errors['false_negatives'] if c['map_id']=='ceatec-2025'};cases=[]
    for old in prior['cases']:
        if old['recovered']:continue
        tid=old['truth_id'];d=targets.get(tid)
        cases.append(dict(truth_id=tid,target_group=d['prior_group'] if d else 'other_prior_omission',
            bounds_pixels=old['bounds_pixels'],prior_category=old['prior_category'],prior_candidate_stage=old['candidate_stage'],
            candidate_stage=d['new_candidate_stage'] if d else None,recovered=tid in matched,
            matched_prediction=matched.get(tid),remaining_error=missing.get(tid)))
    assert len(cases)==182 and len(targets)==84
    assert {c['truth_id'] for c in cases if not c['recovered']}==set(missing)
    groups={}
    for group in ['no_matching_proposal','corner_caption','other_prior_omission']:
        rows=[c for c in cases if c['target_group']==group]
        groups[group]=dict(before=len(rows),recovered=sum(c['recovered'] for c in rows),remaining=sum(not c['recovered'] for c in rows))
    result=dict(date=comparison['date'],split='development',holdout_executed=False,independent_review_completed=False,
        prior_trace=prior_path.relative_to(ROOT).as_posix(),prior_trace_sha256=digest(prior_path),
        diagnosis=diagnosis_path.relative_to(ROOT).as_posix(),diagnosis_sha256=digest(diagnosis_path),
        comparison=args.comparison.resolve().relative_to(ROOT).as_posix(),comparison_sha256=digest(args.comparison),
        errors=args.errors.resolve().relative_to(ROOT).as_posix(),errors_sha256=digest(args.errors),
        summary=dict(before_missing=182,target_before_missing=84,recovered=sum(c['recovered'] for c in cases),after_missing=len(missing),
            groups=groups,remaining_target_stages=dict(Counter(c['candidate_stage'] for c in cases if c['target_group']!='other_prior_omission' and not c['recovered'])),
            remaining_spatial_classes=dict(Counter(c['spatial_class'] for c in missing.values()))),cases=cases)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(result['summary'],indent=2))


if __name__=='__main__':main()
