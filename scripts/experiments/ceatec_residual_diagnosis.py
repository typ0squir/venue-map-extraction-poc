"""Freeze all 104 v3 misses and distinguish source-review flags from CAD gates."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import cv2
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from review_false_positives import digest
from venue_map_extraction import cad_caption_frames as cap,outlined_booths as outline,open_cad_frames as opened


def read(p):return json.loads(p.read_text(encoding='utf-8'))


def main():
    report_path=ROOT/'data/evaluations/development-ceatec-narrow-2026-12-07.json'
    errors_path=ROOT/'data/evaluations/development-ceatec-narrow-errors-2026-12-07.json'
    annotation_path=ROOT/'data/annotations/development/ceatec-2025.json'
    report=read(report_path);row=next(r for r in report['results'] if r['map_id']=='ceatec-2025')
    for p,h in report['source_hashes'].items():
        assert hashlib.sha256(subprocess.check_output(['git','show','4d3e104:'+p],cwd=ROOT)).hexdigest()==h,p
    observed=['src/venue_map_extraction/'+n+'.py' for n in ['outlined_booths','cad_frames','open_cad_frames','cad_caption_frames']]
    for p in observed:assert digest(ROOT/p)==report['source_hashes'][p]
    assert digest(ROOT/row['input'])==row['input_sha256'] and digest(annotation_path)==row['annotation_sha256']
    prediction=ROOT/'outputs/development-ceatec-narrow-2026-12-07/ceatec-2025/booths.json'
    assert digest(prediction)==row['prediction_sha256']
    image=cv2.imdecode(np.fromfile(ROOT/row['input'],np.uint8),1);established=outline.find_outlined_booths(image);notes=[]
    proposals=cap.find_caption_frames(image,established,observations=notes)
    assert proposals==cap.find_caption_frames(image,established)
    truth={c['id']:c for c in read(annotation_path)['booths']}
    cases=[]
    # Manual observations from all 13 source/overlay sheets, not runtime rules.
    gray={f'region-{i:03}' for i in [8,11,12,44,376,377,378,379,416]}
    stage={'region-231'}
    for error in read(errors_path)['false_negatives']:
        if error['map_id']!='ceatec-2025':continue
        tid=error['truth_id'];pts=np.concatenate(truth[tid]['polygons']);lo=pts.min(0);hi=pts.max(0);box=[*lo,*(hi-lo)]
        n=max(notes,key=lambda n:opened._box_iou(box,n['bounds']));value=opened._box_iou(box,n['bounds'])
        gate=n['reason'] if value>.8 else 'no_matching_proposal'
        if tid in gray:category='reference_review_gray_structure'
        elif tid in stage:category='reference_review_stage'
        elif not all(len(set(pts[:,i]))==2 for i in [0,1]):category='nonrectangular_booth'
        elif min(box[2:])<12:category='shallow_booth_below_12'
        elif gate=='accepted':category='occupancy_after_accepted_candidate'
        else:category=gate
        cases.append(dict(error,reference_bounds=list(map(float,box)),baseline_gate=gate,category=category,
            nearest_proposal=n,proposal_bbox_iou=value,source_visually_reviewed=True,
            source_decision='pending_reference_review' if tid in gray|stage else 'numbered_exhibition_booth',
            source_note=('Unnumbered solid gray structure; retain v3 pending a separate reference revision.' if tid in gray else
                'AX stage and audience seating visible; retain v3 pending a separate reference revision.' if tid in stage else
                'A printed exhibitor number and physical boundary are visible. No reference geometry changed.'),
            contact_sheet_sha256=digest(ROOT/error['contact_sheet'])))
    assert len(cases)==104
    result=dict(date='2026-12-08',split='development',holdout_executed=False,independent_review_completed=False,
        baseline_commit='4d3e104',baseline_report=report_path.relative_to(ROOT).as_posix(),baseline_report_sha256=digest(report_path),
        baseline_errors=errors_path.relative_to(ROOT).as_posix(),baseline_errors_sha256=digest(errors_path),
        baseline_prediction_sha256=digest(prediction),input=row['input'],input_sha256=row['input_sha256'],
        annotation=annotation_path.relative_to(ROOT).as_posix(),annotation_sha256=digest(annotation_path),
        annotation_revision='v3 unchanged',observed_source_hashes={p:digest(ROOT/p) for p in observed},
        observations_do_not_change_candidates=True,all_sources_reviewed=True,
        protocol='All 104 frozen omissions. Nearest source-generated proposal bbox IoU > 0.8 identifies gates. Reference-review flags are manual source observations and do not change v3 scoring or runtime behavior.',
        summary=dict(target_count=104,baseline_gates=dict(Counter(c['baseline_gate'] for c in cases)),
            categories=dict(Counter(c['category'] for c in cases))),cases=cases)
    target=ROOT/'data/evaluations/development-ceatec-residual-diagnosis-2026-12-08.json'
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['summary'],indent=2))


if __name__=='__main__':main()
