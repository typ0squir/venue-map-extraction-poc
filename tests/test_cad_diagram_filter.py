"""Diagram-only evidence must distinguish labels, furniture and real stands."""
from copy import deepcopy
import unittest

import cv2
import numpy as np

from test_cad_frames import scene,code
from test_outlined_booths import empty_data
from venue_map_extraction import cad_diagram_filter as diagram
from venue_map_extraction.outlined_booths import append_outlined_booths,Outline
from venue_map_extraction.drawing_clutter import source_boxes,filter_drawing_clutter


def prepared():
    image,anchors=scene();image[200:]=255
    data=empty_data(image);append_outlined_booths(data,anchors,image)
    return image,data


def found(image,data,**kwargs):
    return diagram.diagram_rejections(cv2.cvtColor(image,cv2.COLOR_BGR2HSV),source_boxes(data),data['booths'],**kwargs)


class CadDiagramTests(unittest.TestCase):
    def test_banner_source_at_two_resolutions(self):
        for scale in [1,2]:
            image,data=prepared();cv2.rectangle(image,(50,210),(225,230),(190,40,20),-1)
            cv2.putText(image,'General Zone',(54,227),0,.65,(255,255,255),1,cv2.LINE_AA)
            append_outlined_booths(data,[Outline(50,210,175,20,2)],image)
            if scale!=1:
                image=cv2.resize(image,None,fx=scale,fy=scale,interpolation=cv2.INTER_NEAREST)
                data['hall']['unitSizePixels']*=scale
            with self.subTest(scale=scale):self.assertEqual(set(found(image,data)),{6})

    def test_expanded_banner_at_image_margin_is_kept_without_error(self):
        hsv=np.zeros((300,400,3),np.uint8)
        for box in [(-1,20,150,20),(20,-1,150,20),(300,20,150,20),(20,290,150,20)]:
            with self.subTest(box=box):self.assertIsNone(diagram._banner(hsv,box,5))

    def test_real_framed_colored_booth_with_small_caption_survives(self):
        image,data=prepared();cv2.rectangle(image,(50,210),(180,240),(190,100,80),-1)
        cv2.rectangle(image,(50,210),(180,240),(0,0,0),1);code(image,53,213)
        append_outlined_booths(data,[Outline(50,210,130,30,2)],image)
        self.assertEqual(found(image,data),{})

    def test_caption_without_source_cad_convention_is_preserved(self):
        image,data=prepared();cv2.rectangle(image,(50,210),(225,230),(190,40,20),-1)
        cv2.putText(image,'General Zone',(54,227),0,.65,(255,255,255),1,cv2.LINE_AA)
        append_outlined_booths(data,[Outline(50,210,175,20,2)],image)
        for b in source_boxes(data)[:6]:
            x,y,w,h=map(round,b);image[y+1:y+h,x+1:x+w]=255
        self.assertEqual(found(image,data),{})

    def test_crossed_parent_needs_both_diagonals(self):
        image=np.full((120,120,3),255,np.uint8)
        cv2.rectangle(image,(20,20),(50,100),(190,210,190),-1)
        cv2.rectangle(image,(20,20),(50,100),(0,0,0),1)
        cv2.line(image,(20,20),(50,100),(0,0,0),1)
        hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV)
        self.assertFalse(diagram._crossed_parent(hsv,(20,20,31,81)))
        cv2.line(image,(50,20),(20,100),(0,0,0),1)
        self.assertTrue(diagram._crossed_parent(cv2.cvtColor(image,cv2.COLOR_BGR2HSV),(20,20,31,81)))

    def test_furniture_markers_require_dark_rims(self):
        image=np.full((90,140,3),(190,130,130),np.uint8)
        for x in [20,40,60,80]:cv2.rectangle(image,(x,30),(x+5,35),(255,255,255),-1)
        self.assertEqual(diagram._markers(cv2.cvtColor(image,cv2.COLOR_BGR2HSV),5),[])
        for x in [20,40,60,80]:cv2.rectangle(image,(x-1,29),(x+6,36),(0,0,0),1)
        marks=diagram._markers(cv2.cvtColor(image,cv2.COLOR_BGR2HSV),5)
        self.assertIsNotNone(diagram._furniture(marks,5,False))

    def test_single_marker_or_unrelated_marks_do_not_certify_furniture(self):
        for marks in [[[5,5,3,3,9]],[[1,2,3,3,9],[12,17,3,3,9],[36,40,3,3,9]]]:
            self.assertIsNone(diagram._furniture(marks,5,True))

    def test_half_desks_require_repetition_and_concavity(self):
        marks=[[10,10,4,8,32],[17,12,2,4,8],[10,35,4,8,32],[17,37,2,4,8]]
        self.assertIsNone(diagram._furniture(marks[:2],5,True))
        self.assertIsNone(diagram._furniture(marks,5,False))
        self.assertIsNotNone(diagram._furniture(marks,5,True))

    def test_ruled_legend_requires_three_text_rows_and_adjacent_icon_cells(self):
        image=np.full((500,650),0,np.uint8)
        for y in [140,210,280,350]:cv2.line(image,(150,y),(530,y),1,1)
        for x in [150,380,530]:cv2.line(image,(x,140),(x,350),1,1)
        for y in [140,210,280]:
            cv2.putText(image,'Fire extinguisher',(165,y+25),0,.55,1,1)
            cv2.putText(image,'Emergency exit',(165,y+50),0,.55,1,1)
        self.assertIsNotNone(diagram._ruled_legend(image,(435,305,30,25),5))
        image[142:209,152:379]=0
        self.assertIsNone(diagram._ruled_legend(image,(435,305,30,25),5))

    def test_observations_and_filter_preserve_surviving_objects(self):
        image,data=prepared();cv2.rectangle(image,(50,210),(225,230),(190,40,20),-1)
        cv2.putText(image,'General Zone',(54,227),0,.65,(255,255,255),1,cv2.LINE_AA)
        append_outlined_booths(data,[Outline(50,210,175,20,2)],image);old=deepcopy(data);notes=[]
        self.assertEqual(found(image,data),found(image,data,observations=notes))
        result=filter_drawing_clutter(image,data)
        self.assertEqual(result['booths'],old['booths'][:6]);self.assertEqual(result['hall'],old['hall']);self.assertEqual(data,old)
        self.assertTrue(notes)


if __name__=='__main__':unittest.main()
