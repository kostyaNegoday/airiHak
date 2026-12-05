import unittest
from PIL import Image
from backend.fruit_report import build_fruit_report


def banana(confidence=.9, box=None):
    return {'class_name': 'banana', 'confidence': confidence, 'bbox_xyxy': box or [0, 0, 64, 64]}


class FruitReportTests(unittest.TestCase):
    def test_arithmetic(self):
        report = build_fruit_report(Image.new('RGB', (64, 64)), [banana(), banana(), {'class_name': 'apple'}])
        self.assertEqual(report['total']['mass_g'], 418)
        self.assertEqual(report['total']['kcal'], 304.68)
        self.assertEqual(report['total']['protein_g'], 3.05)
        self.assertEqual(report['total']['fat_g'], 1.09)
        self.assertEqual(report['total']['carbs_g'], 79.04)
        self.assertEqual(report['rows'][1]['protein_g'], 2.57)
        self.assertEqual([r['ordinal'] for r in report['condition']], [1, 2, 1])

    def test_empty(self):
        report = build_fruit_report(Image.new('RGB', (64, 64)), [])
        self.assertEqual(report['rows'], [])
        self.assertEqual(report['condition'], [])
        self.assertEqual(report['total']['kcal'], 0)

    def test_clear_visible_colors(self):
        for color, status in [((60, 190, 40), 'green_peel'), ((220, 190, 30), 'yellow_peel')]:
            report = build_fruit_report(Image.new('RGB', (64, 64), color), [banana()])
            self.assertEqual(report['condition'][0]['status'], status)

    def test_abstains_on_uncertainty(self):
        for color, detection in [('white', banana()), ('black', banana()), ('yellow', banana(.5)), ('green', banana(box=[-1, 0, 64, 64]))]:
            report = build_fruit_report(Image.new('RGB', (64, 64), color), [detection])
            self.assertEqual(report['condition'][0]['status'], 'unknown')
        report = build_fruit_report(Image.new('RGB', (64, 64), (60, 190, 40)), [banana(), {'class_name': 'apple', 'bbox_xyxy': [16, 16, 48, 48]}])
        self.assertTrue(all(r['status'] == 'unknown' for r in report['condition']))


if __name__ == '__main__':
    unittest.main()
