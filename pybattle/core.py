"""초월 마수전(4층) 봇 공통 — ADB, 화면 앵커, 손패 판독, 입장·결과 루프.

화면 판독 방식은 daily/ 와 같다: 사용자 녹화 프레임에서 잘라 둔 작은 영역과 같은 자리를 비교(NCC + 색 차이).
보스 폴더마다 anchors.txt(이름 녹화프레임 x y w h)와 cards.txt(카드이름 녹화프레임 손패칸)를 두고
`python3 bot.py mk`로 anchors/·cards/ PNG를 만든다.

손패: 8칸, 오른쪽 정렬(카드를 쓰면 왼쪽 카드들이 오른쪽으로 당겨짐). 칸 i 중심 x = 136 + 118.6*i, 그림 y 1700~1830.
카드 등급은 카드 위 테두리 색(y 1640~1650)으로: 동(1성)·은(2성)·금(3성)·필살기(보라/파랑).
사용 칸 4개(y 1400~1560): 비었을 때 어둡고 고름(std<35) / 카드가 놓이면 밝고 복잡 / 적 턴엔 칸 자체가 없음.
"""
import os, sys, time, json, struct, subprocess, datetime, uuid
import numpy as np
from PIL import Image

ADB = os.environ.get("RB_ADB", "/Applications/BlueStacks.app/Contents/MacOS/hd-adb")
SERIAL = os.environ.get("RB_SERIAL", "127.0.0.1:5555")
HAND_X = [int(136 + 118.6 * i) for i in range(8)]
HAND_TAP_Y = 1760
SLOT_X = [290, 420, 555, 690]


class Stop(Exception): pass


def adb(*args, timeout=15, binary=False):
    r = subprocess.run([ADB, "-s", SERIAL] + list(args), capture_output=True, timeout=timeout)
    return r.stdout if binary else r.stdout.decode("utf-8", "replace")


