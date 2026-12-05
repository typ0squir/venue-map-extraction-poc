"""Guard source-edge, attached-row, rotated-frame and semantic retries."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from test_outlined_booths import empty_data
from venue_map_extraction import facility_labels as facility
from venue_map_extraction.precise_frames import _edge_label,_dense_stems,_attached_strips
from venue_map_extraction.oriented_booths import find_oriented_frames,append_oriented_frames
from venue_map_extraction.outlined_booths import Outline,append_outlined_booths


def tilted_scene(count=4,labels=True,angle=27,scale=1):
    image=np.full((420,420,3),255,np.uint8)
    for i in range(count):
        x=90;y=80+i*50
        cv2.rectangle(image,(x,y),(x+50,y+50),(70,130,150),1)
        if labels:cv2.putText(image,f'A{i+101}',(x+6,y+29),0,.43,(70,130,150),1,cv2.LINE_AA)
    matrix=cv2.getRotationMatrix2D((210,210),angle,scale)
    return cv2.warpAffine(image,matrix,(420,420),borderValue=(255,255,255))


class PrecisionRecoveryTests(unittest.TestCase):
    def test_edge_caption_can_touch_inset_but_not_continue_outside(self):
        ink=np.zeros((100,100),np.uint8);x,y,w,h=30,30,30,30
        cv2.putText(ink,'A17',(31,48),0,.4,1,1)
        core=ink[y+1:y+h-1,x+1:x+w-1]
        # Move the connected strokes to touch the left inset.
        ink[40:48,31:49]=0;ink[40:48:2,31:49]=1;ink[40:48,31]=1
        self.assertTrue(_edge_label(core,ink,(x,y,w,h)))
        ink[40:48,29]=1
        self.assertFalse(_edge_label(core,ink,(x,y,w,h)))

    def test_both_edges_and_solid_panels_are_not_captions(self):
        ink=np.zeros((100,100),np.uint8);ink[40:48:2,31:59]=1;ink[40:48,31]=1
        self.assertFalse(_edge_label(ink[31:59,31:59],ink,(30,30,30,30)))
        ink[40:48,31:50]=1
        self.assertFalse(_edge_label(ink[31:59,31:59],ink,(30,30,30,30)))

    def test_dense_run_requires_separate_irregular_baseline_character(self):
        run=[7,7,10,7,66]
        self.assertFalse(_dense_stems([run]))
        self.assertTrue(_dense_stems([[3,7,3,7,15],run]))
        self.assertFalse(_dense_stems([[3,0,3,7,15],run]))

    def test_short_row_needs_multiple_real_anchors(self):
        boxes=[(30+i*30,30,31,21) for i in range(3)];hsv=np.zeros((160,180,3),np.uint8)
        self.assertEqual(_attached_strips(boxes,[],hsv),set())
        self.assertEqual(_attached_strips(boxes,[(30,50,91,31)],hsv),set())
        self.assertEqual(_attached_strips(boxes,[(30,50,31,31),(60,50,31,31),(90,50,31,31)],hsv),{0,1,2})

    def test_rotated_chain_is_recovered_under_angle_and_scale_changes(self):
        for angle,scale in [(27,1),(-19,1),(38,1.2)]:
            with self.subTest(angle=angle,scale=scale):
                self.assertEqual(len(find_oriented_frames(tilted_scene(angle=angle,scale=scale))),4)

    def test_blank_or_isolated_rotated_shapes_do_not_establish_booths(self):
        self.assertEqual(find_oriented_frames(tilted_scene(labels=False)),[])
        self.assertEqual(find_oriented_frames(tilted_scene(count=3)),[])

    def test_rotated_append_is_idempotent_and_preserves_old_shapes(self):
        image=tilted_scene();data=empty_data(image)
        append_outlined_booths(data,[Outline(330,330,40,40,3)],image)
        old=dict(data['booths'][0]);append_oriented_frames(data,image)
        self.assertEqual(len(data['booths']),5);self.assertEqual(data['booths'][0],old)
        append_oriented_frames(data,image);self.assertEqual(len(data['booths']),5)
        self.assertEqual(len({b['id'] for b in data['booths']}),5)


class FacilityLabelTests(unittest.TestCase):
    def scene(self):
        image=np.full((160,200,3),255,np.uint8)
        cv2.putText(image,'LOUNGE',(36,80),0,.45,(0,0,0),1,cv2.LINE_AA)
        data=empty_data(image);append_outlined_booths(data,[Outline(25,25,100,100,3)],image)
        return image,data

    def read(self,text='lounge',confidence=.99,minimum=.96):
        return dict(text=text,confidence=confidence,minimum_confidence=minimum)

    def test_complete_facility_label_requires_two_confident_agreeing_views(self):
        image,data=self.scene()
        for second,expected in [(self.read(),0),(self.read('Lounge Ltd'),1),(self.read(confidence=.8),1)]:
            with self.subTest(second=second),patch.object(facility,'_runtime',return_value=(object(),dict(status='enabled'))),patch.object(facility,'_read_line',side_effect=[self.read(),second]):
                result=facility.filter_facility_labels(image,data)
                self.assertEqual(len(result['booths']),expected);self.assertEqual(len(data['booths']),1)
                if not expected:self.assertIsNone(result['diagnostics']['outlinedBoothAdditions'][0]['finalPredictionIndex'])

    def test_company_names_and_uncertain_characters_are_preserved(self):
        for read in [self.read('Lounge Inc'),self.read('ラウンジ店'),self.read('lounge',minimum=.79),self.read('1H113')]:
            self.assertIsNone(facility._term(read))

    def test_no_model_is_explicit_and_does_not_remove_booths(self):
        image,data=self.scene()
        with tempfile.TemporaryDirectory() as directory,patch.dict(os.environ,{'VENUE_OCR_MODEL':str(Path(directory)/'missing.onnx')}):
            result=facility.filter_facility_labels(image,data)
        self.assertEqual(result['booths'],data['booths']);self.assertEqual(result['diagnostics']['facilityOcr']['status'],'model_missing')

    def test_unverified_model_is_never_executed(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'bad.onnx';path.write_bytes(b'not the pinned model')
            with self.assertRaisesRegex(ValueError,'checksum'):facility._runtime(str(path))

    def test_missing_runtime_is_explicit(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'model.onnx';path.write_bytes(b'model')
            import hashlib
            with patch.object(facility,'MODEL_SHA256',hashlib.sha256(b'model').hexdigest()),patch.dict('sys.modules',{'onnxruntime':None}):
                runtime,status=facility._runtime(str(path))
            self.assertIsNone(runtime);self.assertEqual(status['status'],'runtime_missing')


if __name__=='__main__':unittest.main()
