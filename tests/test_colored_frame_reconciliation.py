"""Source-confirmed frames merge fragments without flattening unrelated shapes."""
from copy import deepcopy
import unittest

import cv2
import numpy as np

from support import evaluate
from venue_map_extraction.colored_frame_reconciliation import reconcile_colored_frames
from venue_map_extraction.render import booth_mask


def scene():
    image=np.full((550,1100,3),255,np.uint8)
    data=dict(hall=dict(unitSizePixels=1,originPixels=[0,0],cols=1100,rows=550),booths=[],diagnostics={})
    truth=[]
    def booth(box,color,draw=True):
        x,y,w,h=box
        if draw:cv2.rectangle(image,(x,y),(x+w,y+h),color,-1)
        b=dict(id='unit_'+str(len(data['booths'])),name='keep',color='#'+''.join(f'{c:02x}' for c in color[::-1]),
               x=x,y=y,width=w,height=h,areaUnits=w*h,polygons=[[[0,0],[w,0],[w,h],[0,h]]])
        data['booths'].append(b)
    for i in range(7):
        x=30+i*90;y=30
        cv2.rectangle(image,(x,y),(x+60,y+60),(210,255,210),-1)
        cv2.rectangle(image,(x,y),(x+60,y+60),(0,0,0),2)
        booth((x+(7 if i==6 else 0),y+(7 if i==6 else 0),46 if i==6 else 60,46 if i==6 else 60),(210,255,210),False)
        m=np.zeros(image.shape[:2],np.uint8);m[y:y+60,x:x+60]=255;truth.append(m)
    for i in range(6):
        x=30+i*170;y=180
        cv2.rectangle(image,(x,y),(x+120,y+160),(255,0,255),-1)
        cv2.rectangle(image,(x,y),(x+120,y+160),(0,0,0),2)
        cv2.rectangle(image,(x+20,y+15),(x+100,y+65),(0,0,255),-1)
        cv2.rectangle(image,(x+24,y+19),(x+96,y+61),(0,255,255),-1)
        cv2.putText(image,'AB',(x+28,y+50),0,.9,(0,0,255),2)
        booth((x+2,y+67,116,91),(255,0,255),False)
        booth((x+2,y+2,16,63),(255,0,255),False)
        booth((x+102,y+2,16,63),(255,0,255),False)
        booth((x+24,y+19,72,42),(0,255,255),False)
        m=np.zeros(image.shape[:2],np.uint8);m[y:y+160,x:x+120]=255;truth.append(m)
    return image,data,truth


