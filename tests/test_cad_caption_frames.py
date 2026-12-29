"""Whole-code recovery, source junctions, boundary and occupancy safeguards."""
from copy import deepcopy
import unittest

import cv2
import numpy as np

from test_cad_frames import scene,code
from test_outlined_booths import empty_data
from test_open_cad_frames import broken_scene
from venue_map_extraction import cad_caption_frames as recovery
from venue_map_extraction import cad_frames as cad
from venue_map_extraction.outlined_booths import Outline,append_outlined_booths
from venue_map_extraction.drawing_clutter import source_boxes


def prepared(image,anchors):
    data=empty_data(image);append_outlined_booths(data,anchors,image)
    return data


class CadCaptionFrameTests(unittest.TestCase):
    def test_solid_leading_digit_locates_a_row_but_does_not_certify_it(self):
        image,anchors=broken_scene();image[211:223,61:90]=255
        code(image,67,213);image[213:218,63:65]=0
        hsv,ink,h,v=cad._source(image);box=(60,210,111,56)
        self.assertIsNone(cad._corner_caption(ink,box))
        self.assertEqual(recovery._caption(ink,ink&~(h|v),hsv,box,5,255),(5.,'whole'))
        data=prepared(image,anchors);recovery.append_caption_frames(data,image,anchors)
        self.assertEqual(len(data['booths']),7)
        bars=np.zeros((30,40),np.uint8)
        for x in [3,7,11,15]:bars[3:8,x:x+2]=1
        self.assertIsNone(recovery._caption_row(bars,5))

    def test_fused_antialiasing_uses_whole_component_contrast(self):
        image,anchors=broken_scene();image[213:218,63:78]=220;code(image,63,213)
        hsv,ink,h,v=cad._source(image);box=(60,210,111,56)
        self.assertIsNone(cad._corner_caption(ink,box))
        self.assertEqual(recovery._caption(ink,ink&~(h|v),hsv,box,5,255),(5.,'whole_contrast'))
        data=prepared(image,anchors);recovery.append_caption_frames(data,image,anchors)
        self.assertEqual(len(data['booths']),7)

    def test_contrast_does_not_make_a_clipped_component_complete(self):
        mask=np.zeros((30,40),np.uint8);mask[3:8,0:19]=1
        hsv=np.full((30,40,3),255,np.uint8);hsv[:,:,1]=0
        # Strong disconnected fragments inside a weak component touching edge.
        hsv[3:8,0:19,2]=220;hsv[3:8,3:6,2]=30;hsv[3:8,9:12,2]=30
        self.assertEqual(recovery._caption(mask,mask,hsv,(0,0,40,30),5,255),(None,None))

    def test_long_company_gap_at_two_resolutions(self):
        for scale in [1,1.5]:
            source,anchors=scene();image=np.full((460,400,3),255,np.uint8);image[:340]=source
            image[200:280,50:180]=255;cv2.rectangle(image,(60,210),(170,370),(0,0,0),1);code(image,63,213)
            image[263:315,59:62]=255;image[263:315,169:172]=255
            if scale!=1:
                image=cv2.resize(image,None,fx=scale,fy=scale,interpolation=cv2.INTER_NEAREST)
                anchors=[Outline(round(r.x*scale),round(r.y*scale),round(r.w*scale),round(r.h*scale),4) for r in anchors]
            data=prepared(image,anchors);recovery.append_caption_frames(data,image,anchors)
            with self.subTest(scale=scale):
                self.assertEqual(len(data['booths']),7)
                self.assertAlmostEqual(source_boxes(data)[-1][3],160*scale,delta=2)

    def test_junction_proposals_preserve_internal_full_partitions(self):
        image,anchors=scene();hsv,ink,h,v=cad._source(image)
        self.assertIn((60,210,111,56),recovery._junction_boxes(ink,h,5))
        cv2.line(image,(115,210),(115,265),(0,0,0),1)
        hsv,ink,h,v=cad._source(image)
        boxes=recovery._junction_boxes(ink,h,5)
        self.assertNotIn((60,210,111,56),boxes)

    def test_dimension_ticks_do_not_split_an_interrupted_wide_booth(self):
        image,anchors=broken_scene()
        cv2.line(image,(115,210),(115,216),(0,0,0),1);cv2.line(image,(115,259),(115,265),(0,0,0),1)
        data=prepared(image,anchors);recovery.append_caption_frames(data,image,anchors)
        self.assertEqual(len(data['booths']),7)
        self.assertAlmostEqual(source_boxes(data)[-1][2],110,delta=1)

    def test_no_code_no_anchors_dark_surface_and_missing_corner_fail(self):
        for variant in ['code','anchors','dark','corner']:
            image,anchors=broken_scene();data=prepared(image,anchors)
            if variant=='code':image[211:223,61:90]=255
            elif variant=='anchors':anchors=[]
            elif variant=='dark':
                patch=image[211:265,61:170];patch[np.all(patch==255,axis=2)]=170
            else:image[208:223,58:73]=255
            recovery.append_caption_frames(data,image,anchors)
            with self.subTest(variant=variant):self.assertEqual(len(data['booths']),6)

    def test_existing_inner_occupancy_and_hall_are_preserved(self):
        image,anchors=broken_scene();data=prepared(image,anchors)
        append_outlined_booths(data,[Outline(90,230,10,10,4)],image);old=deepcopy(data)
        recovery.append_caption_frames(data,image,anchors)
        self.assertEqual(data['booths'],old['booths']);self.assertEqual(data['hall'],old['hall'])

    def test_ids_diagnostics_and_repeated_application(self):
        image,anchors=broken_scene();data=prepared(image,anchors);old=deepcopy(data)
        recovery.append_caption_frames(data,image,anchors)
        self.assertEqual(data['booths'][:6],old['booths']);self.assertEqual(data['hall'],old['hall'])
        self.assertEqual(data['diagnostics']['outlinedBoothAdditions'],old['diagnostics']['outlinedBoothAdditions'])
        once=deepcopy(data['booths']);recovery.append_caption_frames(data,image,anchors)
        self.assertEqual(data['booths'],once)

    def test_observations_do_not_change_proposals(self):
        image,anchors=broken_scene();notes=[]
        self.assertEqual(recovery.find_caption_frames(image,anchors),recovery.find_caption_frames(image,anchors,observations=notes))
        self.assertTrue(any(n['reason']=='accepted' for n in notes))


if __name__=='__main__':unittest.main()
