"""Visible source strokes repair missing interior cells without new overlaps."""
import unittest
from copy import deepcopy

import cv2
import numpy as np

from support import evaluate
from venue_map_extraction.boundary_refinement import refine_boundaries


def scene(stroke=(0,0,0)):
    image=np.full((180,240,3),255,np.uint8)
    image[20:81,20:81]=(195,255,195)
    # Technical interior lines are lighter than the actual booth outline.
    for pos in [35,50,65]:
        cv2.line(image,(pos,20),(pos,80),(180,205,180),1)
        cv2.line(image,(20,pos),(80,pos),(180,205,180),1)
    cv2.rectangle(image,(20,20),(80,80),stroke,3)
    cv2.putText(image,'10',(30,58),cv2.FONT_HERSHEY_SIMPLEX,1,(0,65,0),2)
    booth=dict(id='sample',x=20/15,y=20/15,width=4,height=4,
               cells=[[x,y] for y in range(4) for x in range(4) if (x,y)!=(2,2)],
               areaUnits=15,color='#c3ffc3',name='stand',description='kept')
    return image,booth


def repair(image,booths,unit=15):
    hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV)
    return refine_boundaries(booths,hsv,255,unit,[0,0],unit)


class BoundaryRefinementTests(unittest.TestCase):
    def test_dark_neutral_and_saturated_frames_restore_missing_cell(self):
        for stroke in [(0,0,0),(0,57,0)]:
            with self.subTest(stroke=stroke):
                image,booth=scene(stroke);prior=deepcopy(booth)
                refined,changes=repair(image,[booth])
                self.assertEqual(len(changes),1)
                self.assertEqual(booth,prior)
                self.assertEqual(refined[0]['name'],'stand')
                self.assertEqual(refined[0]['id'],'sample')
                truth=np.zeros(image.shape[:2],np.uint8);truth[20:80,20:80]=255
                data=dict(hall=dict(unitSizePixels=15,originPixels=[0,0]),booths=refined)
                self.assertEqual(evaluate(data,[truth])['matchedAt85'],1)
                self.assertGreater(refined[0]['areaUnits'],15.8)

    def test_open_outline_does_not_authorize_repair(self):
        image,booth=scene();image[17:24,37:64]=255
        self.assertEqual(repair(image,[booth]),([booth],[]))

    def test_empty_outline_is_not_an_occupied_booth(self):
        image,booth=scene();image[23:78,23:78]=255
        self.assertEqual(repair(image,[booth]),([booth],[]))

    def test_white_courtyard_is_preserved_even_near_the_edge(self):
        for x,y in [(45,45),(24,24)]:
            with self.subTest(position=(x,y)):
                image,booth=scene();image[y:y+5,x:x+5]=255
                self.assertEqual(repair(image,[booth]),([booth],[]))

    def test_another_prediction_blocks_newly_occupied_pixels(self):
        image,booth=scene()
        other=dict(id='other',x=50/15,y=50/15,width=1,height=1,areaUnits=1,cells=[[0,0]])
        refined,changes=repair(image,[booth,other])
        self.assertEqual(changes,[])
        self.assertEqual(refined,[booth,other])

    def test_nested_enclosures_do_not_fill_the_surrounding_area(self):
        image,booth=scene();cv2.rectangle(image,(38,38),(68,68),(0,0,0),3)
        self.assertEqual(repair(image,[booth]),([booth],[]))

    def test_refinement_uses_native_pixels_not_the_global_grid(self):
        image,booth=scene();unit=17.3
        for key in ['x','y','width','height']:booth[key]*=15/unit
        booth['polygons']=[[[0,0],[60/unit,0],[60/unit,60/unit],[0,60/unit]],
                           [[30/unit,30/unit],[45/unit,30/unit],[45/unit,45/unit],[30/unit,45/unit]]]
        booth.pop('cells');booth['areaUnits']=3375/(unit*unit)
        refined,changes=repair(image,[booth],unit)
        self.assertEqual(len(changes),1)
        self.assertAlmostEqual(refined[0]['x']*unit,20,delta=1)
        self.assertAlmostEqual(refined[0]['width']*unit,60,delta=1)


if __name__=='__main__':unittest.main()
