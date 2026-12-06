"""Explain accepted-but-unrecovered targets using actual pre-append occupancy."""
from copy import deepcopy
import json
from pathlib import Path
import sys
from unittest.mock import patch

import cv2
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts'),str(Path(__file__).resolve().parent)]
from review_false_positives import digest
from fragment_recovery_ablation import footprints
from venue_map_extraction import extractor


def read(p):return json.loads(p.read_text(encoding='utf-8'))


def main():
    diagnosis_path=ROOT/'data/evaluations/development-ceatec-open-vertical-diagnosis-2026-12-06.json'
    report_path=ROOT/'data/evaluations/development-ceatec-open-vertical-2026-12-06.json'
    comparison_path=ROOT/'data/evaluations/development-ceatec-open-vertical-comparison-2026-12-06.json'
    diagnosis=read(diagnosis_path);report=read(report_path)
    row=next(r for r in report['results'] if r['map_id']=='ceatec-2025')
    scored=next(r for r in read(comparison_path)['maps'] if r['map_id']=='ceatec-2025')
    matched={c['truth_id'] for c in scored['after']['thresholds']['0.85']['matches']}
    image=cv2.imdecode(np.fromfile(ROOT/row['input'],np.uint8),1)
    assert digest(ROOT/row['input'])==row['input_sha256']
    for path,h in report['source_hashes'].items():assert digest(ROOT/path)==h,path
    original=extractor.append_open_cad_frames;saved={}
    def observe(data,im,outlines):
        saved['before']=deepcopy(data)
        result=original(data,im,outlines);saved['after']=deepcopy(result)
        return result
    with patch.object(extractor,'append_open_cad_frames',side_effect=observe):actual=extractor.extract_map(image)
    expected_path=ROOT/'outputs/development-ceatec-open-vertical-2026-12-06/ceatec-2025/booths.json'
    assert digest(expected_path)==row['prediction_sha256']
    assert json.loads(json.dumps(actual))==read(expected_path)
    masks=footprints(saved['before'],image.shape);cases=[]
    for c in diagnosis['cases']:
        if c['candidate_stage']!='accepted' or c['truth_id'] in matched:continue
        x,y,w,h=c['nearest_proposal']['bounds'];w-=1;h-=1;intersections=[]
        for i,p in enumerate(masks):
            xx=max(x,p.x);yy=max(y,p.y);right=min(x+w,p.x+p.pixels.shape[1]);bottom=min(y+h,p.y+p.pixels.shape[0])
            pixels=0 if right<=xx or bottom<=yy else int(np.count_nonzero(p.pixels[yy-p.y:bottom-p.y,xx-p.x:right-p.x]))
            if pixels:intersections.append(dict(pre_stage_index=i,booth_id=saved['before']['booths'][i]['id'],pixels=pixels))
        additions=saved['after']['diagnostics']['openCadFrameAdditions']
        appended=any(a['boundsPixels']==[x,y,w,h] for a in additions)
        assert intersections and not appended,c['truth_id']
        cases.append(dict(truth_id=c['truth_id'],bounds_pixels=[x,y,w,h],reason='preexisting_occupancy',
            intersections=intersections,appended=appended))
    result=dict(date=report['date'],split='development',holdout_executed=False,
        report_sha256=digest(report_path),diagnosis_sha256=digest(diagnosis_path),comparison_sha256=digest(comparison_path),
        prediction_sha256=digest(expected_path),complete_json_replay_verified=True,
        scope='Accepted proposals for targeted truth IDs still unmatched at 0.85; actual occupancy before open-CAD append, before final clutter and OCR filters.',cases=cases)
    output=ROOT/'data/evaluations/development-ceatec-open-vertical-occupancy-2026-12-06.json'
    output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(cases,indent=2))


if __name__=='__main__':main()
