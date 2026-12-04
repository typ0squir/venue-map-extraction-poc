"""Behavioral references for text clutter, colored labels and visible frames."""
import unittest

import cv2
import numpy as np

from support import evaluate
from venue_map_extraction import extract_map


FILL=(110,170,220)


def paint(image, boxes):
    masks=[]
    for x,y,w,h in boxes:
        image[y:y+h,x:x+w]=FILL
        mask=np.zeros(image.shape[:2],np.uint8)
        mask[y:y+h,x:x+w]=255
        masks.append(mask)
    return masks


class CandidateFilteringTests(unittest.TestCase):
    def assert_matches(self,image,truth,unit=42):
        data=extract_map(image,unit_pixels=unit,partition_mode='boundaries')
        metrics=evaluate(data,truth)
        self.assertEqual(metrics['predicted'],len(truth),metrics)
        self.assertEqual(metrics['matchedAt85'],len(truth),metrics)
        self.assertEqual(metrics['overlapPixels'],0,metrics)
        return data

    def test_title_in_booth_color_is_removed_but_thin_stand_is_retained(self):
        image=np.full((260,600,3),255,np.uint8)
        truth=paint(image,[(40,90,40,40),(82,90,82,40),(40,150,40,80),(200,90,10,70)])
        cv2.putText(image,'EXPO FLOOR PLAN',(20,45),cv2.FONT_HERSHEY_SIMPLEX,1,FILL,2,cv2.LINE_AA)
        self.assert_matches(image,truth)

    def test_red_booth_numbers_restore_the_fill(self):
        image=np.full((200,300,3),255,np.uint8)
        boxes=[(30,50,80,80),(120,50,100,80)]
        truth=paint(image,boxes)
        for x,y,w,h in boxes:
            cv2.putText(image,'01A',(x+1,y+53),cv2.FONT_HERSHEY_SIMPLEX,1.1,(0,0,240),3,cv2.LINE_AA)
        self.assert_matches(image,truth,80)

    def test_logo_band_with_two_side_frames_is_one_booth(self):
        image=np.full((220,280,3),255,np.uint8)
        truth=paint(image,[(40,40,80,120)])
        image[70:130,40:120]=255
        # A distinct shade leaves the main fill in two connected components;
        # the narrow side frame still supplies visible enclosure evidence.
        image[70:130,40:42]=(70,120,165)
        image[70:130,118:120]=(70,120,165)
        cv2.putText(image,'LOGO',(46,107),cv2.FONT_HERSHEY_SIMPLEX,.65,(0,0,0),2)
        data=self.assert_matches(image,truth,80)
        self.assertEqual(data['diagnostics']['labelFrameJoins'],1)

    def test_text_between_booths_without_two_side_frames_is_not_a_join(self):
        for one_side in (False,True):
            with self.subTest(one_side=one_side):
                image=np.full((220,280,3),255,np.uint8)
                truth=paint(image,[(40,40,80,30),(40,130,80,30)])
                if one_side:image[70:130,40:42]=(70,120,165)
                cv2.putText(image,'EXIT',(46,107),cv2.FONT_HERSHEY_SIMPLEX,.65,(0,0,0),2)
                self.assert_matches(image,truth,40)

    def test_stroke_centers_preserve_shared_edges_and_do_not_cross_aisles(self):
        for color in [(0,0,0),(0,0,240)]:
            with self.subTest(stroke=color):
                image=np.full((240,340,3),255,np.uint8)
                boxes=[(40,50,80,80),(120,50,80,80),(240,50,40,80)]
                truth=paint(image,boxes)
                for x,y,w,h in boxes:
                    cv2.rectangle(image,(x,y),(x+w,y+h),color,8)
                self.assert_matches(image,truth,80)

    def test_touching_different_fills_are_not_mistaken_for_a_border(self):
        for width in (10,80):
            with self.subTest(neighbor_width=width):
                image=np.full((180,260,3),255,np.uint8)
                truth=paint(image,[(40,40,80,80),(120,40,width,80)])
                image[40:120,120:120+width]=(220,170,110)
                self.assert_matches(image,truth,80)

    def test_small_labeled_stands_with_damaged_corners_are_not_text(self):
        image=np.full((200,340,3),255,np.uint8)
        boxes=[(30+i*34,70,28,28) for i in range(7)]
        truth=paint(image,boxes)
        for i,(x,y,w,h) in enumerate(boxes):
            cv2.putText(image,f'N{i+10}',(x+1,y+18),cv2.FONT_HERSHEY_SIMPLEX,
                        .33,(255,255,255),1,cv2.LINE_AA)
            # Raster/quantization defects at a few corner pixels must not
            # override the rectangular exterior and label-bearing fill.
            image[y,x:x+2]=255;image[y+1,x]=255
            image[y,x+w-2:x+w]=255;image[y+1,x+w-1]=255
        for quality in (None,90):
            with self.subTest(jpeg_quality=quality):
                sample=image if quality is None else cv2.imdecode(cv2.imencode(
                    '.jpg',image,[cv2.IMWRITE_JPEG_QUALITY,quality])[1],cv2.IMREAD_COLOR)
                self.assert_matches(sample,truth,34)

    def test_enclosed_row_of_stands_is_not_filled_as_one_logo(self):
        image=np.full((230,230,3),255,np.uint8)
        outer=paint(image,[(20,20,140,180)])[0]
        image[40:180,45:95]=255;outer[40:180,45:95]=0
        inner=paint(image,[(50,45+i*33,40,28) for i in range(4)])
        self.assert_matches(image,[outer,*inner],40)


if __name__=='__main__':unittest.main()
