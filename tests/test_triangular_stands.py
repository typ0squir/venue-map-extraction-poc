"""Independent stand fixtures with different ink, spacing and numbers."""
from copy import deepcopy
import json
import unittest

import cv2
import numpy as np

import support
from test_outlined_booths import empty_data
from venue_map_extraction import extract_map, ExtractionError
from venue_map_extraction.render import booth_mask
from venue_map_extraction.triangular_stands import find_triangular_stands, reconcile_triangular_stands


INK = (30,30,30)
ACCENT = (180,245,65)


def layout(rows=2,cols=3,size=150,labels=4,diagonals=2,highlight=False,stroke=2):
    image = np.full(((size+70)*rows+230,(size+70)*cols+130,3),255,np.uint8)
    panels = []
    for row in range(rows):
        for col in range(cols):
            x = 60+col*(size+70)
            y = 60+row*(size+70)
            panels.append((x,y))
            corners = np.array([[x,y],[x+size,y],[x+size,y+size],[x,y+size]])
            center = corners.mean(0)
            cv2.rectangle(image,(x,y),(x+size,y+size),INK,stroke)
            for i in range(diagonals):
                cv2.line(image,tuple(corners[i]),tuple(corners[i+2]),INK,stroke)
            for i in range(labels):
                pts = np.array([corners[i],corners[(i+1)%4],center])
                if i==0 and highlight:
                    cv2.fillConvexPoly(image,np.int32(pts*.67+pts.mean(0)*.33),ACCENT)
                code = str(670+4*len(panels)+i)
                font = size*.0035
                (w,h),_ = cv2.getTextSize(code,0,font,1)
                origin = np.int32(pts.mean(0)+[-w/2,h/2])
                cv2.putText(image,code,tuple(origin),0,font,INK,1)
    return image,panels


def add_box(data,x,y,w,h):
    data['booths'].append(dict(x=x,y=y,width=w,height=h,areaUnits=w*h,
        id='old_'+str(len(data['booths'])),color='#abdc23',name='',description=''))


def add_key(image,data,with_text=True,color=ACCENT):
    y = image.shape[0]-100
    cv2.fillConvexPoly(image,np.int32([[50,y+65],[90,y],[130,y+65]]),color)
    if with_text:
        cv2.putText(image,'Premier Exhibitor',(160,y+42),0,.75,INK,2)
    add_box(data,50,y,81,66)


