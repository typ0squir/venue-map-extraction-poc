"""Source-frame contraction and isolated rounded-stand recovery safeguards."""
from copy import deepcopy
import unittest

import cv2
import numpy as np
from PIL import Image,ImageDraw

from test_outlined_booths import empty_data
from venue_map_extraction.outlined_booths import Outline,append_outlined_booths
from venue_map_extraction.frame_reconciliation import reconcile_pale_frames,find_rounded_frames,append_rounded_frames,_embedded_support


def pale_scene():
    image=np.full((240,260,3),(230,215,200),np.uint8)
    cv2.rectangle(image,(100,100),(138,138),(30,110,220),1)
    cv2.putText(image,'A10',(105,124),0,.35,(30,110,220),1)
    data=empty_data(image,unit=17.3);unit=17.3;w=39.5/unit
    data['booths']=[dict(id='kept-id',name='kept-name',description='',x=99.25/unit,y=99.25/unit,width=w,height=w,
        areaUnits=w*w,polygons=[[[0,0],[w,0],[w,w],[0,w]]],color='#c8d7e6')]
    return image,data,[Outline(101,101,37,37,4,local_background=True)]


def rounded_scene(scale=1,labels=True,rounded=True):
    image=Image.new('RGB',(500,400),'white');draw=ImageDraw.Draw(image)
    box=(150,200,350,280)
    if rounded:draw.rounded_rectangle(box,radius=10,outline=(220,110,30),width=2)
    else:draw.rectangle(box,outline=(220,110,30),width=2)
    source=np.array(image)[:,:,::-1].copy()
    if labels:
        cv2.putText(source,'BRAND SHOW',(161,225),0,.7,(30,110,220),1,cv2.LINE_AA)
        cv2.putText(source,'AB CO CD',(205,246),0,.4,(0,0,0),1,cv2.LINE_AA)
        cv2.putText(source,'Z1001',(226,269),0,.45,(30,110,220),1,cv2.LINE_AA)
    anchors=[Outline(x,y,40,40,4) for x,y in [(150,140),(190,140),(350,200),(350,240)]]
    for r in anchors:cv2.rectangle(source,(r.x,r.y),(r.x+r.w,r.y+r.h),(80,150,100),1)
    if scale!=1:
        source=cv2.resize(source,None,fx=scale,fy=scale)
        anchors=[Outline(round(r.x*scale),round(r.y*scale),round(r.w*scale),round(r.h*scale),4) for r in anchors]
    return source,anchors


class FrameReconciliationTests(unittest.TestCase):
    def test_pale_background_contracts_to_closed_vivid_frame(self):
        image,data,frames=pale_scene();hall=deepcopy(data['hall'])
        result=reconcile_pale_frames(data,image,frames)
        self.assertEqual(len(result['diagnostics']['paleFrameReconciliations']),1)
        self.assertEqual(result['booths'][0]['id'],'kept-id');self.assertEqual(result['booths'][0]['name'],'kept-name')
        self.assertEqual(result['hall'],hall);self.assertAlmostEqual(result['booths'][0]['width']*17.3,37,places=4)

    def test_open_or_weak_source_stroke_does_not_shrink(self):
        for weak in [False,True]:
            image,data,frames=pale_scene();before=deepcopy(data['booths'])
            image[100,100:139]=(220,210,200) if weak else (230,215,200)
            self.assertEqual(reconcile_pale_frames(data,image,frames)['booths'],before)

    def test_internal_void_and_nonlocal_outline_remain_untouched(self):
        image,data,frames=pale_scene();data['booths'][0]['areaUnits']*=.7;before=deepcopy(data['booths'])
        self.assertEqual(reconcile_pale_frames(data,image,frames)['booths'],before)
        image,data,_=pale_scene();before=deepcopy(data['booths'])
        self.assertEqual(reconcile_pale_frames(data,image,[Outline(101,101,37,37,4)])['booths'],before)

    def test_expansion_and_excessive_contraction_are_refused(self):
        for frame in [Outline(98,98,40,40,4,local_background=True),Outline(104,104,30,30,4,local_background=True)]:
            image,data,_=pale_scene();before=deepcopy(data['booths'])
            self.assertEqual(reconcile_pale_frames(data,image,[frame])['booths'],before)

    def test_even_a_tiny_explicit_courtyard_is_preserved(self):
        image,data,frames=pale_scene();booth=data['booths'][0]
        booth['polygons'].append([[1,1],[1.05,1],[1.05,1.05],[1,1.05]])
        booth['areaUnits']-=.0025;before=deepcopy(data['booths'])
        self.assertEqual(reconcile_pale_frames(data,image,frames)['booths'],before)

    def test_reconciliation_is_idempotent(self):
        image,data,frames=pale_scene();reconcile_pale_frames(data,image,frames);once=deepcopy(data['booths'])
        reconcile_pale_frames(data,image,frames);self.assertEqual(data['booths'],once)

    def test_same_hue_dark_outline_does_not_contract_colored_booth(self):
        image,data,frames=pale_scene();before=deepcopy(data['booths'])
        # Preserve a dark, strongly saturated blue border on a pale blue fill.
        cv2.rectangle(image,(100,100),(138,138),(80,40,0),1)
        self.assertEqual(reconcile_pale_frames(data,image,frames)['booths'],before)

    def test_rich_rounded_stand_with_different_ink_uses_nearby_module(self):
        for scale in [1,1.5]:
            image,anchors=rounded_scene(scale=scale)
            with self.subTest(scale=scale):self.assertEqual(len(find_rounded_frames(image,anchors)),1)

    def test_blank_and_rectangular_panels_are_not_special_stands(self):
        for labels,rounded in [(False,True),(True,False)]:
            image,anchors=rounded_scene(labels=labels,rounded=rounded)
            self.assertEqual(find_rounded_frames(image,anchors),[])

    def test_missing_footer_and_clipped_caption_are_rejected(self):
        image,anchors=rounded_scene();image[253:274,165:335]=255
        self.assertEqual(find_rounded_frames(image,anchors),[])
        image,anchors=rounded_scene();image[201:228,151:180]=(30,110,220)
        self.assertEqual(find_rounded_frames(image,anchors),[])

    def test_one_sided_or_remote_neighbors_do_not_authorize_recovery(self):
        _,anchors=rounded_scene()
        self.assertEqual(_embedded_support((151,201,199,79),anchors[:2]),0)
        remote=[Outline(r.x+1000,r.y,40,40,4) for r in anchors]
        self.assertEqual(_embedded_support((151,201,199,79),remote),0)

    def test_existing_occupancy_and_prior_ids_are_preserved(self):
        image,anchors=rounded_scene();data=empty_data(image)
        append_outlined_booths(data,[Outline(240,235,15,15,3)],image);before=deepcopy(data['booths'])
        append_rounded_frames(data,image,anchors);self.assertEqual(data['booths'],before)

    def test_rounded_polygon_is_not_its_bounding_box_and_is_idempotent(self):
        image,anchors=rounded_scene();data=empty_data(image);append_rounded_frames(data,image,anchors)
        self.assertEqual(len(data['booths']),1);booth=data['booths'][0]
        self.assertGreater(len(booth['polygons'][0]),4);self.assertLess(booth['areaUnits'],booth['width']*booth['height'])
        before=deepcopy(data['booths']);append_rounded_frames(data,image,anchors);self.assertEqual(data['booths'],before)


if __name__=='__main__':unittest.main()
