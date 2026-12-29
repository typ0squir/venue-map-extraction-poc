"""Trace the previous 68 omissions and current residuals without changing predictions."""
import argparse
import ast
from collections import Counter
import json
from pathlib import Path
import sys
from unittest.mock import patch

import cv2
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts'),str(Path(__file__).resolve().parent)]
from review_false_positives import digest
from foodweek_outline_trace import overlap
from venue_map_extraction import outlined_booths as outlines


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report',type=Path,required=True)
    parser.add_argument('--run-dir',type=Path,required=True)
    parser.add_argument('--errors',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();key='foodweek-2025';report=read(args.report)
    row=next(r for r in report['results'] if r['map_id']==key)
    for path,h in report['source_hashes'].items():assert digest(ROOT/path)==h,path
    assert digest(ROOT/row['input'])==row['input_sha256']
    assert digest(args.run_dir/key/'booths.json')==row['prediction_sha256']
    source=(ROOT/'src/venue_map_extraction/outlined_booths.py').read_text(encoding='utf-8')
    fn=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=='_find_outlined_booths')
    loop=next(n for n in fn.body if isinstance(n,ast.For) and ast.unparse(n.target)=='(index, contour)')
    def instrument(nodes,conditions=()):
        result=[]
        for node in nodes:
            if isinstance(node,ast.If) and 'hierarchy' not in ast.unparse(node.test):
                node.body=instrument(node.body,conditions+(ast.unparse(node.test),))
                node.orelse=instrument(node.orelse,conditions+('NOT ('+ast.unparse(node.test)+')',))
            if isinstance(node,ast.Continue) and conditions:
                record="probes.append(dict(bounds=[int(x),int(y),int(w),int(h)],failed="+repr(' AND '.join(conditions))+"))"
                result.append(ast.parse(record).body[0])
            result.append(node)
        return result
    loop.body=instrument(loop.body)
    loop.body.append(ast.parse('probes.append(dict(bounds=[int(x),int(y),int(w),int(h)],failed=None))').body[0])
    module=ast.Module(body=[fn],type_ignores=[]);compiled=compile(ast.fix_missing_locations(module),'<outline evidence trace>','exec')
    image=cv2.imdecode(np.fromfile(ROOT/row['input'],np.uint8),1)
    control=outlines.find_outlined_booths(image);observations={};original=outlines._find_outlined_booths
    def observe(image,**options):
        name='local' if options.get('local_background') else 'global_modular'
        space=dict(outlines.__dict__);space['probes']=[];exec(compiled,space)
        result=space['_find_outlined_booths'](image,**options)
        assert result==original(image,**options)
        observations[name]=dict(probes=space['probes'],selected=result)
        return result
    with patch.object(outlines,'_find_outlined_booths',side_effect=observe):actual=outlines.find_outlined_booths(image)
    assert actual==control
    prior_path=ROOT/'data/evaluations/development-foodweek-background-trace-2026-12-05.json';prior=read(prior_path)
    assert prior['input_sha256']==row['input_sha256'] and prior['annotation_sha256']==row['annotation_sha256']
    annotation_path=ROOT/f'data/annotations/development/{key}.json';annotation=read(annotation_path)
    assert digest(annotation_path)==row['annotation_sha256']
    missing={c['truth_id']:c for c in read(args.errors)['false_negatives'] if c['map_id']==key}
    old_cases={c['truth_id']:c for c in prior['cases'] if not c['recovered']};cases=[]
    matches={m['truth_id']:m for m in row['metrics']['thresholds']['0.85']['matches']}
    for booth in annotation['booths']:
        tid=booth['id']
        if tid not in old_cases and tid not in missing:continue
        pts=np.concatenate(booth['polygons']);lo=pts.min(axis=0);hi=pts.max(axis=0);box=list(map(float,[*lo,*(hi-lo)]))
        stages={}
        for name,observed in observations.items():
            probe=max(observed['probes'],key=lambda p:overlap(box,p['bounds']))
            selected=max(observed['selected'],key=lambda r:overlap(box,[r.x,r.y,r.w,r.h]),default=None)
            stages[name]=dict(nearest_contour=probe,contour_bbox_iou=overlap(box,probe['bounds']),
                selected_bbox_iou=0 if selected is None else overlap(box,[selected.x,selected.y,selected.w,selected.h]))
        chosen=max(control,key=lambda r:overlap(box,[r.x,r.y,r.w,r.h]));selected_iou=overlap(box,[chosen.x,chosen.y,chosen.w,chosen.h])
        if tid not in missing:reason='recovered'
        elif selected_iou>=.5:reason='selected_outline_boundary' if missing[tid]['spatial_class']=='boundary_mismatch' else 'selected_outline_blocked_or_mismatched'
        else:
            stage=max(stages.values(),key=lambda s:s['contour_bbox_iou'])
            if stage['contour_bbox_iou']<.5:reason='no_matching_closed_contour'
            else:reason=stage['nearest_contour']['failed'] or 'repetition_or_size_gate'
        cases.append(dict(truth_id=tid,bounds_pixels=box,was_missing=tid in old_cases,recovered=tid in matches,
            before_reason=old_cases.get(tid,{}).get('after_reason'),after_reason=reason,
            spatial_class=missing.get(tid,{}).get('spatial_class'),max_prediction_iou=missing.get(tid,{}).get('max_iou'),
            matched_prediction=matches.get(tid),stages=stages,selected_outline_bbox_iou=selected_iou))
    result=dict(date=report['date'],split='development',holdout_executed=False,independent_review_completed=False,
        report=args.report.resolve().relative_to(ROOT).as_posix(),report_sha256=digest(args.report),
        prior_trace=prior_path.relative_to(ROOT).as_posix(),prior_trace_sha256=digest(prior_path),
        source_hashes=report['source_hashes'],input_sha256=row['input_sha256'],annotation_sha256=row['annotation_sha256'],
        annotation_revision='v3; Food Week unchanged from v1',instrumented_all_passes_equal_control=True,
        protocol='Stage geometry diagnosis, not semantic labeling. Every previous omission and any new omission included. Full JSON replay is audited separately in the comparison.',
        summary=dict(targeted_layout_before=sum(c['after_reason']=='repetition_or_size_gate' for c in old_cases.values()),targeted_collision_before=sum(c['after_reason']=='selected_outline_blocked_or_mismatched' for c in old_cases.values()),before_missing=len(old_cases),recovered=sum(c['was_missing'] and c['recovered'] for c in cases),
            after_missing=len(missing),new_missing_ids=sorted(set(missing)-set(old_cases)),
            residual_reasons=dict(Counter(c['after_reason'] for c in cases if not c['recovered'])),
            residual_spatial=dict(Counter(c['spatial_class'] for c in cases if not c['recovered']))),cases=cases)
    args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['summary'],indent=2))


if __name__=='__main__':main()
