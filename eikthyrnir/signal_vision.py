"""HP바 위에서 칼 모양과 속성 공을 함께 확인한다."""
from pathlib import Path
import numpy as np
from PIL import Image


def next_attribute(scr):
    a = scr[::2, ::2].astype(float)
    strip = a[8:44, 90:400]
    gray = strip.mean(2)
    candidates = []
    # HUD icons grow when fewer buffs are present. Match blade shape at each scale.
    base = Image.open(Path(__file__).parent / "anchors/next_sword.png")
    for size in (10, 12, 14, 16):
        tpl = np.asarray(base.resize((size, size)), dtype=float).mean(2)
        tpl -= tpl.mean()
        patches = np.lib.stride_tricks.sliding_window_view(gray, tpl.shape)
        centered = patches - patches.mean(axis=(-2, -1), keepdims=True)
        scores = (centered * tpl).sum(axis=(-2, -1)) / (
            np.sqrt((centered ** 2).sum(axis=(-2, -1)) * (tpl ** 2).sum()) + 1e-6)
        for idx in np.argsort(scores.ravel())[::-1][:12]:
            y, x = np.unravel_index(idx, scores.shape)
            score = float(scores[y, x])
            if score < .75: break
            x += 90; y += 8
            scale = size / 12
            r, g, b = a[y + round(8*scale):y + round(15*scale),
                          x - round(5*scale):x + round(2*scale)].mean(axis=(0, 1))
            # A blue attack buff has a blade, but no colored attribute orb.
            name = None
            if r > 150 and g < 120 and b < 120: name = "str"
            if g > 120 and r < 120 and b < 120: name = "hp"
            if b > 150 and r < 120 and g < 175 and b > g + 30: name = "spd"
            if name: candidates.append((score, name))
    return max(candidates)[1] if candidates else None


def strength_immunity(scr):
    """Find the actual red fist + stat-table icon; orange/light buffs are not STR immunity."""
    # Templates are loaded below once; only a small HUD strip is searched.
    a = scr[::2, ::2].astype(float)
    strip = a[0:44, 90:500]
    gray = strip.mean(2)
    found = {}
    for name, base in _IMMUNITY.items():
        best = 0.0
        for size in (15, 17, 19, 21, 23):
            template = np.asarray(Image.fromarray(base.astype(np.uint8)).resize((size, size)), dtype=float)
            tpl = template.mean(2)
            centered_tpl = tpl - tpl.mean()
            patches = np.lib.stride_tricks.sliding_window_view(gray, tpl.shape)
            centered = patches - patches.mean(axis=(-2, -1), keepdims=True)
            scores = (centered * centered_tpl).sum(axis=(-2, -1)) / (
                np.sqrt((centered ** 2).sum(axis=(-2, -1)) * (centered_tpl ** 2).sum()) + 1e-6)
            for idx in np.argsort(scores.ravel())[::-1][:8]:
                y, x = np.unravel_index(idx, scores.shape)
                score = float(scores[y, x])
                if score < .78: break
                region = strip[y:y+size, x:x+size]
                if float(np.abs(region-template).mean()) < 32:
                    best = max(best, score)
        found[name] = best
    if found['str'] >= .78: return True
    # Absence is meaningful only if the immunity row itself is readable.
    if any(found[name] >= .78 for name in ('hp', 'spd', 'light', 'dark')): return False
    return None


_IMMUNITY = {name: np.asarray(Image.open(Path(__file__).parent / ('anchors/immune_' + name + '.png')), dtype=float)
             for name in ('str', 'hp', 'spd', 'light', 'dark')}
