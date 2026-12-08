"""Occluded shared edges need independent rows, print and protected occupancy."""
from copy import deepcopy
import unittest

import cv2
import numpy as np

from test_cad_frames import scene,code
from test_outlined_booths import empty_data
from venue_map_extraction.cad_occluded_frames import append_occluded_frames
from venue_map_extraction.outlined_booths import Outline,append_outlined_booths
from venue_map_extraction.drawing_clutter import source_boxes


def prepared():
    image,anchors=scene();image[200:]=255
    for x,y,w,h in [(210,210,40,20),(210,230,40,20),(190,230,20,20)]:
        cv2.rectangle(image,(x,y),(x+w,y+h),(0,0,0),1);code(image,x+3,y+3)
    cv2.line(image,(190,210),(210,210),(0,0,0),1)
    cv2.line(image,(190,210),(190,221),(0,0,0),1);code(image,193,213)
    image[229:232,188:209]=255
    code(image,188,224);image[225:228,186:188]=0;image[225:228,204:206]=0
    data=empty_data(image);append_outlined_booths(data,anchors+[Outline(210,210,40,20,2),Outline(210,230,40,20,2),Outline(190,228,20,22,2)],image)
    return image,anchors,data


class OccludedCadTests(unittest.TestCase):
    def test_print_crossing_shared_edge_recovers_cell_and_corrects_neighbor(self):
        image,anchors,data=prepared();old=deepcopy(data);result=append_occluded_frames(data,image,anchors)
        self.assertEqual(len(result['booths']),10)
        np.testing.assert_allclose(source_boxes(result)[-1],[190,210,20,20],atol=.001)
        self.assertAlmostEqual(source_boxes(result)[8][1],230,delta=.001)
        self.assertEqual(result['booths'][8]['id'],old['booths'][8]['id'])
        self.assertEqual(data,old);self.assertEqual(result['hall'],old['hall'])
        self.assertEqual(result['booths'][:8],old['booths'][:8])

    def test_blank_opening_missing_caption_and_unobserved_row_are_rejected(self):
        for variant in ['blank','caption','row','anchors','gray']:
            image,anchors,data=prepared()
            if variant=='blank':image[223:230,185:210]=255
            elif variant=='caption':image[211:220,191:209]=255
            elif variant=='row':image[228:233,210:251]=255
            elif variant=='anchors':anchors=anchors[:5]
            else:image[211:229,191:209]=(150,100,60)
            result=append_occluded_frames(data,image,anchors)
            with self.subTest(variant=variant):self.assertEqual(result,data)

    def test_existing_interior_occupancy_is_not_removed(self):
        image,anchors,data=prepared();append_outlined_booths(data,[Outline(195,221,4,3,2)],image)
        old=deepcopy(data);self.assertEqual(append_occluded_frames(data,image,anchors),old)

    def test_repeated_application_keeps_geometry_and_ids(self):
        image,anchors,data=prepared();once=append_occluded_frames(data,image,anchors)
        twice=append_occluded_frames(once,image,anchors)
        self.assertEqual(once,twice)

    def test_large_existing_boundary_error_is_not_rewritten(self):
        image,anchors,data=prepared();b=data['booths'][8];b['y']-=4/data['hall']['unitSizePixels']
        old=deepcopy(data);self.assertEqual(append_occluded_frames(data,image,anchors),old)


if __name__=='__main__':unittest.main()
