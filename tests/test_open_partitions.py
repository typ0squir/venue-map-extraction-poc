"""Independent open-aisle fixtures use different colors, print and spacing."""
from copy import deepcopy
import unittest

import cv2
import numpy as np

from support import evaluate
from test_outlined_booths import empty_data
from venue_map_extraction import extract_map, ExtractionError
from venue_map_extraction.open_partitions import find_open_partitions, reconcile_open_partitions


def layout(color=(35,170,25), rows=4, closed=False, labels=True, merged=False, highlight=False):
    image = np.full((820, 960, 3), 255, np.uint8)
    truth = []
    for row in range(rows):
        y = 55 + row*180
        xs = [68,158,248,338,428,518]
        if merged and row == 0:
            xs.remove(248)
        cv2.line(image,(xs[0],y),(xs[-1],y),color,1)
        if closed:
            cv2.line(image,(xs[0],y+90),(xs[-1],y+90),color,1)
        for x in xs:
            cv2.line(image,(x,y),(x,y+90),color,1)
        for left,right in zip(xs,xs[1:]):
            if labels:
                cv2.putText(image,'82',(left+5,y+20),0,.68,(0,0,0),2)
                if highlight:
                    cv2.ellipse(image,(left+44,y+52),(38,17),0,0,360,(160,190,245),-1)
                cv2.putText(image,'ABCO',(left+14,y+58),0,.68,(0,0,0),2)
            truth_mask = np.zeros(image.shape[:2], np.uint8)
            truth_mask[y:y+90,left:right] = 255
            truth.append(truth_mask)
    return image,truth


def add_box(data,box):
    x,y,w,h = box
    data['booths'].append(dict(x=x,y=y,width=w,height=h,areaUnits=w*h,
        id=f"old_{len(data['booths'])}",color='#fab328',name='',description=''))


