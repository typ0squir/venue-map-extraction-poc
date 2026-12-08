"""Measure the exact artwork early-exit on saved World Dental candidates.

This diagnostic does not replace the complete 30-map, 90-second evaluation.
The legacy function is read from the immutable baseline commit, never copied
over working source. Both variants still run the new CAD diagram filter.
"""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
from types import ModuleType
from unittest.mock import patch

import cv2
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from review_false_positives import digest
from venue_map_extraction import drawing_clutter as drawing


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    source='src/venue_map_extraction/drawing_clutter.py'
    old_source=subprocess.check_output(['git','show','90a2936:'+source],cwd=ROOT)
    legacy=ModuleType('venue_map_extraction._baseline_drawing');legacy.__package__='venue_map_extraction'
    exec(compile(old_source,'git:90a2936:'+source,'exec'),legacy.__dict__)
    path=ROOT/'outputs/development-ceatec-final-2026-12-08/world-dental-2025/booths.json'
    data=json.loads(path.read_text(encoding='utf-8'));before=deepcopy(data)
    report=json.loads((ROOT/'data/evaluations/development-ceatec-final-2026-12-08.json').read_text(encoding='utf-8'))
    row=next(r for r in report['results'] if r['map_id']=='world-dental-2025')
    image=cv2.imdecode(np.fromfile(ROOT/row['input'],np.uint8),1);results={};current=drawing._artwork
    for name,func in [('without_early_exit',legacy._artwork),('with_early_exit',current)]:
        started=time.perf_counter()
        with patch.object(drawing,'_artwork',func):rejections=drawing.drawing_rejections(image,data)
        results[name]=dict(seconds=round(time.perf_counter()-started,6),rejections=rejections)
        print(name,results[name],flush=True)
    assert results['without_early_exit']['rejections']==results['with_early_exit']['rejections']=={}
    assert data==before
    result=dict(date='2026-12-08',split='development',holdout_executed=False,map_id='world-dental-2025',
        source=source,baseline_source_sha256=hashlib.sha256(old_source).hexdigest(),source_sha256=digest(ROOT/source),
        input=row['input'],input_sha256=digest(ROOT/row['input']),
        prediction=path.relative_to(ROOT).as_posix(),prediction_sha256=digest(path),
        protocol='Single ordered run per variant on saved final candidates, same new diagram filter; times are not a repeated benchmark. Exact rejection and input equality asserted.',
        exact_rejection_equality=True,input_unchanged=True,variants=results)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':main()
