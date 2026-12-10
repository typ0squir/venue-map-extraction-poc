"""Recover evidence lost to raster quantization without merging nearby stands."""
from copy import deepcopy
import unittest
import cv2
import numpy as np
from support import ROOT
from test_colored_frame_reconciliation import scene as frame_scene
from test_colored_drawing_filter import scene,add
from test_drawing_facilities import pocket_scene
from venue_map_extraction.colored_frame_reconciliation import reconcile_colored_frames
from venue_map_extraction.drawing_edges import filter_drawing_edges
from venue_map_extraction.drawing_facilities import _door_arcs,filter_drawing_facilities


def inset_scene(kind='normal'):
    image,data,_=frame_scene()
    image[175:355,25:156]=255
    cv2.rectangle(image,(30,180),(90,350),(255,255,0),-1)
    image[300:350,31:90]=255
    cv2.rectangle(image,(30,180),(90,350),(0,0,0),2)
    cv2.rectangle(image,(31,303),(93,349),(0,0,255),-1)
    cv2.rectangle(image,(34,306),(90,346),(0,255,255),-1)
    cv2.putText(image,'AB',(38,336),0,.8,(0,0,255),2)
    body=deepcopy(data['booths'][7]);body.update(id='body',x=32,y=182,width=56,height=118,color='#00ffff',areaUnits=56*118,polygons=[[[0,0],[56,0],[56,118],[0,118]]])
    label=deepcopy(body);label.update(id='label',x=34,y=306,width=56,height=40,color='#ffff00',areaUnits=56*40,polygons=[[[0,0],[56,0],[56,40],[0,40]]])
    data['booths'][7:11]=[body,label]
    if kind=='missing_frame':image[177:183,27:94]=255
    if kind=='divider':cv2.line(image,(30,301),(92,301),(0,0,0),3)
    if kind=='misaligned':
        panel=image[303:350,31:94].copy();image[303:350,31:94]=255;image[303:350,61:124]=panel
        label['x']+=30
    return image,data


def parallel_wall_scene(straight=True,shift=0):
    image,data=scene();yellow=(0,255,255);orange=(0,128,255)
    if straight:
        for x in [741,754]:cv2.line(image,(x,700),(x,735),yellow,2)
        cv2.line(image,(741,700),(754,700),yellow,2)
    else:
        cv2.polylines(image,[np.array([[741,700],[754,709],[741,718],[754,727],[741,735]])],False,yellow,2)
    x,y=750+shift,716
    cv2.ellipse(image,(x,y),(20,20),0,0,90,orange,2)
    cv2.line(image,(x,y),(x+20,y),orange,2);cv2.line(image,(x,y),(x,y+20),orange,2)
    add(data,(741,704,11,14),'#37bebe')
    return image,data


