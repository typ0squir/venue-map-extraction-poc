"""Account for every prior World Dental miss/extra using fixed-v3 correspondence."""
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


def read(p):return json.loads(p.read_text(encoding='utf-8'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ['comparison','errors','run-dir','output']:parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();comparison=read(args.comparison);errors=read(args.errors)
    old_path=ROOT/'data/evaluations/development-ceatec-cleanup-errors-2026-12-08.json'
    old=read(old_path);key='world-dental-2025';m=next(x for x in comparison['maps'] if x['map_id']==key)
    report=read(ROOT/comparison['current_report']);row=next(x for x in report['results'] if x['map_id']==key)
    data=read(args.run_dir/key/'booths.json');changes=data['diagnostics']['coloredFrameReconciliations']
    annotation_path=ROOT/'data/annotations/development/world-dental-2025.json';annotation=read(annotation_path)
    stage_path=ROOT/m['reconciliation_stage_input'];stage=read(stage_path)
    image=cv2.imdecode(np.fromfile(ROOT/row['input'],np.uint8),1);observations=[]
    replay=reconcile_colored_frames(stage,image,observations=observations)
    assert json.loads(json.dumps(replay))==data
    assert reconcile_colored_frames(data,image)==data
    by_final={c['finalPredictionIndex']:c for c in changes}
    new_matches={x['truth_id']:x for x in m['after']['thresholds']['0.85']['matches']}
    new_truth={x['prediction']:x['truth_id'] for x in m['after']['thresholds']['0.85']['matches']}
    changed_by_prior={i:c for c in changes for i in c['inputIndices']}
    misses=[]
    for case in old['false_negatives']:
        if case['map_id']!=key:continue
        match=new_matches.get(case['truth_id']);change=by_final.get(match['prediction']) if match else None
        misses.append(dict(prior=case,current_match=match,recovered=match is not None,
            source_mechanism=change['kind'] if change else None,
            source_evidence=change['sourceEvidence'] if change else None,
            reconciled_prior_indices=change['inputIndices'] if change else []))
    fps=[];removed=set(m['removed_prior_false_positive_indices']);resolved=set(m['resolved_prior_false_positive_indices'])
    for case in old['false_positives']:
        if case['map_id']!=key:continue
        i=case['prediction_index'];change=changed_by_prior.get(i)
        status='merged_into_source_booth' if i in removed else 'boundary_or_fragment_corrected' if i in resolved else 'unchanged_extra'
        fps.append(dict(prior=case,status=status,
            current_prediction_index=change['finalPredictionIndex'] if change else next(p['current'] for p in m['prediction_correspondence'] if p['prior']==i),
            source_booth_truth_id=new_truth.get(change['finalPredictionIndex']) if change else None))
    remaining=[x for x in errors['false_positives'] if x['map_id']==key]
    result=dict(date=report['date'],split='development',holdout_executed=False,independent_review_completed=False,
        comparison=args.comparison.resolve().relative_to(ROOT).as_posix(),comparison_sha256=digest(args.comparison),
        prior_errors=old_path.relative_to(ROOT).as_posix(),prior_errors_sha256=digest(old_path),
        errors=args.errors.resolve().relative_to(ROOT).as_posix(),errors_sha256=digest(args.errors),
        stage_input=stage_path.relative_to(ROOT).as_posix(),stage_input_sha256=digest(stage_path),
        input=row['input'],input_sha256=row['input_sha256'],prediction_sha256=row['prediction_sha256'],
        annotation=annotation_path.relative_to(ROOT).as_posix(),annotation_sha256=digest(annotation_path),
        annotation_notes=annotation.get('notes'),source_only_observations_do_not_change_output=True,idempotent=True,
        convention=data['diagnostics']['coloredFrameConvention'],observations=observations,
        missed_booth_cases=misses,prior_false_positive_cases=fps,remaining_false_positives=remaining,
        summary=dict(prior_misses=len(misses),recovered=sum(x['recovered'] for x in misses),
            prior_spatial_counts=dict(Counter(x['prior']['spatial_class'] for x in misses)),
            source_mechanisms=dict(Counter(x['source_mechanism'] for x in misses)),
            changed_booths=len(changes),change_types=dict(Counter(x['kind'] for x in changes)),
            prior_fp_status=dict(Counter(x['status'] for x in fps)),remaining_fp_spatial_counts=dict(Counter(x['spatial_class'] for x in remaining))),
        limitations=['Spatial outside_reference does not establish semantic non-booth status. Remaining extras require source review.',
                    'Source review by the implementing agent is not an independent annotation review.',
                    'Thresholds were developed on the development images; holdout generalization is not established.'])
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['summary'],indent=2))


if __name__=='__main__':main()
