"""Compression fringes must not relax the caption, stand or desk safeguards."""
from copy import deepcopy
import unittest
import cv2
import numpy as np
from support import ROOT
from test_registration_counters import counter_scene
from venue_map_extraction.registration_counters import filter_registration_counters


def fringe_scene():
    image,data=counter_scene()
    cv2.rectangle(image,(704,557),(896,597),(0,0,0),-1)
    for top,bottom in [(559,566),(569,576)]:
        cv2.rectangle(image,(706,top),(894,bottom),(255,255,255),-1)
    for n in range(10):
        cx=714+n*19
        cv2.rectangle(image,(cx-4,583),(cx+4,587),(255,255,255),-1)
        cv2.ellipse(image,(cx,587),(4,4),0,0,180,(255,255,255),-1)
    # A quantized antialiasing fringe changes one seat's bounding box at the
    # middle cutoff. Its complete shape remains at either side of that cutoff.
    image[582,805:814]=110
    image[582,805]=120
    return image,data


def jpeg(image,quality):
    ok,encoded=cv2.imencode('.jpg',image,[cv2.IMWRITE_JPEG_QUALITY,quality])
    assert ok
    return cv2.imdecode(encoded,1)


class RegistrationJpegTests(unittest.TestCase):
    def test_quantized_fringe_requires_same_seats_at_both_thresholds(self):
        image,data=fringe_scene()
        result=filter_registration_counters(image,data)
        self.assertEqual(len(result['booths']),30)
        desk=result['diagnostics']['registrationCounterRejections'][0]['desk']
        self.assertEqual(desk['seats'],10)
        self.assertIn('thresholdConsensus',desk)

    def test_one_sided_faint_seats_or_faint_frame_are_preserved(self):
        for kind in ['seats','frame']:
            image,data=counter_scene()
            desk=image[557:587,704:897]
            if kind=='seats':
                desk[np.all(desk==255,axis=2)]=110
            else:
                desk[np.all(desk==0,axis=2)]=120
            self.assertEqual(filter_registration_counters(image,data),data,kind)

    def test_consensus_cannot_replace_missing_caption_rails_or_seats(self):
        for kind in ['caption','rails','seats']:
            image,data=fringe_scene()
            if kind=='caption':image[543:549,710:890]=255
            elif kind=='rails':image[557:577,704:897]=255
            else:image[580:595,700:790]=0
            self.assertEqual(filter_registration_counters(image,data),data,kind)

    def test_numbered_and_confirmed_counters_survive_consensus_path(self):
        for kind in ['black','white','confirmed']:
            image,data=fringe_scene()
            if kind=='confirmed':data['diagnostics']['coloredFrameReconciliations']=[dict(finalPredictionIndex=30)]
            else:cv2.putText(image,'41',(760,530),0,.7,(0,0,0) if kind=='black' else (255,255,255),2)
            self.assertEqual(filter_registration_counters(image,data),data,kind)

    def test_compressed_counter_and_negative_words(self):
        for quality in [90,95]:
            image,data=counter_scene()
            self.assertEqual(len(filter_registration_counters(jpeg(image,quality),data)['booths']),30)
            for word in ['RECREATION','REGULATION','RECEPTION','INFORMATION','GROUP PHARMA','REGISTRAT10N']:
                image,data=counter_scene(word=word)
                self.assertEqual(filter_registration_counters(jpeg(image,quality),data),data,(quality,word))

    def test_clipped_frame_cannot_be_completed_by_crop_border(self):
        image,data=fringe_scene()
        image[594:610,704:897]=0
        self.assertEqual(filter_registration_counters(image,data),data)

    def test_consensus_preserves_survivors_metadata_and_reapplication(self):
        image,data=fringe_scene();before=deepcopy(data)
        data['diagnostics']['outlinedBoothAdditions']=[dict(finalPredictionIndex=9),dict(finalPredictionIndex=30)]
        before=deepcopy(data);pixels=image.copy()
        result=filter_registration_counters(image,data)
        self.assertEqual(result['booths'],before['booths'][:30])
        self.assertEqual(result['hall'],before['hall'])
        self.assertEqual(result['diagnostics']['outlinedBoothsRetained'],1)
        self.assertEqual(data,before);np.testing.assert_array_equal(image,pixels)
        self.assertEqual(filter_registration_counters(image,result),result)


if __name__=='__main__':unittest.main()
