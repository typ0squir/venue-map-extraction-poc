"""Architectural source shapes and complete capacity labels protect actual stands."""
from copy import deepcopy
from unittest.mock import patch
import unittest
import cv2
import numpy as np
from support import ROOT
from test_colored_drawing_filter import scene,add
from test_drawing_context import wall_scene
from venue_map_extraction.drawing_facilities import filter_drawing_facilities,_capacity_read,_circled_diamond


def door(image,x,y,r=18):
    color=(0,128,255)
    cv2.ellipse(image,(x+r,y+r),(r,r),0,180,270,color,2)
    cv2.line(image,(x,y+r),(x+r,y+r),color,2)
    cv2.line(image,(x+r,y),(x+r,y+r),color,2)


def pocket_scene(solid=False):
    image,data=wall_scene();data['booths']=data['booths'][:30]
    cv2.rectangle(image,(600,350),(660,376),(0,255,255),-1 if solid else 3)
    door(image,580,350);door(image,662,350)
    add(data,(600,350,60,26),'#ffff00')
    cv2.rectangle(image,(625,359),(633,367),(0,255,255),-1)
    add(data,(625,359,8,8),'#ffff00')
    return image,data


def diamond_scene(diamond=True,filled=False):
    image,data=scene();color=(0,0,255)
    cv2.circle(image,(800,780),16,color,-1 if filled else 2)
    if diamond:cv2.polylines(image,[np.array([[800,764],[816,780],[800,796],[784,780]])],True,color,2)
    add(data,(784,764,32,32),'#ff0000')
    return image,data


class DrawingFacilityTests(unittest.TestCase):
    def test_hollow_pocket_and_inner_island_preserve_metadata(self):
        image,data=pocket_scene()
        data['diagnostics']['outlinedBoothAdditions']=[dict(finalPredictionIndex=10),dict(finalPredictionIndex=31)]
        old=deepcopy(data);result=filter_drawing_facilities(image,data,labels=False)
        self.assertEqual(result['booths'],data['booths'][:30]);self.assertEqual(result['hall'],data['hall']);self.assertEqual(data,old)
        self.assertEqual(result['diagnostics']['outlinedBoothsRetained'],1)
        self.assertEqual(filter_drawing_facilities(image,result,labels=False),result)

    def test_solid_framed_and_identified_stands_survive(self):
        for kind in ['solid','frame','label','protected']:
            image,data=pocket_scene(kind=='solid')
            if kind=='frame':cv2.rectangle(image,(600,350),(660,376),(0,0,0),2)
            if kind=='label':cv2.putText(image,'A1',(610,371),0,.6,(0,0,0),1)
            if kind=='protected':data['diagnostics']['coloredFrameReconciliations']=[dict(finalPredictionIndex=30)]
            self.assertEqual(filter_drawing_facilities(image,data,labels=False),data,kind)

    def test_door_and_wall_context_are_both_required(self):
        for remove in ['none','doors','walls']:
            image,data=pocket_scene();hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV)
            if remove=='doors':image[(hsv[:,:,0]==15)&(hsv[:,:,1]>180)]=255
            if remove=='walls':image[:300]=255;image[400:]=255
            result=filter_drawing_facilities(image,data,labels=False)
            self.assertEqual(len(result['booths']),30 if remove=='none' else 32)

    def test_door_arc_needs_wall_and_radial_leaves(self):
        image,data=wall_scene();data['booths']=data['booths'][:30];door(image,602,410,16);add(data,(602,410,17,17),'#ff8000')
        self.assertEqual(len(filter_drawing_facilities(image,data,labels=False)['booths']),30)
        cv2.line(image,(602,426),(618,426),(255,255,255),3)
        self.assertEqual(filter_drawing_facilities(image,data,labels=False),data)

    def test_scale_palette_and_translation_do_not_name_the_map(self):
        for scale,shift in [(.8,45),(1.4,90)]:
            image,data=pocket_scene();image=cv2.resize(image,None,fx=scale,fy=scale,interpolation=cv2.INTER_NEAREST)
            hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);hsv[:,:,0]=(hsv[:,:,0].astype(int)+shift)%180;image=cv2.cvtColor(hsv,cv2.COLOR_HSV2BGR)
            for b in data['booths']:
                for key in ['x','y','width','height']:b[key]*=scale
                b['areaUnits']*=scale**2;b['polygons']=[(np.asarray(p)*scale).tolist() for p in b['polygons']]
            image=cv2.copyMakeBorder(image,17,0,23,0,cv2.BORDER_CONSTANT,value=(255,255,255))
            for b in data['booths']:b['x']+=23;b['y']+=17
            self.assertEqual(len(filter_drawing_facilities(image,data,labels=False)['booths']),30)

    def test_circle_needs_diamond_and_blank_center(self):
        for diamond,filled in [(True,False),(False,False),(True,True)]:
            image,data=diamond_scene(diamond,filled)
            result=filter_drawing_facilities(image,data,labels=False)
            self.assertEqual(len(result['booths']),30 if diamond and not filled else 31)

    def test_symbol_without_confirmed_drawing_convention_survives(self):
        image,data=diamond_scene();data['booths']=data['booths'][25:]
        self.assertEqual(filter_drawing_facilities(image,data,labels=False),data)

    def test_capacity_needs_complete_agreeing_high_confidence_reads(self):
        good=dict(text='320 pax',confidence=.99,minimum_confidence=.96)
        for reads,expected in [([good,good],True),([good,dict(good,text='320 px')],False),([dict(good,text='pax')]*2,False),([dict(good,text='320 pax A1')]*2,False),([dict(good,minimum_confidence=.7)]*2,False),([dict(good,confidence=.93)]*2,False)]:
            with patch('venue_map_extraction.drawing_facilities._read_line',side_effect=reads):
                self.assertEqual(bool(_capacity_read(object(),np.ones((20,80),np.uint8))),expected)

    def test_capacity_glyph_only_and_missing_model_safe(self):
        image,data=scene();cv2.putText(image,'320 pax',(650,780),0,.8,(255,220,180),2);add(data,(650,762,15,20),'#b4dcff')
        good=dict(text='320 pax',confidence=.99,minimum_confidence=.96)
        with patch('venue_map_extraction.drawing_facilities._runtime',return_value=(object(),{})),patch('venue_map_extraction.drawing_facilities._read_line',return_value=good):
            result=filter_drawing_facilities(image,data,architecture=False)
            self.assertEqual(len(result['booths']),30)
            cv2.rectangle(image,(650,762),(665,782),(0,0,0),1)
            self.assertEqual(filter_drawing_facilities(image,data,architecture=False),data)
        with patch('venue_map_extraction.drawing_facilities._runtime',return_value=(None,{})):
            self.assertEqual(filter_drawing_facilities(image,data,architecture=False),data)


if __name__=='__main__':unittest.main()
