"""Source-only rejection must not trade real booths for fewer drawing labels."""
from copy import deepcopy
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from support import fixture, layouts
from venue_map_extraction import extract_map, ExtractionError
from venue_map_extraction.drawing_clutter import (
    drawing_rejections, filter_drawing_clutter, _callout, _artwork,
)


def data_for(boxes, areas=None):
    return dict(hall=dict(unitSizePixels=1, originPixels=[0, 0], cols=1000, rows=700),
                booths=[dict(id=f'original_{i}', x=x, y=y, width=w, height=h,
                             areaUnits=w*h if areas is None else areas[i],
                             polygons=[[[0, 0], [w, 0], [w, h], [0, h]]],
                             name='preserved', color='#abcdef')
                        for i, (x, y, w, h) in enumerate(boxes)], diagnostics={})


def panel(*, leader=True, stub=True, fill=(250, 235, 225)):
    image=np.full((700, 1000, 3), 255, np.uint8)
    cv2.rectangle(image, (300, 140), (480, 240), fill, -1)
    cv2.rectangle(image, (300, 140), (480, 240), (140, 140, 140), 3)
    cv2.putText(image, 'ABC', (320, 202), cv2.FONT_HERSHEY_SIMPLEX, 1.2,
                (110, 110, 110), 3, cv2.LINE_AA)
    if leader:cv2.line(image, (230, 240), (275, 165), (140, 140, 140), 3)
    if stub:cv2.line(image, (275, 165), (290, 165), (140, 140, 140), 3)
    return image, [300, 140, 180, 100]


