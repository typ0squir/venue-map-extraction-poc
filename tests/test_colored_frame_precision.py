"""Boundary refinement must preserve independent closed parts and visible ink."""
import unittest
import cv2
import numpy as np
from support import ROOT
from venue_map_extraction.colored_frame_reconciliation import _concave_enclosures,_filled_faces
from test_colored_frame_reconciliation import scene


class ColoredPrecisionTests(unittest.TestCase):
    def test_closed_concave_parts_keep_the_gap_and_empty_quadrant(self):
        image=np.full((300,300,3),255,np.uint8)
        for a,b in [((50,50),(110,220)),((116,160),(176,220))]:
            cv2.rectangle(image,a,b,(255,0,255),-1);cv2.rectangle(image,a,b,(0,0,0),3)
        hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);dark=(hsv[:,:,2]<115).astype(np.uint8)
        polygon=np.array([[54,56],[106,56],[106,164],[172,164],[172,216],[54,216]],float)
        result=_concave_enclosures(hsv,dark,polygon,150,60)
        self.assertIsNotNone(result);faces,_=result;self.assertEqual(len(faces),2)
        self.assertLess(min(p[:,0].max() for p in faces),max(p[:,0].min() for p in faces))
        self.assertTrue(all(not (p[:,0].max()>120 and p[:,1].min()<150) for p in faces))
        image[45:225,46:55]=255
        hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV)
        self.assertIsNone(_concave_enclosures(hsv,(hsv[:,:,2]<115).astype(np.uint8),polygon,150,60))

    def test_tinted_frame_excludes_a_wider_printed_panel(self):
        image,data,_=scene()
        cv2.rectangle(image,(30,180),(150,340),(60,60,255),-1)
        cv2.rectangle(image,(30,180),(150,340),(0,0,195),2)
        cv2.line(image,(30,340),(150,340),(0,0,0),3)
        cv2.rectangle(image,(50,195),(130,245),(0,0,255),-1)
        cv2.rectangle(image,(54,199),(126,241),(0,255,255),-1)
        cv2.putText(image,'AB',(58,230),0,.9,(0,0,255),2)
        cv2.rectangle(image,(24,290),(156,330),(0,0,255),3)
        cv2.rectangle(image,(26,292),(154,328),(255,255,255),-1)
        cv2.putText(image,'ABC',(45,319),0,.9,(0,0,255),2)
        data['booths'][7]['color']='#ff3c3c'
        hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);dark=(hsv[:,:,2]<115).astype(np.uint8)
        old=[];new=[]
        _filled_faces(hsv,dark,data,60,old,precision=False)
        _filled_faces(hsv,dark,data,60,new,precision=True)
        refined=[a for a in new if a.get('tinted_frame')]
        self.assertEqual(len(refined),1)
        self.assertGreaterEqual(refined[0]['bounds'][0],29)
        self.assertLessEqual(refined[0]['bounds'][2],123)
        self.assertFalse(any(a.get('tinted_frame') for a in old))


if __name__=='__main__':unittest.main()
