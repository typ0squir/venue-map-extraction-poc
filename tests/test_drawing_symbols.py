"""Dark columns, hatch and glyph fragments require source context."""
from copy import deepcopy
import unittest
import cv2
import numpy as np
from support import ROOT
from test_colored_drawing_filter import scene,add
from test_drawing_context import wall_scene
from venue_map_extraction.drawing_context import _rimmed_column
from venue_map_extraction.drawing_symbols import filter_drawing_symbols


def column_scene(label=False):
    image,data=wall_scene();data['booths']=data['booths'][:30]
    cv2.rectangle(image,(608,350),(628,370),(0,0,255),-1)
    cv2.rectangle(image,(611,353),(625,367),(3,3,7),-1)
    if label:cv2.putText(image,'A',(613,365),0,.35,(255,255,255),1)
    add(data,(608,350,20,20),'#ff0000')
    return image,data


def glyph_scene(peers=True):
    image,data=scene();cv2.rectangle(image,(600,730),(850,820),(210,255,210),-1)
    cv2.putText(image,'116' if peers else '  6',(630,785),0,1,(0,0,0),1)
    # The open upper part of the last digit, not its black stroke or lower loop.
    add(data,(679,766,6,6),'#d2ffd2')
    return image,data


class DrawingSymbolTests(unittest.TestCase):
    def test_chromatic_near_black_column_needs_wall_context(self):
        image,data=column_scene();old=deepcopy(data)
        result=filter_drawing_symbols(image,data,letters=False)
        self.assertEqual(len(result['booths']),30);self.assertEqual(result['booths'],data['booths'][:30])
        self.assertEqual(result['hall'],data['hall']);self.assertEqual(data,old)
        self.assertEqual(filter_drawing_symbols(image,result,letters=False),result)
        hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);image[(hsv[:,:,0]==30)&(hsv[:,:,1]>180)]=255
        self.assertEqual(filter_drawing_symbols(image,data,letters=False),data)

    def test_printed_black_stand_and_confirmed_booth_are_protected(self):
        image,data=column_scene(label=True)
        self.assertEqual(filter_drawing_symbols(image,data,letters=False),data)
        image,data=column_scene();data['diagnostics']['coloredFrameReconciliations']=[dict(finalPredictionIndex=30)]
        self.assertEqual(filter_drawing_symbols(image,data,letters=False),data)

    def test_fine_hatch_is_not_a_large_printed_label(self):
        image=np.full((100,100,3),255,np.uint8)
        cv2.rectangle(image,(20,20),(60,60),(0,0,255),-1)
        cv2.rectangle(image,(27,27),(53,53),(175,175,175),-1)
        for y in range(31,51,5):
            for x in range(31,51,5):image[y,x]=70
        hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV)
        self.assertTrue(_rimmed_column(hsv,(20,20,40,40),80))
        cv2.putText(image,'A',(30,49),0,.65,(0,0,0),2)
        self.assertFalse(_rimmed_column(cv2.cvtColor(image,cv2.COLOR_BGR2HSV),(20,20,40,40),80))

    def test_glyph_fragment_requires_aligned_neighbors(self):
        for peers in [False,True]:
            image,data=glyph_scene(peers)
            result=filter_drawing_symbols(image,data,columns=False)
            self.assertEqual(len(result['booths']),30 if peers else 31)

    def test_closed_small_stand_is_not_a_glyph_fragment(self):
        image,data=glyph_scene();cv2.rectangle(image,(679,766),(685,772),(0,0,0),1)
        self.assertEqual(filter_drawing_symbols(image,data,columns=False),data)

    def test_scale_and_palette_preserve_column_decision(self):
        for scale,shift in [(.8,45),(1.4,90)]:
            image,data=column_scene();image=cv2.resize(image,None,fx=scale,fy=scale,interpolation=cv2.INTER_NEAREST)
            hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);hsv[:,:,0]=(hsv[:,:,0].astype(int)+shift)%180
            image=cv2.cvtColor(hsv,cv2.COLOR_HSV2BGR)
            for b in data['booths']:
                for key in ['x','y','width','height']:b[key]*=scale
                b['areaUnits']*=scale**2;b['polygons']=[(np.asarray(p)*scale).tolist() for p in b['polygons']]
            self.assertEqual(len(filter_drawing_symbols(image,data,letters=False)['booths']),30)


if __name__=='__main__':unittest.main()
