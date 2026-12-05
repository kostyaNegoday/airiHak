import unittest
from unittest.mock import Mock

from PIL import Image
from pydantic import ValidationError

from ml.detector import Detector, Preset


def box(class_id, confidence, coords=None):
    return dict(class_id=class_id, class_name=('apple', 'banana', 'pear', 'orange')[class_id],
                confidence=confidence, bbox_xyxy=coords or [0, 0, 100, 100])


class AdaptiveDetectorTests(unittest.TestCase):
    def detector(self, passes, adaptive=True):
        detector = Detector.__new__(Detector)
        detector.config = Preset(image_size=416, confidence_threshold=.4, iou_threshold=.7,
                                 ambiguity_image_size=640 if adaptive else None)
        detector.model_sha256 = 'weights'
        detector.config_sha256 = 'config'
        detector.labels = {index: (index, name) for index, name in enumerate(('apple', 'banana', 'pear', 'orange'))}
        detector._predict = Mock(side_effect=passes)
        return detector

    def test_old_profile_preserves_call_output_and_metadata(self):
        boxes = [box(0, .8)]
        detector = self.detector([boxes], adaptive=False)
        image = Image.new('RGB', (100, 100))
        result, metadata = detector.predict(image)
        self.assertIs(result, boxes)
        detector._predict.assert_called_once_with(image, 416, .4)
        self.assertNotIn('image_size', metadata)
        self.assertEqual(metadata['model_sha256'], 'weights')
        self.assertEqual(metadata['config_sha256'], 'config')

    def test_below_threshold_competitor_triggers_fallback(self):
        detector = self.detector([[box(1, .41), box(2, .30)], [box(2, .8)]])
        result, metadata = detector.predict(Image.new('RGB', (100, 100)))
        self.assertEqual(result[0]['class_id'], 2)
        self.assertEqual(metadata['image_size'], 640)
        self.assertEqual(detector._predict.call_args_list[0].args[2], .25)
        self.assertEqual(detector._predict.call_args_list[1].args[1:], (640, .4))

    def test_no_accepted_candidate_does_not_trigger(self):
        detector = self.detector([[box(1, .39), box(2, .3)]])
        result, metadata = detector.predict(Image.new('RGB', (100, 100)))
        self.assertEqual(result, [])
        self.assertEqual(metadata['image_size'], 416)
        self.assertEqual(detector._predict.call_count, 1)

    def test_confident_or_distant_or_same_class_stays_first_pass(self):
        for candidates in ([box(1, .7), box(2, .6)],
                           [box(1, .5), box(2, .3)],
                           [box(1, .5), box(1, .4)],
                           [box(1, .5), box(2, .4, [50, 50, 150, 150])]):
            with self.subTest(candidates=candidates):
                detector = self.detector([candidates])
                _, metadata = detector.predict(Image.new('RGB', (200, 200)))
                self.assertEqual(metadata['image_size'], 416)
                self.assertEqual(detector._predict.call_count, 1)

    def test_second_pass_removes_only_cross_class_duplicates(self):
        detector = self.detector([[box(1, .5), box(2, .4)],
                                  [box(1, .7), box(2, .9), box(2, .8), box(0, .6, [70, 70, 100, 100])]])
        result, _ = detector.predict(Image.new('RGB', (100, 100)))
        self.assertEqual([item['class_id'] for item in result], [2, 2, 0])

    def test_optional_size_must_be_larger_and_bounded(self):
        for size in (31, 416, 300, 2049):
            with self.subTest(size=size), self.assertRaises(ValidationError):
                Preset(image_size=416, confidence_threshold=.4, iou_threshold=.7, ambiguity_image_size=size)
