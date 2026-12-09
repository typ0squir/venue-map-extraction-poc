"""Source geometry must distinguish wall details and label spill from stands."""
from copy import deepcopy
import unittest
import cv2
import numpy as np
from support import ROOT
from test_colored_drawing_filter import scene,add
from venue_map_extraction.drawing_edges import filter_drawing_edges


def trim_scene(kind='open',networks=True):
    image,data=scene();color=(190,190,55)
    if networks:
        for a,b in [((600,100),(1100,650)),((40,60),(500,220))]:cv2.rectangle(image,a,b,color,3)
    x,y,w,h=700,740,30,16
    cv2.line(image,(x,y),(x+w,y),color,2);cv2.line(image,(x+w,y),(x+w,y+h),color,2);cv2.line(image,(x,y+h),(x+w,y+h),color,2)
    if kind=='closed':cv2.line(image,(x,y),(x,y+h),color,2)
    if kind=='filled':cv2.rectangle(image,(x,y),(x+w,y+h),color,-1)
    if kind=='label':cv2.putText(image,'A',(x+7,y+12),0,.4,(0,0,0),1)
    add(data,(x,y,w,h),'#37bebe')
    return image,data


def hinge_scene(shift=0):
    image,data=scene();yellow=(0,255,255);orange=(0,128,255)
    cv2.line(image,(741,700),(741,780),yellow,2);cv2.line(image,(741,700),(750,700),yellow,2);cv2.line(image,(750,700),(750,731),yellow,2)
    x,y=750+shift,716
    cv2.ellipse(image,(x,y),(20,20),0,0,90,orange,2);cv2.line(image,(x,y),(x+20,y),orange,2);cv2.line(image,(x,y),(x,y+20),orange,2)
    add(data,(741,704,11,14),'#37bebe')
    return image,data


def cross_scene(kind='cross',network=True):
    image,data=scene();color=(0,0,230)
    if network:
        cv2.line(image,(700,740),(805,740),color,3);cv2.line(image,(730,700),(730,820),color,3)
    cv2.rectangle(image,(785,740),(805,760),color,2)
    if kind=='cross':
        cv2.line(image,(785,740),(805,760),color,2);cv2.line(image,(805,740),(785,760),color,2)
    if kind=='plus':
        cv2.line(image,(795,740),(795,760),color,2);cv2.line(image,(785,750),(805,750),color,2)
    add(data,(780,739,18,18),'#e60000')
    return image,data


def label_scene(parent=True,framed=False,stroke=1):
    image,data=scene()
    cv2.rectangle(image,(363,625),(378,658),(210,255,210),-1)
    cv2.putText(image,'10',(328,648),0,.65,(0,0,0),stroke);cv2.putText(image,'3',(361,648),0,.65,(0,0,0),stroke)
    if not parent:data['booths'].pop()
    if framed:cv2.rectangle(image,(363,647),(374,654),(0,0,0),1)
    add(data,(363,647,11,7),'#d2ffd2')
    return image,data


