"""Reproduce source-only counter evidence, OCR failures and filter sensitivity.

Sensitivity transforms the full source and baseline candidate coordinates; it
does NOT rerun upstream extraction. This script does not declare manual review.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'src')]
from venue_map_extraction.drawing_clutter import source_boxes
from venue_map_extraction.registration_counters import registration_rejections
from venue_map_extraction.facility_labels import _runtime, _read_line, DEFAULT_MODEL


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    output = ROOT/'outputs/world-dental-registration-work-2026-12-10'
    output.mkdir(parents=True, exist_ok=True)
    path = ROOT/'data/external/rendered/world-dental-2025-p01.png'
    prediction = ROOT/'outputs/development-world-dental-last-five-2026-12-09/world-dental-2025/booths.json'
    data = json.loads(prediction.read_text(encoding='utf-8'))
    image = cv2.imdecode(np.fromfile(path, np.uint8), 1)
    evidence = registration_rejections(image, data)
    assert set(evidence) == {276}
    # Coordinates below identify this reviewed source case, never production rules.
    crops = {}
    for name, bounds in [('counter',(1286,2045,1010,289)),
                         ('caption',(1590,2180,260,30)), ('desk',(1570,2180,300,110))]:
        x,y,w,h = bounds
        target = output/(name+'.png')
        cv2.imwrite(str(target), cv2.resize(image[y:y+h,x:x+w], None, fx=3, fy=3, interpolation=cv2.INTER_NEAREST))
        crops[name] = dict(path=target.relative_to(ROOT).as_posix(),sha256=digest(target),bounds=list(bounds),scale=3)
    runtime,status = _runtime(str(DEFAULT_MODEL))
    if runtime is None:
        raise RuntimeError(status)
    probes = []
    for threshold in [100,150,180,205]:
        ink = (cv2.cvtColor(image[2191:2200,1613:1825],cv2.COLOR_BGR2HSV)[:,:,2] < threshold)
        ys,xs = np.nonzero(ink)
        ink = ink[ys.min():ys.max()+1,xs.min():xs.max()+1]
        crop = np.full((*ink.shape,3),255,np.uint8)
        crop[ink] = 0
        probes.append(dict(value_threshold=threshold,read=_read_line(runtime,crop)))
    sensitivity = []
    variants = [('original',1,0,1,None,0,0), ('translated',1,0,1,None,23,17),
                ('area_0.8',.8,0,1,None,0,0), ('cubic_1.25',1.25,0,1,None,0,0),
                ('cubic_1.5',1.5,0,1,None,0,0), ('nearest_2',2,0,1,None,0,0),
                ('hue_30',1,30,1,None,0,0), ('hue_90',1,90,1,None,0,0),
                ('brightness_0.9',1,0,.9,None,0,0),
                ('jpeg_95',1,0,1,95,0,0), ('jpeg_90',1,0,1,90,0,0)]
    for name,scale,hue,brightness,jpeg,dx,dy in variants:
        interpolation = cv2.INTER_AREA if scale<1 else cv2.INTER_NEAREST if scale==2 else cv2.INTER_CUBIC
        transformed = cv2.resize(image,None,fx=scale,fy=scale,interpolation=interpolation) if scale!=1 else image.copy()
        if hue or brightness!=1:
            hsv = cv2.cvtColor(transformed,cv2.COLOR_BGR2HSV)
            hsv[:,:,0] = (hsv[:,:,0].astype(int)+hue)%180
            hsv[:,:,2] = np.round(hsv[:,:,2]*brightness).astype(np.uint8)
            transformed = cv2.cvtColor(hsv,cv2.COLOR_HSV2BGR)
        if jpeg:
            ok,encoded = cv2.imencode('.jpg',transformed,[cv2.IMWRITE_JPEG_QUALITY,jpeg])
            assert ok
            transformed = cv2.imdecode(encoded,1)
        transformed = cv2.copyMakeBorder(transformed,dy,0,dx,0,cv2.BORDER_CONSTANT,value=(255,255,255))
        coordinates = deepcopy(data)
        coordinates['hall']['unitSizePixels'] *= scale
        coordinates['hall']['originPixels'] = (np.array(coordinates['hall']['originPixels'])*scale+[dx,dy]).tolist()
        rejected = registration_rejections(transformed,coordinates)
        sensitivity.append(dict(name=name,scale=scale,interpolation=int(interpolation),hue_shift=hue,
            brightness=brightness,jpeg_quality=jpeg,translation=[dx,dy],rejections=rejected,
            target_removed=276 in rejected,other_removed=sorted(set(rejected)-{276})))
        print(name,sorted(rejected),flush=True)
    counterfactuals = []
    for name in ['caption_erased','desk_erased','numbered_counter','source_confirmed_counter']:
        altered = image.copy()
        candidates = deepcopy(data)
        if name=='caption_erased':
            altered[2191:2200,1613:1825] = 255
        elif name=='desk_erased':
            altered[2205:2270,1580:1860] = 255
        elif name=='numbered_counter':
            cv2.putText(altered,'41',(1700,2165),0,1.2,(0,0,0),2)
        else:
            candidates['diagnostics'].setdefault('coloredFrameReconciliations',[]).append(dict(finalPredictionIndex=276))
        rejected = registration_rejections(altered,candidates)
        assert not rejected, name
        counterfactuals.append(dict(name=name,rejections=rejected))
    result = dict(date='2026-12-10',scope=__doc__,split='development',holdout_executed=False,
        input=path.relative_to(ROOT).as_posix(),input_sha256=digest(path),
        baseline_prediction=prediction.relative_to(ROOT).as_posix(),baseline_prediction_sha256=digest(prediction),
        baseline_bounds=list(map(float,source_boxes(data)[276])),crops=crops,original_evidence=evidence,
        ocr=status,ocr_probes=probes,qualified_complete_registration_reads=sum(
            p['read']['text'].strip().casefold()=='registration' and p['read']['confidence']>=.94 and p['read']['minimum_confidence']>=.8 for p in probes),
        sensitivity=sensitivity,counterfactuals=counterfactuals)
    (output/'evidence.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Sensitivity target removals',sum(v['target_removed'] for v in sensitivity),'/',len(sensitivity))


if __name__=='__main__':
    main()
