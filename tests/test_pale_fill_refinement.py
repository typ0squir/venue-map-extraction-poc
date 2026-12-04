"""Pale source fills support label restoration; real empty areas stay empty."""
from copy import deepcopy
import unittest

import cv2
import numpy as np

from support import evaluate
from venue_map_extraction.pale_fill_refinement import refine_pale_fills


def scene(color=(240,220,205),scale=1):
    image=np.full((120,140,3),255,np.uint8)
    image[20:80,20:80]=color
    cv2.putText(image,'B19',(32,54),cv2.FONT_HERSHEY_SIMPLEX,.45,(20,20,20),1,cv2.LINE_AA)
    image=cv2.resize(image,None,fx=scale,fy=scale,interpolation=cv2.INTER_NEAREST)
    unit=17.3*scale
    booth=dict(id='sample',x=20*scale/unit,y=20*scale/unit,width=60*scale/unit,height=60*scale/unit,
        areaUnits=3000*scale*scale/(unit*unit),color='#cddcf0',name='retained',description='retained',
        polygons=[[[0,0],[60/17.3,0],[60/17.3,60/17.3],[0,60/17.3]],
                  [[15/17.3,15/17.3],[45/17.3,15/17.3],[45/17.3,35/17.3],[15/17.3,35/17.3]]])
    return image,booth,unit


def repair(image,booths,unit):
    hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV)
    return refine_pale_fills(booths,hsv,255,unit,[0,0])


class PaleFillRefinementTests(unittest.TestCase):
    def test_labels_restore_at_multiple_scales_colors_and_jpeg_quality(self):
        for scale in [.75,1,2]:
            for color in [(240,220,205),(205,240,220),(200,220,245)]:
                image,booth,unit=scene(color,scale)
                for quality in [None,80]:
                    with self.subTest(scale=scale,color=color,jpeg_quality=quality):
                        sample=image if quality is None else cv2.imdecode(cv2.imencode('.jpg',image,
                            [cv2.IMWRITE_JPEG_QUALITY,quality])[1],cv2.IMREAD_COLOR)
                        prior=deepcopy(booth);refined,changes=repair(sample,[booth],unit)
                        self.assertEqual(len(changes),1)
                        self.assertEqual(booth,prior)
                        self.assertEqual(refined[0]['id'],'sample')
                        self.assertEqual(refined[0]['name'],'retained')
                        truth=np.zeros(sample.shape[:2],np.uint8)
                        lo,hi=round(20*scale),round(80*scale);truth[lo:hi,lo:hi]=255
                        result=evaluate(dict(hall=dict(unitSizePixels=unit,originPixels=[0,0]),booths=refined),[truth])
                        self.assertEqual(result['matchedAt85'],1)
                        self.assertEqual(result['meanIoU'],1)

    def test_white_courtyard_is_not_lettering(self):
        image,booth,unit=scene();image[35:55,35:65]=255
        self.assertEqual(repair(image,[booth],unit),([booth],[]))

    def test_neutral_rectangle_is_preserved(self):
        image,booth,unit=scene();image[35:55,35:65]=150
        self.assertEqual(repair(image,[booth],unit),([booth],[]))

    def test_contrasting_colored_rectangle_is_preserved(self):
        image,booth,unit=scene();image[35:55,35:65]=(20,140,20)
        self.assertEqual(repair(image,[booth],unit),([booth],[]))

    def test_undetected_internal_frame_is_not_erased(self):
        image,booth,unit=scene();cv2.rectangle(image,(33,33),(66,62),(0,0,0),2)
        self.assertEqual(repair(image,[booth],unit),([booth],[]))

    def test_other_prediction_blocks_new_occupancy(self):
        image,booth,unit=scene()
        other=dict(id='inner',x=35/unit,y=35/unit,width=30/unit,height=20/unit,areaUnits=600/(unit*unit))
        self.assertEqual(repair(image,[booth,other],unit),([booth,other],[]))

    def test_l_shaped_white_notch_remains_empty(self):
        image,booth,unit=scene();image[55:80,55:80]=255
        booth['polygons']=[[[0,0],[60/unit,0],[60/unit,35/unit],[35/unit,35/unit],[35/unit,60/unit],[0,60/unit]]]
        booth['areaUnits']=2975/(unit*unit)
        self.assertEqual(repair(image,[booth],unit),([booth],[]))

    def test_white_background_has_no_fill_evidence(self):
        image,booth,unit=scene();image[20:80,20:80]=255
        cv2.rectangle(image,(20,20),(79,79),(0,0,0),1)
        self.assertEqual(repair(image,[booth],unit),([booth],[]))


if __name__=='__main__':unittest.main()
