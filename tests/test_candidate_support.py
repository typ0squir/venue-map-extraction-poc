"""Source evidence separates text-damaged stands from glyphs and fill fragments."""
import unittest

import cv2
import numpy as np

from support import evaluate
from venue_map_extraction import extract_map
from venue_map_extraction.extractor import Region, _without_text_rows


def scene(color=(240,220,205), scale=1):
    image=np.full((100,100,3),255,np.uint8)
    image[20:80,20:80]=color
    cv2.putText(image,'B19',(28,54),cv2.FONT_HERSHEY_SIMPLEX,.6,(20,20,20),2,cv2.LINE_AA)
    # Simulate a sparse irregular color-cluster component inside a printed
    # rectangle. The source still has the full fill; the old text filter drops it.
    mask=np.zeros((60,60),np.uint8)
    cv2.polylines(mask,[np.array([[0,30],[30,0],[59,30],[30,59]])],True,1,8)
    image=cv2.resize(image,None,fx=scale,fy=scale,interpolation=cv2.INTER_NEAREST)
    mask=cv2.resize(mask,None,fx=scale,fy=scale,interpolation=cv2.INTER_NEAREST)
    return image,Region(0,round(20*scale),round(20*scale),mask.shape[1],mask.shape[0],mask)


def filter_candidates(image,regions):
    diagnostics=[]
    kept,rejected=_without_text_rows(regions,cv2.cvtColor(image,cv2.COLOR_BGR2HSV),255,
                                     protection_diagnostics=diagnostics)
    return kept,rejected,diagnostics


class CandidateSupportTests(unittest.TestCase):
    def test_source_backed_stand_survives_at_multiple_scales_colors_and_jpeg(self):
        for scale in [.75,1,2]:
            for color in [(240,220,205),(205,240,220),(200,220,245)]:
                image,region=scene(color,scale)
                for quality in [None,80]:
                    with self.subTest(scale=scale,color=color,quality=quality):
                        source=image if quality is None else cv2.imdecode(cv2.imencode('.jpg',image,
                            [cv2.IMWRITE_JPEG_QUALITY,quality])[1],cv2.IMREAD_COLOR)
                        original_mask=region.mask.copy();original_source=source.copy()
                        self.assertEqual(_without_text_rows([region]),([],1))
                        kept,rejected,diagnostics=filter_candidates(source,[region])
                        self.assertEqual((len(kept),rejected),(1,0))
                        self.assertTrue(kept[0].mask.all())
                        self.assertEqual((kept[0].x,kept[0].y,kept[0].w,kept[0].h),
                                         (region.x,region.y,region.w,region.h))
                        np.testing.assert_array_equal(region.mask,original_mask)
                        np.testing.assert_array_equal(source,original_source)
                        self.assertEqual(diagnostics[0]['filledPixels'],int((original_mask==0).sum()))

    def assert_not_protected(self,image,region):
        self.assertEqual(filter_candidates(image,[region]),([],1,[]))

    def test_colored_glyph_on_white_has_no_enclosing_fill(self):
        image,region=scene();image[:]=255
        image[20:80,20:80][region.mask>0]=(240,220,205)
        self.assert_not_protected(image,region)

    def test_dark_blue_background_is_not_black_lettering(self):
        image,region=scene((195,50,5))
        image[20:80,20:80]=(195,50,5)
        # The old global dark-pixel threshold classifies this whole fill as ink.
        image[20:80,20:50]=(180,45,5)
        self.assert_not_protected(image,region)

    def test_fragment_of_a_larger_fill_is_not_a_complete_stand(self):
        for side in ['top','bottom','left','right']:
            with self.subTest(side=side):
                image,region=scene()
                if side=='top':image[:20,20:80]=(240,220,205)
                if side=='bottom':image[80:,20:80]=(240,220,205)
                if side=='left':image[20:80,:20]=(240,220,205)
                if side=='right':image[20:80,80:]=(240,220,205)
                self.assert_not_protected(image,region)

    def test_white_neutral_and_contrasting_inserts_remain_unfilled(self):
        for color in [(255,255,255),(150,150,150),(20,140,20)]:
            with self.subTest(color=color):
                image,region=scene();image[42:58,43:57]=color
                self.assert_not_protected(image,region)

    def test_internal_enclosure_is_not_a_label(self):
        image,region=scene();cv2.rectangle(image,(34,34),(66,65),(0,0,0),2)
        self.assert_not_protected(image,region)

    def test_traversing_divider_is_not_erased(self):
        for vertical in [False,True]:
            with self.subTest(vertical=vertical):
                image,region=scene()
                if vertical:image[20:80,49:51]=0
                else:image[49:51,20:80]=0
                self.assert_not_protected(image,region)

    def test_retained_inner_candidate_blocks_restoration_without_mutation(self):
        image,region=scene()
        inner=Region(0,47,47,6,6,np.ones((6,6),np.uint8))
        old=region.mask.copy()
        kept,rejected,diagnostics=filter_candidates(image,[region,inner])
        self.assertEqual((len(kept),rejected),(2,0))
        self.assertIs(kept[0],region);self.assertIs(kept[1],inner)
        np.testing.assert_array_equal(region.mask,old)
        self.assertTrue(diagnostics[0]['restorationBlockedByOtherCandidate'])
        self.assertEqual(diagnostics[0]['filledPixels'],0)

    def test_well_formed_retained_candidate_is_not_rewritten(self):
        image,region=scene();region.mask[:]=1
        kept,rejected,diagnostics=filter_candidates(image,[region])
        self.assertIs(kept[0],region)
        self.assertEqual((rejected,diagnostics),(0,[]))

    def test_neighboring_labeled_stands_keep_a_one_pixel_white_aisle(self):
        image=np.full((160,210,3),255,np.uint8);truth=[]
        for x in [30,91]:
            image[40:100,x:x+60]=(240,220,205)
            cv2.putText(image,'B19',(x+8,74),cv2.FONT_HERSHEY_SIMPLEX,.6,(20,20,20),2,cv2.LINE_AA)
            mask=np.zeros(image.shape[:2],np.uint8);mask[40:100,x:x+60]=255;truth.append(mask)
        data=extract_map(image,unit_pixels=60,partition_mode='boundaries')
        result=evaluate(data,truth)
        self.assertEqual((result['predicted'],result['matchedAt85'],result['overlapPixels']),(2,2,0))


if __name__=='__main__':unittest.main()