class DrawingEdgeTests(unittest.TestCase):
    def test_open_trim_requires_repeated_wall_networks(self):
        for networks in [True,False]:
            image,data=trim_scene(networks=networks)
            self.assertEqual(len(filter_drawing_edges(image,data,overhang=False)['booths']),30 if networks else 31)

    def test_closed_filled_and_numbered_stands_survive(self):
        for kind in ['closed','filled','label']:
            image,data=trim_scene(kind)
            self.assertEqual(filter_drawing_edges(image,data,overhang=False),data,kind)

    def test_wall_fragment_must_contain_actual_door_hinge(self):
        for shift in [0,25]:
            image,data=hinge_scene(shift)
            self.assertEqual(len(filter_drawing_edges(image,data,overhang=False)['booths']),30 if shift==0 else 31)

    def test_crossed_terminal_requires_both_axes_of_structural_ink(self):
        for network in [True,False]:
            image,data=cross_scene(network=network)
            self.assertEqual(len(filter_drawing_edges(image,data,overhang=False)['booths']),30 if network else 31)

    def test_square_and_plus_are_not_crossed_terminals(self):
        for kind in ['square','plus']:
            image,data=cross_scene(kind)
            self.assertEqual(filter_drawing_edges(image,data,overhang=False),data,kind)

    def test_protected_and_dark_framed_candidates_survive(self):
        for factory in [trim_scene,hinge_scene,cross_scene]:
            image,data=factory();data['diagnostics']['coloredFrameReconciliations']=[dict(finalPredictionIndex=30)]
            self.assertEqual(filter_drawing_edges(image,data,overhang=False),data)
            data['diagnostics']={};b=data['booths'][-1];x,y,w,h=(round(b[k]) for k in ['x','y','width','height']);cv2.rectangle(image,(x,y),(x+w,y+h),(0,0,0),2)
            self.assertEqual(filter_drawing_edges(image,data,overhang=False),data)

    def test_label_spill_requires_same_row_parent_and_is_not_a_small_stand(self):
        for parent,framed in [(True,False),(False,False),(True,True)]:
            image,data=label_scene(parent,framed)
            result=filter_drawing_edges(image,data,structural=False)
            self.assertEqual(len(result['booths']),len(data['booths'])-(parent and not framed))

    def test_under_sampled_thin_glyph_is_preserved(self):
        image,data=label_scene(stroke=1);scale=.8
        image=cv2.resize(image,None,fx=scale,fy=scale,interpolation=cv2.INTER_NEAREST)
        for b in data['booths']:
            for key in ['x','y','width','height']:b[key]*=scale
            b['areaUnits']*=scale**2;b['polygons']=[(np.asarray(p)*scale).tolist() for p in b['polygons']]
        # Resampling removes the upper strokes of the final glyph. Without a
        # complete aligned label row, its neighboring fill must stay untouched.
        self.assertEqual(filter_drawing_edges(image,data,structural=False),data)

    def test_no_confirmed_booth_convention_means_no_deletion(self):
        image,data=trim_scene();data['booths']=data['booths'][25:]
        self.assertEqual(filter_drawing_edges(image,data,overhang=False),data)

    def test_survivors_ids_indices_input_and_reapplication(self):
        image,data=trim_scene();data['diagnostics']['outlinedBoothAdditions']=[dict(finalPredictionIndex=9),dict(finalPredictionIndex=30)];before=deepcopy(data)
        result=filter_drawing_edges(image,data,overhang=False)
        self.assertEqual(result['booths'],data['booths'][:30]);self.assertEqual(result['hall'],data['hall']);self.assertEqual(data,before)
        self.assertEqual(result['diagnostics']['outlinedBoothsRetained'],1)
        self.assertEqual(filter_drawing_edges(image,result,overhang=False),result)

    def test_shape_rules_follow_scale_palette_and_translation(self):
        for factory in [trim_scene,hinge_scene,cross_scene]:
            for scale,shift in [(.8,45),(1.4,90)]:
                image,data=factory();image=cv2.resize(image,None,fx=scale,fy=scale,interpolation=cv2.INTER_NEAREST)
                hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);hsv[:,:,0]=(hsv[:,:,0].astype(int)+shift)%180;image=cv2.cvtColor(hsv,cv2.COLOR_HSV2BGR)
                image=cv2.copyMakeBorder(image,17,0,23,0,cv2.BORDER_CONSTANT,value=(255,255,255))
                for b in data['booths']:
                    for key in ['x','y','width','height']:b[key]*=scale
                    b['x']+=23;b['y']+=17;b['areaUnits']*=scale**2;b['polygons']=[(np.asarray(p)*scale).tolist() for p in b['polygons']]
                self.assertEqual(len(filter_drawing_edges(image,data,overhang=False)['booths']),30,(factory.__name__,scale))


if __name__=='__main__':unittest.main()
