"""Freeze and diagnose the prior 64 missing-proposal and 20 caption-gate cases."""
import argparse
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
from venue_map_extraction import extractor,cad_frames as cad,open_cad_frames as old,cad_caption_frames as new


def read(p):return json.loads(p.read_text(encoding='utf-8'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'data/evaluations/development-ceatec-caption-diagnosis-2026-12-07.json')
    args=parser.parse_args()
    prior_path=ROOT/'data/evaluations/development-ceatec-open-vertical-trace-2026-12-06.json'
    prior=read(prior_path);report_path=ROOT/'data/evaluations/development-ceatec-open-vertical-2026-12-06.json';report=read(report_path)
    row=next(r for r in report['results'] if r['map_id']=='ceatec-2025')
    for p,h in report['source_hashes'].items():assert hashlib.sha256(subprocess.check_output(['git','show','0d271d9:'+p],cwd=ROOT)).hexdigest()==h,p
    source=ROOT/row['input'];annotation_path=ROOT/'data/annotations/development/ceatec-2025.json'
    assert digest(source)==row['input_sha256'] and digest(annotation_path)==row['annotation_sha256']
    annotation={c['id']:c for c in read(annotation_path)['booths']}
    image=cv2.imdecode(np.fromfile(source,np.uint8),1);established=extractor.find_outlined_booths(image)
    hsv,ink,horizontal,vertical=cad._source(image);letters=ink&~(horizontal|vertical)
    anchors=cad._layout_anchors(established,ink,letters,hsv);font=float(np.median([h for _,h in anchors]))
    notes=[];proposals=new.find_caption_frames(image,established,observations=notes)
    assert proposals==new.find_caption_frames(image,established)
    baseline_notes=[];old.find_open_cad_frames(image,established,observations=baseline_notes)
    # Observe holes BEFORE the old size/area gates, with the old gap schedule.
    raw={};main_length=max(8,round(min(ink.shape)*.004))
    lengths=[main_length]+sorted({max(3,2*int(font*f//2)+1) for f in [1,1.4,1.8] if max(3,2*int(font*f//2)+1)<main_length})
    for length in lengths:
        v=vertical if length==main_length else cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((length,1),np.uint8))
        for gap in sorted({2*int(font*f//2)+1 for f in [2,4,6,8]}):
            mask=horizontal|cv2.morphologyEx(v,cv2.MORPH_CLOSE,np.ones((gap,1),np.uint8))
            cs,hs=cv2.findContours(mask,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
            if hs is None:continue
            for i,c in enumerate(cs):
                if hs[0,i,3]<0:continue
                x,y,w,h=box=cv2.boundingRect(c)
                fraction=cv2.contourArea(c)/(w*h)
                if box not in raw or fraction>raw[box]['contour_fraction']:
                    raw[box]=dict(bounds=list(box),contour_fraction=fraction,line_length=length,gap_kernel=gap)
    eligible={b for b,n in raw.items() if min(b[2:])>=12 and max(b[2:])<=min(b[2:])*16 and n['contour_fraction']>=.85}
    assert eligible=={tuple(n['bounds']) for n in baseline_notes}
    cases=[]
    for c in prior['cases']:
        if c['recovered'] or c['candidate_stage'] not in ['no_matching_proposal','corner_caption']:continue
        tid=c['truth_id'];box=c['bounds_pixels'];points=np.concatenate(annotation[tid]['polygons'])
        axis_aligned=all(len(set(points[:,axis]))==2 for axis in [0,1])
        nearest_old=max(raw.values(),key=lambda n:old._box_iou(box,n['bounds']));old_iou=old._box_iou(box,nearest_old['bounds'])
        n=max(notes,key=lambda n:old._box_iou(box,n['bounds']));value=old._box_iou(box,n['bounds'])
        if not axis_aligned:origin='non_axis_aligned_reference'
        elif min(box[2:])<12:origin='reference_short_side_below_12'
        elif c['candidate_stage']=='corner_caption':origin='caption_gate'
        elif old_iou>.8:origin='contour_area_gate'
        else:origin='no_corresponding_raw_hole'
        caption_stats=[]
        if c['candidate_stage']=='corner_caption':
            bn=max(baseline_notes,key=lambda n:old._box_iou(box,n['bounds']));x,y,w,h=bn['bounds']
            _,stats,complete=cad.outline._complete_components(ink[y:y+h,x:x+w])
            caption_stats=[stats[i].tolist() for i in complete if stats[i,1]<=font*2]
        cases.append(dict(truth_id=tid,prior_group=c['candidate_stage'],reference_bounds=box,baseline_diagnosis=origin,
            baseline_raw_hole=nearest_old,baseline_raw_hole_bbox_iou=old_iou,baseline_caption_components=caption_stats,
            nearest_new_proposal=n,new_proposal_bbox_iou=value,new_candidate_stage=n['reason'] if value>.8 else 'no_matching_proposal'))
    assert len(cases)==84 and Counter(c['prior_group'] for c in cases)=={'no_matching_proposal':64,'corner_caption':20}
    result=dict(date='2026-12-07',split='development',holdout_executed=False,independent_review_completed=False,baseline_commit='0d271d9',
        prior_trace=prior_path.relative_to(ROOT).as_posix(),prior_trace_sha256=digest(prior_path),baseline_report=report_path.relative_to(ROOT).as_posix(),
        baseline_report_sha256=digest(report_path),input=row['input'],input_sha256=digest(source),annotation_sha256=digest(annotation_path),
        observed_algorithm='src/venue_map_extraction/cad_caption_frames.py',observed_algorithm_sha256=digest(ROOT/'src/venue_map_extraction/cad_caption_frames.py'),
        protocol='Frozen 84 truth IDs; nearest proposal bbox IoU > 0.8 diagnoses geometry only. Reference shape/size are diagnostics, never production input. Full baseline replay is recorded separately in comparison.',
        original_geometry_gates_reproduced=True,observations_do_not_change_candidates=True,
        summary=dict(target_count=84,anchors=len(anchors),font_height=font,proposals=len(proposals),
            baseline_diagnoses=dict(Counter(c['baseline_diagnosis'] for c in cases)),new_candidate_stages=dict(Counter(c['new_candidate_stage'] for c in cases))),cases=cases)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['summary'],indent=2))


if __name__=='__main__':main()
