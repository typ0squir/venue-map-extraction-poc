"""Light floor backgrounds and modular rectangular booth neighbors."""
from copy import deepcopy
import unittest

import cv2
import numpy as np

from support import evaluate
from test_outlined_booths import empty_data,scene
from venue_map_extraction.outlined_booths import (
    find_outlined_booths,append_outlined_booths,_shared_light_background,_modular_support,
    _leading_stroke_inset,_diagonal_divider)


def gray_floor(labels=True,open_top=False):
    image=np.full((480,640,3),255,np.uint8)
    image[50:300,50:390]=220
    truth=[]
    for row in range(3):
        for col in range(4):
            x=80+col*60;y=80+row*60
            cv2.rectangle(image,(x,y),(x+60,y+60),(50,130,140),1)
            if labels:cv2.putText(image,'A101',(x+9,y+35),0,.35,(60,60,60),1,cv2.LINE_AA)
            mask=np.zeros(image.shape[:2],np.uint8);mask[y:y+60,x:x+60]=255;truth.append(mask)
    if open_top:image[79:82,79:321]=220
    return image,truth


class OutlineBackgroundTests(unittest.TestCase):
    def test_gray_floor_is_separated_from_complete_labels_and_frames(self):
        image,truth=gray_floor()
        self.assertEqual(find_outlined_booths(image,local_background=False,modular_sizes=False),[])
        found=find_outlined_booths(image)
        self.assertEqual(len(found),12)
        self.assertTrue(all(r.local_background for r in found))
        data=append_outlined_booths(empty_data(image),found,image)
        score=evaluate(data,truth)
        self.assertEqual((score['matchedAt85'],score['overlapPixels']),(12,0))

    def test_gray_floor_survives_scale_brightness_and_jpeg(self):
        image,truth=gray_floor()
        for scale in [.75,1.5]:
            source=cv2.resize(image,None,fx=scale,fy=scale)
            masks=[cv2.resize(m,None,fx=scale,fy=scale,interpolation=cv2.INTER_NEAREST) for m in truth]
            source=(source.astype(float)*.85).astype(np.uint8)
            source=cv2.imdecode(cv2.imencode('.jpg',source,[cv2.IMWRITE_JPEG_QUALITY,90])[1],1)
            with self.subTest(scale=scale):
                data=append_outlined_booths(empty_data(source),find_outlined_booths(source),source)
                self.assertEqual(evaluate(data,masks)['matchedAt85'],12)

    def test_local_contrast_does_not_invent_labels_or_close_missing_sides(self):
        image,_=gray_floor(labels=False)
        self.assertEqual(find_outlined_booths(image),[])
        image,_=gray_floor(open_top=True)
        found=find_outlined_booths(image)
        self.assertTrue(found)
        self.assertTrue(all(r.y>82 for r in found))

    def test_filled_panels_sharing_only_two_sides_are_not_a_floor_surface(self):
        image=np.full((220,350,3),250,np.uint8)
        image[50:151,30:321]=(235,215,230)
        for x in [30,120,220,320]:cv2.line(image,(x,50),(x,150),(40,120,180),1)
        cv2.line(image,(30,50),(320,50),(40,120,180),1)
        cv2.line(image,(30,150),(320,150),(40,120,180),1)
        self.assertFalse(_shared_light_background(image,(120,50,101,101)))

    def test_a_distinct_colored_panel_is_not_the_gray_floor(self):
        image,_=gray_floor()
        self.assertTrue(_shared_light_background(image,(80,80,61,61)))
        image[81:140,81:140]=(240,210,230)
        self.assertFalse(_shared_light_background(image,(80,80,61,61)))

    def test_rectangular_neighbors_support_a_common_short_side_module(self):
        hsv=np.zeros((400,500,3),np.uint8)
        anchors=[(40,40,51,101),(140,40,51,101),(40,290,51,101)]
        self.assertEqual(_modular_support((40,190,101,51),anchors,hsv),3)
        self.assertEqual(_modular_support((40,190,76,51),anchors,hsv),0)
        self.assertEqual(_modular_support((40,190,101,51),anchors[:2],hsv),0)

    def test_original_faces_and_occupied_booths_keep_their_geometry(self):
        image,truth=scene();before=find_outlined_booths(image,local_background=False,modular_sizes=False)
        after=find_outlined_booths(image)
        self.assertEqual(after[:len(before)],before)
        data=append_outlined_booths(empty_data(image),before,image);prior=deepcopy(data['booths'])
        data=append_outlined_booths(data,after,image)
        self.assertEqual(data['booths'],prior)
        self.assertEqual(data['diagnostics']['outlinedBoothsAdded'],0)

    def test_new_small_face_excludes_source_strokes_beside_a_thick_neighbor_wall(self):
        ink=np.zeros((100,100),np.uint8)
        cv2.rectangle(ink,(30,30),(49,49),1,1)
        ink[30:50,50:52]=1
        self.assertTrue(_leading_stroke_inset((30,30,20,20),ink,cv2.cvtColor(np.repeat(((1-ink)*255)[:,:,None],3,axis=2),cv2.COLOR_BGR2HSV)))
        # The open interior is 31:49 on both axes; the neighboring wall is
        # outside it and must not force inclusion of the top/left strokes.
        self.assertFalse(ink[31:49,31:49].any())

    def test_thick_or_clipped_inner_strokes_are_not_eroded(self):
        ink=np.zeros((100,100),np.uint8)
        cv2.rectangle(ink,(30,30),(49,49),1,2)
        self.assertFalse(_leading_stroke_inset((30,30,20,20),ink,cv2.cvtColor(np.repeat(((1-ink)*255)[:,:,None],3,axis=2),cv2.COLOR_BGR2HSV)))

    def test_local_threshold_edges_of_pale_color_do_not_trigger_extra_inset(self):
        ink=np.zeros((100,100),np.uint8)
        cv2.rectangle(ink,(30,30),(49,49),1,1)
        image=np.full((100,100,3),255,np.uint8)
        image[ink>0]=(100,170,180)
        self.assertFalse(_leading_stroke_inset((30,30,20,20),ink,cv2.cvtColor(image,cv2.COLOR_BGR2HSV)))

    def test_diagonal_partitions_are_not_merged_into_new_rectangular_booths(self):
        ink=np.zeros((180,180),np.uint8)
        cv2.rectangle(ink,(30,30),(150,150),1,1)
        cv2.line(ink,(30,30),(150,150),1,2)
        self.assertTrue(_diagonal_divider((30,30,121,121),ink))
        ink[:]=0;cv2.rectangle(ink,(30,30),(150,150),1,1)
        cv2.line(ink,(30,150),(150,30),1,2)
        self.assertTrue(_diagonal_divider((30,30,121,121),ink))

    def test_short_diagonal_logo_strokes_do_not_count_as_a_partition(self):
        ink=np.zeros((180,180),np.uint8)
        cv2.rectangle(ink,(30,30),(150,150),1,1)
        cv2.line(ink,(70,70),(110,110),1,2)
        cv2.line(ink,(70,110),(110,70),1,2)
        self.assertFalse(_diagonal_divider((30,30,121,121),ink))

    def test_offset_diagonal_dividers_and_shaft_chevrons_are_excluded(self):
        ink=np.zeros((180,180),np.uint8)
        cv2.rectangle(ink,(30,30),(150,150),1,1)
        cv2.line(ink,(30,30),(90,150),1,2)
        cv2.line(ink,(150,30),(90,150),1,2)
        self.assertTrue(_diagonal_divider((30,30,121,121),ink))


if __name__=='__main__':unittest.main()
