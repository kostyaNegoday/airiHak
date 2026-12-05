import csv
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from scripts.data.audit_own_dataset import audit


class OwnDatasetAuditTests(unittest.TestCase):
    def test_missing_minima_and_leakage_are_reported(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for split in ('train', 'val'):
                (root / 'images' / split).mkdir(parents=True)
                (root / 'labels' / split).mkdir(parents=True)
                Image.new('RGB', (8, 8), 'red').save(root / 'images' / split / 'photo.png')
                (root / 'labels' / split / 'photo.txt').write_text('0 .5 .5 .5 .5\n')
            manifest = root / 'capture.csv'
            manifest.write_text('image,capture_group\nimages/train/photo.png,series-a\nimages/val/photo.png,series-a\n')
            result = audit(root, manifest)
            self.assertFalse(result['passed'])
            self.assertEqual(result['counts']['total']['instances']['apple'], 2)
            self.assertEqual(result['cross_split_capture_groups'], ['series-a'])
            self.assertEqual(len(result['exact_duplicate_groups']), 1)
            self.assertIn('total.images: 2 < 200 (missing 198)', result['errors'])

    def test_missing_label_is_not_a_negative_and_manifest_is_exhaustive(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'images' / 'train').mkdir(parents=True)
            Image.new('RGB', (8, 8)).save(root / 'images' / 'train' / 'a.png')
            manifest = root / 'capture.csv'
            manifest.write_text('image,capture_group\nimages/train/absent.png,series\n')
            result = audit(root, manifest)
            self.assertEqual(result['counts']['train']['negative_images'], 0)
            self.assertTrue(any('Invalid image/annotation' in e for e in result['errors']))
            self.assertTrue(any('absent from train/val' in e for e in result['errors']))
            self.assertTrue(any('lacks declared capture group' in e for e in result['errors']))

    def test_compliant_numeric_corpus(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            rows = []
            for split, size, negatives in (('train', 150, 30), ('val', 50, 10)):
                for side in ('images', 'labels'):
                    (root / side / split).mkdir(parents=True)
                for i in range(size):
                    # Unique synthetic test inputs exercise the checker; never submission data.
                    color = (i, 0 if split == 'train' else 1, 0)
                    Image.new('RGB', (8, 8), color).save(root / 'images' / split / f'{i}.png')
                    labels = '' if i < negatives else ''.join(f'{c} .5 .5 .5 .5\n' for c in range(4))
                    (root / 'labels' / split / f'{i}.txt').write_text(labels)
                    rows.append((f'images/{split}/{i}.png', f'{split}-series'))
            manifest = root / 'capture.csv'
            with manifest.open('w', newline='') as stream:
                writer = csv.writer(stream)
                writer.writerow(['image', 'capture_group'])
                writer.writerows(rows)
            self.assertTrue(audit(root, manifest)['passed'])
