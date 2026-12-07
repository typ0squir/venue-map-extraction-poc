"""Source-only narrow faces: topology, printed rows, scale and occupancy."""
from copy import deepcopy
import unittest

import cv2
import numpy as np

from test_cad_frames import scene,code
from test_outlined_booths import empty_data
from venue_map_extraction import narrow_cad_frames as narrow
from venue_map_extraction.outlined_booths import Outline,append_outlined_booths


def narrow_scene(scale=1):
    image,anchors=scene();image[200:]=255
    cv2.rectangle(image,(280,210),(300,270),(0,0,0),1)
    image[211:270,281:300]=170
    for left in [270,300]:
        cv2.rectangle(image,(left,210),(left+10,270),(0,0,0),1)
        for y in [210,230,250]:
            cv2.line(image,(left,y),(left+10,y),(0,0,0),1)
            code(image,260 if left==270 else 303,y+2)
    if scale!=1:
        image=cv2.resize(image,None,fx=scale,fy=scale,interpolation=cv2.INTER_NEAREST)
        anchors=[Outline(round(r.x*scale),round(r.y*scale),round(r.w*scale),round(r.h*scale),4) for r in anchors]
    return image,anchors


class NarrowCadFrameTests(unittest.TestCase):
    def test_source_faces_and_outward_codes_at_two_resolutions(self):
        for scale in [1,1.5]:
            image,anchors=narrow_scene(scale);found=narrow.find_narrow_cad_frames(image,anchors)
            with self.subTest(scale=scale):
                self.assertEqual(len(found),6)
                for r in found:
                    self.assertAlmostEqual(r.w,10*scale,delta=1)
                    self.assertAlmostEqual(r.h,20*scale,delta=1)

    def test_blank_and_solid_bar_captions_are_not_codes(self):
        for bars in [False,True]:
            image,anchors=narrow_scene()
            for y in [210,230,250]:
                image[y+1:y+9,259:280]=255;image[y+1:y+9,301:323]=255
                if bars:
                    for x in [260,264,268,272,303,307,311,315]:image[y+2:y+7,x:x+2]=0
            self.assertEqual(narrow.find_narrow_cad_frames(image,anchors),[])

    def test_unsupported_and_non_neutral_cores_are_rejected(self):
        for variant in ['no_anchors','no_core','colored_core','dark_faces','far_anchors']:
            image,anchors=narrow_scene()
            if variant=='no_anchors':anchors=[]
            elif variant=='no_core':image[211:270,281:300]=255
            elif variant=='colored_core':image[211:270,281:300]=[0,100,200]
            elif variant=='dark_faces':
                for x in [271,301]:
                    patch=image[211:270,x:x+9];patch[np.all(patch==255,axis=2)]=170
            else:
                large=np.full((900,1000,3),255,np.uint8);large[500:840,600:1000]=image
                large[:180,:400]=image[:180];image=large
            with self.subTest(variant=variant):self.assertEqual(narrow.find_narrow_cad_frames(image,anchors),[])

    def test_transverse_walls_and_repeated_group_are_required(self):
        image,anchors=narrow_scene()
        for x in [270,300]:
            image[229:232,x:x+11]=255;image[249:252,x:x+11]=255
        self.assertEqual(narrow.find_narrow_cad_frames(image,anchors),[])

    def test_long_diagonal_and_short_letter_strokes_are_distinct(self):
        mask=np.zeros((80,80),np.uint8)
        cv2.line(mask,(20,20),(30,59),1,1)
        self.assertTrue(narrow._long_diagonal((20,20,11,40),mask))
        mask[:]=0;cv2.line(mask,(21,23),(29,28),1,1)
        self.assertFalse(narrow._long_diagonal((20,20,11,40),mask))

    def test_irregular_spacing_is_not_snapped_to_a_grid(self):
        notes=[dict(core=[100,100,20,100],measured=[90,100+i*23,10,20]) for i in range(4)]
        fitted,info=narrow._regularize(notes,5)
        self.assertEqual(fitted,[]);self.assertEqual(info['reason'],'irregular_spacing')

    def test_existing_booths_hall_diagnostics_and_idempotence(self):
        image,anchors=narrow_scene();data=empty_data(image)
        append_outlined_booths(data,anchors,image);old=deepcopy(data)
        narrow.append_narrow_cad_frames(data,image,anchors)
        self.assertEqual(len(data['booths']),12)
        self.assertEqual(data['booths'][:6],old['booths']);self.assertEqual(data['hall'],old['hall'])
        self.assertEqual(data['diagnostics']['outlinedBoothAdditions'],old['diagnostics']['outlinedBoothAdditions'])
        self.assertEqual(len(data['diagnostics']['narrowCadFrameAdditions']),6)
        once=deepcopy(data['booths']);narrow.append_narrow_cad_frames(data,image,anchors)
        self.assertEqual(data['booths'],once)

    def test_occupied_face_is_not_appended(self):
        image,anchors=narrow_scene();data=empty_data(image)
        append_outlined_booths(data,anchors+[Outline(273,213,4,10,3)],image)
        narrow.append_narrow_cad_frames(data,image,anchors)
        self.assertEqual(len(data['diagnostics']['narrowCadFrameAdditions']),5)

    def test_diagnostics_do_not_change_candidates(self):
        image,anchors=narrow_scene();notes=[]
        self.assertEqual(narrow.find_narrow_cad_frames(image,anchors),narrow.find_narrow_cad_frames(image,anchors,observations=notes))
        self.assertEqual(sum(n['reason']=='accepted' for n in notes),6)


if __name__=='__main__':unittest.main()
