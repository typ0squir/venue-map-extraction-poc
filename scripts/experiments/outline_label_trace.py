"""Observe the pre-change outlined-booth filter without altering its decisions.

Load the pre-change module from commit ae6d8e1 after verifying its source hash.
AST instrumentation only records rejection branches and peer lists; the complete
final extraction must reproduce the frozen drawing-clutter JSON exactly.
"""
import ast
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
import subprocess
import types
from unittest.mock import patch

import cv2
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from review_false_positives import digest
from venue_map_extraction import extractor,outlined_booths


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def overlap(a,b):
    x,y,w,h=a;xx,yy,ww,hh=b
    common=max(0,min(x+w,xx+ww)-max(x,xx))*max(0,min(y+h,yy+hh)-max(y,yy))
    return common/max(1,w*h+ww*hh-common)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'outputs/outline-label-trace-replay.json')
    args=parser.parse_args()
    key='k-edu-wave-2025'
    report_path=ROOT/'data/evaluations/development-drawing-clutter-2026-12-04.json'
    report=read(report_path);row=next(r for r in report['results'] if r['map_id']==key)
    module_path='src/venue_map_extraction/outlined_booths.py'
    baseline_bytes=subprocess.check_output(['git','show','ae6d8e1:'+module_path],cwd=ROOT)
    import hashlib
    assert hashlib.sha256(baseline_bytes).hexdigest()==report['source_hashes'][module_path]
    for p,sha in report['source_hashes'].items():
        if p!=module_path and digest(ROOT/p)!=sha:raise ValueError('Other pipeline code changed: '+p)
    baseline=types.ModuleType('venue_map_extraction._outline_label_baseline')
    baseline.__package__='venue_map_extraction';sys.modules[baseline.__name__]=baseline
    source=baseline_bytes.decode('utf-8');exec(compile(source,'<frozen outlined_booths>','exec'),baseline.__dict__)
    image=cv2.imdecode(np.fromfile(ROOT/row['input'],np.uint8),cv2.IMREAD_COLOR)
    fn=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=='find_outlined_booths')
    tree=ast.Module(body=[fn],type_ignores=[])
    loop=next(n for n in fn.body if isinstance(n,ast.For) and ast.unparse(n.target)=='(index, contour)')
    for node in loop.body:
        if (isinstance(node,ast.If) and any(isinstance(n,ast.Continue) for n in node.body)
                and 'hierarchy' not in ast.unparse(node.test)):
            record="probes.append(dict(bounds=[x,y,w,h], failed="+repr(ast.unparse(node.test))+"))"
            node.body.insert(0,ast.parse(record).body[0])
    loop.body.append(ast.parse("probes.append(dict(bounds=[x,y,w,h], failed=None))").body[0])
    selected=next(i for i,n in enumerate(fn.body) if isinstance(n,ast.Assign) and ast.unparse(n.targets[0])=='selected')
    fn.body.insert(selected,ast.parse("observed.update(raw=raw, adjacency=adjacency)").body[0])
    space=dict(baseline.__dict__);space.update(probes=[],observed={})
    exec(compile(ast.fix_missing_locations(tree),'<read-only outline instrumentation>','exec'),space)
    found=space['find_outlined_booths'](image)
    assert found==baseline.find_outlined_booths(image)
    with patch.object(extractor,'find_outlined_booths',return_value=found),patch.object(extractor,'append_outlined_booths',side_effect=baseline.append_outlined_booths):
        data=extractor.extract_map(image)
    prediction=ROOT/'outputs/development-drawing-clutter-final-2026-12-04'/key/'booths.json'
    assert data==read(prediction)
    annotation_path=ROOT/'data/annotations/development'/f'{key}.json';annotation=read(annotation_path)
    errors=read(ROOT/'data/evaluations/development-drawing-clutter-errors-2026-12-04.json')
    missing={r['truth_id'] for r in errors['false_negatives'] if r['map_id']==key}
    hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);white=float(np.percentile(hsv[:,:,2],95))
    ink=((hsv[:,:,2]<white*.94)|(hsv[:,:,1]>30)).astype(np.uint8)
    raw=space['observed']['raw'];adjacency=space['observed']['adjacency'];cases=[]
    for booth in annotation['booths']:
        pts=np.concatenate(booth['polygons']);low=pts.min(axis=0);high=pts.max(axis=0);box=[*low,*(high-low)]
        p=max(space['probes'],key=lambda p:overlap(box,p['bounds']));x,y,w,h=p['bounds']
        core=ink[y+1:y+h-1,x+1:x+w-1]
        _,_,stats,_=cv2.connectedComponentsWithStats(core,8)
        complete=[s for s in stats[1:] if s[0]>0 and s[1]>0 and s[0]+s[2]<core.shape[1] and s[1]+s[3]<core.shape[0]]
        index=raw.index(tuple(p['bounds'])) if tuple(p['bounds']) in raw else None
        connected=set() if index is None else {index};todo=list(connected)
        while todo:
            for j in adjacency[todo.pop()]:
                if j not in connected:connected.add(j);todo.append(j)
        reason='not_missing'
        if booth['id'] in missing:
            reason='dense_connected_label_rejected' if p['failed']=='len(glyphs) < 2 and (not connected_label)' else 'insufficient_surviving_peers'
        cases.append(dict(truth_id=booth['id'],missing=booth['id'] in missing,reason=reason,
            truth_bounds_pixels=list(map(float,box)),contour_bounds_pixels=p['bounds'],contour_bbox_iou=float(overlap(box,p['bounds'])),
            failed_expression=p['failed'],complete_ink_components=[dict(bounds=list(map(int,s[:4])),ink_pixels=int(s[4]),fill_fraction=float(s[4]/(s[2]*s[3]))) for s in complete],
            surviving_peer_count=len(adjacency[index]) if index is not None else None,
            surviving_component_size=len(connected) if index is not None else None))
    result=dict(date='2026-12-04',split='development',holdout_executed=False,map_id=key,
        report=report_path.relative_to(ROOT).as_posix(),report_sha256=digest(report_path),
        source_hashes=report['source_hashes'],input=row['input'],input_sha256=row['input_sha256'],
        annotation=annotation_path.relative_to(ROOT).as_posix(),annotation_sha256=digest(annotation_path),
        annotation_revision='v3; this map unchanged from v1',prior_prediction_sha256=digest(prediction),
        instrumented_outlines_equal_control=True,complete_extraction_equals_frozen_json=True,
        summary=dict(missing=len(missing),reasons=dict(Counter(c['reason'] for c in cases if c['missing'])),selected_outlines=len(found)),cases=cases)
    target=args.output;target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['summary'],indent=2))


if __name__=='__main__':main()
