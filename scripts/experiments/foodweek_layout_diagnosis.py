"""Audit the fixed 43 layout and 8 occupancy cases against frozen source code."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import types

import cv2
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts'),str(Path(__file__).resolve().parent)]
from review_false_positives import digest
from foodweek_outline_trace import overlap
from fragment_recovery_ablation import footprints
from venue_map_extraction import outlined_booths as current
from venue_map_extraction.evaluation import footprint,intersection


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def capture(module,image):
    observed={}
    def profile(frame,event,arg):
        if event=='return' and frame.f_code is module._find_outlined_booths.__code__:
            observed['local' if frame.f_locals['local_background'] else 'global']=dict(frame.f_locals)
    try:
        sys.setprofile(profile);found=module.find_outlined_booths(image)
    finally:sys.setprofile(None)
    assert found==module.find_outlined_booths(image)
    return found,observed


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--comparison',type=Path,required=True)
    parser.add_argument('--run-dir',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();comparison=read(args.comparison);key='foodweek-2025'
    prior=read(ROOT/comparison['prior_report']);report=read(ROOT/comparison['current_report'])
    for path,h in report['source_hashes'].items():assert digest(ROOT/path)==h,path
    old_row=next(r for r in prior['results'] if r['map_id']==key)
    row=next(r for r in report['results'] if r['map_id']==key)
    assert digest(ROOT/row['input'])==old_row['input_sha256']==row['input_sha256']
    source=subprocess.check_output(['git','show','98a31c0:src/venue_map_extraction/outlined_booths.py'],cwd=ROOT)
    assert hashlib.sha256(source).hexdigest()==prior['source_hashes']['src/venue_map_extraction/outlined_booths.py']
    module=types.ModuleType('venue_map_extraction._frozen_layout_baseline')
    module.__package__='venue_map_extraction';sys.modules[module.__name__]=module
    exec(compile(source,'<98a31c0 outlined_booths>','exec'),module.__dict__)
    image=cv2.imdecode(np.fromfile(ROOT/row['input'],np.uint8),1)
    old_found,old_observed=capture(module,image);new_found,new_observed=capture(current,image)
    prior_path=ROOT/'outputs/development-foodweek-background-accepted-2026-12-05'/key/'booths.json'
    assert digest(prior_path)==old_row['prediction_sha256']
    before=read(prior_path);masks=footprints(before,image.shape)
    current_path=args.run_dir/key/'booths.json'
    assert digest(current_path)==row['prediction_sha256']
    after=read(current_path)
    additions={a.get('finalPredictionIndex',a['candidateIndex']):a for a in after['diagnostics']['outlinedBoothAdditions']}
    trace_path=ROOT/'data/evaluations/development-foodweek-background-trace-2026-12-05.json'
    old_trace=read(trace_path);record=next(m for m in comparison['maps'] if m['map_id']==key)
    matches={m['truth_id']:m for m in record['after']['thresholds']['0.85']['matches']}
    cases=[]
    for c in old_trace['cases']:
        reason=c['after_reason']
        if reason not in ['repetition_or_size_gate','selected_outline_blocked_or_mismatched']:continue
        box=c['bounds_pixels'];case=dict(truth_id=c['truth_id'],before_reason=reason,bounds_pixels=box,
            recovered=c['truth_id'] in matches,after_match=matches.get(c['truth_id']),passes={})
        for label,observations in [('before',old_observed),('after',new_observed)]:
            case['passes'][label]={}
            for name,loc in observations.items():
                raw=loc['raw'];i=max(range(len(raw)),key=lambda i:overlap(box,raw[i]));candidate=raw[i]
                detail=dict(nearest_valid_frame=candidate,frame_iou=overlap(box,candidate),
                    eligible=i in loc['eligible'],same_size_neighbor_count=len(loc['adjacency'][i]),
                    originally_selected=i in loc['selected'],mixed_support=loc['mixed'].get(i,0),
                    linked_support=loc.get('linked',{}).get(i,0))
                if label=='after':
                    groups=[]
                    for size in sorted(min(raw[j][2]-1,raw[j][3]-1) for j in loc['selected']):
                        if not groups or size>groups[-1][0]*1.12:groups.append([size])
                        else:groups[-1].append(size)
                    units=[float(np.median(g)) for g in groups if len(g)>=3]
                    detail['established_modules']=units
                    detail['fitting_modules']=[u for u in units if all(1<=round(d/u)<=8 and abs(d-round(d/u)*u)<=max(1.5,u*.08)*round(d/u) for d in [candidate[2]-1,candidate[3]-1])]
                case['passes'][label][name]=detail
        if reason=='selected_outline_blocked_or_mismatched':
            r=max(old_found,key=lambda r:overlap(box,[r.x,r.y,r.w,r.h]))
            f=footprint([[[r.x,r.y],[r.x+r.w,r.y],[r.x+r.w,r.y+r.h],[r.x,r.y+r.h]]],image.shape[:2])
            case['old_selected_bounds']=[r.x,r.y,r.w,r.h]
            case['prior_occupants']=[dict(prediction_index=j,intersection_pixels=intersection(f,p),
                bounds_pixels=[p.x,p.y,p.pixels.shape[1],p.pixels.shape[0]]) for j,p in enumerate(masks) if intersection(f,p)]
            case['diagnosis']='Existing colored neighbor occupies one source edge row; no interior blockage.'
            if case['recovered']:
                repair=additions[case['after_match']['prediction']]
                assert repair['boundaryEvidence']=='occupied_source_edge_interior'
                assert repair['boundsPixels']==[r.x,r.y+1,r.w,r.h-1]
                case['after_repair']=repair
        elif not case['recovered']:
            best=max(case['passes']['after'].values(),key=lambda p:p['frame_iou'])
            case['diagnosis']='off_module_dimensions' if not best['fitting_modules'] else 'insufficient_connected_same_color_anchors'
        else:case['diagnosis']='mixed_size_component_connected_to_established_anchors'
        cases.append(case)
    summary={reason:dict(before=sum(c['before_reason']==reason for c in cases),
        recovered=sum(c['before_reason']==reason and c['recovered'] for c in cases))
        for reason in ['repetition_or_size_gate','selected_outline_blocked_or_mismatched']}
    result=dict(date=report['date'],split='development',holdout_executed=False,
        comparison=args.comparison.resolve().relative_to(ROOT).as_posix(),comparison_sha256=digest(args.comparison),
        prior_commit='98a31c0',prior_source_hashes=prior['source_hashes'],current_source_hashes=report['source_hashes'],
        prior_trace=trace_path.relative_to(ROOT).as_posix(),prior_trace_sha256=digest(trace_path),
        input=row['input'],input_sha256=row['input_sha256'],annotation_sha256=row['annotation_sha256'],
        profiling_preserves_candidates=True,summary=summary,
        remaining_reasons=dict(Counter(c['diagnosis'] for c in cases if not c['recovered'])),cases=cases)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['summary'],indent=2));print(result['remaining_reasons'])


if __name__=='__main__':main()