class ColoredFrameTests(unittest.TestCase):
    def test_number_fragments_and_insets_are_reconciled(self):
        im,data,truth=scene();before=deepcopy(data)
        actual=reconcile_colored_frames(data,im)
        self.assertEqual(evaluate(actual,truth)['matchedAt85'],13)
        self.assertEqual(len(actual['booths']),13)
        self.assertEqual(data,before)
        self.assertEqual(actual['hall'],before['hall'])
        self.assertTrue({b['id'] for b in actual['booths']}<={b['id'] for b in data['booths']})
        self.assertTrue(all(b['name']=='keep' for b in actual['booths']))
        self.assertEqual(reconcile_colored_frames(actual,im),actual)

    def test_no_repeated_frames_no_changes(self):
        im,data,_=scene();data['booths']=data['booths'][6:]
        self.assertIs(reconcile_colored_frames(data,im),data)

    def test_missing_source_edge_does_not_expand_pale_cell(self):
        im,data,_=scene();im[25:35,565:635]=255
        actual=reconcile_colored_frames(data,im,inserts=False)
        self.assertEqual(actual['booths'][6],data['booths'][6])

    def test_enclosed_blank_hole_is_not_filled(self):
        im,data,_=scene();im[49:71,589:611]=255
        actual=reconcile_colored_frames(data,im,inserts=False)
        self.assertEqual(actual['booths'][6],data['booths'][6])

    def test_full_dark_divider_is_respected(self):
        im,data,_=scene();cv2.line(im,(90,180),(90,340),(0,0,0),3)
        # Start with separate candidates, not an already-merged old booth.
        left=deepcopy(data['booths'][7]);right=deepcopy(left)
        left.update(width=56,areaUnits=56*91,polygons=[[[0,0],[56,0],[56,91],[0,91]]])
        right.update(id='right',x=92,width=56,areaUnits=56*91,polygons=deepcopy(left['polygons']))
        data['booths'][7:11]=[left,right]
        im[400:455,40:125]=im[192:247,217:302]
        actual=reconcile_colored_frames(data,im)
        for b in actual['booths']:
            mask=booth_mask(b,im.shape[:2],1)>0
            self.assertFalse(mask[220:310,40:80].any() and mask[220:310,100:140].any())

    def test_concave_extension_does_not_become_a_rectangle(self):
        im,data,_=scene();im[175:346,25:156]=255
        polygon=np.array([[30,180],[90,180],[90,280],[150,280],[150,340],[30,340]],np.int32)
        cv2.fillPoly(im,[polygon],(255,0,255));cv2.polylines(im,[polygon],True,(0,0,0),2)
        cv2.rectangle(im,(34,190),(86,236),(0,0,255),-1)
        cv2.rectangle(im,(37,193),(83,233),(0,255,255),-1)
        cv2.putText(im,'AB',(41,222),0,.7,(0,0,255),1)
        parts=[]
        for j,(x,y,w,h,color) in enumerate([(32,238,56,100,'#ff00ff'),(92,282,56,56,'#ff00ff'),(37,193,46,40,'#ffff00')]):
            b=deepcopy(data['booths'][7]);b.update(id='concave_'+str(j),x=x,y=y,width=w,height=h,color=color,
                areaUnits=w*h,polygons=[[[0,0],[w,0],[w,h],[0,h]]]);parts.append(b)
        data['booths'][7:11]=parts
        actual=reconcile_colored_frames(data,im)
        repaired=[b for b in actual['booths'] if b['id'].startswith('concave')]
        self.assertEqual(len(repaired),1)
        mask=booth_mask(repaired[0],im.shape[:2],1)>0
        self.assertFalse(mask[200:270,100:140].any())
        self.assertGreater(mask[290:330,100:140].mean(),.95)

    def test_existing_other_unit_is_not_erased(self):
        im,data,_=scene();other=deepcopy(data['booths'][0])
        other.update(id='protected',x=560,y=40,width=30,height=40,areaUnits=1200,polygons=[[[0,0],[30,0],[30,40],[0,40]]])
        data['booths'].append(other)
        actual=reconcile_colored_frames(data,im,inserts=False)
        self.assertIn(other,actual['booths'])
        self.assertEqual(actual['booths'][6],data['booths'][6])

    def test_company_panel_inside_and_outside_physical_frame(self):
        for top in [290,346]:
            im,data,_=scene()
            cv2.rectangle(im,(27,top),(153,top+40),(255,0,255),3)
            cv2.rectangle(im,(29,top+2),(151,top+38),(255,255,255),-1)
            cv2.putText(im,'ABC',(45,top+29),0,.9,(0,0,255),2)
            actual=reconcile_colored_frames(data,im)
            first=next(b for b in actual['booths'] if b['id']=='unit_7')
            self.assertGreater(first['height'],150)
            self.assertLess(first['y']+first['height'],345)

    def test_scale_and_palette_are_source_derived(self):
        for factor,shift in [(0.8,30),(1.4,60)]:
            im,data,_=scene();im=cv2.resize(im,None,fx=factor,fy=factor,interpolation=cv2.INTER_NEAREST)
            hsv=cv2.cvtColor(im,cv2.COLOR_BGR2HSV);hsv[:,:,0]=(hsv[:,:,0].astype(int)+shift)%180;im=cv2.cvtColor(hsv,cv2.COLOR_HSV2BGR)
            for b in data['booths']:
                for k in ['x','y','width','height']:b[k]*=factor
                b['areaUnits']*=factor**2;b['polygons']=[(np.asarray(r)*factor).tolist() for r in b['polygons']]
                rgb=np.array(list(bytes.fromhex(b['color'][1:])),np.uint8).reshape(1,1,3)
                c=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV);c[:,:,0]=(c[:,:,0].astype(int)+shift)%180
                b['color']='#'+''.join(f'{v:02x}' for v in cv2.cvtColor(c,cv2.COLOR_HSV2RGB)[0,0])
            actual=reconcile_colored_frames(data,im)
            self.assertEqual(len(actual['booths']),13)
            self.assertGreater(len(actual['diagnostics']['coloredFrameReconciliations']),5)

    def test_diagnostics_reference_retained_final_indices(self):
        im,data,_=scene();data['diagnostics']['outlinedBoothAdditions']=[dict(finalPredictionIndex=7),dict(finalPredictionIndex=10)]
        actual=reconcile_colored_frames(data,im)
        additions=actual['diagnostics']['outlinedBoothAdditions']
        self.assertEqual(additions,[dict(finalPredictionIndex=7),dict(finalPredictionIndex=None)])
        self.assertEqual(actual['diagnostics']['outlinedBoothsRetained'],1)
        for change in actual['diagnostics']['coloredFrameReconciliations']:
            self.assertEqual(actual['booths'][change['finalPredictionIndex']]['id'],change['retainedId'])


if __name__=='__main__':unittest.main()