class TriangularStandTests(unittest.TestCase):
    def test_shared_intersection_and_area_after_serialization(self):
        image,panels = layout()
        for unit in (1,16.17,66.25):
            data = empty_data(image,unit)
            data['hall']['originPixels'] = [.375,.25]
            result = json.loads(json.dumps(reconcile_triangular_stands(image,data)))
            self.assertEqual(len(result['booths']),24)
            self.assertEqual(result['hall'],data['hall'])
            self.assertEqual(reconcile_triangular_stands(image,result),result)
            coverage = np.zeros(image.shape[:2],np.uint16)
            for b in result['booths']:
                coverage += booth_mask(b,image.shape[:2],unit,data['hall']['originPixels'])>0
            self.assertEqual(coverage.max(),1)
            for x,y in panels:
                self.assertTrue(coverage[y+1:y+150,x+1:x+150].all())
            for j,(x,y) in enumerate(panels):
                for i in range(4):
                    b = result['booths'][j*4+i]
                    self.assertAlmostEqual(b['areaUnits']*unit**2,150**2/4,delta=1)
                    points = (np.array(b['polygons'][0])+[b['x'],b['y']])*unit+[.375,.25]
                    np.testing.assert_allclose(points[-1],[x+75.5,y+75.5],atol=.001)

    def test_repeated_labels_sizes_and_rotations(self):
        for size in (118,175):
            image,_ = layout(size=size,labels=3)
            for k in range(4):
                frames = find_triangular_stands(np.rot90(image,k).copy())
                self.assertEqual(len(frames),6)
                for f in frames:
                    self.assertEqual({p['side'] for p in f['faces']},{(i-k)%4 for i in range(3)})

    def test_isolated_or_blank_symbols_do_not_trigger(self):
        for config in (dict(rows=1,cols=2),dict(labels=0),dict(labels=2),
                       dict(diagonals=1),dict(diagonals=0)):
            image,_ = layout(**config)
            data = empty_data(image)
            self.assertIs(reconcile_triangular_stands(image,data),data)

    def test_missing_wall_does_not_invent_a_panel(self):
        image,panels = layout()
        x,y = panels[0]
        image[y+20:y+110,x-3:x+3] = 255
        frames = find_triangular_stands(image)
        self.assertEqual(len(frames),5)

    def test_walls_can_continue_beyond_side_edges(self):
        image,panels = layout(labels=3)
        for x,y in panels:
            cv2.line(image,(x,y-25),(x,y+180),INK,2)
        self.assertEqual(sum(len(f['faces']) for f in find_triangular_stands(image)),18)

    def test_colored_cross_over_label_is_not_a_divider(self):
        image,panels = layout()
        for x,y in panels:
            for d in (-1,1):
                cv2.line(image,(x+63,y+25-11*d),(x+87,y+25+11*d),(10,20,240),2)
        self.assertEqual(sum(len(f['faces']) for f in find_triangular_stands(image)),24)

    def test_manual_scale_and_auto_fallback(self):
        image,_ = layout()
        result = extract_map(image)
        self.assertEqual(result['diagnostics']['pitchMethod'],'triangle_frame_pitch')
        self.assertEqual(len(result['booths']),24)
        result = extract_map(image,unit_pixels=27.5,unit_meters=2)
        self.assertEqual(result['hall']['unitSizePixels'],27.5)
        self.assertEqual(result['hall']['unitSizeMeters'],2)
        self.assertEqual(len(result['booths']),24)
        for mode in ('grid','boundaries'):
            with self.assertRaises(ExtractionError):
                extract_map(image,partition_mode=mode)

    def test_blocked_frame_keeps_both_previous_records(self):
        image,panels = layout(highlight=True)
        data = empty_data(image,1)
        x,y = panels[0]
        add_box(data,x+36,y+10,77,36)
        add_box(data,x+44,y+88,23,35)
        data['booths'][1]['id']='triangle_0'
        saved = deepcopy(data)
        result = reconcile_triangular_stands(image,data)
        self.assertEqual(data,saved)
        self.assertEqual(result['booths'][:2],saved['booths'])
        self.assertEqual(len({b['id'] for b in result['booths']}),22)
        self.assertFalse(result['diagnostics']['triangleRejections'])

    def test_remap_only_replaced_highlights(self):
        image,panels = layout(highlight=True)
        data = empty_data(image,1)
        x,y = panels[0]
        add_box(data,x+36,y+10,77,36)
        add_box(data,4,7,35,30)
        data['diagnostics']['outlinedBoothAdditions'] = [
            dict(finalPredictionIndex=0),dict(finalPredictionIndex=1,adjustedBoothFinalIndex=0)]
        result = reconcile_triangular_stands(image,data)
        self.assertEqual(result['booths'][0],data['booths'][1])
        self.assertEqual(result['diagnostics']['outlinedBoothAdditions'],
                         [dict(finalPredictionIndex=None),dict(finalPredictionIndex=0,adjustedBoothFinalIndex=None)])
        self.assertEqual(result['diagnostics']['outlinedBoothsRetained'],1)
        self.assertEqual(result['diagnostics']['triangleRejections'][0]['reason'],'inset_highlight')

    def test_outside_key_requires_matching_ink_and_neighboring_text(self):
        for text,color,remove in [(True,ACCENT,True),(False,ACCENT,False),(True,(0,170,245),False)]:
            image,_ = layout(highlight=True)
            data = empty_data(image,1)
            add_key(image,data,text,color)
            result = reconcile_triangular_stands(image,data)
            self.assertEqual(len(result['booths']),24 if remove else 25)
            if remove:
                self.assertEqual(result['diagnostics']['triangleRejections'][0]['reason'],'highlight_key')
            else:
                self.assertEqual(result['booths'][0],data['booths'][0])

    def test_unrelated_solid_stands_are_preserved(self):
        image,_ = layout(highlight=True)
        data = empty_data(image,1)
        add_key(image,data)
        x,y,w,h = 50,image.shape[0]-100,81,66
        image[y:y+h,x:x+w] = ACCENT
        result = reconcile_triangular_stands(image,data)
        self.assertEqual(result['booths'][0],data['booths'][0])

    def test_frames_must_fit_hall_bounds(self):
        image,_ = layout()
        data = empty_data(image,1)
        data['hall']['boundsPixels'] = [270,0,490,image.shape[0]]
        result = reconcile_triangular_stands(image,data)
        self.assertEqual(len(result['booths']),16)
        self.assertTrue(all(b['x']>=270 for b in result['booths']))


if __name__=='__main__':
    unittest.main()
