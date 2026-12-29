"""Probe the two source facility crops; report failures without retuning rules."""
import sys,json,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
import cv2,numpy as np
from venue_map_extraction import facility_labels as f
base=ROOT/'outputs/development-foodweek-precision-full-2026-12-05/ceatec-2025/booths.json'
source=ROOT/'data/external/rendered/ceatec-2025-p01.png'
report=json.loads((base.parents[1]/'report.json').read_text(encoding='utf-8'))
row=next(r for r in report['results'] if r['map_id']=='ceatec-2025')
assert hashlib.sha256(base.read_bytes()).hexdigest()==row['prediction_sha256']
assert hashlib.sha256(source.read_bytes()).hexdigest()==row['input_sha256']
data=json.loads(base.read_text(encoding='utf-8'));im=cv2.imread(str(source));runtime,status=f._runtime(str(f.DEFAULT_MODEL));cases=[]
for entry in data['diagnostics']['facilityRejections']:
 x,y,w,h=map(lambda v:int(round(v)),entry['boundsPixels']);patch=im[y-10:y+h+10,x-10:x+w+10]
 for name,scale,brightness,quality in [('native',1,1,None),('translation',1,1,None),('scale_1.3',1.3,1,None),('brightness_85',1,.85,None),('jpeg_90',1,1,90)]:
  image=cv2.resize(patch,None,fx=scale,fy=scale);image=(image.astype(float)*brightness).astype(np.uint8)
  if quality:image=cv2.imdecode(cv2.imencode('.jpg',image,[cv2.IMWRITE_JPEG_QUALITY,quality])[1],1)
  offset=13 if name=='translation' else 0
  if offset:image=cv2.copyMakeBorder(image,offset,0,offset,0,cv2.BORDER_CONSTANT,value=(255,255,255))
  box=[round(10*scale)+offset,round(10*scale)+offset,round(w*scale),round(h*scale)]
  result=f._facility(runtime,image,box,dict(width=1,height=1,areaUnits=1))
  cases.append(dict(prior_prediction=entry['candidateIndex'],variant=name,recognized=bool(result),evidence=result))
  print(entry['candidateIndex'],name,bool(result))
out=dict(date='2026-12-05',scope='Local crop classifier perturbations, not a full-image benchmark or holdout',model=status,
 input=row['input'],input_sha256=row['input_sha256'],prediction_sha256=row['prediction_sha256'],
 script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),cases=cases)
(ROOT/'data/evaluations/development-foodweek-precision-ocr-2026-12-05.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
