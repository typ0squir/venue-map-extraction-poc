"""Diagnose the 186 frozen CEATEC omissions without a matching closed contour."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import cv2
import numpy as np
from PIL import Image

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from analyze_remaining_errors import panels
from review_false_positives import digest
from venue_map_extraction import extractor
from venue_map_extraction import open_cad_frames as opened
from venue_map_extraction import cad_frames as cad
from venue_map_extraction.render import rings


def read(p):return json.loads(p.read_text(encoding='utf-8'))


def source_edges(ink,box):
    x,y,w,h=box;x=int(round(x));y=int(round(y));right=int(round(box[0]+w));bottom=int(round(box[1]+h))
    # Locate each edge near the independent reference, preferring actual end
    # stubs to company glyphs in the interrupted middle. Diagnostic only.
    pad=max(3,round(min(w,h)*.15))
    def vertical(pos):
        return max(range(pos-2,pos+3),key=lambda xx:float(np.r_[ink[y:y+pad,xx],ink[bottom-pad:bottom,xx]].mean()))
    def horizontal(pos):
        return max(range(pos-2,pos+3),key=lambda yy:float(np.r_[ink[yy,x:x+pad],ink[yy,right-pad:right]].mean()))
    left=vertical(x);right=vertical(right);top=horizontal(y);bottom=horizontal(bottom)
    aligned=(left,top,right-left+1,bottom-top+1);profiles=opened._edge_profiles(ink,aligned)
    def gaps(p):
        delta=np.diff(np.r_[False,~p,False].astype(int))
        return [[int(a),int(b)] for a,b in zip(np.flatnonzero(delta==1),np.flatnonzero(delta==-1))]
    return dict(aligned_bounds=list(aligned),edge_support=[float(p.mean()) for p in profiles],
        edge_gaps=[gaps(p) for p in profiles],vertical_end_runs=[opened._end_runs(p) for p in profiles[2:]])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'data/evaluations/development-ceatec-open-vertical-diagnosis-2026-12-06.json')
    parser.add_argument('--preview-dir',type=Path,default=ROOT/'outputs/ceatec-open-vertical-diagnosis-2026-12-06')
    args=parser.parse_args();args.preview_dir=args.preview_dir.resolve();args.preview_dir.mkdir(parents=True,exist_ok=True)
    report_path=ROOT/'data/evaluations/development-ceatec-recovery-2026-12-06.json'
    trace_path=ROOT/'data/evaluations/development-ceatec-recovery-trace-2026-12-06.json'
    errors_path=ROOT/'data/evaluations/development-ceatec-recovery-errors-2026-12-06.json'
    report=read(report_path);row=next(r for r in report['results'] if r['map_id']=='ceatec-2025')
    for p,h in report['source_hashes'].items():assert hashlib.sha256(subprocess.check_output(['git','show','4547793:'+p],cwd=ROOT)).hexdigest()==h,p
    target={c['truth_id']:c for c in read(trace_path)['cases'] if not c['recovered'] and c['baseline_category']=='no_closed_contour'}
    assert len(target)==186
    data_path=ROOT/'outputs/development-ceatec-recovery-2026-12-06/ceatec-2025/booths.json';data=read(data_path)
    ap=ROOT/'data/annotations/development/ceatec-2025.json';annotation=read(ap)
    assert digest(data_path)==row['prediction_sha256'] and digest(ap)==row['annotation_sha256'] and digest(ROOT/row['input'])==row['input_sha256']
    image=cv2.imdecode(np.fromfile(ROOT/row['input'],np.uint8),1)
    with patch.object(extractor,'append_open_cad_frames',side_effect=lambda d,im,rs:d,create=True):actual=extractor.extract_map(image)
    assert actual==data
    established=extractor.find_outlined_booths(image);notes=[]
    proposals=opened.find_open_cad_frames(image,established,observations=notes)
    assert proposals==opened.find_open_cad_frames(image,established)
    _,ink,_,_=cad._source(image);cases=[]
    for error in read(errors_path)['false_negatives']:
        if error['map_id']!='ceatec-2025' or error['truth_id'] not in target:continue
        box=target[error['truth_id']]['bounds_pixels']
        nearest=max(notes,key=lambda n:opened._box_iou(box,n['bounds']));value=opened._box_iou(box,nearest['bounds'])
        category=nearest['reason'] if value>.8 else 'no_matching_proposal'
        cases.append(dict(error,source_bounds_exact=box,source_edge_diagnosis=source_edges(ink,box),
            nearest_proposal=nearest,proposal_bbox_iou=value,candidate_stage=category))
    polys=[[((np.asarray(p)+[b['x'],b['y']])*data['hall']['unitSizePixels']+data['hall']['originPixels']).tolist() for p in rings(b)] for b in data['booths']]
    with Image.open(ROOT/row['input']) as im:panels(im.convert('RGB'),annotation,polys,cases,args.preview_dir,'ceatec-open')
    result=dict(date='2026-12-06',split='development',holdout_executed=False,independent_review_completed=False,
        baseline_commit='4547793',report=report_path.relative_to(ROOT).as_posix(),report_sha256=digest(report_path),
        prior_trace=trace_path.relative_to(ROOT).as_posix(),prior_trace_sha256=digest(trace_path),
        input=row['input'],input_sha256=row['input_sha256'],annotation=ap.relative_to(ROOT).as_posix(),annotation_sha256=digest(ap),
        annotation_revision='v3; CEATEC unchanged from v1',baseline_prediction_sha256=digest(data_path),
        observed_algorithm='src/venue_map_extraction/open_cad_frames.py',observed_algorithm_sha256=digest(ROOT/'src/venue_map_extraction/open_cad_frames.py'),
        baseline_complete_json_verified=True,observations_do_not_change_candidates=True,
        protocol='All 186 prior no-closed-contour omissions. Reference-aligned edge profiles are diagnosis only, never runtime input. Nearest repaired proposal bbox IoU > 0.8 identifies candidate gates; geometry is not semantic adjudication.',
        summary=dict(target_count=len(cases),proposals=len(proposals),candidate_stages=dict(Counter(c['candidate_stage'] for c in cases))),cases=cases)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['summary'],indent=2))


if __name__=='__main__':main()
