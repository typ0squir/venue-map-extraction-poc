"""Join text fragments while retaining real one-pixel aisles and dividers."""
import unittest

import cv2
import numpy as np

from support import ROOT
from venue_map_extraction.extractor import Region,_join_label_frames
from venue_map_extraction.frames import colored_frames


def text_scene(gap=1,vertical=True):
    image=np.full((110,130,3),255,np.uint8);image[20:80,20:60]=(240,220,205)
    cv2.putText(image,'A',(30,55),cv2.FONT_HERSHEY_SIMPLEX,.6,(60,60,60),2,cv2.LINE_AA)
    a=Region(1,20,20,40,30,np.ones((30,40),np.uint8))
    b=Region(1,20,50+gap,40,30-gap,np.ones((30-gap,40),np.uint8))
    if not vertical:
        image=image.transpose(1,0,2).copy()
        a=Region(1,a.y,a.x,a.h,a.w,a.mask.T.copy());b=Region(1,b.y,b.x,b.h,b.w,b.mask.T.copy())
    return image,[a,b]


def join(image,regions):
    return _join_label_frames(regions,cv2.cvtColor(image,cv2.COLOR_BGR2HSV),255)


def framed_scene(fill=(200,110,200),thickness=4):
    image=np.full((200,380,3),255,np.uint8);image[50:130,40:280]=fill
    for x in [120,200]:cv2.line(image,(x,55),(x,125),(35,35,35),2)
    cv2.rectangle(image,(40,50),(280,130),(0,0,255),thickness)
    return image


class FragmentRecoveryTests(unittest.TestCase):
    def test_near_touching_text_fragments_join_in_both_orientations(self):
        for gap in [-1,0,1]:
            for vertical in [True,False]:
                with self.subTest(gap=gap,vertical=vertical):
                    image,regions=text_scene(gap,vertical);result,count=join(image,regions)
                    self.assertEqual(count,1);self.assertEqual(len(result),1)
                    r=result[0];self.assertEqual((r.x,r.y,r.w,r.h),(20,20,40,60) if vertical else (20,20,60,40))
                    self.assertGreaterEqual(float(np.mean(r.mask)),.99)

    def test_single_pixel_white_aisle_is_preserved(self):
        for vertical in [True,False]:
            image,regions=text_scene(vertical=vertical)
            if vertical:image[50,20:60]=255
            else:image[20:60,50]=255
            for quality in [None,90]:
                with self.subTest(vertical=vertical,jpeg_quality=quality):
                    sample=image if quality is None else cv2.imdecode(cv2.imencode('.jpg',image,[cv2.IMWRITE_JPEG_QUALITY,quality])[1],1)
                    result,count=join(sample,regions)
                    self.assertEqual(count,0);self.assertEqual(len(result),2)

    def test_neutral_and_colored_dividers_are_preserved(self):
        for color in [(0,0,0),(180,180,180),(0,0,255),(230,120,30)]:
            with self.subTest(divider=color):
                image,regions=text_scene();image[50,20:60]=color
                result,count=join(image,regions)
                self.assertEqual(count,0);self.assertEqual(len(result),2)

    def test_one_continuous_side_is_insufficient(self):
        image,regions=text_scene();image[48:53,54:60]=255
        result,count=join(image,regions)
        self.assertEqual(count,0);self.assertEqual(len(result),2)

    def test_touching_fills_without_ink_are_not_joined(self):
        image,regions=text_scene();image[20:80,20:60]=(240,220,205)
        result,count=join(image,regions)
        self.assertEqual(count,0);self.assertEqual(len(result),2)

    def test_join_preserves_existing_white_courtyard(self):
        image,regions=text_scene();image[30:35,35:40]=255;regions[0].mask[10:15,15:20]=0
        result,count=join(image,regions)
        self.assertEqual(count,1);self.assertFalse(np.any(result[0].mask[10:15,15:20]))

    def test_secondary_frames_recover_low_contrast_and_thick_strokes(self):
        for fill,thickness in [((10,59,255),4),((200,110,200),8)]:
            with self.subTest(fill=fill,thickness=thickness):
                image=framed_scene(fill,thickness);hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV)
                self.assertEqual(len(colored_frames(hsv,255,80,recover_fragments=False)[0]),0)
                frames,_=colored_frames(hsv,255,80)
                self.assertEqual(len(frames),1);self.assertTrue(frames[0].recovered)
                self.assertEqual(frames[0].edges,(40,50,280,130))

    def test_secondary_frames_keep_equal_neighbors_and_reject_empty_or_open(self):
        image=framed_scene((10,59,255));cv2.line(image,(160,50),(160,130),(0,0,255),4)
        frames,joins=colored_frames(cv2.cvtColor(image,cv2.COLOR_BGR2HSV),255,80)
        self.assertEqual(len(frames),2);self.assertEqual(joins,0)
        for mode in ['empty','open']:
            with self.subTest(mode=mode):
                image=framed_scene((10,59,255))
                if mode=='empty':image[53:128,43:278]=255
                else:image[127:135,40:281]=255
                frames,_=colored_frames(cv2.cvtColor(image,cv2.COLOR_BGR2HSV),255,80)
                self.assertEqual(frames,[])


if __name__=='__main__':unittest.main()