class OpenPartitionTests(unittest.TestCase):
    def test_open_rows_in_both_orientations(self):
        image,truth = layout()
        for k in [0,1,2,3]:
            with self.subTest(k=k):
                moved = np.rot90(image,k).copy()
                result = reconcile_open_partitions(moved,empty_data(moved))
                scores = evaluate(result,[np.rot90(m,k) for m in truth])
                self.assertEqual((scores['matchedAt85'],scores['predicted'],scores['overlapPixels']),(20,20,0))

    def test_no_ink_or_few_rails_do_not_establish_layout(self):
        for opts in [dict(labels=False),dict(rows=2),dict(closed=True),dict(color=(0,0,0))]:
            image,_ = layout(**opts)
            data = empty_data(image)
            self.assertIs(reconcile_open_partitions(image,data),data)

    def test_open_rail_fallback_without_filled_regions(self):
        image,truth = layout()
        result = extract_map(image)
        self.assertEqual(result['diagnostics']['pitchMethod'],'partition_pitch')
        self.assertEqual(evaluate(result,truth)['matchedAt85'],20)
        for mode in ('grid','boundaries'):
            with self.assertRaises(ExtractionError):
                extract_map(image,partition_mode=mode)

    def test_manual_scale_and_meter_override_survive_fallback(self):
        image,truth = layout()
        result = extract_map(image,unit_pixels=24.25,unit_meters=2)
        self.assertEqual(result['hall']['unitSizePixels'],24.25)
        self.assertEqual(result['hall']['unitSizeMeters'],2)
        self.assertEqual(evaluate(result,truth)['matchedAt85'],20)

    def test_contiguous_slots_keep_unpartitioned_company_together(self):
        image,truth = layout(merged=True,color=(149,30,217))
        cv2.putText(image,'83',(295,75),0,.68,(0,0,0),2)
        result = reconcile_open_partitions(image,empty_data(image))
        scores = evaluate(result,truth)
        self.assertEqual((scores['predicted'],scores['matchedAt85']),(19,19))

    def test_blank_faces_are_not_invented(self):
        image,truth = layout()
        image[56:145,69:158] = 255
        result = reconcile_open_partitions(image,empty_data(image))
        self.assertEqual(evaluate(result,truth[1:])['matchedAt85'],19)
        self.assertEqual(len(result['booths']),19)

    def test_occupied_stand_and_hall_preserved(self):
        image,truth = layout()
        data = empty_data(image,unit=1)
        add_box(data,(68,55,90,90))
        data['booths'][0]['id']='partition_0'
        saved = deepcopy(data)
        result = reconcile_open_partitions(image,data)
        self.assertEqual(data,saved)
        self.assertEqual(result['hall'],saved['hall'])
        self.assertEqual(result['booths'][0],saved['booths'][0])
        self.assertEqual(len({b['id'] for b in result['booths']}),20)
        self.assertEqual(evaluate(result,truth)['overlapPixels'],0)
        self.assertEqual(reconcile_open_partitions(image,result),result)

    def test_repeated_letter_highlights_and_indices(self):
        image,truth = layout(highlight=True)
        data = empty_data(image,unit=1)
        for i in range(5):
            add_box(data,(74+90*i,90,77,35))
        add_box(data,(700,400,35,60))
        data['diagnostics']['outlinedBoothAdditions']=[
            dict(finalPredictionIndex=0),dict(finalPredictionIndex=5,adjustedBoothFinalIndex=3)]
        result = reconcile_open_partitions(image,data)
        self.assertEqual(result['booths'][0],data['booths'][5])
        self.assertEqual(result['diagnostics']['outlinedBoothAdditions'],
                         [dict(finalPredictionIndex=None),dict(finalPredictionIndex=0,adjustedBoothFinalIndex=None)])
        self.assertEqual(result['diagnostics']['outlinedBoothsRetained'],1)
        self.assertEqual(evaluate(result,truth)['matchedAt85'],20)
        self.assertEqual(len(result['diagnostics']['openPartitionRejections']),5)

    def test_highlights_do_not_replace_matching_stands_on_reapplication(self):
        image,truth = layout()
        data = empty_data(image,unit=1)
        for x in range(68,518,90):
            patch = image[55:145,x:x+90]
            oval = np.zeros((90,90),np.uint8)
            cv2.ellipse(oval,(45,45),(42,37),0,0,360,1,-1)
            patch[(oval > 0) & (patch[:,:,0] == 255)] = (160,190,245)
            add_box(data,(x,55,90,90))
        result = reconcile_open_partitions(image,data)
        self.assertEqual(result['booths'][:5],data['booths'])
        self.assertEqual(evaluate(result,truth)['matchedAt85'],20)
        self.assertEqual(reconcile_open_partitions(image,result),result)

    def test_long_legend_requires_matching_highlights_in_four_stands(self):
        image,_ = layout(highlight=True)
        data = empty_data(image,unit=1)
        cv2.ellipse(image,(360,767),(165,23),0,0,360,(160,190,245),-1)
        cv2.putText(image,'EXHIBIT LEGEND',(245,775),0,.8,(0,0,0),2)
        add_box(data,(195,744,331,47))
        for i in range(3):
            add_box(data,(74+90*i,90,77,35))
        result = reconcile_open_partitions(image,data)
        self.assertEqual(result['booths'][:4],data['booths'])
        add_box(data,(74+90*3,90,77,35))
        result = reconcile_open_partitions(image,data)
        self.assertEqual(result['diagnostics']['openPartitionRejections'][0]['reason'],'highlight_legend')
        self.assertEqual(len(result['booths']),20)

    def test_corner_artwork_requires_both_gradient_and_neighbors(self):
        image,_ = layout()
        data = empty_data(image,unit=1)
        image[4:95,760:957] = (150,120,85)
        for x in (787,827,867,907):
            image[30:63,x:x+33] = 255
            cv2.circle(image,(x+16,46),15,(150,120,85),-1)
            if x != 907:
                cv2.circle(image,(x+16,46),9,(197,158,111),-1)
            add_box(data,(x,30,33,33))
        result = reconcile_open_partitions(image,data)
        self.assertEqual(result['booths'][0],data['booths'][3])
        self.assertEqual([p['reason'] for p in result['diagnostics']['openPartitionRejections']],
                         ['corner_illustration']*3)
        data['booths'].pop(0)
        result = reconcile_open_partitions(image,data)
        self.assertEqual(result['booths'][:3],data['booths'])

    def test_solid_and_isolated_colored_stands_not_erased(self):
        image,_ = layout()
        data = empty_data(image,unit=1)
        for y in (100,210,320,430):
            image[y:y+56,680:785]=(160,190,245)
            cv2.putText(image,'SHOP',(685,y+34),0,.7,(0,0,0),2)
            add_box(data,(680,y,105,56))
        result = reconcile_open_partitions(image,data)
        self.assertEqual(result['booths'][:4],data['booths'])

    def test_blocked_replacement_keeps_original_caption(self):
        image,_ = layout(highlight=True)
        data = empty_data(image,unit=1)
        for i in range(5):
            add_box(data,(74+90*i,90,77,35))
        add_box(data,(70,63,26,19))
        result = reconcile_open_partitions(image,data)
        self.assertEqual(result['booths'][:2],[data['booths'][0],data['booths'][5]])
        self.assertEqual(len(result['diagnostics']['openPartitionRejections']),4)

    def test_end_of_row_requires_facing_wall_and_print(self):
        image,_ = layout()
        # A full module of rail survives, half a module short of a through-wall.
        image[56:146,518] = 255
        cv2.line(image,(565,0),(565,145),(35,170,25),1)
        image = cv2.copyMakeBorder(image,50,0,0,0,cv2.BORDER_CONSTANT,value=(255,255,255))
        cv2.line(image,(565,15),(565,105),(35,170,25),1)
        self.assertEqual(sum(p['kind']=='short_rail' for p in find_open_partitions(image)),1)
        blank = image.copy()
        blank[106:195,429:565] = 255
        self.assertFalse(any(p['kind']=='short_rail' for p in find_open_partitions(blank)))
        image[:105,565] = 255
        self.assertFalse(any(p['kind']=='short_rail' for p in find_open_partitions(image)))

    def test_spanning_end_requires_merged_space_and_both_caption_rows(self):
        image,_ = layout()
        color = (35,170,25)
        cv2.line(image,(690,80),(690,350),color,1)
        for y in (350,530):
            cv2.line(image,(600,y),(780,y),color,1)
        for y in (373,521):
            for x in (632,703):
                cv2.putText(image,'82',(x,y),0,.7,(0,0,0),2)
        self.assertTrue(any(p['kind']=='terminal_block' for p in find_open_partitions(image)))
        cv2.line(image,(690,350),(690,530),color,1)
        self.assertFalse(any(p['kind']=='terminal_block' for p in find_open_partitions(image)))
        image[351:530,690] = 255
        image[490:529,601:779] = 255
        self.assertFalse(any(p['kind']=='terminal_block' for p in find_open_partitions(image)))

    def test_occluded_stroke_and_missing_divider_are_distinct(self):
        image,_ = layout()
        image[95:108,158] = 0
        self.assertEqual(len(find_open_partitions(image)),20)
        image[56:146,158] = 255
        self.assertEqual(len(find_open_partitions(image)),19)

    def test_symbol_needs_repeated_irregular_shape(self):
        image,_ = layout()
        data = empty_data(image,unit=1)
        for y in (80,210,340,470):
            image[y:y+52,700:708]=(0,150,255)
            for offset in [0,22,44]:
                image[y+offset:y+offset+8,700:734]=(0,150,255)
            add_box(data,(700,y,34,52))
        image[470:522,700:734]=(0,150,255)
        result = reconcile_open_partitions(image,data)
        self.assertEqual(result['booths'][0],data['booths'][3])
        self.assertEqual([p['reason'] for p in result['diagnostics']['openPartitionRejections']],
                         ['repeated_glyph']*3)

    def test_open_diagonal_uses_measured_vertices(self):
        image,truth = layout()
        points = np.array([[643,300],[704,236],[770,303],[707,369]],np.int32)
        cv2.polylines(image,[points],False,(35,170,25),1)
        cv2.putText(image,'BACK',(669,309),0,.8,(0,0,0),2)
        mask = np.zeros(image.shape[:2],np.uint8)
        cv2.fillPoly(mask,[points],1)
        result = reconcile_open_partitions(image,empty_data(image))
        self.assertEqual(evaluate(result,truth+[mask>0])['matchedAt85'],21)
        cv2.line(image,tuple(points[-1]),tuple(points[0]),(35,170,25),1)
        self.assertEqual(len(find_open_partitions(image)),20)


if __name__=='__main__':
    unittest.main()
