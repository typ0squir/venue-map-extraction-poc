"""An occluded word alone cannot decide whether a colored stand is a facility."""
from copy import deepcopy
import unittest
import cv2
import numpy as np
from support import ROOT
from test_colored_drawing_filter import scene, add
from venue_map_extraction.registration_counters import filter_registration_counters


def counter_scene(word='REGISTRATION', caption=True, desk=True, seats=10):
    image, data = scene()
    box = (500, 500, 600, 40)
    x, y, w, h = box
    # Produce text independently, then let the counter obscure its upper part.
    text = np.zeros((70, 500), np.uint8)
    cv2.putText(text, word, (5, 40), cv2.FONT_HERSHEY_SIMPLEX, .75, 1, 2)
    ys, xs = np.nonzero(text)
    text = text[ys.min():ys.max()+1, xs.min():xs.max()+1]
    text = text[-7:]
    left = 800-text.shape[1]//2
    if caption:
        image[542:549, left:left+text.shape[1]][text > 0] = 0
    cv2.rectangle(image, (x,y), (x+w,y+h), (255,255,0), -1)
    cv2.rectangle(image, (x,y), (x+w,y+h), (0,0,0), 3)
    if desk:
        # Two rails and rounded seat holes share the same connected desk frame.
        cv2.rectangle(image, (704,557), (896,572), (0,0,0), 1)
        for n in range(seats):
            cx = 714 + n*19
            cv2.line(image, (cx,572), (cx,578), (0,0,0), 1)
            cv2.line(image, (cx-4,577), (cx+4,577), (0,0,0), 1)
            cv2.line(image, (cx-4,577), (cx-4,582), (0,0,0), 1)
            cv2.line(image, (cx+4,577), (cx+4,582), (0,0,0), 1)
            cv2.ellipse(image, (cx,582), (4,4), 0, 0, 180, (0,0,0), 1)
    add(data, box, '#00ffff')
    return image, data


class RegistrationCounterTests(unittest.TestCase):
    def test_joint_caption_and_staffed_counter_remove_empty_facility(self):
        image, data = counter_scene()
        result = filter_registration_counters(image, data)
        self.assertEqual(len(result['booths']), 30)
        self.assertEqual(result['diagnostics']['registrationCounterRejections'][0]['desk']['seats'], 10)

    def test_either_missing_evidence_preserves_possible_booth(self):
        for caption, desk in [(False,True),(True,False),(False,False)]:
            image, data = counter_scene(caption=caption, desk=desk)
            self.assertEqual(filter_registration_counters(image, data), data)

    def test_other_occluded_words_do_not_identify_registration(self):
        for word in ['RECREATION','REGULATION','RECEPTION','INFORMATION','GROUP PHARMA','REGISTRAT10N']:
            image, data = counter_scene(word=word)
            self.assertEqual(filter_registration_counters(image, data), data, word)

    def test_few_seats_and_freestanding_chairs_are_not_staffed_desk(self):
        image, data = counter_scene(seats=4)
        self.assertEqual(filter_registration_counters(image, data), data)
        image, data = counter_scene()
        image[557:573,704:897] = 255
        self.assertEqual(filter_registration_counters(image, data), data)

    def test_numbered_and_confirmed_stands_survive(self):
        for confirmed in [True, False]:
            image, data = counter_scene()
            if confirmed:
                data['diagnostics']['coloredFrameReconciliations'] = [dict(finalPredictionIndex=30)]
            else:
                cv2.putText(image, '41', (760,530), 0, .7, (0,0,0), 2)
            self.assertEqual(filter_registration_counters(image, data), data)

    def test_missing_drawing_convention_preserves_candidate(self):
        image, data = counter_scene()
        data['booths'] = data['booths'][25:]
        self.assertEqual(filter_registration_counters(image, data), data)

    def test_unframed_counter_survives(self):
        for region in [(497,497,1104,505),(497,537,1104,543)]:
            image, data = counter_scene()
            x,y,xx,yy = region
            image[y:yy,x:xx] = 255
            self.assertEqual(filter_registration_counters(image, data), data)

    def test_caption_must_touch_occluding_edge(self):
        image, data = counter_scene()
        text = image[543:549,710:890].copy()
        image[543:549,710:890] = 255
        image[550:556,710:890] = text
        self.assertEqual(filter_registration_counters(image, data), data)

    def test_survivor_json_indices_immutability_and_idempotence(self):
        image, data = counter_scene()
        data['diagnostics']['outlinedBoothAdditions'] = [dict(finalPredictionIndex=9),dict(finalPredictionIndex=30)]
        data['diagnostics']['other'] = [dict(adjustedBoothFinalIndex=30)]
        before = deepcopy(data)
        result = filter_registration_counters(image, data)
        self.assertEqual(result['booths'], before['booths'][:30])
        self.assertEqual(result['hall'], before['hall'])
        self.assertEqual(data, before)
        self.assertEqual(result['diagnostics']['outlinedBoothsRetained'], 1)
        self.assertIsNone(result['diagnostics']['other'][0]['adjustedBoothFinalIndex'])
        self.assertEqual(filter_registration_counters(image, result), result)


if __name__ == '__main__':
    unittest.main()
