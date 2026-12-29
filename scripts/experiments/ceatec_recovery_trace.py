"""Track all 293 frozen CEATEC omissions against the same-v3 final comparison."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'scripts')]
from review_false_positives import digest


def read(p):return json.loads(p.read_text(encoding='utf-8'))


def category(reason):
    if reason=='no_matching_closed_contour':return 'no_closed_contour'
    if reason=='existing_boundary_mismatch':return 'boundary_mismatch'
    if reason=='repetition_or_size_gate':return 'layout_or_size'
    if 'core.mean()' in reason:return 'interior_print_density'
    if 'min(w, h)' in reason:return 'size_aspect_or_contour_area'
    if '_shared_light_background' in reason:return 'background_surface'
    if 'label' in reason or '_label_shape' in reason:return 'caption_shape_or_contrast'
    raise ValueError(reason)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ['comparison','errors','output']:parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();diagnosis_path=ROOT/'data/evaluations/development-ceatec-diagnosis-2026-12-05.json'
    diagnosis=read(diagnosis_path);comparison=read(args.comparison);errors=read(args.errors)
    m=next(m for m in comparison['maps'] if m['map_id']=='ceatec-2025')
    matches={c['truth_id']:c for c in m['after']['thresholds']['0.85']['matches']}
    missing={c['truth_id']:c for c in errors['false_negatives'] if c['map_id']=='ceatec-2025'}
    cases=[]
    for old in diagnosis['cases']:
        tid=old['truth_id'];cases.append(dict(truth_id=tid,bounds_pixels=old['bounds_exact'],
            baseline_category=category(old['outline_stage_reason']),baseline_outline_reason=old['outline_stage_reason'],
            baseline_spatial_class=old['spatial_class'],before_max_iou=old['max_iou'],
            recovered=tid in matches,matched_prediction=matches.get(tid),remaining_error=missing.get(tid)))
    assert len(cases)==293 and len({c['truth_id'] for c in cases})==293
    assert {c['truth_id'] for c in cases if not c['recovered']}==set(missing)
    result=dict(date=comparison['date'],split='development',holdout_executed=False,independent_review_completed=False,
        diagnosis=diagnosis_path.relative_to(ROOT).as_posix(),diagnosis_sha256=digest(diagnosis_path),
        comparison=args.comparison.resolve().relative_to(ROOT).as_posix(),comparison_sha256=digest(args.comparison),
        errors=args.errors.resolve().relative_to(ROOT).as_posix(),errors_sha256=digest(args.errors),
        scope='All 293 baseline omissions. Categories describe the frozen baseline outline gate, not a new semantic judgment or the final pipeline rejection stage.',
        summary=dict(before_missing=len(cases),recovered=sum(c['recovered'] for c in cases),after_missing=len(missing),
            baseline_categories=dict(Counter(c['baseline_category'] for c in cases)),
            recovered_categories=dict(Counter(c['baseline_category'] for c in cases if c['recovered'])),
            remaining_baseline_categories=dict(Counter(c['baseline_category'] for c in cases if not c['recovered'])),
            remaining_spatial_classes=dict(Counter(c['spatial_class'] for c in missing.values()))),cases=cases)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['summary'],indent=2))


if __name__=='__main__':main()
