"""Behavioral references for separating booth boundaries from an internal grid."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import cv2
import numpy as np

from support import ROOT, evaluate
from venue_map_extraction import ExtractionError, extract_map
from venue_map_extraction.render import booth_mask


def rectangles(boxes, separator=255):
    image=np.full((260,360,3),255,np.uint8)
    truth=[]
    for x,y,w,h in boxes:
        image[y:y+h,x:x+w]=(110,170,220)
        mask=np.zeros(image.shape[:2],np.uint8);mask[y:y+h,x:x+w]=255
        truth.append(mask)
    if separator!=255:
        image[40:70,70:72]=separator
    return image,truth


class PartitioningTests(unittest.TestCase):
    def assert_matches(self,data,truth):
        metrics=evaluate(data,truth)
        self.assertEqual(metrics['predicted'],len(truth),metrics)
        self.assertEqual(metrics['matchedAt85'],len(truth),metrics)
        self.assertEqual(metrics['overlapPixels'],0,metrics)

    def test_mixed_booths_keep_white_and_gray_boundaries_at_different_scales(self):
        boxes=[(40,40,30,30),(72,40,30,30),(104,40,62,30),
               (40,104,30,62),(72,104,62,62),(168,104,94,30)]
        for separator in [255,180]:
            image,truth=rectangles(boxes,separator)
            for scale in [.5,1,2]:
                with self.subTest(separator=separator,scale=scale):
                    im=cv2.resize(image,None,fx=scale,fy=scale,interpolation=cv2.INTER_NEAREST)
                    masks=[cv2.resize(m,None,fx=scale,fy=scale,interpolation=cv2.INTER_NEAREST) for m in truth]
                    data=extract_map(im)
                    self.assert_matches(data,masks)
                    self.assertEqual(data['diagnostics']['partitionMode'],'boundaries')

    def test_explicit_boundary_mode_disambiguates_uniform_neighbor_stands(self):
        image,truth=rectangles([(40,40,30,30),(72,40,30,30),(40,72,30,30),(72,72,30,30)])
        self.assert_matches(extract_map(image,partition_mode='boundaries'),truth)
        # The same pixels can also describe four internal cells in one booth.
        grid=extract_map(image,partition_mode='grid')
        self.assertEqual(len(grid['booths']),1)
        self.assertEqual(grid['booths'][0]['areaUnits'],4)

    def test_boundary_geometry_keeps_small_booths_even_with_large_scale_unit(self):
        image,truth=rectangles([(40,40,16,16),(58,40,16,16),(100,40,70,30)])
        for unit in [16,64,128]:
            with self.subTest(unit=unit):
                self.assert_matches(extract_map(image,unit_pixels=unit,partition_mode='boundaries'),truth)

    def test_interlocking_boundaries_and_hole_are_preserved(self):
        image=np.full((220,300,3),255,np.uint8);truth=[]
        for boxes in [[(30,30,30,80),(60,80,50,30)],[(62,30,48,48)],
                      [(160,30,80,20),(160,50,20,40),(220,50,20,40),(160,90,80,20)]]:
            mask=np.zeros(image.shape[:2],np.uint8)
            for x,y,w,h in boxes:mask[y:y+h,x:x+w]=255
            image[mask>0]=(110,170,220);truth.append(mask)
        self.assert_matches(extract_map(image,unit_pixels=30,partition_mode='boundaries'),truth)

    def test_white_labels_and_jpeg_do_not_become_booth_holes(self):
        boxes=[(40,40,40,40),(82,40,82,40),(40,100,40,80)]
        image,truth=rectangles(boxes)
        for x,y,w,h in boxes:
            cv2.putText(image,'E39',(x+3,y+h//2+5),cv2.FONT_HERSHEY_SIMPLEX,
                        0.5,(255,255,255),1,cv2.LINE_AA)
        for quality in [None,90]:
            with self.subTest(jpeg_quality=quality):
                sample=image if quality is None else cv2.imdecode(
                    cv2.imencode('.jpg',image,[cv2.IMWRITE_JPEG_QUALITY,quality])[1],cv2.IMREAD_COLOR)
                self.assert_matches(extract_map(sample,unit_pixels=42,partition_mode='boundaries'),truth)

    def test_small_rectangular_courtyard_is_not_filled_as_lettering(self):
        image,truth=rectangles([(40,40,80,80)])
        image[70:80,70:80]=255;truth[0][70:80,70:80]=0
        data=extract_map(image,unit_pixels=80,partition_mode='boundaries')
        self.assert_matches(data,truth)
        mask=booth_mask(data['booths'][0],image.shape,80,data['hall']['originPixels'])
        self.assertFalse(np.any(mask[71:79,71:79]))

    def test_partition_mode_validation_and_both_clis(self):
        with self.assertRaisesRegex(ExtractionError,'partition_mode'):
            extract_map(None,partition_mode='unknown')
        image,truth=rectangles([(40,40,30,30),(72,40,30,30)])
        with tempfile.TemporaryDirectory() as folder:
            folder=Path(folder);source=folder/'input.png';cv2.imwrite(str(source),image)
            for script in ['export_data.py','rebuild.py']:
                completed=subprocess.run([sys.executable,str(ROOT/'scripts'/script),'--input',str(source),
                    '--output-dir',str(folder),'--partition-mode','boundaries'],capture_output=True,text=True)
                self.assertEqual(completed.returncode,0,completed.stderr)
            data=json.loads((folder/'booths.json').read_text())
            self.assert_matches(data,truth)
            self.assertTrue((folder/'rebuilt_map.png').exists())


if __name__=='__main__':unittest.main()
