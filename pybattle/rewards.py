"""Offline result-screen rewards. Never infer drops from boss/floor probabilities."""
import datetime
import json
import os
from pathlib import Path
from functools import lru_cache
import re
import subprocess
import sys
import tempfile
import uuid

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
REFS = Path(__file__).with_name('reward_refs')
NAMES = {
    'bird_orb': '흐레스벨그의 보주', 'bird_feather': '흐레스벨그의 깃털',
    'river_root': '강물의 근원',
    'deer_orb': '에이크쉬르니르의 보주', 'deer_horn': '에이크쉬르니르의 부러진 뿔',
    'dogs_orb': '스콜과 하티의 보주', 'dogs_claw': '스콜과 하티의 발톱',
    'rat_root': '순환의 근원', 'rat_fruit': '위그드라실의 열매',
    'blue_essence': '푸른 마력의 정수', 'purple_essence': '알 수 없는 마력의 정수',
    'gold_essence': '금빛 마력의 정수', 'black_essence': '검은 마력의 정수',
    'brok': '브록의 강인함', 'volund': '볼룬드의 집념',
    'surt_rune': '마력을 띤 룬', 'surt_root': '불의 근원',
}


def feature(image):
    # Exclude frames, rarity marks and the quantity in the lower right.
    return np.asarray(image.crop((12, 12, 116, 88)).resize((26, 19)), dtype=float)


def similarity(a, b):
    x, y = a.ravel() - a.mean(), b.ravel() - b.mean()
    return float(x @ y / (np.linalg.norm(x) * np.linalg.norm(y) + 1e-9))


class Reader:
    def __init__(self):
        self.images = {key: Image.open(REFS / (key + '.png')).convert('RGB') for key in NAMES}
        self.features = {key: feature(im) for key, im in self.images.items()}
        self.logo = np.asarray(Image.open(REFS / 'victory.png'), dtype=float)
        mask = np.zeros((128, 128), dtype=bool)
        mask[1:4, 15:110] = True
        mask[15:110, 1:4] = True
        mask[15:110, 124:127] = True
        self.mask = mask
        self.borders = [np.asarray(self.images[k], dtype=float)[mask] for k in ('bird_orb', 'gold_essence', 'rat_fruit', 'blue_essence')]

    def ready(self, image):
        if image.size != (1080, 1920): return False
        a = np.asarray(image, dtype=float)
        button = a[1760:1850, 380:700]
        green = (button[:, :, 1] > 150) & (button[:, :, 0] < 140) & (button[:, :, 1] > button[:, :, 0] + 40)
        logo = np.asarray(image.crop((320, 350, 760, 455)).resize((220, 53)), dtype=float)
        return green.sum() > 3000 and similarity(logo, self.logo) > .92

    def positions(self, image):
        a = np.asarray(image, dtype=float)
        found = []
        for x in (142, 311, 480, 649, 818):
            candidates = []
            for y in range(650, 951):
                best = min((float(np.abs(a[y:y+128, x+dx:x+dx+128][self.mask] - border).mean()), dx)
                           for dx in (-1, 0, 1) for border in self.borders)
                if best[0] < 23: candidates.append((best[0], y, x+best[1]))
            chosen = []
            for score, y, actual_x in sorted(candidates):
                if all(abs(y - old[1]) > 100 for old in chosen): chosen.append((actual_x, y))
            found.extend(chosen)
        return sorted(found, key=lambda xy: (round(xy[1] / 10), xy[0]))

    def identify(self, tile):
        f = feature(tile)
        scores = sorted(((similarity(f, v), k, float(np.abs(f-v).mean())) for k, v in self.features.items()), reverse=True)
        score, key, mad = scores[0]
        return (key if score > .92 and mad < 24 and score - scores[1][0] > .035 else None), round(score, 3)


@lru_cache(maxsize=1)
def default_reader():
    return Reader()


def numeric_ocr(crops):
    """Vision is installed with macOS. Missing backend means unknown, never zero."""
    if sys.platform != 'darwin': raise RuntimeError('macOS Vision OCR 필요')
    source = ROOT / 'tools/reward_ocr.swift'
    cache = ROOT / '.cache'
    cache.mkdir(exist_ok=True)
    binary = cache / 'reward-ocr'
    if not binary.exists() or binary.stat().st_mtime < source.stat().st_mtime:
        build = subprocess.run(['swiftc', str(source), '-o', str(binary)], capture_output=True, timeout=90)
        if build.returncode: raise RuntimeError(build.stderr.decode('utf-8', 'replace')[-500:])
    with tempfile.TemporaryDirectory(prefix='reward-ocr-') as folder:
        paths = []
        for i, crop in enumerate(crops):
            p = Path(folder) / ('%d.png' % i)
            crop.resize((crop.width * 4, crop.height * 4)).save(p)
            paths.append(str(p))
        proc = subprocess.run([str(binary)] + paths, capture_output=True, text=True, timeout=20)
        if proc.returncode: raise RuntimeError(proc.stderr[-500:])
        rows = [json.loads(line)['rows'] for line in proc.stdout.splitlines()]
        if len(rows) != len(crops): raise RuntimeError('OCR response incomplete')
        return rows


def number(rows):
    candidates = []
    for row in rows:
        text = row['text'].strip().replace(',', '').replace(' ', '')
        if re.fullmatch(r'[1-9][0-9]*', text) and row['confidence'] >= .5:
            candidates.append(int(text))
    return candidates[0] if len(candidates) == 1 else None


