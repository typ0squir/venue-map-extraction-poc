"""Printed detail faces, fixed prior anchors and source/occupancy safeguards."""
from copy import deepcopy
import unittest

import cv2
import numpy as np

from test_cad_frames import scene,code
from test_outlined_booths import empty_data
from venue_map_extraction import cad_detail_frames as detail
from venue_map_extraction.outlined_booths import Outline,append_outlined_booths
from venue_map_extraction.drawing_clutter import source_boxes


def prepared(image,anchors):
    data=empty_data(image);append_outlined_booths(data,anchors,image);return data


class CadDetailFrameTests(unittest.TestCase):
    def test_numbered_source_frame_at_two_resolutions(self):
        for scale in [1,1.5]:
            image,anchors=scene(scale);data=prepared(image,anchors)
            detail.append_detail_frames(data,image,anchors)
            with self.subTest(scale=scale):
                self.assertEqual(len(data['booths']),7)
                self.assertAlmostEqual(source_boxes(data)[-1][2],110*scale,delta=1)

    def test_frame_connected_code_and_leader_are_kept(self):
        image,anchors=scene();image[200:]=255
        cv2.rectangle(image,(60,210),(80,230),(0,0,0),1)
        code(image,61,212);cv2.line(image,(69,205),(69,221),(0,0,0),1)
        data=prepared(image,anchors);detail.append_detail_frames(data,image,anchors)
        self.assertEqual(len(data['booths']),7)

    def test_whole_source_face_precedes_a_company_fragment(self):
        image,anchors=scene()
        code(image,63,230)
        data=prepared(image,anchors);detail.append_detail_frames(data,image,anchors)
        self.assertEqual(len(data['booths']),7)
        self.assertGreater(source_boxes(data)[-1][3],50)

    def test_blank_bars_gray_and_missing_corner_do_not_certify_a_face(self):
        for variant in ['blank','bars','gray','corner','anchors']:
            image,anchors=scene();data=prepared(image,anchors)
            if variant in ['blank','bars']:
                image[211:223,61:100]=255
                if variant=='bars':
                    for x in [63,67,71,75]:image[213:218,x:x+2]=0
            elif variant=='gray':
                patch=image[211:265,61:170];patch[np.all(patch==255,axis=2)]=170
            elif variant=='corner':image[208:220,58:70]=255
            else:anchors=[]
            detail.append_detail_frames(data,image,anchors)
            with self.subTest(variant=variant):self.assertEqual(len(data['booths']),6)

    def test_crossed_shaft_with_extra_roof_is_rejected(self):
        ink=np.zeros((80,80),np.uint8)
        cv2.rectangle(ink,(20,20),(42,43),1,1)
        cv2.line(ink,(21,24),(41,41),1,1);cv2.line(ink,(21,41),(41,24),1,1)
        self.assertTrue(detail._crossed_frame((20,20,23,24),ink))
        ink[:]=0;cv2.line(ink,(22,25),(28,30),1,1)
        self.assertFalse(detail._crossed_frame((20,20,23,24),ink))

    def test_shallow_face_requires_a_solid_structure(self):
        for core in [False,True]:
            image,anchors=scene();image[200:]=255
            cv2.rectangle(image,(60,210),(100,220),(0,0,0),1);code(image,63,212)
            if core:image[221:261,61:100]=170
            data=prepared(image,anchors);detail.append_detail_frames(data,image,anchors)
            with self.subTest(core=core):self.assertEqual(len(data['booths']),7 if core else 6)

    def test_prior_faces_are_source_checked_and_do_not_establish_the_convention(self):
        source,anchors=scene();image=np.full((650,800,3),255,np.uint8);image[:180,:400]=source[:180]
        old=[]
        for x,y in [(500,400),(500,475),(575,475)]:
            cv2.rectangle(image,(x,y),(x+55,y+55),(0,0,0),1);code(image,x+3,y+3);old.append([x,y,55,55])
        cv2.rectangle(image,(600,400),(655,455),(0,0,0),1);code(image,603,403)
        def target(found):return any(abs(r.x-600)<=1 and abs(r.y-400)<=1 for r in found)
        self.assertFalse(target(detail.find_detail_frames(image,anchors)))
        self.assertTrue(target(detail.find_detail_frames(image,anchors,prior_boxes=old)))
        self.assertEqual(detail.find_detail_frames(image,[],prior_boxes=old),[])
        for x,y,w,h in old:image[y+1:y+h,x+1:x+w]=255
        self.assertFalse(target(detail.find_detail_frames(image,anchors,prior_boxes=old)))

    def test_occupancy_inside_the_face_is_preserved(self):
        image,anchors=scene();data=prepared(image,anchors)
        append_outlined_booths(data,[Outline(100,235,10,10,3)],image);old=deepcopy(data)
        detail.append_detail_frames(data,image,anchors)
        self.assertEqual(data['booths'],old['booths']);self.assertEqual(data['hall'],old['hall'])

    def test_existing_json_and_diagnostics_survive_repeated_application(self):
        image,anchors=scene();data=prepared(image,anchors);old=deepcopy(data)
        detail.append_detail_frames(data,image,anchors)
        self.assertEqual(data['booths'][:6],old['booths']);self.assertEqual(data['hall'],old['hall'])
        self.assertEqual(data['diagnostics']['outlinedBoothAdditions'],old['diagnostics']['outlinedBoothAdditions'])
        self.assertTrue(data['diagnostics']['detailCadFrameAdditions'])
        once=deepcopy(data['booths']);detail.append_detail_frames(data,image,anchors)
        self.assertEqual(data['booths'],once)

    def test_observations_do_not_change_proposals(self):
        image,anchors=scene();notes=[]
        self.assertEqual(detail.find_detail_frames(image,anchors),detail.find_detail_frames(image,anchors,observations=notes))
        self.assertTrue(any(n['reason']=='accepted' for n in notes))


if __name__=='__main__':unittest.main()
