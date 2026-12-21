"""HP바 위에서 칼 모양과 속성 공을 함께 확인한다."""
from pathlib import Path
import numpy as np
from PIL import Image

_SWORD = np.asarray(Image.open(Path(__file__).parent / "anchors/next_sword.png"), dtype=float).mean(2)
_SWORD -= _SWORD.mean()


def next_attribute(scr):
    a = scr[::2, ::2].astype(float)
    strip = a[12:44, 90:360]
    gray = strip.mean(2)
    patches = np.lib.stride_tricks.sliding_window_view(gray, _SWORD.shape)
    centered = patches - patches.mean(axis=(-2, -1), keepdims=True)
    scores = (centered * _SWORD).sum(axis=(-2, -1)) / (
        np.sqrt((centered ** 2).sum(axis=(-2, -1)) * (_SWORD ** 2).sum()) + 1e-6)
    # 칼만 있는 파란 공격 버프는 아래쪽의 속성 공 색 검사에서 제외한다.
    for idx in np.argsort(scores.ravel())[::-1]:
        y, x = np.unravel_index(idx, scores.shape)
        if scores[y, x] < 0.75: break
        x += 90; y += 12
        r, g, b = a[y + 8:y + 15, x - 5:x + 2].mean(axis=(0, 1))
        if r > 150 and g < 120 and b < 120: return "str"
        if g > 120 and r < 120 and b < 120: return "hp"
        if b > 150 and r < 120 and g < 175 and b > g + 30: return "spd"
    return None