def digit_mask(tile):
    a = np.asarray(tile, dtype=int)
    white = (a[:, :, :3].min(2) > 205) & (np.ptp(a[:, :, :3], axis=2) < 35)
    dark = a[:, :, :3].max(2) < 100
    # White quantity text has a black outline; the illustrated background does not.
    outline = sum(np.roll(np.roll(dark, dy, 0), dx, 1) for dy, dx in ((-2,0),(2,0),(0,-2),(0,2)))
    return (white & (outline >= 2))[87:119, 79:124]

def has_digit_ink(tile):
    return int(digit_mask(tile).sum()) > 8

def quantity_from_pixels(tile):
    mask = digit_mask(tile)
    if mask.sum() <= 8: return 1
    by_quantity = {}
    for path in REFS.glob('quantity_*.png'):
        ref = np.asarray(Image.open(path)) > 0
        best = 0.0
        for dy in range(-1, 2):
            for dx in range(-1, 2):
                moved = np.roll(np.roll(ref, dy, 0), dx, 1)
                best = max(best, float(2 * (mask & moved).sum() / (mask.sum() + moved.sum())))
        quantity = int(path.stem.split('_')[1])
        by_quantity[quantity] = max(best, by_quantity.get(quantity, 0))
    scores = sorted(((score, qty) for qty, score in by_quantity.items()), reverse=True)
    if scores and scores[0][0] > .80 and (len(scores) == 1 or scores[0][0] - scores[1][0] > .08):
        return scores[0][1]
    return None


def read(image, reader=None, ocr=numeric_ocr):
    reader = reader or default_reader()
    if not reader.ready(image):
        return {'status': 'review', 'reason': '보상이 펼쳐진 승리 화면 미확인', 'items': [], 'gold': None}
    positions = reader.positions(image)
    crops = [image.crop((x+75, y+83, x+125, y+121)) for x, y in positions]
    crops.append(image.crop((130, 1065, 310, 1125)))
    error = None
    try: texts = ocr(crops)
    except Exception as ex:
        texts = [None] * len(crops); error = str(ex)
    items = []
    for (x, y), rows in zip(positions, texts):
        tile = image.crop((x, y, x+128, y+128))
        key, confidence = reader.identify(tile)
        qty = number(rows) if rows is not None else None
        pixel_qty = quantity_from_pixels(tile)
        if qty is None: qty = pixel_qty
        elif pixel_qty is not None and qty != pixel_qty: qty = None
        label = np.asarray(image.crop((x, y+128, x+128, y+166)))
        yellow = ((label[:, :, 0] > 170) & (label[:, :, 1] > 110) & (label[:, :, 2] < 100)).sum()
        pink = ((label[:, :, 0] > 140) & (label[:, :, 2] > 100) & (label[:, :, 1] < 140)).sum()
        source = 'set' if pink > 600 else 'guaranteed' if yellow > 600 else 'random'
        items.append({'id': key, 'name': NAMES.get(key, '미확인 아이템'), 'quantity': qty,
                      'source': source, 'confidence': confidence, 'box': [x, y, 128, 128], 'ocr': rows})
    gold = number(texts[-1]) if texts[-1] is not None else None
    complete = bool(items) and all(i['id'] and i['quantity'] is not None for i in items) and gold is not None
    return {'status': 'complete' if complete else 'review', 'items': items, 'gold': gold,
            'reason': error or (None if complete else '아이템 또는 수량 확인 필요')}


def record(folder, image, boss, floor, outcome='win', attempt=None, ocr=numeric_ocr):
    """Save lossless evidence first; append one event per attempt, even after a retry."""
    folder = Path(folder)
    attempt = attempt or uuid.uuid4().hex
    ledger = folder / 'rewards.jsonl'
    if ledger.exists():
        for line in ledger.read_text(encoding='utf-8').splitlines():
            if line.strip():
                row = json.loads(line)
                if row['attempt'] == attempt: return row
    evidence = folder / 'frames/rewards'
    evidence.mkdir(parents=True, exist_ok=True)
    # attempt can be supplied by external callers: it must never become a path.
    import hashlib
    path = evidence / (hashlib.sha256(attempt.encode()).hexdigest()[:32] + '.png')
    image.convert('RGB').save(path)
    try:
        reward = read(image, ocr=ocr) if outcome == 'win' else {'status': 'not_applicable' if outcome == 'lose' else 'review', 'items': [], 'gold': None, 'reason': None if outcome == 'lose' else '결과 화면을 놓침'}
    except Exception as ex:
        reward = {'status': 'review', 'items': [], 'gold': None, 'reason': str(ex)}
    row = dict(reward, version=1, attempt=attempt, t=datetime.datetime.now().astimezone().isoformat(),
               boss=boss, floor=floor, result=outcome, screenshot=str(path.relative_to(folder)))
    with ledger.open('a', encoding='utf-8') as f:
        f.write(json.dumps(row, ensure_ascii=False) + '\n'); f.flush(); os.fsync(f.fileno())
    return row


def main():
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('image', type=Path)
    p.add_argument('--folder', type=Path)
    p.add_argument('--boss', default='unknown')
    p.add_argument('--floor', type=int, default=1)
    p.add_argument('--outcome', default='win', choices=('win', 'lose', 'unknown'))
    p.add_argument('--attempt')
    a = p.parse_args()
    im = Image.open(a.image).convert('RGB')
    row = record(a.folder, im, a.boss, a.floor, a.outcome, a.attempt) if a.folder else read(im)
    print(json.dumps(row, ensure_ascii=False))

if __name__ == '__main__': main()
