"""화면 인식: anchors.txt의 고정 영역을 녹화 프레임에서 잘라 둔 PNG와 비교한다.

같은 기기·해상도라 렌더링이 같으므로, 정해진 자리의 작은 영역이 '그 화면의 그 부분'과 같은지로 화면을 판별한다.
점수: 회색조 NCC(밝기 변화에 강함) + 색 평균 차이 MAD(팝업 뒤로 어두워진 화면을 구분).
"""
import os
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ANCHOR_FILE = os.path.join(HERE, "anchors.txt")
ANCHOR_DIR = os.path.join(HERE, "anchors")
NCC_MIN = 0.80
MAD_MAX = 32.0


def load_defs():
    defs = {}
    for line in open(ANCHOR_FILE, encoding="utf-8"):
        line = line.split("#")[0].strip()
        if not line: continue
        p = line.split()
        defs[p[0]] = (int(p[1]), int(p[2]), int(p[3]), int(p[4]), int(p[5]))
    return defs


def to_arr(img):
    """PIL 또는 ndarray(H,W,3 uint8) → float32 ndarray"""
    if isinstance(img, Image.Image): img = np.asarray(img.convert("RGB"))
    return img.astype(np.float32)


def shrink(a, f=4):
    h, w = a.shape[0] // f * f, a.shape[1] // f * f
    a = a[:h, :w]
    return a.reshape(h // f, f, w // f, f, -1).mean(axis=(1, 3))


def compare(region, tpl):
    """region, tpl: float32 (h,w,3) 같은 크기 → (ncc, mad)"""
    a, b = shrink(region), shrink(tpl)
    mad = float(np.abs(a - b).mean())
    ga, gb = a.mean(axis=2).ravel(), b.mean(axis=2).ravel()
    ga = ga - ga.mean(); gb = gb - gb.mean()
    ncc = float((ga * gb).sum() / (np.sqrt((ga * ga).sum() * (gb * gb).sum()) + 1e-6))
    return ncc, mad


class Vision:
    def __init__(self):
        self.defs = load_defs()
        self.tpl = {}
        for n in self.defs:
            p = os.path.join(ANCHOR_DIR, n + ".png")
            if os.path.exists(p): self.tpl[n] = to_arr(Image.open(p))

    def score(self, scr, name):
        _, x, y, w, h = self.defs[name]
        return compare(scr[y:y + h, x:x + w], self.tpl[name])

    def has(self, scr, name, ncc=NCC_MIN, mad=MAD_MAX):
        n, m = self.score(scr, name)
        return n >= ncc and m <= mad

    def which(self, scr, names=None):
        return [n for n in (names or self.tpl) if self.has(scr, n)]

    def find_x(self, scr, name, y0, y1, step=4, ncc=0.75, x0=0, x1=None):
        """템플릿을 가로·세로로 밀어 가며 찾기(난이도 카드처럼 자리가 바뀌는 것). 찾으면 (중심x, 중심y, ncc)"""
        _, _, _, w, h = self.defs[name]
        t = shrink(self.tpl[name], 2).mean(axis=2)
        t = t - t.mean(); tn = np.sqrt((t * t).sum()) + 1e-6
        best = None
        for y in range(y0, y1 - h + 1, step):
            for x in range(x0, (x1 or scr.shape[1]) - w + 1, step):
                r = shrink(scr[y:y + h, x:x + w], 2).mean(axis=2)
                r = r - r.mean()
                v = float((r * t).sum() / (np.sqrt((r * r).sum()) * tn + 1e-6))
                if best is None or v > best[2]: best = (x + w // 2, y + h // 2, v)
        return best if best and best[2] >= ncc else None


def make_anchors(rec_dir):
    os.makedirs(ANCHOR_DIR, exist_ok=True)
    for n, (f, x, y, w, h) in load_defs().items():
        im = Image.open(os.path.join(rec_dir, "%04d.png" % f)).convert("RGB")
        im.crop((x, y, x + w, y + h)).save(os.path.join(ANCHOR_DIR, n + ".png"))
        print("anchor", n, f, x, y, w, h)
