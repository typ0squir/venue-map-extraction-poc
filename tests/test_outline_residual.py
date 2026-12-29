"""Offset opposing faces and guarded retries for dense source printing."""
import unittest
from copy import deepcopy
from unittest.mock import patch

import cv2
import numpy as np

from test_outlined_booths import scene,empty_data
from test_outline_labels import blurred_codes
from venue_map_extraction.outlined_booths import (
    Outline,_linked_support,_source_label,_printed_interior,find_outlined_booths,append_outlined_booths)
from venue_map_extraction import extractor


class OutlineResidualTests(unittest.TestCase):
    def test_offset_facing_edges_join_an_established_module(self):
        raw=[(40,40,51,51),(90,40,51,51),(140,40,51,51),(60,145,101,101)]
        hsv=np.zeros((400,700,3),np.uint8)
        self.assertNotIn(3,_linked_support(raw,list(range(4)),[0,1,2],hsv))
        self.assertIn(3,_linked_support(raw,list(range(4)),[0,1,2],hsv,facing_edges=True))
        reverse=_linked_support(raw[::-1],list(range(4)),[1,2,3],hsv,facing_edges=True)
        self.assertEqual(set(reverse),{0})

    def test_diagonal_short_overlap_distance_and_missing_anchors_are_rejected(self):
        anchors=[(40,40,51,51),(90,40,51,51),(140,40,51,51)]
        hsv=np.zeros((700,700,3),np.uint8)
        for candidate in [(175,145,101,101),(60,500,101,101),(60,145,126,101)]:
            with self.subTest(candidate=candidate):
                self.assertNotIn(3,_linked_support(anchors+[candidate],list(range(4)),[0,1,2],hsv,facing_edges=True))
        self.assertEqual(_linked_support(anchors+[(60,145,101,101)],list(range(4)),[0,1],hsv,facing_edges=True),{})

    def test_facing_rectangles_still_require_the_same_frame_color(self):
        raw=[(40,40,51,51),(90,40,51,51),(140,40,51,51),(60,145,101,101)]
        hsv=np.zeros((400,700,3),np.uint8);hsv[145:246,60:161]=(80,200,200)
        self.assertNotIn(3,_linked_support(raw,list(range(4)),[0,1,2],hsv,facing_edges=True))

    def test_long_numbered_rows_need_a_bounded_established_module(self):
        raw=[(40,40,51,51),(90,40,51,51),(140,40,51,51),(60,145,451,51)]
        hsv=np.zeros((400,1100,3),np.uint8)
        self.assertNotIn(3,_linked_support(raw,list(range(4)),[0,1,2],hsv))
        self.assertIn(3,_linked_support(raw,list(range(4)),[0,1,2],hsv,facing_edges=True))
        raw[-1]=(60,145,851,51)
        self.assertNotIn(3,_linked_support(raw,list(range(4)),[0,1,2],hsv,facing_edges=True))

    def test_quantile_retries_preserve_the_original_complete_component(self):
        image,_=blurred_codes((177,177,100));core=image[81:149,81:179].copy()
        def detect(im):
            hsv=cv2.cvtColor(im,cv2.COLOR_BGR2HSV)
            ink=((hsv[:,:,2]<255*.94)|(hsv[:,:,1]>30)).astype(np.uint8)
            return _source_label(ink,hsv,255,100,70)
        self.assertTrue(detect(core))
        cv2.line(core,(0,30),(25,30),(220,220,220),2)
        self.assertFalse(detect(core))
        solid=np.full((68,98,3),255,np.uint8);solid[20:40,20:70]=170
        self.assertFalse(detect(solid))

    def test_dense_logo_needs_separate_whole_lettering(self):
        ink=np.zeros((70,100),np.uint8);ink[12:50,8:40]=1
        cv2.putText(ink,'A12',(46,38),0,.6,1,1)
        self.assertTrue(_printed_interior(ink,(0,0,100,70)))
        ink[:,43:]=0
        self.assertFalse(_printed_interior(ink,(0,0,100,70)))
        ink[12:50,:40]=1
        cv2.putText(ink,'A12',(46,38),0,.6,1,1)
        self.assertFalse(_printed_interior(ink,(0,0,100,70)))

    def test_retry_cannot_bootstrap_an_unestablished_layout(self):
        image,_=scene(rows=1,cols=3)
        self.assertEqual(find_outlined_booths(image),[])

    def test_existing_faces_and_opt_out_remain_stable(self):
        image,_=scene()
        for local in [False,True]:
            before=find_outlined_booths(image,local_background=local,residual_details=False)
            after=find_outlined_booths(image,local_background=local)
            self.assertEqual(after[:len(before)],before)

    def test_many_recovered_details_cannot_redefine_the_fallback_pitch(self):
        small,_=scene();image=np.full((500,800,3),255,np.uint8)
        image[:small.shape[0],:small.shape[1]]=small
        before=extractor.extract_map(image);established=find_outlined_booths(image)
        # Inject many differently sized details to isolate scale inference from
        # image detection. They must not outweigh the original 50px booth grid.
        details=[Outline(350+i%5*42,40+i//5*42,37,37,3,detail_recovery=True) for i in range(20)]
        with patch.object(extractor,'find_outlined_booths',return_value=established+details):
            after=extractor.extract_map(image)
        self.assertEqual(after['hall']['unitSizePixels'],before['hall']['unitSizePixels'])
        self.assertEqual(after['booths'][:len(before['booths'])],before['booths'])

    def test_offset_recovery_survives_scale_brightness_and_jpeg(self):
        small,_=scene();source=np.full((500,650,3),255,np.uint8)
        source[:small.shape[0],:small.shape[1]]=small
        cv2.rectangle(source,(65,250),(165,350),(0,0,0),1)
        for offset in [25,50,75]:cv2.putText(source,'A101',(77,250+offset),0,.7,(0,0,0),1,cv2.LINE_AA)
        self.assertFalse(any(r.y>240 for r in find_outlined_booths(source,residual_details=False)))
        for scale in [.8,1,1.5]:
            image=cv2.resize(source,None,fx=scale,fy=scale)
            image=(image.astype(float)*.85).astype(np.uint8)
            image=cv2.imdecode(cv2.imencode('.jpg',image,[cv2.IMWRITE_JPEG_QUALITY,90])[1],1)
            with self.subTest(scale=scale):
                recovered=[r for r in find_outlined_booths(image) if r.y>240*scale]
                self.assertEqual(len(recovered),1)
                self.assertTrue(recovered[0].detail_recovery)

    def test_detail_additions_preserve_ids_after_existing_collision_recovery(self):
        image=np.full((150,220,3),255,np.uint8);image[60,30:70]=(30,130,170)
        old=[Outline(30,30,40,31,4),Outline(30,60,40,40,4)]
        before=append_outlined_booths(empty_data(image),old,image)
        detail=Outline(120,30,40,40,4,detail_recovery=True)
        after=append_outlined_booths(empty_data(image),old+[detail],image)
        self.assertEqual(after['booths'][:len(before['booths'])],before['booths'])
        self.assertEqual(len(after['booths']),3)
        saved=deepcopy(after['booths']);append_outlined_booths(after,old+[detail],image)
        self.assertEqual(after['booths'],saved)


if __name__=='__main__':unittest.main()
