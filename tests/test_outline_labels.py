"""Blur may join printed codes, but cannot authorize clipped text or solid keys."""
import unittest

import cv2
import numpy as np

from support import evaluate
from venue_map_extraction import extract_map
from venue_map_extraction.outlined_booths import find_outlined_booths,append_outlined_booths,_contrast_label
from test_outlined_booths import scene,empty_data


def blurred_codes(color=(255,0,0),sigma=1.,single_clear=False,solid=False):
    image=np.full((400,600,3),255,np.uint8);truth=[]
    for row in range(3):
        for col in range(4):
            x=80+col*100;y=80+row*70
            cv2.rectangle(image,(x,y),(x+100,y+70),(60,60,240),2)
            if solid:cv2.rectangle(image,(x+24,y+24),(x+75,y+42),color,-1)
            else:
                code='111' if single_clear and row==col==0 else 'B08'
                cv2.putText(image,code,(x+22,y+43),0,.75,color,2,cv2.LINE_AA)
            mask=np.zeros(image.shape[:2],np.uint8);mask[y:y+70,x:x+100]=255;truth.append(mask)
    return cv2.GaussianBlur(image,(0,0),sigma),truth


class OutlineLabelTests(unittest.TestCase):
    def test_blurred_codes_recover_with_chromatic_and_gray_ink(self):
        for color in [(255,0,0),(0,0,0),(150,0,150)]:
            with self.subTest(color=color):
                image,truth=blurred_codes(color)
                self.assertEqual(find_outlined_booths(image,contrast_labels=False),[])
                found=find_outlined_booths(image)
                self.assertEqual(len(found),12)
                self.assertTrue(all(r.contrast_label for r in found))
                result=append_outlined_booths(empty_data(image),found,image);score=evaluate(result,truth)
                self.assertEqual((score['predicted'],score['matchedAt85'],score['overlapPixels']),(12,12,0))
                self.assertTrue(all(a['labelEvidence']=='contrast_retry' for a in result['diagnostics']['outlinedBoothAdditions']))

    def test_blur_scales_translation_and_jpeg(self):
        for scale in [.75,1.5]:
            for sigma in [.7,1.3]:
                with self.subTest(scale=scale,sigma=sigma):
                    image,truth=blurred_codes(sigma=sigma)
                    image=cv2.resize(image,None,fx=scale,fy=scale)
                    image=cv2.copyMakeBorder(image,23,11,37,17,cv2.BORDER_CONSTANT,value=(255,255,255))
                    image=cv2.imdecode(cv2.imencode('.jpg',image,[cv2.IMWRITE_JPEG_QUALITY,90])[1],1)
                    # Test label evidence separately: severe blur can fail the
                    # unchanged strong-frame gate even when lettering is valid.
                    for row in range(3):
                        for col in range(4):
                            x=round((80+col*100)*scale+37);y=round((80+row*70)*scale+23)
                            w=round(100*scale);h=round(70*scale)
                            hsv=cv2.cvtColor(image[y:y+h,x:x+w],cv2.COLOR_BGR2HSV)
                            ink=((hsv[:,:,2]<255*.94)|(hsv[:,:,1]>30)).astype(np.uint8)
                            self.assertTrue(_contrast_label(ink,hsv,255,w,h))

    def test_gray_blurred_codes_recover_in_the_full_pipeline(self):
        image,truth=blurred_codes((0,0,0))
        score=evaluate(extract_map(image),truth)
        self.assertEqual((score['predicted'],score['matchedAt85'],score['overlapPixels']),(12,12,0))

    def test_restored_neighbors_rescue_a_previously_isolated_clear_label(self):
        image,_=blurred_codes(single_clear=True)
        self.assertEqual(find_outlined_booths(image,contrast_labels=False),[])
        found=find_outlined_booths(image)
        self.assertEqual(len(found),12)
        self.assertEqual(sum(r.contrast_label for r in found),11)
        self.assertTrue(all(r.peers>=2 for r in found))

    def test_faint_connection_to_frame_cannot_be_cut_to_invent_a_label(self):
        image=np.full((100,160,3),255,np.uint8)
        cv2.putText(image,'B08',(40,65),0,1,(255,0,0),2,cv2.LINE_AA)
        image=cv2.GaussianBlur(image,(0,0),1.)
        hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV)
        ink=((hsv[:,:,2]<255*.94)|(hsv[:,:,1]>30)).astype(np.uint8)
        self.assertTrue(_contrast_label(ink,hsv,255,162,102))
        cv2.line(image,(0,50),(45,50),(220,220,220),2)
        hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV)
        ink=((hsv[:,:,2]<255*.94)|(hsv[:,:,1]>30)).astype(np.uint8)
        self.assertFalse(_contrast_label(ink,hsv,255,162,102))

    def test_solid_graphics_inside_frames_do_not_supply_text(self):
        image,_=blurred_codes(solid=True)
        self.assertEqual(find_outlined_booths(image),[])

    def test_weak_frames_stay_rejected_despite_dense_print(self):
        image,_=blurred_codes()
        # Keep the dense blue code but replace the colored frame with faint ink.
        hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV)
        red=(hsv[:,:,0]<15)|(hsv[:,:,0]>170)
        image[red&(hsv[:,:,1]>20)]=(225,225,225)
        self.assertEqual(find_outlined_booths(image),[])

    def test_clear_labels_keep_the_existing_path_and_geometry(self):
        image,_=scene()
        self.assertEqual(find_outlined_booths(image),find_outlined_booths(image,contrast_labels=False))
        self.assertTrue(all(not r.contrast_label for r in find_outlined_booths(image)))


if __name__=='__main__':unittest.main()
