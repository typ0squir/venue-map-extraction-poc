"""Isolated diagnostic variants of a frozen extractor; no production edits."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import types

import cv2
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
from venue_map_extraction.evaluation import evaluate

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--output-dir',type=Path,default=ROOT/'outputs/recall-ablation-reproduction')
args=parser.parse_args()
OUT=args.output_dir.resolve();OUT.mkdir(parents=True,exist_ok=True)
SNAPSHOT=ROOT/'data/evaluations/snapshots/candidate-filter-extractor-2026-12-01.py'
SOURCE=SNAPSHOT.read_text(encoding='utf-8')
REFERENCE=json.loads((ROOT/'data/evaluations/development-candidate-filter-2026-12-01.json').read_text())
BOUNDARY=json.loads((ROOT/'data/evaluations/development-boundary-improvement-2026-11-30.json').read_text())


def module(name,replacements=()):
    source=SOURCE
    for before,after in replacements:
        assert source.count(before)==1,before
        source=source.replace(before,after)
    result=types.ModuleType('venue_map_extraction._ablation_'+name)
    result.__package__='venue_map_extraction'
    sys.modules[result.__name__]=result
    exec(compile(source,str(SNAPSHOT),'exec'),result.__dict__)
    return result


variants={
    'current':(),
    'no_text_filter':(),
    'previous_area_floor':(('scale*scale*0.25]','scale*scale*0.1]'),),
    'no_stroke_fitting':(),
    'no_new_label_restoration':(('if white_letter or label:','if white_letter:'),
                                ('text_notches = framed and','text_notches = False and')),
    'no_label_joins':(),
    'no_outline_filter':(),
    'no_neighbor_guards':(),
}
report=dict(date='2026-12-01',split='development',holdout_executed=False,
    extractor_sha256=hashlib.sha256(SNAPSHOT.read_bytes()).hexdigest(),
    protocol='One stage disabled at a time; original full images, frozen annotations and pitch; default metrics must equal saved reference.',
    variants={name:list(replacements) for name,replacements in variants.items()},results=[])

assert report['extractor_sha256']==REFERENCE['source_hashes']['src/venue_map_extraction/extractor.py']

for key in ['education-korea-2025','korea-expo-2025','klibf-2025']:
    reference=next(r for r in REFERENCE['results'] if r['map_id']==key)
    boundary=next(r for r in BOUNDARY['results'] if r['map_id']==key)
    annotation_path=ROOT/f'data/annotations/development/{key}.json'
    annotation=json.loads(annotation_path.read_text())
    input_path=ROOT/reference['input']
    assert hashlib.sha256(input_path.read_bytes()).hexdigest()==reference['input_sha256']
    assert hashlib.sha256(annotation_path.read_bytes()).hexdigest()==reference['annotation_sha256']
    image=cv2.imdecode(np.fromfile(input_path,np.uint8),cv2.IMREAD_COLOR)
    original=module('original');regions,hsv,white=original._regions(image)
    unit,method=original._pitch(regions,None)
    prior_ids={x['truth_id'] for x in boundary['metrics']['thresholds']['0.85']['matches']}
    current_ids={x['truth_id'] for x in reference['metrics']['thresholds']['0.85']['matches']}
    record=dict(map_id=key,input_sha256=reference['input_sha256'],annotation_sha256=reference['annotation_sha256'],
                lost_truth_ids=sorted(prior_ids-current_ids),gained_truth_ids=sorted(current_ids-prior_ids),variants={})
    for name,replacements in variants.items():
        e=module(name,replacements)
        e._regions=lambda image:(regions,hsv,white)
        e._pitch=lambda regions,override:(unit,method)
        if name=='no_text_filter':e._without_text_rows=lambda rs:(rs,0)
        if name=='no_stroke_fitting':e._fit_stroke_frame=lambda r,*args:r
        if name=='no_label_joins':e._join_label_frames=lambda rs,*args:(rs,0)
        if name=='no_outline_filter':e._without_stroke_frames=lambda rs:(rs,0)
        if name=='no_neighbor_guards':
            fit=e._fit_stroke_frame
            e._fit_stroke_frame=lambda r,h,w,n,fit=fit:fit(r,h,w,[])
        data=e.extract_map(image)
        metrics=evaluate(data,annotation)
        if name=='current':
            assert metrics==reference['metrics'],(key,'Default metrics differ from frozen reference')
        ids={m['truth_id'] for m in metrics['thresholds']['0.85']['matches']}
        record['variants'][name]=dict(metrics=metrics,recovered_lost_ids=sorted((prior_ids-current_ids)&ids),
                                     newly_lost_ids=sorted(current_ids-ids),newly_matched_ids=sorted(ids-current_ids))
        target=OUT/key/name;target.mkdir(parents=True,exist_ok=True)
        (target/'booths.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print(key,name,'pred',metrics['predicted'],'TP',metrics['thresholds']['0.85']['tp'],
              'recovered',len(record['variants'][name]['recovered_lost_ids']),
              'new losses',len(record['variants'][name]['newly_lost_ids']),flush=True)
    report['results'].append(record)
    (OUT/'ablation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
