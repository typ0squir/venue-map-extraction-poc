"""Closed labeled booth rows are distinct from blank boxes and background grids."""
from copy import deepcopy
import unittest

import cv2
import numpy as np

from support import evaluate
from venue_map_extraction import extract_map
from venue_map_extraction.extractor import ExtractionError
from venue_map_extraction.outlined_booths import find_outlined_booths,append_outlined_booths


def scene(rows=3,cols=4,labels=True,stroke=(0,0,0),fill=(255,255,255)):
    image=np.full((rows*50+80,cols*50+80,3),255,np.uint8);truth=[]
    for row in range(rows):
        for col in range(cols):
            x=40+col*50;y=40+row*50
            cv2.rectangle(image,(x,y),(x+50,y+50),fill,-1)
    for row in range(rows):
        for col in range(cols):
            x=40+col*50;y=40+row*50
            cv2.rectangle(image,(x,y),(x+50,y+50),stroke,1)
            if labels:cv2.putText(image,str(200+row*cols+col),(x+8,y+33),cv2.FONT_HERSHEY_SIMPLEX,.4,(0,0,0),1,cv2.LINE_AA)
            mask=np.zeros(image.shape[:2],np.uint8);mask[y:y+50,x:x+50]=255;truth.append(mask)
    return image,truth


def empty_data(image,unit=17.3):
    return dict(hall=dict(unitSizePixels=unit,unitSizeMeters=3,originPixels=[0,0],
        cols=int(np.ceil(image.shape[1]/unit)),rows=int(np.ceil(image.shape[0]/unit)),
        boundsPixels=[0,0,image.shape[1],image.shape[0]]),booths=[],diagnostics={})


class OutlinedBoothTests(unittest.TestCase):
    def test_grayscale_labeled_grid_recovers_without_a_color_seed(self):
        image,truth=scene();data=extract_map(image)
        score=evaluate(data,truth)
        self.assertEqual((score['predicted'],score['matchedAt85'],score['overlapPixels']),(12,12,0))
        self.assertEqual(data['diagnostics']['pitchMethod'],'outline_pitch')
        self.assertEqual(data['diagnostics']['outlinedBoothsAdded'],12)

    def test_shared_edges_colors_scales_and_jpeg_preserve_native_geometry(self):
        for scale in [1,1.5,2]:
            for color in [(0,0,0),(120,150,20),(20,120,180)]:
                image,truth=scene(stroke=color)
                image=cv2.resize(image,None,fx=scale,fy=scale,interpolation=cv2.INTER_NEAREST)
                truth=[cv2.resize(m,None,fx=scale,fy=scale,interpolation=cv2.INTER_NEAREST) for m in truth]
                for quality in [None,90]:
                    with self.subTest(scale=scale,color=color,quality=quality):
                        source=image if quality is None else cv2.imdecode(cv2.imencode('.jpg',image,[cv2.IMWRITE_JPEG_QUALITY,quality])[1],cv2.IMREAD_COLOR)
                        data=append_outlined_booths(empty_data(source),find_outlined_booths(source),source)
                        score=evaluate(data,truth)
                        self.assertEqual((score['predicted'],score['matchedAt85'],score['overlapPixels']),(12,12,0))

    def test_blank_furniture_and_courtyards_do_not_supply_labels(self):
        image,_=scene(labels=False)
        self.assertEqual(find_outlined_booths(image),[])

    def test_a_three_box_label_row_does_not_establish_a_layout(self):
        image,_=scene(rows=1,cols=3)
        self.assertEqual(find_outlined_booths(image),[])

    def test_nested_faces_do_not_become_independent_booths(self):
        image,_=scene()
        image=cv2.copyMakeBorder(image,0,370,0,520,cv2.BORDER_CONSTANT,value=(255,255,255))
        cv2.rectangle(image,(25,25),(255,205),(0,0,0),1)
        self.assertEqual(find_outlined_booths(image),[])

    def test_outline_pitch_rescues_a_large_isolated_colored_booth(self):
        image,truth=scene()
        image=cv2.copyMakeBorder(image,0,200,0,0,cv2.BORDER_CONSTANT,value=(255,255,255))
        truth=[cv2.copyMakeBorder(m,0,200,0,0,cv2.BORDER_CONSTANT,value=0) for m in truth]
        image[250:400,40:240]=(100,180,230)
        colored=np.zeros(image.shape[:2],np.uint8);colored[250:400,40:240]=255;truth.append(colored)
        data=extract_map(image);score=evaluate(data,truth)
        self.assertEqual(data['diagnostics']['pitchMethod'],'outline_pitch')
        self.assertEqual((score['predicted'],score['matchedAt85'],score['overlapPixels']),(13,13,0))

    def test_light_background_grid_is_not_a_booth_frame(self):
        image,_=scene(stroke=(225,225,225))
        self.assertEqual(find_outlined_booths(image),[])

    def test_caption_clipped_by_strong_grid_does_not_become_booth_labels(self):
        image,_=scene(labels=False)
        cv2.putText(image,'EXHIBITION',(35,102),cv2.FONT_HERSHEY_SIMPLEX,1.5,(0,0,0),2,cv2.LINE_AA)
        self.assertEqual(find_outlined_booths(image),[])

    def test_missing_side_is_not_invented(self):
        image,_=scene()
        # Remove the upper border: these faces are open to the page background.
        image[39:42,39:241]=255
        found=find_outlined_booths(image)
        self.assertTrue(found)
        self.assertTrue(all(r.y>40 for r in found))

    def test_existing_booth_and_metadata_are_preserved_without_overlap(self):
        image,truth=scene();outlines=find_outlined_booths(image);data=empty_data(image)
        data['booths']=[dict(id='kept',x=40/17.3,y=40/17.3,width=50/17.3,height=50/17.3,
                            color='#ffffff',name='original',description='metadata')]
        prior=deepcopy(data['booths'][0]);source=image.copy()
        data=append_outlined_booths(data,outlines,image)
        self.assertEqual(data['booths'][0],prior)
        self.assertEqual(data['diagnostics']['outlinedBoothsAdded'],11)
        score=evaluate(data,truth)
        self.assertEqual((score['predicted'],score['matchedAt85'],score['overlapPixels']),(12,12,0))
        np.testing.assert_array_equal(image,source)
        again=append_outlined_booths(data,outlines,image)
        self.assertEqual(again['diagnostics']['outlinedBoothsAdded'],0)
        self.assertEqual(len(again['booths']),12)

    def test_provided_scale_is_used_and_invalid_scale_is_not_masked(self):
        image,truth=scene();data=extract_map(image,unit_pixels=23.7)
        self.assertEqual(data['hall']['unitSizePixels'],23.7)
        self.assertEqual(evaluate(data,truth)['matchedAt85'],12)
        for unit in [0,float('nan'),float('inf')]:
            with self.subTest(unit=unit),self.assertRaises(ExtractionError):extract_map(image,unit_pixels=unit)


if __name__=='__main__':unittest.main()
