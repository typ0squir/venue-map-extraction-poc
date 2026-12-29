"""Reproduce manual source-crop OCR probes; never alter extractor decisions or GT."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import cv2
import numpy as np
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src')]
from venue_map_extraction.facility_labels import _runtime,_read_line,DEFAULT_MODEL


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'outputs/world-dental-last-five-work-2026-12-09/registration-probes.json')
    args=parser.parse_args();path=ROOT/'data/external/rendered/world-dental-2025-p01.png'
    image=cv2.imdecode(np.fromfile(path,np.uint8),1);runtime,status=_runtime(str(DEFAULT_MODEL))
    if runtime is None:raise RuntimeError(status)
    probes=[]
    for bounds in [(1608,2189,222,14),(1612,2190,218,13),(1612,2191,218,12)]:
        x,y,w,h=bounds;probes.append(dict(preprocessing='unaltered crop',bounds_pixels=list(bounds),read=_read_line(runtime,image[y:y+h,x:x+w])))
    bounds=[1608,2184,224,20];x,y,w,h=bounds;crop=image[y:y+h,x:x+w];hsv=cv2.cvtColor(crop,cv2.COLOR_BGR2HSV)
    mask=((hsv[:,:,1]<100)&(hsv[:,:,2]<150)).astype(np.uint8)
    mask[mask.sum(1)>mask.shape[1]*.7]=0
    ys=np.flatnonzero(mask.any(1));xs=np.flatnonzero(mask.any(0));ink=mask[ys[0]:ys[-1]+1,xs[0]:xs[-1]+1]
    base=np.full((*ink.shape,3),255,np.uint8);base[ink>0]=0
    for sx,sy in [(1,1),(1,1.5),(1,2),(2,2),(2,3),(2,4),(3,6)]:
        view=cv2.resize(base,None,fx=sx,fy=sy,interpolation=cv2.INTER_CUBIC)
        probes.append(dict(preprocessing='neutral dark ink; remove rows over 70 percent ink; trim; cubic scaling',bounds_pixels=bounds,trimmed_size=[int(ink.shape[1]),int(ink.shape[0])],scale_x=sx,scale_y=sy,read=_read_line(runtime,view)))
    result=dict(date='2026-12-09',scope='manual diagnostic crops only; not used by the extraction pipeline',input=path.relative_to(ROOT).as_posix(),input_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),ocr=status,probes=probes,
                qualified_complete_registration_reads=sum(p['read']['text'].strip().casefold()=='registration' and p['read']['confidence']>=.94 and p['read']['minimum_confidence']>=.8 for p in probes))
    args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print('Probes',len(probes),'qualified complete reads',result['qualified_complete_registration_reads'],'max confidence',max(p['read']['confidence'] for p in probes))


if __name__=='__main__':main()