def shrink(a, f=4):
    h, w = a.shape[0] // f * f, a.shape[1] // f * f
    a = a[:h, :w]
    return a.reshape(h // f, f, w // f, f, -1).mean(axis=(1, 3))


def compare(region, tpl):
    a, b = shrink(region), shrink(tpl)
    mad = float(np.abs(a - b).mean())
    ga, gb = a.mean(axis=2).ravel(), b.mean(axis=2).ravel()
    ga = ga - ga.mean(); gb = gb - gb.mean()
    return float((ga * gb).sum() / (np.sqrt((ga * ga).sum() * (gb * gb).sum()) + 1e-6)), mad


def card_feat(art):
    g = art.reshape(13, 10, 9, 10, 3).mean(axis=(1, 3)).ravel()
    g = g - g.mean()
    return g / (np.linalg.norm(g) + 1e-6)


class Bot:
    """보스별 봇은 이걸 상속해 turn(phase)만 채운다."""
    NAME = "boss"
    STOP_AFTER_LOSSES = 3  # None: keep the requested bounded attempt count despite losses
    LOOSE = {}          # 앵커별 NCC 기준(기본 0.80)
    LOOSE_MAD = {}      # 앵커별 색 차이 기준(기본 32)

    def __init__(self, here):
        self.here = here
        self.rec = os.path.join(here, "rec")
        self.log_path = os.path.join(here, "log.txt")
        self.frames = os.path.join(here, "frames")
        self.stop_path = os.path.join(here, "stop")
        os.makedirs(self.frames, exist_ok=True)
        self.anchors = {}; self.tpl = {}
        self.cards = []    # (name, feat)
        self.load()
        self.scr = None
        self.mem = {}
        self.bad = set()
        self.last_ar = 0
        self.potions = 0
        self.max_potions = int(os.environ.get("MAX_POTIONS", "6"))

    # ---------- 자료 ----------
    def _src(self, ref):
        """'1219_1/0065' 또는 다른 폴더 '../hraesvelgr/rec/1219_1/0070' → png 경로"""
        if ref.startswith(".."): return os.path.normpath(os.path.join(self.here, ref + ".png"))
        return os.path.join(self.rec, ref + ".png")

    def load(self):
        af = os.path.join(self.here, "anchors.txt")
        for line in open(af, encoding="utf-8"):
            line = line.split("#")[0].strip()
            if not line: continue
            p = line.split()
            self.anchors[p[0]] = (p[1], int(p[2]), int(p[3]), int(p[4]), int(p[5]))
            png = os.path.join(self.here, "anchors", p[0] + ".png")
            if os.path.exists(png): self.tpl[p[0]] = np.asarray(Image.open(png).convert("RGB")).astype(np.float32)
        cdir = os.path.join(self.here, "cards")
        cf = os.path.join(self.here, "cards.txt")
        if os.path.exists(cf):
            for line in open(cf, encoding="utf-8"):
                line = line.split("#")[0].strip()
                if not line: continue
                p = line.split()
                png = os.path.join(cdir, "%s_%s_%s.png" % (p[0], p[1].replace("/", "-").replace(".", ""), p[2]))
                if os.path.exists(png):
                    self.cards.append((p[0], card_feat(np.asarray(Image.open(png).convert("RGB")).astype(np.float32))))

    def make(self):
        os.makedirs(os.path.join(self.here, "anchors"), exist_ok=True)
        for n, (ref, x, y, w, h) in self.anchors.items():
            Image.open(self._src(ref)).convert("RGB").crop((x, y, x + w, y + h)).save(os.path.join(self.here, "anchors", n + ".png"))
        cdir = os.path.join(self.here, "cards"); os.makedirs(cdir, exist_ok=True)
        cf = os.path.join(self.here, "cards.txt")
        if os.path.exists(cf):
            for line in open(cf, encoding="utf-8"):
                line = line.split("#")[0].strip()
                if not line: continue
                name, ref, pos = line.split()[:3]
                c = HAND_X[int(pos)]
                im = Image.open(self._src(ref)).convert("RGB").crop((c - 45, 1700, c + 45, 1830))
                im.save(os.path.join(cdir, "%s_%s_%s.png" % (name, ref.replace("/", "-").replace(".", ""), pos)))
        print("anchors", len(self.anchors), "made")

    # ---------- 기기 ----------
    def log(self, msg):
        line = datetime.datetime.now().strftime("%m-%d %H:%M:%S") + "  " + msg
        print(line, flush=True)
        with open(self.log_path, "a", encoding="utf-8") as f: f.write(line + "\n")

    def grab(self):
        for _ in range(3):
            raw = adb("exec-out", "screencap", binary=True)
            if len(raw) > 16:
                w, h = struct.unpack("<II", raw[:8]); hdr = len(raw) - w * h * 4
                if hdr in (12, 16) and (w, h) == (1080, 1920):
                    self.scr = np.frombuffer(raw[hdr:], np.uint8).reshape(h, w, 4)[:, :, :3].astype(np.float32)
                    return self.scr
            subprocess.run([ADB, "connect", SERIAL], capture_output=True); time.sleep(1.5)
        raise RuntimeError("screencap 실패")

    def check_stop(self):
        if os.path.exists(self.stop_path): raise Stop()

    def tap(self, x, y, why=""):
        self.check_stop()
        adb("shell", "input", "tap", str(int(x)), str(int(y)))
        if why: self.log("  tap %d,%d  %s" % (x, y, why))

    def back(self, why=""):
        adb("shell", "input", "keyevent", "4")
        if why: self.log("  뒤로가기  " + why)

    def snap(self, name):
        p = os.path.join(self.frames, datetime.datetime.now().strftime("%m%d_%H%M%S_") + name + ".png")
        if self.scr is not None: Image.fromarray(self.scr.astype(np.uint8)).save(p)
        return p

    def check_ar(self):
        """AR 설치 안내(게임 안 InstallActivity) 또는 플레이 스토어 AR 페이지 → 뒤로가기 (일일 봇과 같음)"""
        if time.time() - self.last_ar < 2: return False
        self.last_ar = time.time()
        acts = adb("shell", "dumpsys activity activities | grep -E 'topResumedActivity|mResumedActivity'")
        if "com.google.ar.core.InstallActivity" in acts or "com.android.vending/" in acts:
            self.back("AR 설치 안내 닫음"); return True
        return False

    # ---------- 인식 ----------
    def score(self, name, scr=None):
        scr = self.scr if scr is None else scr
        _, x, y, w, h = self.anchors[name]
        return compare(scr[y:y + h, x:x + w], self.tpl[name])

    def has(self, name, scr=None):
        n, m = self.score(name, scr)
        # 12-19 스콜: 안내 글자가 반투명이라 배경에 따라 MAD 32 넘음(0.85/32.2) → 턴 못 찾음 90초 → 기본값을 느슨하게
        dn, dm = (0.6, 65) if name == "need_move" else (0.80, 32)
        return n >= self.LOOSE.get(name, dn) and m <= max(self.LOOSE_MAD.get(name, dm), dm)

    def find(self, name, y0, y1, x0=0, x1=1080, step=4, ncc=0.75, scr=None):
        scr = self.scr if scr is None else scr
        _, _, _, w, h = self.anchors[name]
        t = shrink(self.tpl[name], 2).mean(axis=2); t = t - t.mean(); tn = np.sqrt((t * t).sum()) + 1e-6
        best = None
        for y in range(y0, y1 - h + 1, step):
            for x in range(x0, x1 - w + 1, step):
                r = shrink(scr[y:y + h, x:x + w], 2).mean(axis=2); r = r - r.mean()
                v = float((r * t).sum() / (np.sqrt((r * r).sum()) * tn + 1e-6))
                if best is None or v > best[2]: best = (x + w // 2, y + h // 2, v)
        return best if best and best[2] >= ncc else None

    SLOT_X3 = [355, 490, 625]
    SLOT_X2 = [425, 560]
    SLOT_X1 = [490]     # 아군이 1명 죽으면 사용 칸이 3개로 줄고 가운데로 모임(12-19 실전)

    def _slot_read(self, scr, xs):
        out = ""
        for x0 in xs:
            s = scr[1400:1560, x0:x0 + 100]
            m, sd = s.mean(), s.std()
            # 12-19: 봉인된(어두운) 카드가 놓인 칸은 std·밝기가 애매 → 빈 칸이 아니면 전부 'c'.
            r, g, b = s.reshape(-1, 3).mean(0)
            # 12-19 흐레스: 봉인된 분홍·빨강 카드(56,26,29)가 빈 칸처럼 어두움 → 빨강이 초록의 1.6배 넘으면 카드
            empty = sd < 35 and m < 115 and not r > 1.6 * g + 5
            # 12-19 스콜: 어둡게 눌린(흐린) 카드가 빈 칸처럼 읽혀 'cece' → 턴 못 찾음 90초 포기. 카드 금테 윗부분이 주황빛
            # (빨강-파랑 45, 빈 칸은 최대 27, 턴 시작 화면 330칸 실측) → 윗테가 주황이면 카드
            if empty:
                t = scr[1384:1400, x0 + 10:x0 + 90].reshape(-1, 3).mean(0)
                if t[0] - t[2] > 38: empty = False
            # 12-19 에이크: '스킬을 이동시키거나 슬롯을 닫아 주세요' 때 빈 칸이 청록으로 빛남(std 39) → 빈 칸
            # 12-19 에이크 4페이즈: 칸이 없는 연출 중 풀밭 배경(빨강 13~17)도 이 조건에 걸려 'ccce' 가짜 턴 → 빛나는 칸은 빨강 ~35
            if not empty and sd < 45 and m < 90 and r > 25 and g > 1.8 * r + 10 and b > 1.8 * r + 10: empty = True
            out += "e" if empty else "c"
        return out

    @staticmethod
    def _valid(p):
        return p.rstrip("e") == p.rstrip("e").replace("e", "")

    def slots(self, scr=None):
        """사용 칸 상태: 'e'(빈 칸) / 'c'(카드 놓임 또는 칸 아님). 4칸 배치가 'c…ce…e' 꼴이 아니면 3칸 배치로 다시 읽음"""
        scr = self.scr if scr is None else scr
        lay = self.mem.get("layout")     # 턴 못 찾음 뒤 다시 시도로 정한 배치가 있으면 그것부터
        if lay in (2, 3):
            p = self._slot_read(scr, self.SLOT_X2 if lay == 2 else self.SLOT_X3)
            if self._valid(p) and "e" in p: return p
        if self.mem.get("one"):
            p1 = self._slot_read(scr, self.SLOT_X1)
            if p1 == "e": return p1
        p4 = self._slot_read(scr, SLOT_X)
        if self._valid(p4) and "e" in p4: return p4
        p3 = self._slot_read(scr, self.SLOT_X3)
        # 3칸 배치는 턴 시작(전부 빈 칸 'eee')으로 한 번 확인된 뒤에만 믿음 — 카드 발동 연출 중 'cce' 오판(흐레스 녹화 0092·0192)
        # 12-19 흐레스: 턴 시작에 옮김 표시가 이미 있으면 'cee' → 이것도 3칸 확인으로(연출 오판은 'cce'뿐이었음)
        if p3 in ("eee", "cee") and self.phase() > 0: self.mem["three"] = True
        if self.mem.get("three") and self._valid(p3) and "e" in p3: return p3
        # 아군 2명이 쓰러지면 칸 2개(12-19 에이크 4페이즈) — 같은 방식으로 'ee'/'ce'로 확인
        p2 = self._slot_read(scr, self.SLOT_X2)
        if p2 == "ee" and self.phase() > 0 and "e" not in p3: self.mem["two"] = True
        if self.mem.get("two") and self._valid(p2) and "e" in p2: return p2
        # 아군 3명이 쓰러져 칸 1개(12-19 에이크 4페이즈, 스쿨드만 남음)
        return p4

    def ability(self):
        """어빌리티 버튼(사용 칸 위 빨간 원, 녹화 0113 (561,1305)). 빛나면 (x,y)"""
        a = self.scr[1240:1380, 440:700]
        red = (a[..., 0] > 200) & (a[..., 1] < 110) & (a[..., 2] < 110)
        if red.sum() < 250: return None
        ys, xs = np.nonzero(red)
        return int(xs.mean()) + 440, int(ys.mean()) + 1240

    def fill_rest(self):
        """턴 로직이 끝났는데 빈 칸이 남음(손패가 전부 봉인 등) → 카드 옮기기, 안 되면 빈 칸 눌러 닫기. 12-19 흐레스 2페이즈"""
        for k in range(4):
            time.sleep(0.8); self.grab()
            if not self.my_turn(): return
            s = self.slots()
            if k < 2 and self.move("남은 칸 채우기(낼 카드 없음)"): continue
            xs = {4: SLOT_X, 3: self.SLOT_X3, 2: self.SLOT_X2, 1: self.SLOT_X1}[len(s)]
            i = s.index("e")
            self.tap(xs[i] + 50, 1480, "빈 칸 닫기")

    def unstick(self):
        """'스킬을 이동시키거나 슬롯을 닫아 주세요' — 낼 수 있는 카드가 없음. 카드 옮기기(합치기 우선) → 안 되면 빈 칸을 눌러 닫기"""
        self.log("  낼 카드 없음 안내 → 카드 옮기기/칸 닫기")
        t = 0
        for k in range(7):
            self.grab()
            if not self.has("need_move"): return
            if k < 2 and self.move("낼 카드 없음"): continue
            # 안내 글자가 칸 위에 겹쳐 칸 읽기가 틀림(12-19 스콜: 아군 2명 빙결로 칸 2개인데 'cccc') → 알려진 배치부터 차례로 눌러 봄
            known = [n for n, f in ((1, "one"), (2, "two"), (3, "three")) if self.mem.get(f)]
            order = known + [n for n in (2, 3, 1, 4) if n not in known]
            n = order[min(t, len(order) - 1)]; t += 1
            for x0 in {4: SLOT_X, 3: self.SLOT_X3, 2: self.SLOT_X2, 1: self.SLOT_X1}[n]:
                self.tap(x0 + 50, 1480, "칸 닫기(%d칸 배치)" % n); time.sleep(0.8)
                self.grab()
                if not self.has("need_move"):
                    if n < 4: self.mem[{1: "one", 2: "two", 3: "three"}[n]] = True
                    return
        self.snap("need_move_left")

    def give_up(self, why):
        """전투 포기 → 결과 화면(라타토스크 봇과 같은 버튼: 일시정지 → 포기 → 확인)"""
        self.log("  전투 포기: " + why); self.snap("giveup_before")
        self.tap(1032, 62, "일시정지"); time.sleep(1.8); self.grab(); self.snap("pause")
        self.tap(540, 1257, "포기"); time.sleep(1.8); self.grab(); self.snap("giveup")
        self.tap(700, 1143, "포기 확인"); time.sleep(3)
        self.mem["gave_up"] = True

    def my_turn(self, scr=None):
        """빈 사용 칸 + 전투 화면(Phase 표시). 12-19: 시작 화면 아래쪽이 빈 칸처럼 보여 손패 칸을 눌러 댐 → Phase 표시 필수"""
        s = self.slots(scr)
        if scr is not None: old, self.scr = self.scr, scr
        # 칸은 왼쪽부터 참 → 'c…ce…e' 꼴일 때만 내 턴(연출 중 'eecc'·'ee-c' 같은 오판 방지)
        ok = self._valid(s) and "e" in s and self.phase() > 0
        if scr is not None: self.scr = old
        return ok

    def hand(self, scr=None):
        """손패 [(칸, 이름, 등급)] — 등급 1/2/3, 필살기는 'U'(쓸 수 있음)/'u'(회색, 못 씀). 이름 모르면 '?'"""
        scr = self.scr if scr is None else scr
        out = []
        for i, c in enumerate(HAND_X):
            art = scr[1700:1830, c - 45:c + 45]
            if art.std() < 25: continue
            bot = scr[1870:1880, c - 40:c + 40].reshape(-1, 3).mean(0)
            # 12-19: 손패가 7장이면 칸 0은 전장 배경(어두운 남색) — 아래 별 막대가 없으면 빈 칸
            if bot[2] > bot[0] + 25 and bot.mean() < 90: continue
            fr = scr[1640:1650, c - 40:c + 40].reshape(-1, 3).mean(0)
            r, g, b = fr
            if b > 160 and b > r + 15: rank = "U"
            elif r > 150 and b < 100: rank = 3
            elif r < 125 and b < 90 and r > g + 10: rank = 1
            elif abs(r - b) < 20 and r > 115: rank = 2
            else: rank = 0      # 어두움(봉인·연출 중)
            v = card_feat(art)
            best, bs = "?", 0.0
            for name, f in self.cards:
                s = float(v @ f)
                if s > bs: best, bs = name, s
            if bs < 0.7: best = "?"
            if rank == "U" and bot.mean() < 120: continue      # 필살기 카드는 아래가 밝은 보라 — 어두우면 빈 칸(배경)
            if rank == "U":
                sat = np.abs(art[..., 0] - art[..., 2]).mean() + np.abs(art[..., 1] - art[..., 2]).mean()
                if sat < 40: rank = "u"
                if best == "?" or not best.startswith("ult"): best = "ult"
            if i in self.bad: continue
            out.append((i, best, rank))
        return out

    # ---------- 전투 공통 ----------
    def play(self, pos, why=""):
        """카드 한 장 사용. 사용 칸이 하나 더 차면 True (안 차면 그 칸은 이번 턴에 다시 안 누름)"""
        before = self.slots().count("c")
        self.tap(HAND_X[pos], HAND_TAP_Y, why)
        # 12-19 흐레스: 1초 뒤 한 번만 보면 연출(페이즈 시작 등) 때문에 칸이 늦게 차서 멀쩡한 2성 카드를 '안 참'으로 제외함
        # → 2.6초까지 여러 번 확인
        t0 = time.time(); ok = False
        time.sleep(0.8)
        while True:
            self.grab()
            ok = self.slots().count("c") > before or not self.my_turn()
            if ok or time.time() - t0 > 2.6: break
            time.sleep(0.4)
        if not ok:
            self.bad.add(pos); self.log("    (칸이 안 참 — 칸 %d 이번 턴 제외)" % pos)
        else:
            # 12-19 에이크 4페이즈: 카드를 내면 손패가 오른쪽으로 미끄러져 다시 정렬됨 → 곧바로 손패를 읽어 누르면
            # 엉뚱한 칸(빈 자리)을 눌러 '안 참' → 사이클이 깨짐. 정렬될 시간을 줌
            time.sleep(0.6)
            # 카드가 빠지면 손패 칸 번호가 밀림 → '안 참'으로 뺀 칸 번호가 엉뚱한 카드를 가리킴
            # (12-19 흐레스: 그래서 가호용 2성 멀린을 못 내고 2장뿐으로 짐) → 성공하면 제외 목록을 비움
            self.bad = set()
        return ok

    def move(self, why="", merge_only=False, max_rank=2):
        """카드 옮기기(행동 1회 소모, 사용 칸에 옮김 표시가 들어감). 같은 카드·같은 등급이 떨어져 있으면 옆으로 붙여 합침,
        없으면 맨 왼쪽 카드를 오른쪽 옆 칸으로. 12-19 녹화: 손패 카드를 옆 칸으로 끌면(855→749) 칸에 옮김 아이콘."""
        h = [x for x in self.hand() if x[2] not in ("U", "u", 0)]
        pair = None
        for a in range(len(h)):
            for b in range(a + 2, len(h)):
                if h[a][1] == h[b][1] and h[a][2] == h[b][2] and h[a][1] != "?" and h[a][2] <= max_rank:
                    pair = (h[b][0], h[a][0] + 1); break
            if pair: break
        if not pair and merge_only: return False
        if not pair:
            allh = self.hand()
            if len(allh) < 2: return False
            pair = (allh[0][0], allh[1][0])
        before = self.slots().count("c")
        self.check_stop()
        adb("shell", "input", "swipe", str(HAND_X[pair[0]]), "1760", str(HAND_X[pair[1]]), "1760", "900")
        self.log("  카드 옮김 %d→%d %s" % (pair[0], pair[1], why))
        time.sleep(1.5); self.grab()
        return self.slots().count("c") > before or not self.my_turn()

    def wait_turn(self, timeout=90):
        """내 턴(빈 사용 칸)이 될 때까지. 전투가 끝나면(승리·패배·목록) 그 이름을 돌려준다."""
        t0 = time.time(); stable = None; mt0 = None
        while time.time() - t0 < timeout:
            self.check_stop(); self.grab()
            r = self.result_screen()
            if r: return r
            if self.has_any(["sleep"]): self.tap(540, 960, "절전 해제"); time.sleep(1); continue
            if "need_move" in self.tpl and self.has("need_move"): return "need_move"
            if self.my_turn():
                # 12-19: 봉인된 카드는 반짝여서 이름이 매번 달라 '같은 손패 두 번'이 안 나와 90초 멈춤 → 칸·카드 수만 비교
                h = self.hand()
                key = (self.slots(), len(h))
                known = sum(1 for x in h if x[1] != "?" and x[2] != 0)
                same = getattr(self, "_same", 0)
                same = same + 1 if (stable is not None and key == stable) else 0
                self._same = same
                # 12-19 흐레스: 카드 뽑는 연출 중('?0' 5장) 내 턴으로 봐서 엉뚱한 칸을 누름
                # → 아는 카드 4장 이상이면 2번 같을 때, 아니면(전부 봉인 등) 6번(약 5초) 같을 때 턴으로
                if same >= (1 if known >= 4 else 5): self._same = 0; return "turn"
                # 12-19 흐레스 2페이즈: 전부 봉인돼 반짝이는 손패는 카드 수까지 흔들려 '같음'이 안 나옴 → 90초 포기.
                # 빈 칸이 있는 내 턴 화면이 15초 넘게 계속되면 턴으로 봄
                if mt0 is None: mt0 = time.time()
                elif time.time() - mt0 > 15: self._same = 0; self.log("  (손패가 계속 흔들림 — 15초째 내 턴 화면이라 턴으로 봄)"); return "turn"
                stable = key; time.sleep(0.8); continue
            stable = None; mt0 = None
            if self.has_any(["skip"]): self.tap(540, 1850, "SKIP")
            self.check_ar()
            time.sleep(1.0)
        return "timeout"

    def has_any(self, names):
        return any(n in self.tpl and self.has(n) for n in names)

    def unlock_popup(self):
        """'황혼의 근원 x1 … 잠금을 해제하겠습니까?' 창이 떠 있는지"""
        return self.has_any(["unlock_pop"])

    def result_screen(self):
        if self.has_any(["victory"]): return "win"
        if self.has_any(["defeat"]): return "lose"
        return None

    def phase(self):
        """'Phase N' 숫자 — 1과 2가 서로 0.83까지 닮아서 기준을 넘는 것 중 가장 높은 점수"""
        best, bs = 0, 0.0
        for p in (1, 2, 3, 4):
            n = "phase%d" % p
            if n in self.tpl and self.has(n):
                s = self.score(n)[0]
                if s > bs: best, bs = p, s
        return best

    # ---------- 입장 → 전투 → 결과 ----------
    def enter(self, timeout=120):
        """보스 목록/파티/시작 화면에서 전투 시작까지. 성공하면 True"""
        t0 = time.time(); started = False
        while time.time() - t0 < timeout:
            self.check_stop(); self.grab()
            if self.phase():
                self.log("  전투 화면 도착"); return True
            if self.has_any(["sleep"]): self.tap(540, 960, "절전 해제"); time.sleep(1); continue
            if self.has_any(["potion_pop", "potion_pop2"]):
                if self.potions >= self.max_potions:
                    self.log("  행동력 부족 — 이번 실행 물약 %d개 다 씀 → 멈춤" % self.potions); self.snap("no_stamina")
                    self.tap(*self.POTION_CLOSE, "물약 창 닫기"); raise Stop()
                self.potions += 1
                self.tap(*self.POTION_USE, "보유 행동력 물약 1개 사용 (%d/%d, 무료·MAX 안 누름)" % (self.potions, self.max_potions))
                # 12-19 19:10: 서버 응답(로딩 원)이 늦어 2초 뒤에도 창이 남아 '보유 없음'으로 멈춤(실제로는 사용됨, 보유 124)
                # → 8초까지 창이 닫히길 기다림
                t0 = time.time()
                while True:
                    time.sleep(1.5); self.grab()
                    if not self.has_any(["potion_pop", "potion_pop2"]) or time.time() - t0 > 8: break
                if self.has_any(["potion_pop", "potion_pop2"]):
                    self.log("  물약 사용 안 됨(보유 없음?) → 멈춤"); self.snap("potion_fail"); raise Stop()
                continue
            if self.has_any(["defeat"]): self.tap(540, 1800, "패배 확인(입장 전 남은 화면)"); time.sleep(3); continue
            if self.has_any(["victory"]): self.tap(*self.RESULT_OK, "결과 확인(입장 전 남은 화면)"); time.sleep(3); continue
            if self.unlock_popup():
                # 12-19: 4층을 깨면 초월 칸이 잠김 → '황혼의 근원 x1'(보유 아이템, 다이아 아님)로 해제. 사용자 녹화 스콜 0144도 확인을 누름
                self.tap(710, 1290, "황혼의 근원 1개로 잠금 해제"); time.sleep(2.5); continue
            if self.has_any(["used_ok"]): self.tap(540, 1250, "아이템 사용 확인"); time.sleep(1); continue
            if self.has_any(["start_btn"]):
                self.tap(*self.START, "시작합니다!"); started = True; time.sleep(3); continue
            if self.has_any(["party_btn"]): self.tap(*self.REGISTER, "등록하기"); time.sleep(2); continue
            if self.has_any(["stage_list"]): self.tap(*self.NODE, "초월 마수 칸"); time.sleep(2); continue
            if self.has_any(["skip"]): self.tap(540, 1850, "SKIP"); time.sleep(1); continue
            if self.check_ar(): continue
            time.sleep(1.5)
        self.snap("enter_timeout"); self.log("  입장 실패(시간 초과)")
        return False

    def after(self, timeout=90):
        """결과 화면 → 보스 목록까지"""
        t0 = time.time()
        while time.time() - t0 < timeout:
            self.check_stop(); self.grab()
            if self.has_any(["stage_list"]): return True
            # 12-28: 결과 뒤에 잠금 해제 창이 떠 있으면 목록 제목이 가려 못 돌아온 것으로 멈춤 → 다음 enter()에 맡김
            if self.unlock_popup(): return True
            if self.has_any(["sleep"]): self.tap(540, 960, "절전 해제"); time.sleep(1); continue
            if self.has_any(["victory"]): self.tap(*self.RESULT_OK, "결과 확인"); time.sleep(3); continue
            if self.has_any(["defeat"]): self.tap(540, 1800, "패배 확인"); time.sleep(3); continue
            self.check_ar()
            # 패배·포기 결과 화면은 앵커가 없음 → 모르는 화면이면 4.5초마다 아래 확인 자리(라타토스크 FAILED 확인과 같은 곳)
            unk = getattr(self, "_unk", 0) + 1; self._unk = unk
            if unk % 3 == 0 and not self.phase(): self.tap(540, 1805, "결과 화면 넘기기")
            time.sleep(1.5)
        return False

    def turn_jpg(self, tag=""):
        """턴 시작 화면을 작은 jpg로(frames/turns/) — 진 판의 원인 분석용(12-19). 최근 400장만 남김"""
        try:
            d = os.path.join(self.frames, "turns"); os.makedirs(d, exist_ok=True)
            n = datetime.datetime.now().strftime("%m%d_%H%M%S") + "_t%02d%s.jpg" % (self.turn_no, tag)
            Image.fromarray(self.scr.astype(np.uint8)).resize((540, 960)).save(os.path.join(d, n), quality=80)
            fs = sorted(os.listdir(d))
            for f in fs[:-400]: os.remove(os.path.join(d, f))
        except Exception as e:
            self.log("  turn_jpg 오류 %s" % e)

    def battle(self, max_turns=40):
        self.turn_no = 0; self.mem = {}
        while self.turn_no < max_turns:
            r = self.wait_turn()
            if r in ("win", "lose"): return r
            if r == "need_move":
                self.unstick(); continue
            if r == "timeout":
                self.snap("turn_timeout"); self.log("  턴을 못 찾음(90초)")
                self.grab()
                # 12-19 흐레스: 둘이 쓰러진 턴 첫 장을 놓은 뒤라 'ee'를 못 봐서 2칸 배치를 모름('ce') → 3·2칸 배치로도 다시 시도
                retried = False
                tried = self.mem.setdefault("tried_layouts", [])
                for n, xs in ((2, self.SLOT_X2), (3, self.SLOT_X3)):
                    p = self._slot_read(self.scr, xs)
                    if n not in tried and self.phase() > 0 and self._valid(p) and "e" in p:
                        self.log("  사용 칸 %d개로 보고 다시 시도(%s)" % (n, p)); tried.append(n); self.mem["layout"] = n
                        retried = True; break
                if retried: continue
                if not self.mem.get("one") and self.phase() > 0 and self._slot_read(self.scr, self.SLOT_X1) == "e":
                    # 12-19 에이크: 셋이 쓰러져 칸이 1개(가운데)만 남음 → 1칸 배치로 다시 시도
                    self.log("  사용 칸 1개로 보고 다시 시도"); self.mem["one"] = True; continue
                if self.phase() > 0 and not self.mem.get("gave_up"):
                    # 12-19: 아군 2명이 쓰러져 칸이 2개 + '스킬을 이동시키거나 슬롯을 닫아 주세요' 같은 모르는 상황
                    # → 밤새 멈춰 있지 않게 그 판은 포기하고 다시 입장
                    self.give_up("턴 인식 실패(전투 화면은 그대로)"); return "giveup"
                return "stuck"
            self.turn_no += 1
            ph = self.phase()
            self.turn_jpg()
            h = self.hand()
            self.log("턴 %d  페이즈 %s  손패 %s  칸 %s" % (self.turn_no, ph, " ".join("%s%s" % (n, k) for _, n, k in h), self.slots()))
            self.bad = set()
            self.turn(ph)
            if self.mem.get("gave_up"): return "giveup"
            self.fill_rest()
            time.sleep(2)
        return "stuck"

    def initial_streak(self):
        return 0

    def run(self, n):
        wins = losses = 0
        streak = self.initial_streak()
        limit = self.STOP_AFTER_LOSSES
        if limit and streak >= limit:
            self.log("이전 기록 %d연패 → 입장 중지" % limit)
            return wins, losses
        self.log("==== %s 봇 시작: %d회 ====" % (self.NAME, n))
        try:
            for k in range(1, n + 1):
                self.log("--- %d/%d회 ---" % (k, n))
                if not self.enter(): break
                self._reward_attempt = uuid.uuid4().hex
                self._reward = None
                r = self.battle()
                self.snap("result_%d_%s" % (k, r))
                if r == "giveup": self.log("  (포기 → 다시 입장)")
                if r == "win": wins += 1; streak = 0
                else: losses += 1; streak += 1
                self.log("%d회 결과: %s (승 %d 패 %d)" % (k, r, wins, losses))
                try:
                    if r in ("win", "lose"): self.capture_rewards(r)
                finally:
                    self.record(r)
                if r == "stuck": break
                if not self.after(): self.log("  결과 뒤 목록으로 못 돌아옴"); break
                if limit and streak >= limit: self.log("%d번 연속 실패 → 멈춤" % limit); break
        except Stop:
            self.log("멈춤")
        self.log("==== 끝: 승 %d 패 %d ====" % (wins, losses))
        return wins, losses

    def capture_rewards(self, result):
        from .rewards import default_reader, record
        self._reward = None
        try:
            reader = default_reader()
            if result == "win":
                # Victory is detected while the chests are still closed. Do not acknowledge yet.
                deadline = time.monotonic() + 20
                previous = None
                while time.monotonic() < deadline:
                    self.check_stop()
                    current = Image.fromarray(self.scr.astype(np.uint8))
                    positions = reader.positions(current) if reader.ready(current) else []
                    if positions and positions == previous: break
                    previous = positions
                    time.sleep(.8)
                    self.grab()
            image = Image.fromarray(self.scr.astype(np.uint8))
            self._reward = record(self.here, image, os.path.basename(os.path.normpath(self.here)), 4,
                                  result, self._reward_attempt)
            self.log("  보상 기록: %s — %s" % (self._reward["status"], self._reward["screenshot"]))
        except Stop:
            raise
        except Exception as ex:
            self.log("  보상 기록 확인 필요: %s" % ex)

    def record(self, r):
        p = os.path.join(self.here, "results.json")
        d = json.load(open(p)) if os.path.exists(p) else []
        row = {"t": datetime.datetime.now().isoformat(timespec="seconds"), "r": r}
        if getattr(self, "_reward", None):
            row["reward_attempt"] = self._reward["attempt"]
            row["reward_status"] = self._reward["status"]
            row["reward_screenshot"] = self._reward["screenshot"]
        d.append(row)
        json.dump(d, open(p, "w"), ensure_ascii=False, indent=0)

    # ---------- 명령 ----------
    def main(self, argv):
        cmd = argv[1] if len(argv) > 1 else "run"
        if cmd == "mk": self.make(); return
        if cmd == "test":
            for p in argv[2:]:
                self.scr = np.asarray(Image.open(p).convert("RGB")).astype(np.float32)
                print(p, self.describe())
            return
        if cmd == "now": self.grab(); print(self.describe()); return
        if cmd == "run":
            if os.path.exists(self.stop_path): os.remove(self.stop_path)
            n = int(argv[2]) if len(argv) > 2 else 5
            self.run(n)

    def describe(self):
        seen = [n for n in self.tpl if self.has(n)]
        return "보임=%s 페이즈=%s 칸=%s 손패=%s %s" % (seen, self.phase(), self.slots(), self.hand(), self.extra())

    def extra(self): return ""
