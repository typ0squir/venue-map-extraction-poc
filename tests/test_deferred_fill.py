"""A discarded raw fragment must not permanently veto source-backed filling."""
from dataclasses import replace
import unittest

import cv2
import numpy as np

from test_candidate_support import scene
from venue_map_extraction.candidate_support import restore_deferred_fills
from venue_map_extraction.extractor import Region,_without_text_rows,_boundary_regions,_framed_regions


def retry(image,regions,deferred):
    return restore_deferred_fills(regions,deferred,cv2.cvtColor(image,cv2.COLOR_BGR2HSV),255)


class DeferredFillTests(unittest.TestCase):
    def test_retry_after_normal_filtering_removes_only_the_small_blocker(self):
        image,region=scene();image=cv2.copyMakeBorder(image,0,0,0,100,cv2.BORDER_CONSTANT,value=(255,255,255))
        image[20:80,120:180]=(240,220,205)
        anchor=Region(0,120,20,60,60,np.ones((60,60),np.uint8))
        inner=Region(0,47,47,6,6,np.ones((6,6),np.uint8))
        hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);pending=[];diagnostics=[]
        kept,_=_without_text_rows([region,inner,anchor],hsv,255,
            deferred_regions=pending,protection_diagnostics=diagnostics)
        self.assertEqual(len(pending),1);self.assertIs(pending[0],region)
        self.assertTrue(diagnostics[0]['restorationBlockedByOtherCandidate'])
        self.assertEqual(len(kept),3)
        kept,scale=_boundary_regions(kept,60,hsv,255)
        kept,_,_=_framed_regions(kept,hsv,255,scale)
        self.assertEqual(len(kept),2)
        original=[r.mask.copy() for r in kept]
        result,repairs=restore_deferred_fills(kept,pending,hsv,255)
        self.assertEqual(len(repairs),1);self.assertEqual(len(result),2)
        self.assertTrue(result[0].mask.all())
        self.assertIs(result[1],kept[1])
        for r,mask in zip(kept,original):np.testing.assert_array_equal(r.mask,mask)

    def test_surviving_inner_candidate_still_blocks_filling(self):
        image,region=scene();inner=Region(0,47,47,6,6,np.ones((6,6),np.uint8))
        for other_color in [0,1]:
            with self.subTest(color=other_color):
                other=replace(inner,color=other_color)
                result,repairs=retry(image,[region,other],[region])
                self.assertEqual(repairs,[])
                self.assertIs(result[0],region);self.assertIs(result[1],other)

    def test_candidate_added_by_later_frame_stage_is_not_overwritten(self):
        image,region=scene()
        frame=Region(-1,47,47,6,6,np.ones((6,6),np.uint8),framed=True)
        result,repairs=retry(image,[region,frame],[region])
        self.assertEqual(repairs,[]);self.assertIs(result[0],region);self.assertIs(result[1],frame)

    def test_discarded_candidate_is_not_recreated(self):
        image,region=scene()
        self.assertEqual(retry(image,[],[region]),([],[]))

    def test_unqueued_or_changed_bounds_and_color_do_not_get_filled(self):
        image,region=scene()
        for pending in [[],[replace(region,x=19)],[replace(region,w=59)],[replace(region,color=1)]]:
            with self.subTest(pending=bool(pending)):
                result,repairs=retry(image,[region],pending)
                self.assertEqual(repairs,[]);self.assertIs(result[0],region)

    def test_source_evidence_is_rechecked_after_deferral(self):
        image,region=scene()
        for kind in ['courtyard','divider','frame']:
            with self.subTest(kind=kind):
                altered=image.copy()
                if kind=='courtyard':altered[42:58,43:57]=255
                if kind=='divider':altered[49:51,20:80]=0
                if kind=='frame':cv2.rectangle(altered,(34,34),(66,65),(0,0,0),2)
                result,repairs=retry(altered,[region],[region])
                self.assertEqual(repairs,[]);self.assertIs(result[0],region)

    def test_success_preserves_metadata_source_and_original_masks(self):
        for scale in [.75,1,2]:
            for color in [(240,220,205),(205,240,220),(200,220,245)]:
                image,region=scene(color,scale)
                source=cv2.imdecode(cv2.imencode('.jpg',image,[cv2.IMWRITE_JPEG_QUALITY,80])[1],cv2.IMREAD_COLOR)
                with self.subTest(scale=scale,color=color):
                    original=region.mask.copy();source_before=source.copy()
                    result,repairs=retry(source,[region],[region])
                    self.assertEqual(len(repairs),1)
                    self.assertTrue(result[0].mask.all())
                    for field in ['color','x','y','w','h','framed']:self.assertEqual(getattr(result[0],field),getattr(region,field))
                    np.testing.assert_array_equal(region.mask,original)
                    np.testing.assert_array_equal(source,source_before)
                    self.assertEqual(repairs[0]['filledPixels'],int((original==0).sum()))

    def test_repeated_retry_is_idempotent(self):
        image,region=scene()
        once,repairs=retry(image,[region],[region]);self.assertEqual(len(repairs),1)
        twice,repairs=retry(image,once,[region])
        self.assertEqual(repairs,[]);self.assertIs(twice[0],once[0])


if __name__=='__main__':unittest.main()
