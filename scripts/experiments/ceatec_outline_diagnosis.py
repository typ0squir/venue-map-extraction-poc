"""Freeze and trace all 293 CEATEC omissions against the f095e03 outline gates."""
import argparse
import ast
from collections import Counter
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import types
from unittest.mock import patch

import cv2
import numpy as np
from PIL import Image

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts'),str(Path(__file__).resolve().parent)]
from review_false_positives import digest
from foodweek_outline_trace import overlap
from analyze_remaining_errors import panels
from venue_map_extraction.render import rings
from venue_map_extraction import extractor


def read(p):return json.loads(p.read_text(encoding='utf-8'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'data/evaluations/development-ceatec-diagnosis-2026-12-05.json')
    parser.add_argument('--preview-dir',type=Path,default=ROOT/'outputs/ceatec-diagnosis-2026-12-05')
    parser.add_argument('--verify-extraction',action='store_true')
    args=parser.parse_args();args.preview_dir=args.preview_dir.resolve();args.preview_dir.mkdir(parents=True,exist_ok=True)
    report_path=ROOT/'data/evaluations/development-foodweek-final-guarded-2026-12-05.json'
    errors_path=ROOT/'data/evaluations/development-foodweek-final-guarded-errors-2026-12-05.json'
    annotation_path=ROOT/'data/annotations/development/ceatec-2025.json'
    prediction=ROOT/'outputs/development-foodweek-final-guarded-2026-12-05/ceatec-2025/booths.json'
    report=read(report_path);row=next(r for r in report['results'] if r['map_id']=='ceatec-2025')
    source_path='src/venue_map_extraction/outlined_booths.py'
    source=subprocess.check_output(['git','show','f095e03:'+source_path],cwd=ROOT)
    assert hashlib.sha256(source).hexdigest()==report['source_hashes'][source_path]
    baseline=types.ModuleType('venue_map_extraction._ceatec_baseline');baseline.__package__='venue_map_extraction'
    sys.modules[baseline.__name__]=baseline
    exec(compile(source,'<frozen CEATEC outlines>','exec'),baseline.__dict__)
    fn=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=='_find_outlined_booths')
    loop=next(n for n in fn.body if isinstance(n,ast.For) and ast.unparse(n.target)=='(index, contour)')
    def instrument(nodes,conditions=()):
        result=[]
        for node in nodes:
            if isinstance(node,ast.If) and 'hierarchy' not in ast.unparse(node.test):
                node.body=instrument(node.body,conditions+(ast.unparse(node.test),))
                node.orelse=instrument(node.orelse,conditions+('NOT ('+ast.unparse(node.test)+')',))
            if isinstance(node,ast.Continue) and conditions:
                result.append(ast.parse('probes.append(dict(bounds=[int(x),int(y),int(w),int(h)],failed='+repr(' AND '.join(conditions))+'))').body[0])
            result.append(node)
        return result
    loop.body=instrument(loop.body)
    loop.body.append(ast.parse('probes.append(dict(bounds=[int(x),int(y),int(w),int(h)],failed=None))').body[0])
    compiled=compile(ast.fix_missing_locations(ast.Module(body=[fn],type_ignores=[])),'<CEATEC outline trace>','exec')
    assert digest(ROOT/row['input'])==row['input_sha256'] and digest(prediction)==row['prediction_sha256']
    assert digest(annotation_path)==row['annotation_sha256']
    image=cv2.imdecode(np.fromfile(ROOT/row['input'],np.uint8),1)
    control=baseline.find_outlined_booths(image);observations={};original=baseline._find_outlined_booths
    def observe(im,**options):
        name=('local' if options.get('local_background') else 'global')+('_detail' if options.get('residual_details') else '')
        space=dict(baseline.__dict__);space['probes']=[];exec(compiled,space)
        selected=space['_find_outlined_booths'](im,**options)
        assert selected==original(im,**options)
        observations[name]=dict(probes=space['probes'],selected=selected)
        return selected
    with patch.object(baseline,'_find_outlined_booths',side_effect=observe):actual=baseline.find_outlined_booths(image)
    assert actual==control
    if args.verify_extraction:
        for path,h in report['source_hashes'].items():assert digest(ROOT/path)==h,path
        with patch.object(extractor,'find_outlined_booths',return_value=actual):data=extractor.extract_map(image)
        assert data==read(prediction)
    data=read(prediction);annotation=read(annotation_path)
    missing=[r for r in read(errors_path)['false_negatives'] if r['map_id']=='ceatec-2025'];assert len(missing)==293
    truth={b['id']:b for b in annotation['booths']};cases=[]
    for error in missing:
        points=np.concatenate(truth[error['truth_id']]['polygons']);lo=points.min(0);hi=points.max(0)
        box=list(map(float,[*lo,*(hi-lo)]));stages={}
        for name,observed in observations.items():
            nearest=max(observed['probes'],key=lambda p:overlap(box,p['bounds']))
            selected=max(observed['selected'],key=lambda r:overlap(box,[r.x,r.y,r.w,r.h]),default=None)
            stages[name]=dict(nearest_contour=nearest,contour_bbox_iou=overlap(box,nearest['bounds']),
                selected_outline=asdict(selected) if selected else None,
                selected_bbox_iou=overlap(box,[selected.x,selected.y,selected.w,selected.h]) if selected else 0)
        chosen=max(actual,key=lambda r:overlap(box,[r.x,r.y,r.w,r.h]));selected_iou=overlap(box,[chosen.x,chosen.y,chosen.w,chosen.h])
        if error['spatial_class']=='boundary_mismatch':reason='existing_boundary_mismatch'
        elif selected_iou>=.5:reason='selected_outline_blocked_or_mismatched'
        else:
            best=max(stages.values(),key=lambda s:s['contour_bbox_iou'])
            reason='no_matching_closed_contour' if best['contour_bbox_iou']<.5 else best['nearest_contour']['failed'] or 'repetition_or_size_gate'
        cases.append(dict(error,bounds_exact=box,outline_stage_reason=reason,stages=stages,
            selected_outline=asdict(chosen),selected_outline_bbox_iou=selected_iou))
    polygons=[[((np.asarray(p)+[b['x'],b['y']])*data['hall']['unitSizePixels']+data['hall']['originPixels']).tolist() for p in rings(b)] for b in data['booths']]
    with Image.open(ROOT/row['input']) as im:
        panels(im.convert('RGB'),annotation,polygons,cases,args.preview_dir,'ceatec-2025')
        panels(im.convert('RGB'),annotation,polygons,[c.copy() for c in cases if c['spatial_class']=='boundary_mismatch'],args.preview_dir,'ceatec-boundary')
    result=dict(date='2026-12-05',split='development',holdout_executed=False,map_id='ceatec-2025',baseline_commit='f095e03',
        report=report_path.relative_to(ROOT).as_posix(),report_sha256=digest(report_path),errors_sha256=digest(errors_path),
        source_hashes=report['source_hashes'],input=row['input'],input_sha256=row['input_sha256'],
        annotation=annotation_path.relative_to(ROOT).as_posix(),annotation_sha256=digest(annotation_path),
        annotation_revision='v3; CEATEC unchanged from v1',prediction_sha256=digest(prediction),
        instrumented_outlines_equal_control=True,full_extraction_verified=args.verify_extraction,
        protocol='All 293 frozen omissions; geometric stage diagnosis only. Original source review and semantic judgments remain separate.',
        summary=dict(missing=len(cases),selected_outlines=len(actual),reasons=dict(Counter(c['outline_stage_reason'] for c in cases)),
            spatial_counts=dict(Counter(c['spatial_class'] for c in cases))),cases=cases)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['summary'],indent=2))


if __name__=='__main__':main()