class DrawingClutterTests(unittest.TestCase):
    def test_dimension_zeros_touching_other_hue_are_text(self):
        image=np.full((700, 1000, 3), 255, np.uint8)
        cv2.putText(image, '3,000', (100, 200), cv2.FONT_HERSHEY_SIMPLEX, 1,
                    (90, 235, 90), 2, cv2.LINE_AA)
        green=(cv2.cvtColor(image, cv2.COLOR_BGR2HSV)[:, :, 1]>40).astype(np.uint8)
        _, _, stats, _=cv2.connectedComponentsWithStats(green, 8)
        glyphs=[s for s in stats[1:] if s[3]>10]
        # A differently colored dimension line joins the glyphs in a combined
        # ink mask. Hue-separated context must still recognize the text row.
        cv2.line(image, (80, 198), (240, 198), (50, 50, 240), 1)
        boxes=[list(map(int, s[:4])) for s in glyphs]
        data=data_for(boxes, [int(s[4]) for s in glyphs])
        found=drawing_rejections(image, data)
        self.assertEqual(set(found), set(range(len(boxes))))
        self.assertEqual({v['reason'] for v in found.values()}, {'chromatic_text_line'})

    def test_small_solid_and_labeled_booth_rows_survive(self):
        image=np.full((700, 1000, 3), 255, np.uint8);boxes=[]
        for i in range(6):
            x=70+i*35
            cv2.rectangle(image, (x, 150), (x+25, 175), (80, 230, 80), -1)
            boxes.append([x, 150, 25, 25])
            if i%2:cv2.putText(image, str(i), (x+4, 168), 0, .4, (0, 0, 0), 1)
        self.assertEqual(drawing_rejections(image, data_for(boxes)), {})

    def test_panel_requires_label_tint_and_bent_leader(self):
        for leader, stub, fill, expected in [
            (True, True, (250, 235, 225), True),
            (False, True, (250, 235, 225), False),
            (True, False, (250, 235, 225), False),
            (True, True, (255, 255, 255), False),
        ]:
            with self.subTest(leader=leader, stub=stub, fill=fill):
                image, box=panel(leader=leader, stub=stub, fill=fill)
                self.assertEqual(_callout(cv2.cvtColor(image, cv2.COLOR_BGR2HSV), 255, box) is not None, expected)
        image, box=panel();image[145:236, 305:476]=(250, 235, 225)
        self.assertIsNone(_callout(cv2.cvtColor(image, cv2.COLOR_BGR2HSV), 255, box))

    def test_irregular_fills_with_internal_labels_are_not_colored_text(self):
        image=np.full((700, 1000, 3),255,np.uint8);boxes=[]
        for i in range(3):
            x=100+i*180
            points=np.array([[x,140],[x+130,140],[x+130,185],
                             [x+100,185],[x+100,210],[x,210]],np.int32)
            cv2.fillPoly(image,[points],(100,220,230))
            cv2.putText(image,'B3',(x+25,180),0,1,(0,0,0),2,cv2.LINE_AA)
            boxes.append([x,140,130,70])
        # Damaged exported fills/holes have low occupancy but their labels and
        # source background remain visible. They must stay for later repair.
        self.assertEqual(drawing_rejections(image,data_for(boxes,[5000]*3)),{})

    def test_panel_scales_translates_and_survives_jpeg(self):
        image, box=panel()
        for scale in [.75, 1.5]:
            with self.subTest(scale=scale):
                source=cv2.resize(image, None, fx=scale, fy=scale)
                source=cv2.copyMakeBorder(source, 23, 11, 37, 17, cv2.BORDER_CONSTANT, value=(255, 255, 255))
                source=cv2.imdecode(cv2.imencode('.jpg', source, [cv2.IMWRITE_JPEG_QUALITY, 90])[1], 1)
                x, y, w, h=box;box2=[x*scale+37, y*scale+23, w*scale, h*scale]
                self.assertIsNotNone(_callout(cv2.cvtColor(source, cv2.COLOR_BGR2HSV), 255, box2))

    def test_artwork_needs_original_edge_contact_and_protects_labels(self):
        image=np.full((700, 1000, 3), 255, np.uint8)
        points=np.array([[0, 20], [90, 20], [90, 90], [20, 90]], np.int32)
        cv2.fillPoly(image, [points], (220, 160, 100))
        box=[0, 20, 90, 70];booth=data_for([box], [5000])['booths'][0]
        self.assertIsNotNone(_artwork(cv2.cvtColor(image, cv2.COLOR_BGR2HSV), 255, box, booth))
        # Near-edge ink is insufficient even if dilation would reach the edge.
        shifted=np.full_like(image, 255);shifted[:, 2:]=image[:, :-2]
        self.assertIsNone(_artwork(cv2.cvtColor(shifted, cv2.COLOR_BGR2HSV), 255, [2, 20, 90, 70], booth))
        cv2.putText(image, 'AB', (30, 60), 0, .6, (0, 0, 0), 2, cv2.LINE_AA)
        self.assertIsNone(_artwork(cv2.cvtColor(image, cv2.COLOR_BGR2HSV), 255, box, booth))

    def test_original_artwork_contact_on_each_image_edge(self):
        image=np.full((300,400,3),255,np.uint8)
        cv2.fillPoly(image,[np.array([[0,20],[90,20],[90,90],[20,90]],np.int32)],(220,160,100))
        for turns in range(4):
            rotated=np.ascontiguousarray(np.rot90(image,turns))
            box=list(cv2.boundingRect((rotated[:,:,0]<255).astype(np.uint8)))
            booth=data_for([box],[5000])['booths'][0]
            with self.subTest(edge=turns):
                self.assertIsNotNone(_artwork(cv2.cvtColor(rotated,cv2.COLOR_BGR2HSV),255,box,booth))

    def test_blank_rectangular_booth_at_edge_is_preserved(self):
        image=np.full((700, 1000, 3), 255, np.uint8)
        image[20:90, :90]=(220, 160, 100)
        self.assertEqual(drawing_rejections(image, data_for([[0, 20, 90, 70]])), {})

    def test_selection_preserves_source_metadata_and_is_idempotent(self):
        image, box=panel();data=data_for([box, [600, 400, 90, 70]])
        image[400:470, 600:690]=(220, 160, 100)
        data['diagnostics']['outlinedBoothAdditions']=[dict(candidateIndex=i) for i in range(2)]
        before=deepcopy(data);pixels=image.copy()
        result=filter_drawing_clutter(image, data)
        self.assertEqual(data, before);np.testing.assert_array_equal(image, pixels)
        self.assertEqual(result['hall'], data['hall'])
        self.assertEqual(result['booths'], data['booths'][1:])
        self.assertEqual(result['diagnostics']['drawingClutterRetainedIndices'], [1])
        self.assertEqual([a['finalPredictionIndex'] for a in result['diagnostics']['outlinedBoothAdditions']], [None, 0])
        self.assertEqual(filter_drawing_clutter(image, result), result)

    def test_no_candidates_after_final_filter_is_explicit_failure(self):
        image, _=fixture(layouts()[0], text=True)
        with patch('venue_map_extraction.extractor.filter_drawing_clutter',
                   side_effect=lambda image, data:dict(data, booths=[])):
            with self.assertRaisesRegex(ExtractionError, 'drawing clutter'):extract_map(image)


if __name__=='__main__':unittest.main()
