"""Independent fixtures and pixel-mask evaluation, not extractor-derived labels."""
import json
from pathlib import Path
import sys
import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from venue_map_extraction.render import booth_mask


def layouts():
    return json.loads((ROOT/'tests/fixtures/layouts.json').read_text())


def fixture(layout, text=False):
    unit = layout['unit']; p = layout['padding']
    image = np.full((layout['rows']*unit+2*p,layout['cols']*unit+2*p,3),255,np.uint8)
    cv2.rectangle(image,(p,p),(p+layout['cols']*unit,p+layout['rows']*unit),(170,165,160),2)
    truth = []
    gap = max(1,round(unit*0.035))
    for booth in layout['booths']:
        mask = np.zeros(image.shape[:2],np.uint8)
        color = tuple(int(booth['color'][i:i+2],16) for i in (5,3,1))
        for x,y in booth['cells']:
            x=p+x*unit; y=p+y*unit
            cv2.rectangle(image,(x+gap,y+gap),(x+unit-gap-1,y+unit-gap-1),color,-1)
            mask[y:y+unit,x:x+unit]=255
            if text:
                cv2.putText(image,'AB',(x+unit//5,y+unit*2//3),cv2.FONT_HERSHEY_SIMPLEX,unit/95,(0,0,0),max(1,unit//18))
        truth.append(mask)
    if 'separator' in layout:
        x,y,x2,y2=layout['separator']
        cv2.line(image,(p+x*unit,p+y*unit),(p+x2*unit,p+y2*unit),(0,0,0),2)
    return image,truth


def sample_truth():
    annotations=json.loads((ROOT/'tests/fixtures/sample_annotations.json').read_text())
    image=cv2.imread(str(ROOT/annotations['image']))
    masks=[]
    for booth in annotations['booths']:
        mask=np.zeros(image.shape[:2],np.uint8)
        for x,y,w,h in booth['rects']:mask[y:y+h,x:x+w]=255
        masks.append(mask)
    return image,masks


def evaluate(data, truth):
    predicted=[booth_mask(b,truth[0].shape,data['hall']['unitSizePixels'],data['hall']['originPixels'])>0
               for b in data['booths']]
    candidates=[]
    for i,a in enumerate(predicted):
        for j,b in enumerate(truth):
            intersection=np.count_nonzero(a & (b>0))
            if intersection:
                union=np.count_nonzero(a | (b>0))
                candidates.append((intersection/union,i,j))
    used_a=set(); used_b=set(); matches=[]
    for iou,i,j in sorted(candidates,reverse=True):
        if i not in used_a and j not in used_b:
            used_a.add(i);used_b.add(j);matches.append((iou,i,j))
    hits=sum(iou>=0.85 for iou,_,_ in matches)
    coverage=np.sum(predicted,axis=0) if predicted else np.zeros(truth[0].shape)
    return dict(predicted=len(predicted),expected=len(truth),matchedAt85=hits,
                meanIoU=round(sum(m[0] for m in matches)/max(1,len(truth)),4),
                minIoU=round(min((m[0] for m in matches),default=0),4),
                overlapPixels=int(np.count_nonzero(coverage>1)))
