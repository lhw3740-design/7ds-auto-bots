"""Offline: real reward strips, unknown drops, unavailable OCR, duplicate delivery."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
from pybattle import rewards
from tools.reward_report import totals, load, drain

DATA = Path(__file__).with_name('data')


def sample(name):
    image = Image.new('RGB', (1080, 1920))
    image.paste(Image.open(DATA / (name + '.png')), (130, 680))
    return image


def gold_only(crops):
    return [[] for _ in crops[:-1]] + [[{'text': '24,000', 'confidence': 1.0}]]


class RewardsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reader = rewards.Reader()
        cls.reader.ready = lambda im: True  # strips intentionally exclude logo/button/personal data

    def read(self, name, ocr=gold_only):
        return rewards.read(sample(name), self.reader, ocr=ocr)

    def test_observed_rewards_including_second_row_set_bonus(self):
        expected = {
            'bird': {'bird_orb': 1, 'bird_feather': 3, 'purple_essence': 30},
            'deer': {'deer_orb': 1, 'deer_horn': 6, 'gold_essence': 15},
            'deer_live': {'deer_orb': 1, 'deer_horn': 7, 'purple_essence': 15},
            'dogs': {'dogs_orb': 2, 'dogs_claw': 5, 'blue_essence': 15, 'black_essence': 15},
            'rat': {'rat_root': 1, 'rat_fruit': 2, 'blue_essence': 15, 'gold_essence': 15},
            'surt': {'gold_essence': 7, 'volund': 3},
        }
        for boss, wanted in expected.items():
            with self.subTest(boss=boss):
                row = self.read(boss)
                got = {}
                for item in row['items']: got[item['id']] = got.get(item['id'], 0) + (item['quantity'] or 0)
                self.assertEqual(got, wanted)
                self.assertEqual(row['status'], 'complete')
        self.assertEqual(self.read('dogs')['items'][-1]['source'], 'set')
        self.assertEqual(self.read('bird')['items'][0]['source'], 'guaranteed')

    def test_unknown_art_does_not_become_an_expected_drop(self):
        image = sample('bird')
        # Preserve the frame and quantity; replace the icon art with an unseen item.
        image.paste(Image.new('RGB', (104, 76), '#a45712'), (154, 794))
        row = rewards.read(image, self.reader, ocr=gold_only)
        self.assertEqual(row['status'], 'review')
        self.assertIsNone(row['items'][0]['id'])
        self.assertEqual(len(row['items']), 5)

    def test_no_ocr_keeps_evidence_and_partial_quantities_without_fabricating_gold(self):
        def unavailable(crops): raise RuntimeError('OCR unavailable')
        row = self.read('bird', unavailable)
        self.assertEqual(row['status'], 'review')
        self.assertIsNone(row['gold'])
        self.assertEqual(row['items'][2]['quantity'], 2)

    def test_closed_chests_or_wrong_size_not_counted_as_zero_rewards(self):
        for image in (Image.new('RGB', (1080, 1920)), Image.new('RGB', (540, 960))):
            self.assertEqual(rewards.read(image, ocr=gold_only)['status'], 'review')

    def test_pending_replay_and_copied_worktree_do_not_double_count(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            folder = root / 'surt'
            pending = folder / 'reward-pending'
            pending.mkdir(parents=True)
            meta = {'boss': 'surt', 'floor': 1, 'outcome': 'win', 'attempt': 'same-clear'}
            def enqueue():
                sample('surt').save(pending / 'clear.png')
                (pending / 'clear.json').write_text(json.dumps(meta))
            parsed = self.read('surt')
            with patch.object(rewards, 'read', return_value=parsed):
                enqueue(); drain(folder)
                enqueue(); drain(folder)
            rows = load([root, root])
            self.assertEqual(len(rows), 1)
            self.assertEqual(len((folder / 'rewards.jsonl').read_text().splitlines()), 1)
            self.assertTrue((folder / rows[0]['screenshot']).exists())
            self.assertEqual(totals(rows)[('surt', 1, '금빛 마력의 정수')], 7)
            self.assertFalse(list(pending.glob('*')))


if __name__ == '__main__': unittest.main()
