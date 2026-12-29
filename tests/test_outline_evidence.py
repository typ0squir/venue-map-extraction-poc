"""Muted printing, mixed booth sizes and single-pixel source borders."""
import unittest

import cv2
import numpy as np

from support import evaluate
from test_outline_labels import blurred_codes
from test_outlined_booths import scene,empty_data
from venue_map_extraction.outlined_booths import find_outlined_booths,append_outlined_booths,_contrast_label
from venue_map_extraction.evaluation import evaluate as evaluate_polygons


def mixed_scene(width=100,color=(0,0,0),blank=False):
    image,truth=scene()
    image=cv2.copyMakeBorder(image,0,100,0,100,cv2.BORDER_CONSTANT,value=(255,255,255))
    cv2.rectangle(image,(40,190),(40+width,240),color,1)
    if not blank:cv2.putText(image,'A101',(48,222),0,.4,(0,0,0),1,cv2.LINE_AA)
    return image


class OutlineEvidenceTests(unittest.TestCase):
    def test_muted_chromatic_and_gray_codes_use_adaptive_evidence(self):
        for color in [(177,177,100),(160,180,100),(180,180,180)]:
            with self.subTest(color=color):
                image,truth=blurred_codes(color)
                self.assertEqual(find_outlined_booths(image,adaptive_labels=False),[])
                found=find_outlined_booths(image)
                self.assertEqual(len(found),12)
                self.assertTrue(all(r.adaptive_label for r in found))
                data=append_outlined_booths(empty_data(image),found,image)
                self.assertEqual(evaluate(data,truth)['matchedAt85'],12)
                self.assertTrue(all(x['labelEvidence']=='adaptive_contrast' for x in data['diagnostics']['outlinedBoothAdditions']))

    def test_adaptive_threshold_preserves_original_complete_component_requirement(self):
        image,_=blurred_codes((177,177,100))
        core=image[81:149,81:179].copy()
        hsv=cv2.cvtColor(core,cv2.COLOR_BGR2HSV)
        ink=((hsv[:,:,2]<255*.94)|(hsv[:,:,1]>30)).astype(np.uint8)
        self.assertTrue(_contrast_label(ink,hsv,255,100,70,adaptive=True))
        cv2.line(core,(0,30),(25,30),(220,220,220),2)
        hsv=cv2.cvtColor(core,cv2.COLOR_BGR2HSV)
        ink=((hsv[:,:,2]<255*.94)|(hsv[:,:,1]>30)).astype(np.uint8)
        self.assertFalse(_contrast_label(ink,hsv,255,100,70,adaptive=True))

    def test_muted_solid_keys_still_are_not_printed_codes(self):
        for color in [(177,177,100),(180,180,180)]:
            image,_=blurred_codes(color,solid=True)
            self.assertEqual(find_outlined_booths(image),[])

    def test_mixed_size_face_requires_established_modular_neighbors(self):
        image=mixed_scene()
        prior=find_outlined_booths(image,mixed_sizes=False,inset_frames=False)
        found=find_outlined_booths(image,inset_frames=False)
        self.assertEqual(len(prior),12)
        self.assertEqual(len(found),13)
        new=[r for r in found if r.mixed_layout]
        self.assertEqual(len(new),1)
        self.assertEqual((new[0].x,new[0].y,new[0].w,new[0].h),(40,190,100,50))
        data=append_outlined_booths(empty_data(image),found,image)
        self.assertEqual(data['diagnostics']['outlinedBoothAdditions'][-1]['layoutEvidence'],'mixed_size_neighbors')

    def test_wrong_module_color_or_blank_face_is_not_promoted(self):
        for image in [mixed_scene(width=75),mixed_scene(color=(60,60,230)),mixed_scene(blank=True)]:
            self.assertFalse(any(r.mixed_layout for r in find_outlined_booths(image)))

    def test_one_small_row_cannot_seed_a_mixed_layout(self):
        image,_=scene(rows=1,cols=3)
        image=cv2.copyMakeBorder(image,0,100,0,100,cv2.BORDER_CONSTANT,value=(255,255,255))
        cv2.rectangle(image,(40,90),(140,140),(0,0,0),1)
        cv2.putText(image,'A101',(48,122),0,.4,(0,0,0),1,cv2.LINE_AA)
        self.assertEqual(find_outlined_booths(image),[])

    def test_crisp_frames_exclude_all_four_strokes_and_keep_shared_edges_disjoint(self):
        image,truth=scene()
        old=find_outlined_booths(image,inset_frames=False)
        new=find_outlined_booths(image)
        self.assertTrue(all(r.inset_frame for r in new))
        self.assertEqual([(r.x+1,r.y+1,r.w-1,r.h-1) for r in old],[(r.x,r.y,r.w,r.h) for r in new])
        data=append_outlined_booths(empty_data(image),new,image);score=evaluate(data,truth)
        self.assertEqual((score['matchedAt85'],score['overlapPixels']),(12,0))

    def test_thick_or_blurry_frames_keep_the_original_bounds(self):
        image,_=blurred_codes()
        self.assertEqual(find_outlined_booths(image),find_outlined_booths(image,inset_frames=False))

    def test_small_crisp_frames_tolerate_subpixel_reference_boundaries(self):
        image=np.full((160,200,3),255,np.uint8);booths=[]
        for row in range(3):
            for col in range(4):
                x=40+col*23;y=40+row*23
                cv2.rectangle(image,(x,y),(x+23,y+23),(0,0,0),1)
                cv2.putText(image,'101',(x+3,y+14),0,.22,(0,0,0),1,cv2.LINE_AA)
                booths.append(dict(id=f'{row}-{col}',polygons=[[[x+.7,y+.7],[x+23.7,y+.7],[x+23.7,y+23.7],[x+.7,y+23.7]]]))
        annotation=dict(image_size=[image.shape[1],image.shape[0]],booths=booths)
        scores=[]
        for enabled in [False,True]:
            data=append_outlined_booths(empty_data(image),find_outlined_booths(image,inset_frames=enabled),image)
            scores.append(evaluate_polygons(data,annotation))
        self.assertEqual(scores[0]['thresholds']['0.85']['tp'],0)
        self.assertEqual(scores[1]['thresholds']['0.85']['tp'],12)
        self.assertEqual(scores[1]['overlap_pixels'],0)


if __name__=='__main__':unittest.main()
