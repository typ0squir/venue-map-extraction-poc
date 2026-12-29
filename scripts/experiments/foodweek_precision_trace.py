"""Join all 17 frozen omissions to current metrics and source-based evidence."""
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
    'region-190':('edge_caption','A5506; number touches the one-pixel inset; no continuing text outside the source border.'),
    'region-225':('edge_caption','A3403; number touches the one-pixel inset; adjacent booth text must not count as continuation.'),
    'region-307':('edge_caption','A6506; edge caption plus the existing thin-frame inset is required.'),
    'region-358':('dense_digit_run','S1101; a dense short digit run has a separate irregular letter on its baseline.'),
    'region-375':('attached_short_row','G01; light background continuation on three sides fails, but the face shares edges with the anchored short row.'),
    'region-376':('attached_short_row','G02; nonmodule short height; shares a complete horizontal edge with an established booth.'),
    'region-377':('attached_short_row','G03; nonmodule short height; shares a complete horizontal edge with an established booth.'),
    'region-378':('attached_short_row','G04; nonmodule short height; shares a complete horizontal edge with an established booth.'),
    'L006':('oblique_frame','Closed teal quadrilateral with a source-contained caption; belongs to a chain of four.'),
    'L007':('oblique_frame','Closed teal quadrilateral with a source-contained caption; belongs to a chain of four.'),
    'L008':('oblique_frame','Closed teal quadrilateral with a source-contained caption; belongs to a chain of four.'),
    'L009':('oblique_frame','Double-length closed teal quadrilateral; same short side and angle as the three adjacent faces.'),
    'region-288':('boundary_mismatch','A9119; existing pale fill is 24x24 occupied pixels versus 22x22 GT; IoU 0.84028. No speculative contraction of existing shapes.'),
    'B4001-House-of-Sauce':('isolated_rounded_frame','Source code B4101, retained historical GT ID B4001-House-of-Sauce. Orange rounded frame has no sufficient same-color layout anchors among surrounding teal frames.'),
    'region-287':('reference_unit_review','v3 combines separately framed and numbered A9117/A9118. Keep separate predictions and unchanged v3; do not merge to improve the score.'),
    'region-382':('reference_unit_review','Source label Ticket bar is a facility. v3 includes this region; preserve v3 and leave FN pending a separate revision.'),
    'region-481':('reference_unit_review','Central C-grid face has no visible booth number. Insufficient evidence to recover as an actual stand; preserve v3 FN.')
}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ['comparison','errors','output']:parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args()
    prior_path=ROOT/'data/evaluations/development-foodweek-residual-trace-2026-12-05.json'
    prior=read(prior_path);comparison=read(args.comparison);errors=read(args.errors)
    old={c['truth_id']:c for c in prior['cases'] if not c['recovered']}
    assert set(old)==set(NOTES) and len(old)==17
    current=next(m for m in comparison['maps'] if m['map_id']=='foodweek-2025')
    matches={m['truth_id']:m for m in current['after']['thresholds']['0.85']['matches']}
    missing={c['truth_id']:c for c in errors['false_negatives'] if c['map_id']=='foodweek-2025'}
    cases=[]
    for tid,case in old.items():
        category,note=NOTES[tid]
        cases.append(dict(truth_id=tid,bounds_pixels=case['bounds_pixels'],category=category,note=note,
            recovered=tid in matches,matched_prediction=matches.get(tid),
            remaining_error=missing.get(tid),prior_reason=case['after_reason']))
    result=dict(date='2026-12-05',split='development',holdout_executed=False,independent_review_completed=False,
        prior_trace=prior_path.relative_to(ROOT).as_posix(),prior_trace_sha256=digest(prior_path),
        comparison=args.comparison.resolve().relative_to(ROOT).as_posix(),comparison_sha256=digest(args.comparison),
        errors=args.errors.resolve().relative_to(ROOT).as_posix(),errors_sha256=digest(args.errors),
        summary=dict(before_missing=17,recovered=sum(c['recovered'] for c in cases),after_missing=len(missing),
            remaining_categories=dict(Counter(c['category'] for c in cases if not c['recovered']))),cases=cases)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(result['summary'])


if __name__=='__main__':main()