class JpegDrawingRecoveryTests(unittest.TestCase):
    def test_sparse_caption_ring_uses_shared_source_frame(self):
        image,data=inset_scene();notes=[]
        result=reconcile_colored_frames(data,image,observations=notes)
        self.assertEqual([b['id'] for b in result['booths'] if b['id'] in ['body','label']],['body'])
        changed=next(c for c in result['diagnostics']['coloredFrameReconciliations'] if c['retainedId']=='body')
        self.assertIn('frame_supported_adjacency',changed['sourceEvidence']['caption_inserts'][0])
        self.assertGreater(next(b for b in result['booths'] if b['id']=='body')['height'],155)

    def test_missing_shared_frame_does_not_expand_body(self):
        image,data=inset_scene('missing_frame');result=reconcile_colored_frames(data,image)
        self.assertIn(data['booths'][7],result['booths']);self.assertIn(data['booths'][8],result['booths'])

    def test_dark_divider_preserves_separate_units(self):
        image,data=inset_scene('divider');result=reconcile_colored_frames(data,image)
        body=next(b for b in result['booths'] if b['id']=='body')
        self.assertLess(body['y']+body['height'],data['booths'][8]['y'])
        self.assertIn(data['booths'][8],result['booths'])

    def test_offset_caption_is_not_associated_with_nearby_body(self):
        image,data=inset_scene('misaligned');result=reconcile_colored_frames(data,image)
        self.assertIn(data['booths'][7],result['booths']);self.assertIn(data['booths'][8],result['booths'])

    def test_caption_adjacency_follows_scale_palette_and_orientation(self):
        for scale,flip,hue in [(1.4,False,40),(1,True,20)]:
            image,data=inset_scene()
            if flip:
                image=cv2.flip(image,0)
                for b in data['booths']:b['y']=image.shape[0]-b['y']-b['height']
            hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);hsv[:,:,0]=(hsv[:,:,0].astype(int)+hue)%180;image=cv2.cvtColor(hsv,cv2.COLOR_HSV2BGR)
            for b in data['booths']:
                rgb=np.array(list(bytes.fromhex(b['color'][1:])),np.uint8).reshape(1,1,3)
                hsv=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV);hsv[:,:,0]=(hsv[:,:,0].astype(int)+hue)%180
                b['color']='#'+''.join(f'{v:02x}' for v in cv2.cvtColor(hsv,cv2.COLOR_HSV2RGB)[0,0])
            image=cv2.resize(image,None,fx=scale,fy=scale,interpolation=cv2.INTER_NEAREST);data['hall']['unitSizePixels']*=scale
            result=reconcile_colored_frames(data,image)
            self.assertNotIn('label',[b['id'] for b in result['booths']])

    def test_recovery_keeps_ids_hall_input_and_final_indices(self):
        image,data=inset_scene();data['diagnostics']['outlinedBoothAdditions']=[dict(finalPredictionIndex=7),dict(finalPredictionIndex=8)];before=deepcopy(data)
        result=reconcile_colored_frames(data,image)
        self.assertEqual(data,before);self.assertEqual(result['hall'],data['hall'])
        self.assertEqual(result['diagnostics']['outlinedBoothsRetained'],1)
        self.assertEqual(reconcile_colored_frames(result,image),result)

    def test_integer_sized_door_arc_survives_fractional_scale_cutoff(self):
        image=np.full((100,130,3),255,np.uint8);color=(0,128,255)
        cv2.ellipse(image,(80,60),(23,14),0,180,270,color,1)
        cv2.line(image,(57,60),(80,60),color,1);cv2.line(image,(80,46),(80,60),color,1)
        arcs=_door_arcs(cv2.cvtColor(image,cv2.COLOR_BGR2HSV),76)
        self.assertTrue(any(a['bounds'][2:]==[24,15] for a in arcs))

    def test_small_triangle_is_not_a_door_arc(self):
        image=np.full((100,130,3),255,np.uint8)
        cv2.polylines(image,[np.array([[57,60],[80,46],[80,60]])],True,(0,128,255),1)
        self.assertFalse(_door_arcs(cv2.cvtColor(image,cv2.COLOR_BGR2HSV),76))

    def test_joined_parallel_wall_strokes_keep_actual_linear_evidence(self):
        image,data=parallel_wall_scene();result=filter_drawing_edges(image,data,overhang=False)
        self.assertEqual(len(result['booths']),30)
        self.assertIn('wall_linear_bounds',result['diagnostics']['drawingEdgeRejections'][0])

    def test_wide_zigzag_has_no_long_straight_wall_core(self):
        image,data=parallel_wall_scene(straight=False)
        self.assertEqual(filter_drawing_edges(image,data,overhang=False),data)

    def test_linear_core_needs_hinge_and_cannot_remove_framed_stand(self):
        for kind in ['shift','frame','protected']:
            image,data=parallel_wall_scene(shift=25 if kind=='shift' else 0)
            if kind=='frame':cv2.rectangle(image,(741,704),(752,718),(0,0,0),2)
            if kind=='protected':data['diagnostics']['coloredFrameReconciliations']=[dict(finalPredictionIndex=30)]
            self.assertEqual(filter_drawing_edges(image,data,overhang=False),data,kind)

    def test_compressed_pocket_preserves_solid_stands(self):
        for solid in [False,True]:
            image,data=pocket_scene(solid=solid)
            ok,encoded=cv2.imencode('.jpg',image,[cv2.IMWRITE_JPEG_QUALITY,90]);self.assertTrue(ok)
            result=filter_drawing_facilities(cv2.imdecode(encoded,1),data,labels=False)
            self.assertEqual(len(result['booths']),32 if solid else 30)


if __name__=='__main__':unittest.main()
