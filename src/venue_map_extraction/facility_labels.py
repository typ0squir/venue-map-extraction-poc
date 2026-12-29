"""Optional, offline facility-caption recognition with a pinned CTC model.

Only a complete, central label read consistently in two views can reject a
rectangular proposal. No event names, coordinates, booth codes or GT are used.
Missing optional assets leave proposals unchanged and are reported explicitly.
"""
from copy import deepcopy
from functools import lru_cache
import hashlib
import os
from pathlib import Path
import unicodedata

import cv2
import numpy as np

from .drawing_clutter import source_boxes

MODEL_SHA256='e1075a67dba758ecfc7ebc78a10ae61c95ac8fb66a9c86fab5541e33f085cb7a'
DEFAULT_MODEL=Path(__file__).resolve().parents[2]/'data/models/japan_PP-OCRv4_rec_mobile.onnx'
FACILITY_TERMS=frozenset({'ラウンジ','lounge'})


@lru_cache(maxsize=2)
def _runtime(path):
    model=Path(path)
    if not model.is_file():return None,dict(status='model_missing')
    digest=hashlib.sha256(model.read_bytes()).hexdigest()
    if digest!=MODEL_SHA256:raise ValueError('Facility OCR model checksum mismatch')
    try:import onnxruntime as ort
    except ImportError:return None,dict(status='runtime_missing',model_sha256=digest)
    options=ort.SessionOptions();options.intra_op_num_threads=1;options.inter_op_num_threads=1
    session=ort.InferenceSession(str(model),sess_options=options,providers=['CPUExecutionProvider'])
    chars=['blank']+session.get_modelmeta().custom_metadata_map['character'].splitlines()+[' ']
    return (session,chars),dict(status='enabled',model_sha256=digest,runtime=ort.__version__,provider='CPUExecutionProvider')


def _read_line(runtime,image):
    session,chars=runtime
    padded=cv2.copyMakeBorder(image,2,2,2,2,cv2.BORDER_CONSTANT,value=(255,255,255))
    width=max(16,round(padded.shape[1]/padded.shape[0]*32))
    tensor=cv2.resize(padded,(width,32)).astype(np.float32)/127.5-1
    probabilities=session.run(None,{session.get_inputs()[0].name:tensor.transpose(2,0,1)[None]})[0][0]
    ids=probabilities.argmax(1);scores=probabilities.max(1)
    kept=[i for i,k in enumerate(ids) if k and (i==0 or k!=ids[i-1])]
    text=''.join(chars[ids[i]] for i in kept)
    return dict(text=text,confidence=float(scores[kept].mean()) if kept else 0,
                minimum_confidence=float(scores[kept].min()) if kept else 0)


def _term(read):
    value=unicodedata.normalize('NFKC',read['text']).strip().casefold()
    return value if value in FACILITY_TERMS and read['confidence']>=.94 and read['minimum_confidence']>=.8 else None


def _facility(runtime,image,box,booth):
    x,y,w,h=map(lambda v:int(round(v)),box)
    if min(w,h)<20 or max(w,h)>600 or booth['areaUnits']<booth['width']*booth['height']*.95:return None
    if x<0 or y<0 or x+w>image.shape[1] or y+h>image.shape[0]:return None
    crop=image[y+2:y+h-2,x+2:x+w-2]
    hsv=cv2.cvtColor(crop,cv2.COLOR_BGR2HSV)
    if np.mean((hsv[:,:,2]>=160)&(hsv[:,:,1]<=80))<.6:return None
    gray=cv2.cvtColor(crop,cv2.COLOR_BGR2GRAY)
    _,mask=cv2.threshold(gray,0,1,cv2.THRESH_BINARY_INV|cv2.THRESH_OTSU)
    active=mask.sum(1)>=2;edges=np.diff(np.r_[False,active,False].astype(int))
    for a,b in zip(np.flatnonzero(edges==1),np.flatnonzero(edges==-1)):
        if b-a<3 or not .15*h<=(a+b)/2<=.85*h:continue
        xs=np.flatnonzero(mask[a:b].any(0));lo,hi=xs[0],xs[-1]+1
        if lo<1 or hi>=crop.shape[1] or hi-lo<2*(b-a) or hi-lo>12*(b-a):continue
        line=crop[max(0,a-1):b+1,lo-1:hi+1]
        first=_read_line(runtime,line);term=_term(first)
        if not term:continue
        # A second rendering must agree; no fuzzy matching or partial words.
        up=cv2.resize(line,None,fx=4,fy=4,interpolation=cv2.INTER_CUBIC)
        _,binary=cv2.threshold(cv2.cvtColor(up,cv2.COLOR_BGR2GRAY),0,255,cv2.THRESH_BINARY|cv2.THRESH_OTSU)
        second=_read_line(runtime,cv2.cvtColor(binary,cv2.COLOR_GRAY2BGR))
        if _term(second)==term:
            return dict(reason='facility_caption',term=term,reads=[first,second],
                        labelBoundsPixels=[int(x+2+lo),int(y+2+a),int(hi-lo),int(b-a)])
    return None


def filter_facility_labels(image,data):
    runtime,status=_runtime(os.environ.get('VENUE_OCR_MODEL',str(DEFAULT_MODEL)))
    result=deepcopy(data);result['diagnostics']['facilityOcr']=dict(status)
    if runtime is None:return result
    boxes=source_boxes(data);removed={}
    for i,(box,booth) in enumerate(zip(boxes,data['booths'])):
        evidence=_facility(runtime,image,box,booth)
        if evidence:removed[i]=evidence
    kept=[i for i in range(len(data['booths'])) if i not in removed]
    result['booths']=[result['booths'][i] for i in kept]
    diag=result['diagnostics'];diag['facilityRejections']=[dict(candidateIndex=i,boothId=data['booths'][i]['id'],
        boundsPixels=[round(float(v),3) for v in boxes[i]],**e) for i,e in sorted(removed.items())]
    diag['facilityRetainedIndices']=kept
    mapping={old:new for new,old in enumerate(kept)}
    for key in ['outlinedBoothAdditions','precisionFrameAdditions','orientedFrameAdditions','roundedFrameAdditions','paleFrameReconciliations','cadEdgeReconciliations','cadFrameAdditions','openCadFrameAdditions','captionFrameAdditions','narrowCadFrameAdditions','detailCadFrameAdditions','neighborCadFrameAdditions','occludedCadFrameAdditions']:
        for addition in diag.get(key,[]):
            old=addition.get('finalPredictionIndex',addition['candidateIndex'])
            addition['finalPredictionIndex']=mapping.get(old)
            if 'adjustedBoothIndex' in addition:
                addition['adjustedBoothFinalIndex']=mapping.get(addition.get('adjustedBoothFinalIndex',addition['adjustedBoothIndex']))
    if 'outlinedBoothAdditions' in diag:
        diag['outlinedBoothsRetained']=sum(a['finalPredictionIndex'] is not None for a in diag['outlinedBoothAdditions'])
    return result
