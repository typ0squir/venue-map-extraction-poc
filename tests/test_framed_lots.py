"""References for local lot outlines over mixed internal grids."""
import unittest

import cv2
import numpy as np

from support import evaluate
from venue_map_extraction import extract_map


FILL=(200,110,200)
STROKE=(0,0,240)


def lot(image,box,fill=FILL,stroke=STROKE,grid=80):
    x,y,w,h=box
    image[y:y+h,x:x+w]=fill
    for offset in range(grid,w,grid):
        cv2.line(image,(x+offset,y),(x+offset,y+h),(35,35,35),2)
    for offset in range(grid,h,grid):
        cv2.line(image,(x,y+offset),(x+w,y+offset),(35,35,35),2)
    cv2.rectangle(image,(x,y),(x+w,y+h),stroke,4)
    truth=np.zeros(image.shape[:2],np.uint8)
    truth[y:y+h,x:x+w]=255
    return truth


class FramedLotTests(unittest.TestCase):
    def check(self,image,truth,unit=80):
        result=extract_map(image,unit_pixels=unit,partition_mode='boundaries')
        metrics=evaluate(result,truth)
        self.assertEqual(metrics['predicted'],len(truth),metrics)
        self.assertEqual(metrics['matchedAt85'],len(truth),metrics)
        self.assertEqual(metrics['overlapPixels'],0,metrics)
        return result

    def test_colored_outline_groups_internal_grid_and_preserves_gray_fill(self):
        image=np.full((340,610,3),255,np.uint8)
        truth=[lot(image,(40,40,240,160)),
               lot(image,(350,180,160,80),(90,90,90),(220,40,0))]
        image[50:130,350:430]=FILL
        plain=np.zeros(image.shape[:2],np.uint8);plain[50:130,350:430]=255
        truth.append(plain)
        for scale in (1,2):
            with self.subTest(scale=scale):
                sample=cv2.resize(image,None,fx=scale,fy=scale,interpolation=cv2.INTER_NEAREST)
                masks=[cv2.resize(m,None,fx=scale,fy=scale,interpolation=cv2.INTER_NEAREST) for m in truth]
                result=self.check(sample,masks,80*scale)
                self.assertEqual(result['diagnostics']['closedColorFrames'],2)
                self.assertIn('#5a5a5a',[b['color'] for b in result['booths']])

    def test_equal_strength_shared_outline_keeps_neighboring_lots_separate(self):
        image=np.full((250,340,3),255,np.uint8)
        truth=[lot(image,(40,50,80,160)),lot(image,(120,50,160,160))]
        result=self.check(image,truth)
        self.assertEqual(result['diagnostics']['closedColorFrames'],2)
        self.assertEqual(result['diagnostics']['weakFrameDividersJoined'],0)

    def test_weak_thin_internal_divider_does_not_split_a_strong_frame(self):
        image=np.full((250,340,3),255,np.uint8)
        truth=lot(image,(40,50,240,160))
        cv2.line(image,(120,53),(120,207),(120,120,230),1)
        # Restore the strong external boundary after drawing the internal line.
        cv2.rectangle(image,(40,50),(280,210),STROKE,4)
        result=self.check(image,[truth])
        self.assertEqual(result['diagnostics']['closedColorFrames'],1)
        self.assertEqual(result['diagnostics']['weakFrameDividersJoined'],1)

    def test_open_outline_does_not_authorize_merging(self):
        image=np.full((250,460,3),255,np.uint8)
        lot(image,(40,50,240,160))
        image[207:214,40:281]=255
        # Provide a separate, valid colored region to keep the test focused on
        # open-outline behavior rather than the no-candidates error path.
        image[50:130,340:420]=FILL
        result=extract_map(image,unit_pixels=80,partition_mode='boundaries')
        self.assertEqual(result['diagnostics']['closedColorFrames'],0)
        self.assertGreater(len(result['booths']),2)

    def test_empty_outline_does_not_become_a_filled_lot(self):
        image=np.full((250,460,3),255,np.uint8)
        cv2.rectangle(image,(40,50),(280,210),STROKE,4)
        image[50:130,340:420]=FILL
        result=extract_map(image,unit_pixels=80,partition_mode='boundaries')
        self.assertEqual(result['diagnostics']['closedColorFrames'],0)
        self.assertEqual(len(result['booths']),1)

    def test_existing_single_region_keeps_its_boundary(self):
        image=np.full((220,240,3),255,np.uint8)
        truth=lot(image,(40,50,120,100),grid=200)
        result=self.check(image,[truth])
        self.assertEqual(result['diagnostics']['closedColorFrames'],0)


if __name__=='__main__':
    unittest.main()
