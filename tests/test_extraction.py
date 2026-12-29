import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from support import ROOT,evaluate,fixture,layouts,sample_truth
from venue_map_extraction import ExtractionError,extract_map


class ExtractionTests(unittest.TestCase):
    def test_labeled_layouts_and_text(self):
        for layout in layouts():
            for text in (False,True):
                with self.subTest(layout=layout['name'],text=text):
                    image,truth=fixture(layout,text)
                    data=extract_map(image)
                    metrics=evaluate(data,truth)
                    self.assertEqual(metrics['predicted'],metrics['expected'],metrics)
                    self.assertEqual(metrics['matchedAt85'],metrics['expected'],metrics)
                    self.assertEqual(metrics['overlapPixels'],0,metrics)
                    self.assertAlmostEqual(data['hall']['unitSizePixels'],layout['unit'],delta=layout['unit']*.05)
                    self.assertEqual(data['hall']['cols'],layout['cols'])
                    self.assertEqual(data['hall']['rows'],layout['rows'])
                    self.assertEqual(sorted(b['areaUnits'] for b in data['booths']),sorted(len(b['cells']) for b in layout['booths']))

    def test_original_and_variants(self):
        image,truth=sample_truth()
        cases=[('original',image,truth)]
        for scale in (.5,2):
            cases.append((f'scale_{scale}',cv2.resize(image,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA if scale<1 else cv2.INTER_LINEAR),
                          [cv2.resize(m,None,fx=scale,fy=scale,interpolation=cv2.INTER_NEAREST) for m in truth]))
        cases.append(('brightness_80',(image*.8).astype(np.uint8),truth))
        _,encoded=cv2.imencode('.jpg',image,[cv2.IMWRITE_JPEG_QUALITY,90])
        cases.append(('jpeg_90',cv2.imdecode(encoded,cv2.IMREAD_COLOR),truth))
        for name,img,masks in cases:
            with self.subTest(case=name):
                metrics=evaluate(extract_map(img),masks)
                print(name,metrics)
                self.assertEqual(metrics['predicted'],30,metrics)
                self.assertEqual(metrics['matchedAt85'],30,metrics)
                self.assertGreaterEqual(metrics['meanIoU'],.93,metrics)
                self.assertEqual(metrics['overlapPixels'],0,metrics)

    def test_input_validation_and_manual_pitch(self):
        for image in (None,np.full((100,100,3),255,np.uint8),np.zeros((10,10),np.uint8)):
            with self.subTest(input_type=type(image)):
                with self.assertRaises(ExtractionError):extract_map(image)
        image=np.full((120,120,3),255,np.uint8)
        cv2.rectangle(image,(20,20),(49,49),(100,180,230),-1)
        with self.assertRaisesRegex(ExtractionError,'pitch'):extract_map(image)
        self.assertEqual(len(extract_map(image,unit_pixels=30)['booths']),1)
        for invalid in (0,-1,float('nan')):
            with self.assertRaises(ExtractionError):extract_map(image,unit_meters=invalid)

    def test_cli_from_unrelated_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            completed=subprocess.run([sys.executable,str(ROOT/'scripts/export_data.py'),'--output-dir',temp,'--unit-meters','2'],cwd=temp,capture_output=True,text=True)
            self.assertEqual(completed.returncode,0,completed.stderr)
            self.assertEqual(json.loads((Path(temp)/'booths.json').read_text())['hall']['unitSizeMeters'],2)
            failure=subprocess.run([sys.executable,str(ROOT/'scripts/export_data.py'),'--input','missing.png'],cwd=temp,capture_output=True,text=True)
            self.assertEqual(failure.returncode,2)
            self.assertNotIn('Traceback',failure.stderr)
            empty=Path(temp)/'empty.png'
            empty.write_bytes(b'')
            with self.assertRaisesRegex(ExtractionError,'empty'):extract_map(empty)


if __name__=='__main__':unittest.main()
