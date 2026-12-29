"""Document layout filtering must preserve booth shapes and labeled cells."""
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from support import fixture, layouts
from venue_map_extraction import ExtractionError, extract_map
from venue_map_extraction.document_regions import document_rejections


def directory():
    image=np.full((600,800,3),255,np.uint8)
    boxes=[]
    for i in range(9):
        y=100+i*25
        image[y:y+18,30:60]=(180,40,40)
        boxes.append([30,y,30,18])
        cv2.putText(image,'COMPANY NAME',(67,y+15),cv2.FONT_HERSHEY_SIMPLEX,.5,(0,0,0),1,cv2.LINE_AA)
    return image,boxes


class DocumentRegionTests(unittest.TestCase):
    def test_repeated_keys_with_external_text_are_directory(self):
        image,boxes=directory()
        rejected=document_rejections(image,boxes)
        self.assertEqual(set(rejected),set(range(len(boxes))))
        self.assertEqual(set(rejected.values()),{'directory_column'})

    def test_repeated_rectangles_without_external_text_are_kept(self):
        image,boxes=directory()
        image[:,65:]=255
        self.assertEqual(document_rejections(image,boxes),{})

    def test_labels_inside_booths_do_not_make_a_directory(self):
        image=np.full((600,800,3),255,np.uint8);boxes=[]
        for i in range(9):
            y=40+i*50
            image[y:y+45,40:200]=(160,200,220)
            cv2.putText(image,'COMPANY',(48,y+25),cv2.FONT_HERSHEY_SIMPLEX,.5,(0,0,0),1,cv2.LINE_AA)
            boxes.append([40,y,160,45])
        self.assertEqual(document_rejections(image,boxes),{})

    def test_directory_survives_scale_translation_and_jpeg(self):
        image,boxes=directory()
        for scale in (.75,1.5):
            with self.subTest(scale=scale):
                scaled=cv2.resize(image,None,fx=scale,fy=scale,interpolation=cv2.INTER_LINEAR)
                scaled=cv2.copyMakeBorder(scaled,23,11,37,19,cv2.BORDER_CONSTANT,value=(255,255,255))
                scaled=cv2.imdecode(cv2.imencode('.jpg',scaled,[cv2.IMWRITE_JPEG_QUALITY,90])[1],1)
                moved=[[x*scale+37,y*scale+23,w*scale,h*scale] for x,y,w,h in boxes]
                self.assertEqual(set(document_rejections(scaled,moved)),set(range(len(boxes))))

    def test_colored_title_has_no_color_identity_requirement(self):
        image=np.full((700,1000,3),255,np.uint8)
        x=25;boxes=[]
        for i,letter in enumerate('EXHIBITION'):
            color=(40,120,40) if i%2 else (160,40,40)
            cv2.putText(image,letter,(x,80),cv2.FONT_HERSHEY_SIMPLEX,1.3,color,3,cv2.LINE_AA)
            x+=32
        hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV)
        _,_,stats,_=cv2.connectedComponentsWithStats((hsv[:,:,1]>28).astype(np.uint8),8)
        boxes=[list(map(int,b[:4])) for b in stats[1:] if b[4]>8]
        rejected=document_rejections(image,boxes)
        self.assertGreaterEqual(len(rejected),len(boxes)-2)
        # An isolated narrow stand has no text-row neighbors.
        image[200:290,500:512]=(160,40,40);boxes.append([500,200,12,90])
        self.assertNotIn(len(boxes)-1,document_rejections(image,boxes))

    def test_final_selection_preserves_geometry_and_canvas(self):
        image,_=fixture(layouts()[1],text=True)
        with patch('venue_map_extraction.extractor.document_rejections',return_value={}):
            original=extract_map(image)
        self.assertGreater(len(original['booths']),1)
        with patch('venue_map_extraction.extractor.document_rejections',return_value={0:'text_line'}):
            filtered=extract_map(image)
        self.assertEqual(filtered['hall'],original['hall'])
        self.assertEqual(len(filtered['booths']),len(original['booths'])-1)
        for before,after in zip(original['booths'][1:],filtered['booths']):
            self.assertEqual({k:v for k,v in before.items() if k!='id'},
                             {k:v for k,v in after.items() if k!='id'})

    def test_document_only_result_is_an_explicit_extraction_failure(self):
        image,_=fixture(layouts()[0],text=True)
        with patch('venue_map_extraction.extractor.document_rejections',
                   side_effect=lambda image,boxes:{i:'text_line' for i in range(len(boxes))}):
            with self.assertRaisesRegex(ExtractionError,'document'):
                extract_map(image)


if __name__=='__main__':unittest.main()
