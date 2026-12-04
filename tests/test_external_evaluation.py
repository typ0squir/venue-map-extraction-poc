import copy
import json
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from venue_map_extraction.evaluation import evaluate, footprint, intersection, matching_at, validate_annotation


def reference(polygons):
    return dict(map_id='test', split='development', status='reviewed', scope='full_image',
                image='missing.png', image_size=[30,30], image_sha256='unused',
                booths=[dict(id=str(i),polygons=[p]) for i,p in enumerate(polygons)])


class ExternalEvaluationTests(unittest.TestCase):
    def test_matching_finds_two_pairs_when_greedy_would_find_one(self):
        pairs=matching_at(np.array([[.9,.86],[.87,0]]),.85)
        self.assertEqual({(i,j) for i,j,_ in pairs},{(0,1),(1,0)})

    def test_shared_edges_do_not_overlap_and_triangle_is_not_bounding_box(self):
        left=footprint([[[0,0],[10,0],[10,10],[0,10]]],(20,20))
        right=footprint([[[10,0],[20,0],[20,10],[10,10]]],(20,20))
        triangle=footprint([[[0,0],[10,0],[0,10]]],(20,20))
        self.assertEqual(intersection(left,right),0)
        self.assertEqual(left.area,100)
        self.assertTrue(40<=triangle.area<=55)

    def test_merged_prediction_cannot_match_both_booths(self):
        truth=reference([[[0,0],[10,0],[10,10],[0,10]],[[10,0],[20,0],[20,10],[10,10]]])
        data={'hall':{'unitSizePixels':1,'originPixels':[0,0]},'booths':[{'x':0,'y':0,'width':20,'height':10}]}
        m=evaluate(data,truth)
        self.assertEqual(m['thresholds']['0.5']['tp'],1)
        self.assertEqual(m['thresholds']['0.85']['tp'],0)
        self.assertFalse(m['exact_map_pass_at_85'])

    def test_failed_extraction_counts_as_missed_booths(self):
        truth=reference([[[0,0],[10,0],[10,10],[0,10]]])
        m=evaluate(None,truth)
        self.assertEqual(m['thresholds']['0.85']['fn'],1)
        self.assertEqual(m['thresholds']['0.85']['f1'],0)
        self.assertIsNone(m['thresholds']['0.85']['matched_mean_iou'])

    def test_ground_truth_cannot_be_draft_holdout_or_out_of_bounds(self):
        base=reference([[[0,0],[10,0],[10,10],[0,10]]])
        for field,value in [('status','draft'),('split','holdout'),('uncertainties',['ambiguous'])]:
            a=copy.deepcopy(base);a[field]=value
            with self.assertRaises(ValueError):validate_annotation(a,ROOT,False)
        base['booths'][0]['polygons'][0][0]=[-1,0]
        with self.assertRaises(ValueError):validate_annotation(base,ROOT,False)

    def test_runner_rejects_holdout_before_reading_files(self):
        sys.path.insert(0,str(ROOT/'scripts'))
        try:
            from evaluate_development import prepare
            with self.assertRaisesRegex(ValueError,'Holdout execution'):
                prepare({'split':'holdout'})
        finally:
            sys.path.pop(0)

    def test_oversized_prediction_cannot_get_perfect_iou_by_clipping(self):
        truth=reference([[[0,0],[10,0],[10,10],[0,10]]])
        data={'hall':{'unitSizePixels':1,'originPixels':[0,0]},'booths':[{'x':-10,'y':0,'width':20,'height':10}]}
        m=evaluate(data,truth)
        self.assertEqual(m['out_of_bounds_predictions'],1)
        self.assertEqual(m['thresholds']['0.5']['tp'],0)

    def test_all_annotation_records_match_development_manifest(self):
        manifest=json.loads((ROOT/'data/external/manifest.json').read_text(encoding='utf-8'))
        development={e['id']:e for e in manifest['maps'] if e['split']=='development'}
        annotations=list((ROOT/'data/annotations/development').glob('*.json'))
        self.assertEqual({p.stem for p in annotations},set(development))
        for path in annotations:
            a=json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(a['source_sha256'],development[a['map_id']]['sha256'])
            self.assertEqual(a['status'],'reviewed',path.stem)
            masks=validate_annotation(a,ROOT,False)
            self.assertTrue(all(m.area>0 for m in masks))
            for i,mask in enumerate(masks):
                for j,other in enumerate(masks[:i]):
                    self.assertEqual(intersection(mask,other),0,
                        f'{path.stem}: {a["booths"][i]["id"]} overlaps {a["booths"][j]["id"]}')


if __name__=='__main__':unittest.main()
