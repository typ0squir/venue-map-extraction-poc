"""Drawing context must distinguish repeated labels and walls from real stands."""
from copy import deepcopy
import unittest
import cv2
import numpy as np
from support import ROOT
from venue_map_extraction.colored_drawing_filter import filter_colored_drawing


def scene():
    image=np.full((900,1200,3),255,np.uint8)
    data=dict(hall=dict(unitSizePixels=1,originPixels=[0,0],cols=1200,rows=900),booths=[],diagnostics={})
    for row in range(5):
        for col in range(6):
            x=20+col*60;y=300+row*80
            cv2.rectangle(image,(x,y),(x+40,y+40),(210,255,210),-1)
            cv2.rectangle(image,(x,y),(x+40,y+40),(0,0,0),2)
            add(data,(x,y,40,40),'#d2ffd2')
    return image,data


def add(data,box,color):
    x,y,w,h=box;i=len(data['booths']);data['booths'].append(dict(id=f'unit_{i}',name='keep',color=color,
        x=x,y=y,width=w,height=h,areaUnits=w*h,polygons=[[[0,0],[w,0],[w,h],[0,h]]]))
    return i


def panels(image,data,text='C',frame=False,count=3):
    for x in [70,190,310][:count]:
        y=345;cv2.rectangle(image,(x,y),(x+44,y+32),(0,0,0) if frame else (0,0,255),-1)
        cv2.rectangle(image,(x+3,y+3),(x+41,y+29),(0,255,0),-1)
        cv2.putText(image,text,(x+8,y+25),0,.8 if len(text)==1 else .6,(0,0,255),2)
        add(data,(x+3,y+3,38,26),'#00ff00')


def columns(image,data,label=False):
    cv2.rectangle(image,(700,100),(1000,860),(0,255,255),3)
    cv2.line(image,(816,100),(816,860),(0,255,255),4)
    for j in range(6):
        y=300+j*70;cv2.rectangle(image,(820,y),(842,y+22),(0,0,255),-1)
        cv2.rectangle(image,(823,y+3),(839,y+19),(0,0,0),-1)
        if label:cv2.putText(image,'A',(826,y+16),0,.4,(255,255,255),1)
        add(data,(820,y,22,22),'#ff0000')


class ColoredDrawingTests(unittest.TestCase):
    def test_repeated_caption_panels_removed_with_metadata_preserved(self):
        image,data=scene();panels(image,data);before=deepcopy(data)
        result=filter_colored_drawing(image,data)
        self.assertEqual(len(result['booths']),30)
        self.assertEqual(result['booths'],before['booths'][:30]);self.assertEqual(result['hall'],before['hall'])
        self.assertEqual(data,before);self.assertEqual(filter_colored_drawing(image,result),result)

    def test_unique_caption_is_not_a_repeated_zone(self):
        image,data=scene();panels(image,data,count=1)
        self.assertEqual(filter_colored_drawing(image,data),data)

    def test_numbered_caption_and_physical_frame_survive(self):
        for text,frame in [('C1',False),('C',True)]:
            image,data=scene();panels(image,data,text=text,frame=frame)
            self.assertEqual(filter_colored_drawing(image,data),data)

    def test_pale_spill_is_removed_but_closed_narrow_booth_survives(self):
        for framed in [False,True]:
            image,data=scene();cv2.rectangle(image,(63,300),(76,340),(210,255,210),-1)
            if framed:cv2.rectangle(image,(63,300),(76,340),(0,0,0),2)
            add(data,(63,300,13,40),'#d2ffd2')
            self.assertEqual(len(filter_colored_drawing(image,data)['booths']),31 if framed else 30)

    def test_columns_need_colored_wall_context(self):
        for wall in [False,True]:
            image,data=scene();columns(image,data)
            if not wall:
                hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);image[(hsv[:,:,0]==30)&(hsv[:,:,1]>200)]=255
            self.assertEqual(len(filter_colored_drawing(image,data)['booths']),30 if wall else 36)

    def test_printed_dark_stands_and_source_confirmed_units_survive(self):
        image,data=scene();columns(image,data,label=True)
        self.assertEqual(filter_colored_drawing(image,data),data)
        image,data=scene();columns(image,data)
        data['diagnostics']['coloredFrameReconciliations']=[dict(finalPredictionIndex=i) for i in range(30,36)]
        self.assertEqual(filter_colored_drawing(image,data),data)

    def test_header_requires_two_text_rows_and_whitespace(self):
        for rows in [1,2]:
            image,data=scene();cv2.putText(image,'DENTAL FLOORPLAN TITLE',(80,85),0,1.8,(120,50,20),3)
            if rows==2:cv2.putText(image,'AN EXHIBITION AT THE CONVENTION CENTER',(80,165),0,1.4,(0,0,0),2)
            add(data,(84,46,32,40),'#143278')
            self.assertEqual(len(filter_colored_drawing(image,data)['booths']),30 if rows==2 else 31)

    def test_no_grid_convention_no_rejection(self):
        image,data=scene();panels(image,data);data['booths']=data['booths'][25:]
        self.assertEqual(filter_colored_drawing(image,data),data)

    def test_repeated_panels_follow_source_scale_and_palette(self):
        for factor,shift in [(.8,30),(1.4,60)]:
            image,data=scene();panels(image,data)
            image=cv2.resize(image,None,fx=factor,fy=factor,interpolation=cv2.INTER_NEAREST)
            hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);hsv[:,:,0]=(hsv[:,:,0].astype(int)+shift)%180
            image=cv2.cvtColor(hsv,cv2.COLOR_HSV2BGR)
            for b in data['booths']:
                for key in ['x','y','width','height']:b[key]*=factor
                b['areaUnits']*=factor**2;b['polygons']=[(np.asarray(p)*factor).tolist() for p in b['polygons']]
            self.assertEqual(len(filter_colored_drawing(image,data)['booths']),30)


if __name__=='__main__':unittest.main()
