"""CAD source-stroke and corner-caption safeguards, without event fixtures."""
from copy import deepcopy
import unittest

import cv2
import numpy as np

from test_outlined_booths import empty_data
from venue_map_extraction.cad_frames import find_cad_frames,append_cad_frames,reconcile_cad_edges,_stroke_edges
from venue_map_extraction.outlined_booths import Outline,append_outlined_booths


def code(image,x,y):
    glyphs=['101101111101101','110001010100111','111001010001111','101101111001001']
    for i,text in enumerate(glyphs):
        patch=image[y:y+5,x+4*i:x+4*i+3]
        patch[np.array(list(text)).reshape(5,3)=='1']=0


def scene(scale=1):
    image=np.full((340,400,3),255,np.uint8);anchors=[]
    for y in [35,110]:
        for x in [35,110,185]:
            cv2.rectangle(image,(x,y),(x+55,y+55),(0,0,0),1);code(image,x+3,y+3)
            anchors.append(Outline(x,y,55,55,4))
    cv2.rectangle(image,(60,210),(170,265),(0,0,0),1);code(image,63,213)
    if scale!=1:
        image=cv2.resize(image,None,fx=scale,fy=scale,interpolation=cv2.INTER_NEAREST)
        anchors=[Outline(round(r.x*scale),round(r.y*scale),round(r.w*scale),round(r.h*scale),4) for r in anchors]
    return image,anchors


class CadFrameTests(unittest.TestCase):
    def test_sparse_corner_caption_recovers_at_two_resolutions(self):
        for scale in [1,1.5]:
            image,anchors=scene(scale)
            with self.subTest(scale=scale):
                found=find_cad_frames(image,anchors)
                self.assertEqual(len(found),1)
                self.assertAlmostEqual(found[0].w,110*scale,delta=2)

    def test_blank_panel_centered_caption_and_no_established_convention_fail(self):
        for variant in ['blank','centered','no_anchors','unprinted_anchors']:
            image,anchors=scene()
            if variant in ['blank','centered']:
                image[211:265,61:170]=255
                if variant=='centered':code(image,100,235)
            elif variant=='no_anchors':anchors=[]
            else:
                for r in anchors:image[r.y+1:r.y+r.h,r.x+1:r.x+r.w]=255
            with self.subTest(variant=variant):self.assertEqual(find_cad_frames(image,anchors),[])

    def test_open_wall_diagonal_partition_and_dark_fill_fail(self):
        for variant in ['open','diagonal','gray']:
            image,anchors=scene()
            if variant=='open':image[228:246,60]=255
            elif variant=='diagonal':cv2.line(image,(60,210),(170,265),(0,0,0),1)
            else:
                image[211:265,61:170]=180;code(image,63,213)
            with self.subTest(variant=variant):self.assertEqual(find_cad_frames(image,anchors),[])

    def test_far_anchors_and_colored_border_do_not_authorize_recovery(self):
        image,anchors=scene()
        # Old frames remain on the source but are not part of the supplied layout.
        self.assertEqual(find_cad_frames(image,anchors[:2]),[])
        cv2.rectangle(image,(60,210),(170,265),(0,0,220),1)
        self.assertEqual(find_cad_frames(image,anchors),[])
        source,anchors=scene();remote=np.full((340,1600,3),255,np.uint8)
        remote[:,:400]=source;remote[200:280,50:180]=255
        cv2.rectangle(remote,(1300,210),(1410,265),(0,0,0),1);code(remote,1303,213)
        self.assertEqual(find_cad_frames(remote,anchors),[])

    def test_new_faces_preserve_existing_occupancy_ids_hall_and_outline_diagnostics(self):
        image,anchors=scene();data=empty_data(image)
        append_outlined_booths(data,anchors,image)
        old=deepcopy(data);append_cad_frames(data,image,anchors)
        self.assertEqual(data['booths'][:6],old['booths']);self.assertEqual(len(data['booths']),7)
        self.assertEqual(data['hall'],old['hall'])
        self.assertEqual(data['diagnostics']['outlinedBoothAdditions'],old['diagnostics']['outlinedBoothAdditions'])
        once=deepcopy(data['booths']);append_cad_frames(data,image,anchors)
        self.assertEqual(data['booths'],once)

    def test_occupied_candidate_is_not_appended(self):
        image,anchors=scene();data=empty_data(image)
        append_outlined_booths(data,[Outline(90,230,10,10,3)],image)
        before=deepcopy(data['booths']);append_cad_frames(data,image,anchors)
        self.assertEqual(data['booths'],before)

    def test_measured_one_and_two_pixel_strokes_use_four_independent_edges(self):
        image=np.full((90,90,3),255,np.uint8)
        cv2.rectangle(image,(30,30),(49,49),(0,0,0),1)
        hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV)
        self.assertEqual(_stroke_edges(hsv,(30,30,20,20)),(31,31,19,19))
        image[30:50,29]=0;image[29,29:50]=0
        self.assertEqual(_stroke_edges(cv2.cvtColor(image,cv2.COLOR_BGR2HSV),(30,30,20,20)),(30,30,20,20))

    def small_scene(self):
        image,anchors=scene();cv2.rectangle(image,(250,210),(269,229),(0,0,0),1);code(image,252,213)
        small=Outline(251,211,18,18,3,inset_frame=True,leading_inset=True,local_background=True)
        data=empty_data(image);append_outlined_booths(data,[small],image)
        return image,anchors+[small],data

    def test_edge_reconciliation_preserves_metadata_and_is_idempotent(self):
        image,anchors,data=self.small_scene();before=deepcopy(data)
        reconcile_cad_edges(data,image,anchors)
        self.assertEqual(len(data['diagnostics']['cadEdgeReconciliations']),1)
        self.assertEqual(data['hall'],before['hall']);self.assertEqual(data['booths'][0]['id'],before['booths'][0]['id'])
        self.assertGreater(data['booths'][0]['areaUnits'],before['booths'][0]['areaUnits'])
        once=deepcopy(data);reconcile_cad_edges(data,image,anchors);self.assertEqual(data,once)

    def test_reconciliation_refuses_occupied_edge_or_courtyard(self):
        for variant in ['occupied','hole']:
            image,anchors,data=self.small_scene()
            if variant=='occupied':append_outlined_booths(data,[Outline(269,211,5,18,3)],image)
            else:data['booths'][0]['polygons'].append([[.1,.1],[.2,.1],[.2,.2],[.1,.2]])
            before=deepcopy(data);reconcile_cad_edges(data,image,anchors)
            with self.subTest(variant=variant):self.assertEqual(data,before)


if __name__=='__main__':unittest.main()
