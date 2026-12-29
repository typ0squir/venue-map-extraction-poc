"""Source-supported neighboring cells and real trapezoids, without event data."""
from copy import deepcopy
import json
import unittest

import cv2
import numpy as np

from test_cad_frames import scene,code
from test_outlined_booths import empty_data
from venue_map_extraction import cad_neighbor_frames as neighbor
from venue_map_extraction.outlined_booths import Outline,append_outlined_booths
from venue_map_extraction.drawing_clutter import source_boxes


def prepared(trapezoid=False,scale=1):
    image,anchors=scene();image[200:]=255
    if trapezoid:
        points=np.array([[70,210],[160,210],[160,280],[40,280]],np.int32)
        cv2.polylines(image,[points],True,(0,0,0),1);code(image,73,213)
    else:
        for x in [60,90]:
            cv2.rectangle(image,(x,210),(x+30,240),(0,0,0),1);code(image,x+3,213)
        anchors=anchors+[Outline(60,210,30,30,2)]
    if scale!=1:
        image=cv2.resize(image,None,fx=scale,fy=scale,interpolation=cv2.INTER_NEAREST)
        anchors=[Outline(round(r.x*scale),round(r.y*scale),round(r.w*scale),round(r.h*scale),4) for r in anchors]
    data=empty_data(image);append_outlined_booths(data,anchors,image)
    return image,anchors,data


class NeighborFrameTests(unittest.TestCase):
    def test_neighbor_at_two_resolutions(self):
        for scale in [1,1.5]:
            image,anchors,data=prepared(scale=scale);old=len(data['booths'])
            neighbor.append_neighbor_frames(data,image,anchors)
            with self.subTest(scale=scale):
                self.assertEqual(len(data['booths']),old+1)
                self.assertAlmostEqual(source_boxes(data)[-1][2],30*scale,delta=2)

    def test_real_trapezoid_retains_slanted_boundary(self):
        image,anchors,data=prepared(trapezoid=True)
        neighbor.append_neighbor_frames(data,image,anchors)
        self.assertEqual(len(data['booths']),7)
        p=np.array(data['booths'][-1]['polygons'][0]);edges=np.roll(p,-1,0)-p
        self.assertEqual(sum(np.min(np.abs(e))>.5 for e in edges),1)

    def test_blank_gray_and_open_trapezoid_fail(self):
        for variant in ['blank','gray','open']:
            image,anchors,data=prepared(trapezoid=True)
            if variant=='blank':image[211:225,71:105]=255
            elif variant=='gray':
                mask=np.zeros(image.shape[:2],np.uint8);cv2.fillPoly(mask,[np.array([[70,210],[160,210],[160,280],[40,280]])],1)
                image[(mask>0)&np.all(image==255,2)]=170
            else:image[230:250,157:163]=255
            neighbor.append_neighbor_frames(data,image,anchors)
            with self.subTest(variant=variant):self.assertEqual(len(data['booths']),6)

    def test_blank_neighbor_and_missing_source_wall_fail(self):
        for variant in ['blank','wall']:
            image,anchors,data=prepared()
            if variant=='blank':image[211:225,91:119]=255
            else:image[212:239,118:123]=255
            neighbor.append_neighbor_frames(data,image,anchors)
            with self.subTest(variant=variant):self.assertEqual(len(data['booths']),7)

    def test_six_source_anchors_required(self):
        image,anchors,data=prepared();prior=source_boxes(data)
        self.assertEqual(neighbor.find_neighbor_frames(image,anchors[:5],prior),([],[]))
        for r in anchors:image[r.y+1:r.y+r.h,r.x+1:r.x+r.w]=255
        self.assertEqual(neighbor.find_neighbor_frames(image,anchors,prior),([],[]))

    def test_local_cell_rejects_company_size_and_off_grid(self):
        prior=[[100,100,20,40]]
        self.assertTrue(neighbor._local_cell((120,120,21,21),prior,5))
        self.assertFalse(neighbor._local_cell((120,120,27,21),prior,5))
        self.assertFalse(neighbor._local_cell((127,120,21,21),prior,5))
        self.assertFalse(neighbor._local_cell((600,120,21,21),prior,5))

    def test_thin_dividers_rejected_but_dense_print_is_not_a_partition(self):
        ink=np.zeros((60,60),np.uint8);box=(10,10,31,31)
        ink[25,12:39]=1;self.assertTrue(neighbor._partitioned(ink,box,5))
        ink[:]=0;ink[12:39,25]=1;self.assertTrue(neighbor._partitioned(ink,box,5))
        ink[:]=0;ink[20:30,12:39]=1;self.assertFalse(neighbor._partitioned(ink,box,5))

    def test_existing_booths_hall_and_diagnostics_preserved(self):
        image,anchors,data=prepared();old=deepcopy(data)
        neighbor.append_neighbor_frames(data,image,anchors)
        self.assertEqual(data['booths'][:7],old['booths']);self.assertEqual(data['hall'],old['hall'])
        self.assertEqual(data['diagnostics']['outlinedBoothAdditions'],old['diagnostics']['outlinedBoothAdditions'])
        json.dumps(data)
        once=deepcopy(data['booths']);neighbor.append_neighbor_frames(data,image,anchors)
        self.assertEqual(once,data['booths'])

    def test_interior_occupancy_blocks_trapezoid(self):
        image,anchors,data=prepared(trapezoid=True)
        append_outlined_booths(data,[Outline(90,240,20,20,2)],image);old=deepcopy(data)
        neighbor.append_neighbor_frames(data,image,anchors)
        self.assertEqual(data['booths'],old['booths'])

    def test_observations_leave_proposals_unchanged(self):
        image,anchors,data=prepared();notes=[]
        a=neighbor.find_neighbor_frames(image,anchors,source_boxes(data))
        b=neighbor.find_neighbor_frames(image,anchors,source_boxes(data),observations=notes)
        self.assertEqual(a[0],b[0]);self.assertTrue(any(n['reason']=='accepted' for n in notes))


if __name__=='__main__':unittest.main()
