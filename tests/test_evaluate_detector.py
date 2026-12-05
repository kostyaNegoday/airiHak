import unittest

import numpy as np

from scripts.evaluate_detector import calculate, match


class EvaluationTests(unittest.TestCase):
    def test_matching_assigns_only_one_prediction_per_target(self):
        target = [(1, np.array([3, 5, 23, 35]))]
        detection = {"class_id": 1, "confidence": .8, "bbox_xyxy": [3, 5, 23, 35]}
        result = match([detection, detection], target)
        self.assertTrue(result[0].all())
        self.assertFalse(result[1].any())

    def test_empty_ground_truth_reports_false_positives_without_ap(self):
        banana = {"class_id": 1, "confidence": .6, "bbox_xyxy": [3, 5, 23, 35]}
        report = calculate([([banana], []), ([], [])], .4, False)
        self.assertIsNone(report["map50"])
        self.assertIsNone(report["macro_f1"])
        self.assertEqual(report["per_class"]["banana"]["fp"], 1)
        self.assertEqual(report["negative_image_false_positive_rate"], .5)
        filtered = calculate([([banana], []), ([], [])], .4, False, fixed_class_thresholds={"banana": .65})
        self.assertEqual(filtered["negative_image_false_positive_rate"], 0)
