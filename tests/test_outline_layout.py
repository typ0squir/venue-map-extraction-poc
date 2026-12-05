"""Mixed modular components and occupied source-edge recovery."""
from copy import deepcopy
import unittest

import cv2
import numpy as np

from support import evaluate
from test_outlined_booths import scene,empty_data
from venue_map_extraction.outlined_booths import (
    Outline,find_outlined_booths,append_outlined_booths,_linked_support,_unoccupied_frame_interior)


def linked_scene(blank=False,diagonal=False,color=(0,0,0),width=100):
    original,_=scene()
    image=np.full((800,1000,3),255,np.uint8)
    image[:original.shape[0],:original.shape[1]]=original
    for x,y,w,h in [(40,240,100,100),(40,390,150,100),(40,540,width,150)]:
        cv2.rectangle(image,(x,y),(x+w,y+h),color if y==540 else (0,0,0),1)
        if not blank or y!=540:
            for offset in [25,45,65]:cv2.putText(image,'A101',(x+8,y+offset),0,.6,(0,0,0),1,cv2.LINE_AA)
        if diagonal and y==540:cv2.line(image,(x,y),(x+w,y+h),(0,0,0),2)
    return image


class OutlineLayoutTests(unittest.TestCase):
    def test_mixed_chain_reaches_existing_anchors_without_same_size_neighbors(self):
        image=linked_scene()
        old=find_outlined_booths(image,linked_sizes=False)
        found=find_outlined_booths(image)
        self.assertEqual(found[:len(old)],old)
        self.assertFalse(any(r.y>530 for r in old))
        self.assertTrue(any(r.y>530 and r.linked_layout for r in found))

    def test_missing_labels_and_diagonal_partitions_do_not_extend_the_chain(self):
        for image in [linked_scene(blank=True),linked_scene(diagonal=True)]:
            self.assertFalse(any(r.y>530 for r in find_outlined_booths(image)))

    def test_linked_layout_survives_resizing_brightness_and_jpeg(self):
        source=linked_scene()
        for scale in [.8,1.5]:
            image=cv2.resize(source,None,fx=scale,fy=scale)
            image=(image.astype(float)*.85).astype(np.uint8)
            image=cv2.imdecode(cv2.imencode('.jpg',image,[cv2.IMWRITE_JPEG_QUALITY,90])[1],1)
            with self.subTest(scale=scale):
                self.assertTrue(any(r.y>530*scale and r.linked_layout for r in find_outlined_booths(image)))

    def test_nonmodular_sizes_and_different_frame_colors_do_not_extend_the_chain(self):
        for image in [linked_scene(width=125),linked_scene(color=(0,0,220))]:
            self.assertFalse(any(r.y>530 for r in find_outlined_booths(image)))

    def test_component_without_three_existing_anchors_is_not_self_supporting(self):
        raw=[(40,40,51,51),(90,40,51,51),(40,140,101,101),(40,290,151,101)]
        hsv=np.zeros((500,500,3),np.uint8)
        self.assertEqual(_linked_support(raw,list(range(4)),[0,1],hsv),{})

    def test_disconnected_modular_faces_do_not_borrow_distant_anchors(self):
        raw=[(40,40,51,51),(90,40,51,51),(140,40,51,51),(40,700,101,101)]
        hsv=np.zeros((900,500,3),np.uint8)
        self.assertNotIn(3,_linked_support(raw,list(range(4)),[0,1,2],hsv))

    def test_component_membership_is_independent_of_candidate_order(self):
        raw=[(40,40,51,51),(90,40,51,51),(140,40,51,51),(40,140,101,101),(40,290,151,101)]
        hsv=np.zeros((500,500,3),np.uint8)
        a=_linked_support(raw,list(range(5)),[0,1,2],hsv)
        b=_linked_support(raw[::-1],list(range(5)),[2,3,4],hsv)
        self.assertEqual({raw[i] for i in a},{raw[::-1][i] for i in b})
        self.assertTrue(a)

    def test_occupied_source_edge_is_trimmed_from_new_face_on_each_side(self):
        r=Outline(30,30,40,40,4)
        for side in ['top','bottom','left','right']:
            image=np.full((100,100,3),255,np.uint8);coverage=np.zeros((100,100),np.uint8)
            band={'top':(slice(30,31),slice(30,70)),'bottom':(slice(69,70),slice(30,70)),
                'left':(slice(30,70),slice(30,31)),'right':(slice(30,70),slice(69,70))}[side]
            image[band]=(30,130,170);coverage[band]=255
            clipped=_unoccupied_frame_interior(r,coverage,image)
            with self.subTest(side=side):
                self.assertIsNotNone(clipped)
                self.assertEqual(clipped.w*clipped.h,39*40)
                self.assertFalse(coverage[clipped.y:clipped.y+clipped.h,clipped.x:clipped.x+clipped.w].any())

    def test_occupied_interior_or_excessive_border_is_not_carved_away(self):
        r=Outline(30,30,40,40,4);image=np.zeros((100,100,3),np.uint8)
        for band in [(slice(45,48),slice(45,48)),(slice(30,35),slice(30,70))]:
            coverage=np.zeros((100,100),np.uint8);coverage[band]=255
            self.assertIsNone(_unoccupied_frame_interior(r,coverage,image))

    def test_boundary_occupancy_without_an_actual_source_stroke_is_rejected(self):
        r=Outline(30,30,40,40,4);image=np.full((100,100,3),255,np.uint8)
        coverage=np.zeros((100,100),np.uint8);coverage[30,30:70]=255
        self.assertIsNone(_unoccupied_frame_interior(r,coverage,image))

    def test_edge_retry_preserves_existing_geometry_and_has_no_overlap(self):
        image=np.full((120,120,3),255,np.uint8);image[60,30:70]=(30,130,170)
        old=Outline(30,30,40,31,4);new=Outline(30,60,40,40,4)
        before=append_outlined_booths(empty_data(image),[old],image,edge_collisions=False)
        unchanged=deepcopy(before['booths'])
        disabled=append_outlined_booths(deepcopy(before),[new],image,edge_collisions=False)
        self.assertEqual(disabled['booths'],unchanged)
        result=append_outlined_booths(before,[new],image)
        self.assertEqual(result['booths'][:1],unchanged)
        self.assertEqual(len(result['booths']),2)
        truth=[]
        for x,y,w,h in [(30,30,40,31),(30,61,40,39)]:
            mask=np.zeros(image.shape[:2],np.uint8);mask[y:y+h,x:x+w]=255;truth.append(mask)
        self.assertEqual(evaluate(result,truth)['overlapPixels'],0)
        saved=deepcopy(result['booths']);append_outlined_booths(result,[old,new],image)
        self.assertEqual(result['booths'],saved)


if __name__=='__main__':unittest.main()
