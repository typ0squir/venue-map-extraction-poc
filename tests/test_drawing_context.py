"""Connected wall context and exact facility reads must protect real stands."""
from copy import deepcopy
from unittest.mock import patch
import unittest
import cv2
import numpy as np
from support import ROOT
from test_colored_drawing_filter import scene,add
from venue_map_extraction.drawing_context import filter_drawing_context,_read_pair


def wall_scene():
    image,data=scene()
    for a,b in [((600,100),(1100,700)),((40,60),(500,220))]:
        cv2.rectangle(image,a,b,(0,255,255),3)
    cv2.rectangle(image,(598,350),(618,370),(0,255,255),-1)
    add(data,(598,350,20,20),'#ffff00')
    return image,data


class DrawingContextTests(unittest.TestCase):
    def test_wall_mark_removed_survivors_and_input_preserved(self):
        image,data=wall_scene();old=deepcopy(data)
        result=filter_drawing_context(image,data,labels=False)
        self.assertEqual(len(result['booths']),30)
        self.assertEqual(result['booths'],data['booths'][:30]);self.assertEqual(result['hall'],data['hall'])
        self.assertEqual(data,old);self.assertEqual(filter_drawing_context(image,result,labels=False),result)

    def test_independent_solid_stand_and_closed_frame_survive(self):
        for box,frame in [((800,300,20,20),False),((598,350,20,20),True)]:
            image,data=wall_scene();data['booths']=data['booths'][:30]
            x,y,w,h=box;cv2.rectangle(image,(x,y),(x+w,y+h),(0,255,255),-1)
            if frame:cv2.rectangle(image,(x,y),(x+w,y+h),(0,0,0),2)
            add(data,box,'#ffff00')
            self.assertEqual(filter_drawing_context(image,data,labels=False),data)

    def test_confirmed_frame_and_missing_repeated_convention_survive(self):
        image,data=wall_scene();data['diagnostics']['coloredFrameReconciliations']=[dict(finalPredictionIndex=30)]
        self.assertEqual(filter_drawing_context(image,data,labels=False),data)
        data['diagnostics']={};data['booths']=data['booths'][25:]
        self.assertEqual(filter_drawing_context(image,data,labels=False),data)

    def test_scale_and_palette_follow_source(self):
        for scale,hue in [(.8,45),(1.4,90)]:
            image,data=wall_scene();image=cv2.resize(image,None,fx=scale,fy=scale,interpolation=cv2.INTER_NEAREST)
            hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);hsv[:,:,0]=(hsv[:,:,0].astype(int)+hue)%180
            image=cv2.cvtColor(hsv,cv2.COLOR_HSV2BGR)
            for b in data['booths']:
                for key in ['x','y','width','height']:b[key]*=scale
                b['areaUnits']*=scale**2;b['polygons']=[(np.asarray(p)*scale).tolist() for p in b['polygons']]
            self.assertEqual(len(filter_drawing_context(image,data,labels=False)['booths']),30)

    def test_direction_removes_glyphs_only_with_two_confident_exact_reads(self):
        image,data=scene();cv2.putText(image,'Exit',(650,780),0,1,(0,0,255),2)
        add(data,(652,758,16,23),'#ff0000')
        good=dict(text='Exit',confidence=.99,minimum_confidence=.96)
        for reads,removed in [([good,good],True),([good,dict(good,text='Ex1t')],False),([dict(good,text='Exit A1')]*2,False),([dict(good,minimum_confidence=.6)]*2,False)]:
            with patch('venue_map_extraction.drawing_context._runtime',return_value=(object(),{})),patch('venue_map_extraction.drawing_context._read_line',side_effect=reads):
                result=filter_drawing_context(image,data,structural=False)
            self.assertEqual(len(result['booths']),30 if removed else 31)

    def test_missing_ocr_is_safe(self):
        image,data=scene()
        with patch('venue_map_extraction.drawing_context._runtime',return_value=(None,{})):
            self.assertEqual(filter_drawing_context(image,data,structural=False),data)


if __name__=='__main__':unittest.main()
