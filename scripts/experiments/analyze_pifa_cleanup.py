"""Source review of 17 title slices and two small-face background failures."""
import json
from pathlib import Path
import sys
import cv2
import numpy as np
from PIL import Image,ImageDraw

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts'),str(Path(__file__).parent)]
from pifa_cleanup_experiment import WORK,EV,SOURCE,ANNOTATION,BEFORE,AFTER,read,save,reference,baseline_module,transformed
from analyze_pifa_recovery import box_ious
from venue_map_extraction.shadow_frames import find_shadow_frames
from venue_map_extraction.page_banners import banner_rejections
from venue_map_extraction.drawing_clutter import source_boxes,_artwork
from venue_map_extraction.evaluation import evaluate


def main():
    WORK.mkdir(parents=True,exist_ok=True);old=baseline_module();truth=read(ANNOTATION)
    image=cv2.imdecode(np.fromfile(SOURCE,np.uint8),1);before=read(BEFORE)
    experiment=read(EV/'pifa-cleanup-experiment-2026-12-11.json')
    after_path=ROOT/experiment['full_pipeline']['original']['after_prediction']['path'];after=read(after_path)
    rejected=banner_rejections(image,before);boxes=source_boxes(before);hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV)
    assert len(rejected)==17
    by_id={b['id']:b for b in after['booths']};false_positives=[];previews=[]
    sheet=Image.new('RGB',(1000,720),'white');draw=ImageDraw.Draw(sheet)
    for slot,(i,evidence) in enumerate(sorted(rejected.items())):
        b=before['booths'][i];bid=b['id'];box=boxes[i];x,y,w,h=box
        assert bid not in by_id and _artwork(hsv,255,box,b) is None
        if bid in ['booth_3','booth_4','booth_5','booth_16','booth_17','booth_18']:kind='title_and_page_number'
        elif bid in ['booth_9','booth_10','booth_12','booth_13']:kind='event_logo_or_wordmark'
        else:kind='plain_gradient_or_ribbon'
        false_positives.append(dict(booth_id=bid,prior_prediction_index=i,source_class=kind,bounds_pixels=list(map(float,box)),
            prior_rectangle_occupancy=b['areaUnits']/(b['width']*b['height']),prior_page_artwork_rejected=False,evidence=evidence))
        crop=Image.fromarray(cv2.cvtColor(image[max(0,int(y-12)):int(y+h+12),max(0,int(x-12)):int(x+w+12)],cv2.COLOR_BGR2RGB))
        crop.thumbnail((190,150));xx=(slot%5)*200;yy=(slot//5)*180;sheet.paste(crop,(xx,yy+24));draw.text((xx+3,yy+3),bid,fill='black')
    target=WORK/'rejected-title-slices.png';sheet.save(target);previews.append(reference(target))
    small,expected=transformed(image,truth,scale=.8);old_notes=[];new_notes=[]
    old.find_shadow_frames(small,observations=old_notes);find_shadow_frames(small,observations=new_notes)
    full=experiment['full_pipeline']['area_0.8'];before_small=read(ROOT/full['before_prediction']['path']);after_small=read(ROOT/full['after_prediction']['path'])
    bm=evaluate(before_small,expected);am=evaluate(after_small,expected)
    assert bm==full['before'] and am==full['after']
    matched_before={m['truth_id'] for m in bm['thresholds']['0.85']['matches']};matches={m['truth_id']:m for m in am['thresholds']['0.85']['matches']}
    misses=[t for t in expected['booths'] if t['id'] not in matched_before];assert {t['id'] for t in misses}=={'1824','2032'}
    cases=[];sheet=Image.new('RGB',(900,420),'white');draw=ImageDraw.Draw(sheet);additions={a['boothId']:a for a in after_small['diagnostics']['shadowFrameAdditions']}
    for slot,t in enumerate(misses):
        pts=np.concatenate(t['polygons']);lo=pts.min(0);tb=np.r_[lo,pts.max(0)-lo]
        def nearest(notes):return notes[int(box_ious([n['bounds'] for n in notes],np.array([tb]))[:,0].argmax())]
        a=nearest(old_notes);b=nearest(new_notes);match=matches[t['id']];booth=after_small['booths'][match['prediction']]
        assert a['gate']=='surface' and a['light_surface']<.65 and b['gate']=='proposed'
        cases.append(dict(truth_id=t['id'],primary_cause='code_antialias_pixels_counted_as_background',before_source_candidate=a,after_source_candidate=b,after_match=match,after_booth_id=booth['id']))
        x,y,w,h=b['bounds'];crop=Image.fromarray(cv2.cvtColor(small[y-12:y+h+12,x-12:x+w+12],cv2.COLOR_BGR2RGB))
        d=ImageDraw.Draw(crop);d.rectangle((12,12,12+w,12+h),outline='blue',width=1);crop=crop.resize((360,360),Image.Resampling.NEAREST)
        sheet.paste(crop,(slot*450,40));draw.text((slot*450+5,5),t['id']+' / IoU '+f"{match['iou']:.5f}",fill='black')
        assert additions[booth['id']]['finalPredictionIndex']==match['prediction']
    target=WORK/'recovered-small-faces.png';sheet.save(target);previews.append(reference(target))
    kept=[b for b in before['booths'] if b['id'] in by_id];assert kept==after['booths'] and len(kept)==176
    for a in after['diagnostics']['shadowFrameAdditions']:assert after['booths'][a['finalPredictionIndex']]['id']==a['boothId']
    result=dict(date='2026-12-11',baseline_commit='b8b4ae9',split='development',holdout_executed=False,independent_review_completed=False,
        review='Implementing agent compared the full source page and all 17 source crops; all belong to the same title/logo band, not exhibition stands. Two scaled source faces were inspected with their complete code, frame and transformed v3 truth. No annotation changes.',
        source=reference(SOURCE),annotation=reference(ANNOTATION),before_prediction=reference(BEFORE),after_prediction=reference(after_path),
        scaled_input=full['input'],scaled_before_prediction=full['before_prediction'],scaled_after_prediction=full['after_prediction'],
        false_positives=false_positives,scaled_misses=cases,preserved_original_booth_json=len(kept),previews=previews)
    save(EV/'development-pifa-cleanup-diagnosis-2026-12-11.json',result)
    print('Reviewed',len(false_positives),'title fragments and',len(cases),'scaled faces; original booths preserved:',len(kept))


if __name__=='__main__':main()
