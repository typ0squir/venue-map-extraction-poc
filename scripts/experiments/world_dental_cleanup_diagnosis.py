"""Join reviewed source categories to preserved IDs, rejections and precision."""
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
from venue_map_extraction.colored_frame_reconciliation import reconcile_colored_frames
from venue_map_extraction.colored_drawing_filter import drawing_rejections,filter_colored_drawing
from venue_map_extraction.evaluation import evaluate


def read(p):return json.loads(p.read_text(encoding='utf-8'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ['comparison','errors','run-dir','output']:parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();comparison=read(args.comparison);m=next(x for x in comparison['maps'] if x['map_id']=='world-dental-2025')
    source_path=ROOT/'data/evaluations/world-dental-cleanup-source-review-2026-12-08.json';source=read(source_path)
    report=read(ROOT/comparison['current_report']);row=next(x for x in report['results'] if x['map_id']=='world-dental-2025')
    after=read(args.run_dir/row['map_id']/'booths.json');stage=read(ROOT/m['variants']['10']['prediction'])
    image=cv2.imdecode(np.fromfile(ROOT/row['input'],np.uint8),1)
    assert filter_colored_drawing(image,stage)==after
    # Each stage is stable on its own output. Re-entering the earlier stage
    # after removing clutter changes its occupancy constraints; audit that
    # separately rather than treating it as the supported single-pass pipeline.
    assert reconcile_colored_frames(stage,image)==stage
    assert filter_colored_drawing(image,after)==after
    repeated=filter_colored_drawing(image,reconcile_colored_frames(after,image))
    repeated_path=ROOT/'outputs/world-dental-cleanup-work-2026-12-08/reapplied.json'
    repeated_path.parent.mkdir(parents=True,exist_ok=True)
    repeated_path.write_text(json.dumps(repeated,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    changed_ids=[a['id'] for a,b in zip(after['booths'],repeated['booths']) if a!=b]
    assert len(after['booths'])==len(repeated['booths'])
    annotation=read(ROOT/'data/annotations/development/world-dental-2025.json')
    repeated_metrics=evaluate(repeated,annotation)
    removed={x['candidateIndex']:x for x in after['diagnostics']['coloredDrawingRejections']}
    observed=drawing_rejections(image,stage)
    assert set(observed)==set(removed)
    before=read(ROOT/'outputs/development-world-dental-final-2026-12-08/world-dental-2025/booths.json')
    final={b['id']:i for i,b in enumerate(after['booths'])};cases=[]
    for c in source['cases']:
        i=c['prediction_index'];b=before['booths'][i];rejection=removed.get(i)
        if rejection:assert rejection['boothId']==b['id']
        cases.append(dict(source=c,booth_id=b['id'],removed=rejection is not None,rejection=rejection,current_prediction_index=final.get(b['id'])))
    changes=[]
    old={a['truth_id']:a for a in m['before']['thresholds']['0.85']['matches']}
    for a in m['after']['thresholds']['0.85']['matches']:
        if abs(a['iou']-old[a['truth_id']]['iou'])>1e-12:
            changes.append(dict(truth_id=a['truth_id'],before=old[a['truth_id']],after=a))
    result=dict(date=report['date'],split='development',holdout_executed=False,independent_review_completed=False,
        comparison=args.comparison.resolve().relative_to(ROOT).as_posix(),comparison_sha256=digest(args.comparison),
        errors=args.errors.resolve().relative_to(ROOT).as_posix(),errors_sha256=digest(args.errors),
        source_review=source_path.relative_to(ROOT).as_posix(),source_review_sha256=digest(source_path),
        input=row['input'],input_sha256=row['input_sha256'],prediction_sha256=row['prediction_sha256'],
        source_only_replay_matches=True,filter_idempotent=True,precision_stage_idempotent=True,
        combined_reapplication=dict(complete_json_equal=repeated==after,changed_booth_ids=changed_ids,
            prediction=repeated_path.relative_to(ROOT).as_posix(),prediction_sha256=digest(repeated_path),metrics=repeated_metrics,
            interpretation='Not the production execution order: removing grid captions releases one occupancy constraint for a preceding pale-frame proposal. Full extraction is deterministic; the pipeline is not a fixed-point iteration.'),
        source_cases=cases,precision_changes=changes,
        summary=dict(reviewed=len(cases),removed=sum(c['removed'] for c in cases),retained=sum(not c['removed'] for c in cases),
            removed_reasons=dict(Counter(x['reason'] for x in removed.values())),
            retained_categories=dict(Counter(c['source']['source_category'] for c in cases if not c['removed']))),
        residual_analysis={
            'architectural_fixture_or_partition':'30 source-confirmed drawing elements fail the conservative solid-dark-core / repeated connected wall tests; doors, partitions and hatched columns need additional shape evidence.',
            'pale_background_spill':'One small detached pale fragment lacks sufficient adjacency coverage to the confirmed booth frames.',
            'annotation_or_direction_text':'Pax and entry/exit character fragments do not meet the large separated header test.',
            'registration_counter':'The registration caption is outside the long cyan counter; color and aspect alone are insufficient for removal.',
            'prohibition_symbol':'A crossed round facility symbol needs explicit circle/slash geometry evidence.',
            'architectural_line_fragment':'An isolated boundary-line fragment lacks repeated wall/core context.'})
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(result['summary'],indent=2))


if __name__=='__main__':main()
