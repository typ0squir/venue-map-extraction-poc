"""Source-stroke, tick-mark and occupancy checks for interrupted CAD faces."""
from copy import deepcopy
import unittest

import cv2
import numpy as np

from test_cad_frames import scene,code
from test_outlined_booths import empty_data
from venue_map_extraction.open_cad_frames import find_open_cad_frames,append_open_cad_frames
from venue_map_extraction.outlined_booths import Outline,append_outlined_booths
from venue_map_extraction.drawing_clutter import source_boxes


def broken_scene(scale=1):
    image,anchors=scene()
    image[230:246,59:62]=255;image[230:246,169:172]=255
    cv2.putText(image,'ACME',(92,245),0,.4,(0,0,0),1)
    if scale!=1:
        image=cv2.resize(image,None,fx=scale,fy=scale,interpolation=cv2.INTER_NEAREST)
        anchors=[Outline(round(r.x*scale),round(r.y*scale),round(r.w*scale),round(r.h*scale),4) for r in anchors]
    return image,anchors


class OpenCadFrameTests(unittest.TestCase):
    def test_interrupted_sides_recover_at_two_resolutions(self):
        for scale in [1,1.5]:
            image,anchors=broken_scene(scale);data=empty_data(image)
            append_open_cad_frames(data,image,anchors)
            with self.subTest(scale=scale):
                self.assertEqual(len(data['booths']),1)
                box=source_boxes(data)[0]
                self.assertAlmostEqual(box[2],110*scale,delta=2)
                self.assertAlmostEqual(box[3],55*scale,delta=2)

    def test_closed_faces_stay_in_the_existing_path(self):
        image,anchors=scene()
        self.assertEqual(find_open_cad_frames(image,anchors),[])

    def test_missing_top_wall_or_corner_does_not_become_a_rectangle(self):
        for variant in ['top','corner','whole_side']:
            image,anchors=broken_scene()
            if variant=='top':image[209:212,59:172]=255
            elif variant=='corner':image[208:223,58:73]=255
            else:image[209:267,59:62]=255
            with self.subTest(variant=variant):self.assertEqual(find_open_cad_frames(image,anchors),[])

    def test_no_number_no_layout_and_dark_surface_are_rejected(self):
        for variant in ['number','layout','dark']:
            image,anchors=broken_scene()
            if variant=='number':image[211:222,61:90]=255
            elif variant=='layout':anchors=anchors[:2]
            else:
                patch=image[211:265,61:170];patch[np.all(patch==255,axis=2)]=170
            with self.subTest(variant=variant):self.assertEqual(find_open_cad_frames(image,anchors),[])

    def test_dimension_ticks_do_not_split_a_wide_booth(self):
        image,anchors=broken_scene()
        cv2.line(image,(115,210),(115,216),(0,0,0),1)
        cv2.line(image,(115,259),(115,265),(0,0,0),1)
        data=empty_data(image);append_open_cad_frames(data,image,anchors)
        self.assertEqual(len(data['booths']),1)
        self.assertAlmostEqual(source_boxes(data)[0][2],110,delta=1)

    def test_company_strokes_are_not_joined_into_a_new_horizontal_divider(self):
        image,anchors=broken_scene()
        for left,right in [(50,85),(95,110),(120,135),(145,180)]:
            cv2.line(image,(left,238),(right,238),(0,0,0),1)
        data=empty_data(image);append_open_cad_frames(data,image,anchors)
        self.assertEqual(len(data['booths']),1)
        self.assertAlmostEqual(source_boxes(data)[0][3],55,delta=1)

    def test_shorter_source_stems_need_both_ends_and_do_not_bootstrap(self):
        image,anchors=scene();large=np.full((2250,2350,3),255,np.uint8);large[:340,:400]=image
        large[200:280,50:180]=255
        cv2.rectangle(large,(60,210),(88,238),(0,0,0),1);code(large,63,213)
        large[218:230,60]=255;large[218:230,88]=255
        data=empty_data(large);append_open_cad_frames(data,large,anchors)
        self.assertEqual(len(data['booths']),1)
        self.assertFalse(data['diagnostics']['openCadFrameAdditions'][0]['sourceEvidence']['strong'])
        self.assertEqual(find_open_cad_frames(large,[]),[])

    def test_existing_partial_occupancy_blocks_the_entire_new_face(self):
        image,anchors=broken_scene();data=empty_data(image)
        append_outlined_booths(data,[Outline(90,230,10,10,4)],image);before=deepcopy(data['booths'])
        append_open_cad_frames(data,image,anchors)
        self.assertEqual(data['booths'],before)

    def test_hall_origin_ids_and_prior_diagnostics_survive_and_recovery_is_idempotent(self):
        image,anchors=broken_scene();data=empty_data(image)
        append_outlined_booths(data,anchors,image);before=deepcopy(data)
        append_open_cad_frames(data,image,anchors)
        self.assertEqual(len(data['booths']),7);self.assertEqual(data['booths'][:6],before['booths'])
        self.assertEqual(data['hall'],before['hall'])
        self.assertEqual(data['diagnostics']['outlinedBoothAdditions'],before['diagnostics']['outlinedBoothAdditions'])
        once=deepcopy(data['booths']);append_open_cad_frames(data,image,anchors)
        self.assertEqual(data['booths'],once)

    def test_diagnostic_observation_is_pure(self):
        image,anchors=broken_scene();notes=[]
        self.assertEqual(find_open_cad_frames(image,anchors),find_open_cad_frames(image,anchors,observations=notes))
        self.assertTrue(any(n['reason']=='accepted' for n in notes))


if __name__=='__main__':unittest.main()
