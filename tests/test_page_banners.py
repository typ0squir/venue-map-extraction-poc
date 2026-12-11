"""A gradient title band needs full source continuity, text and page context."""
from copy import deepcopy
import unittest
import cv2
import numpy as np
from test_drawing_clutter import data_for
from venue_map_extraction.page_banners import banner_rejections,filter_page_banners


def banner(*,text=True,gradient=True,y=30,width=1000):
    image=np.full((700,1000,3),255,np.uint8);hsv=np.zeros((70,width,3),np.uint8)
    hsv[:,:,0]=np.linspace(5,110,width).astype(np.uint8) if gradient else 60
    hsv[:,:,1]=180;hsv[:,:,2]=220
    image[y:y+70,:width]=cv2.cvtColor(hsv,cv2.COLOR_HSV2BGR)
    if text:cv2.putText(image,'PRODUCT DIRECTORY',(80,y+48),0,1.1,(255,255,255),2,cv2.LINE_AA)
    boxes=[[i*125,y,125,70] for i in range(width//125)]
    return image,data_for(boxes)


class PageBannerTests(unittest.TestCase):
    def test_gradient_slices_are_one_source_title_band(self):
        image,data=banner();found=banner_rejections(image,data)
        self.assertEqual(set(found),set(range(8)))
        self.assertTrue(all(v['reason']=='continuous_gradient_title_band' for v in found.values()))

    def test_text_gradient_full_span_and_margin_context_are_all_required(self):
        for kwargs in [dict(text=False),dict(gradient=False),dict(width=875),dict(y=300)]:
            image,data=banner(**kwargs);self.assertEqual(banner_rejections(image,data),{},kwargs)

    def test_black_separators_and_white_gaps_are_not_bridged(self):
        for color in [(0,0,0),(255,255,255)]:
            image,data=banner();image[30:100,495:505]=color
            self.assertEqual(banner_rejections(image,data),{})

    def test_adjacent_solid_colors_are_not_a_smooth_gradient(self):
        image,data=banner()
        for i in range(8):
            color=cv2.cvtColor(np.array([[[i*14+5,180,220]]],np.uint8),cv2.COLOR_HSV2BGR)[0,0].tolist()
            image[30:100,i*125:(i+1)*125]=color
        cv2.putText(image,'PRODUCT DIRECTORY',(80,78),0,1.1,(255,255,255),2,cv2.LINE_AA)
        self.assertEqual(banner_rejections(image,data),{})

    def test_independently_framed_stand_inside_title_band_survives(self):
        image,data=banner();box=[750,40,100,50]
        cv2.rectangle(image,(750,40),(850,90),(0,0,0),2)
        real=data_for([box])['booths'][0];real['id']='real';data['booths'].append(real)
        self.assertNotIn(8,banner_rejections(image,data))

    def test_white_margin_scale_brightness_and_jpeg_preserve_band_evidence(self):
        image,data=banner()
        variants=[('scale',cv2.resize(image,None,fx=.8,fy=.8,interpolation=cv2.INTER_AREA)),
                  ('bright',np.rint(image*.8).astype(np.uint8)),
                  ('jpeg',cv2.imdecode(cv2.imencode('.jpg',image,[cv2.IMWRITE_JPEG_QUALITY,90])[1],1)),
                  ('margin',cv2.copyMakeBorder(image,11,7,13,9,cv2.BORDER_CONSTANT,value=(255,255,255)))]
        for name,im in variants:
            d=deepcopy(data)
            if name=='scale':d['hall']['unitSizePixels']=.8
            if name=='margin':d['hall']['originPixels']=[13,11]
            self.assertEqual(len(banner_rejections(im,d)),8,name)

    def test_vertical_rotated_title_band_is_supported(self):
        image,data=banner();rotated=cv2.rotate(image,cv2.ROTATE_90_CLOCKWISE)
        boxes=[[700-b['y']-b['height'],b['x'],b['height'],b['width']] for b in data['booths']]
        self.assertEqual(len(banner_rejections(rotated,data_for(boxes))),8)

    def test_selection_preserves_input_hall_ids_geometry_and_remaps_diagnostics(self):
        image,data=banner();data['booths'].append(data_for([[400,400,80,60]])['booths'][0]);data['booths'][-1]['id']='keep'
        data['diagnostics']['shadowFrameAdditions']=[dict(candidateIndex=8,finalPredictionIndex=8,boothId='keep')]
        data['diagnostics']['oldEvidence']=[dict(finalPredictionIndex=0,adjustedBoothFinalIndex=8)]
        original=deepcopy(data);result=filter_page_banners(image,data)
        self.assertEqual(data,original);self.assertEqual(result['hall'],original['hall'])
        self.assertEqual(result['booths'],original['booths'][8:])
        self.assertEqual(result['diagnostics']['shadowFrameAdditions'][0]['finalPredictionIndex'],0)
        self.assertIsNone(result['diagnostics']['oldEvidence'][0]['finalPredictionIndex'])
        self.assertEqual(result['diagnostics']['oldEvidence'][0]['adjustedBoothFinalIndex'],0)
        self.assertEqual(filter_page_banners(image,result),result)


if __name__=='__main__':unittest.main()
