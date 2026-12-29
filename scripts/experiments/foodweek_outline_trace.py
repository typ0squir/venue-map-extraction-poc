"""Observe all Food Week v3 omissions against the frozen pre-change pipeline."""
import argparse
import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import types
from unittest.mock import patch

import cv2
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from review_false_positives import digest
from venue_map_extraction import extractor


def read(p):return json.loads(p.read_text(encoding='utf-8'))


def overlap(a,b):
    x,y,w,h=a;xx,yy,ww,hh=b
    common=max(0,min(x+w,xx+ww)-max(x,xx))*max(0,min(y+h,yy+hh)-max(y,yy))
    return common/max(1,w*h+ww*hh-common)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'outputs/foodweek-trace-replay.json')
    parser.add_argument('--report',type=Path,default=ROOT/'data/evaluations/development-outline-label-2026-12-04.json')
    parser.add_argument('--run-dir',type=Path,default=ROOT/'outputs/development-outline-label-2026-12-04')
    parser.add_argument('--errors',type=Path,default=ROOT/'data/evaluations/development-outline-label-errors-2026-12-04.json')
    parser.add_argument('--source-commit',default='243b9eb',help='Frozen Git commit, or worktree with exact report-source hash verification')
    args=parser.parse_args();key='foodweek-2025'
    report_path=args.report.resolve()
    report=read(report_path);row=next(r for r in report['results'] if r['map_id']==key)
    p='src/venue_map_extraction/outlined_booths.py'
    source_bytes=(ROOT/p).read_bytes() if args.source_commit=='worktree' else subprocess.check_output(['git','show',args.source_commit+':'+p],cwd=ROOT)
    assert hashlib.sha256(source_bytes).hexdigest()==report['source_hashes'][p]
    baseline=types.ModuleType('venue_map_extraction._foodweek_baseline');baseline.__package__='venue_map_extraction'
    sys.modules[baseline.__name__]=baseline
    exec(compile(source_bytes.decode(),'<frozen outlined_booths>','exec'),baseline.__dict__)
    image=cv2.imdecode(np.fromfile(ROOT/row['input'],np.uint8),1)
    assert digest(ROOT/row['input'])==row['input_sha256']
    fn=next(n for n in ast.parse(source_bytes).body if isinstance(n,ast.FunctionDef) and n.name=='find_outlined_booths')
    tree=ast.Module(body=[fn],type_ignores=[])
    loop=next(n for n in fn.body if isinstance(n,ast.For) and ast.unparse(n.target)=='(index, contour)')
    def instrument(nodes,conditions=()):
        result=[]
        for n in nodes:
            if isinstance(n,ast.If) and 'hierarchy' not in ast.unparse(n.test):
                n.body=instrument(n.body,conditions+(ast.unparse(n.test),))
                n.orelse=instrument(n.orelse,conditions+('NOT ('+ast.unparse(n.test)+')',))
            if isinstance(n,ast.Continue) and conditions:
                record="probes.append(dict(bounds=[int(x),int(y),int(w),int(h)], failed="+repr(' AND '.join(conditions))+"))"
                result.append(ast.parse(record).body[0])
            result.append(n)
        return result
    loop.body=instrument(loop.body)
    loop.body.append(ast.parse('probes.append(dict(bounds=[int(x),int(y),int(w),int(h)],failed=None))').body[0])
    selected=next(i for i,n in enumerate(fn.body) if isinstance(n,ast.Assign) and ast.unparse(n.targets[0])=='selected')
    fn.body.insert(selected,ast.parse('observed.update(raw=raw,adjacency=adjacency)').body[0])
    space=dict(baseline.__dict__);space.update(probes=[],observed={})
    exec(compile(ast.fix_missing_locations(tree),'<outline observations>','exec'),space)
    found=space['find_outlined_booths'](image);assert found==baseline.find_outlined_booths(image)
    # Other modules must still match the baseline when reproducing the control.
    for p,h in report['source_hashes'].items():
        if p.endswith('/outlined_booths.py'):continue
        assert digest(ROOT/p)==h,p
    with patch.object(extractor,'find_outlined_booths',return_value=found),patch.object(extractor,'append_outlined_booths',side_effect=baseline.append_outlined_booths):
        actual=extractor.extract_map(image)
    prediction=args.run_dir.resolve()/key/'booths.json'
    assert digest(prediction)==row['prediction_sha256'] and actual==read(prediction)
    annotation_path=ROOT/f'data/annotations/development/{key}.json';annotation=read(annotation_path)
    assert digest(annotation_path)==row['annotation_sha256']
    errors=read(args.errors.resolve())
    missing={r['truth_id']:r for r in errors['false_negatives'] if r['map_id']==key}
    raw=space['observed']['raw'];adj=space['observed']['adjacency'];cases=[]
    for booth in annotation['booths']:
        if booth['id'] not in missing:continue
        pts=np.concatenate(booth['polygons']);low=pts.min(axis=0);high=pts.max(axis=0);box=list(map(float,[*low,*(high-low)]))
        nearest=max(space['probes'],key=lambda p:overlap(box,p['bounds']));biou=overlap(box,nearest['bounds'])
        chosen=max(found,key=lambda r:overlap(box,[r.x,r.y,r.w,r.h]));siou=overlap(box,[chosen.x,chosen.y,chosen.w,chosen.h])
        index=raw.index(tuple(nearest['bounds'])) if tuple(nearest['bounds']) in raw else None
        seen=set() if index is None else {index};todo=list(seen)
        while todo:
            for j in adj[todo.pop()]:
                if j not in seen:seen.add(j);todo.append(j)
        if biou<.5:reason='no_matching_closed_contour'
        elif nearest['failed']:reason=nearest['failed']
        elif siou<.5:reason='repetition_or_size_gate'
        elif missing[booth['id']]['spatial_class']=='boundary_mismatch':reason='selected_outline_boundary_mismatch'
        else:reason='selected_outline_blocked_or_mismatched'
        cases.append(dict(truth_id=booth['id'],bounds_pixels=box,spatial_class=missing[booth['id']]['spatial_class'],
            max_prediction_iou=missing[booth['id']]['max_iou'],outline_stage_reason=reason,
            nearest_contour=nearest,contour_bbox_iou=biou,selected_outline_bounds=[chosen.x,chosen.y,chosen.w,chosen.h],
            selected_outline_bbox_iou=siou,peer_count=None if index is None else len(adj[index]),component_size=len(seen)))
    result=dict(date='2026-12-04',split='development',holdout_executed=False,map_id=key,
        report=report_path.relative_to(ROOT).as_posix(),report_sha256=digest(report_path),source_hashes=report['source_hashes'],
        input=row['input'],input_sha256=row['input_sha256'],annotation=annotation_path.relative_to(ROOT).as_posix(),
        annotation_sha256=digest(annotation_path),annotation_revision='v3; Food Week unchanged from v1',
        prior_prediction_sha256=digest(prediction),instrumented_outlines_equal_control=True,complete_extraction_equals_frozen_json=True,
        scope='All omissions in the referenced report, earliest failed outline gate for nearest contour with bbox IoU >= 0.5; absent faces and final geometry are separate. Diagnostic geometry only, not semantic adjudication.',
        summary=dict(missing=len(cases),selected_outlines=len(found),reasons=dict(Counter(c['outline_stage_reason'] for c in cases)),
            spatial_counts=dict(Counter(c['spatial_class'] for c in cases))),cases=cases)
    args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['summary'],indent=2))


if __name__=='__main__':main()
