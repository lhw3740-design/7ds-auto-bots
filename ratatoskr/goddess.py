"""마엘&에스카노르·엘리자베스·엘라테·류드시엘 전용 1~3층 루프."""

import argparse
import os
import sys
import time
import uuid
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from pybattle import core, rewards

# January run: cropped 1080x1920 UI references and card art, no full frames.
with np.load(HERE / "goddess.npz", allow_pickle=False) as data:
    T = dict(data)
ART = [
    (name[5], core.card_feat(a)) for name, a in T.items() if name.startswith("card_")
]
XS = [136 + round(118.6 * i) for i in range(8)]
SLOTS = {4: (296, 430, 565, 700), 3: (365, 500, 635), 2: (432, 566), 1: (500,)}
# m/s 마엘·에스카노르 단일, a/f 전체, t/b 엘리자베스, h/g 엘라테,
# p/c 류드시엘. L/G 이동 시도용 필살기, M/E 공격 필살기.
SINGLES = "msph"
CHARGE = "cpgh"
BURST = "MEafbtmsphcg"


def region(s, key):
    x, y, w, h = T[key + "_xy"]
    return s[y : y + h, x : x + w]


def matches(s, key, n=0.84, m=40):
    score, error = core.compare(region(s, key), T[key])
    return score >= n and error < m


def phase(s):
    # Do not classify an unrecognised animation as phase 3.
    a = region(s, "p1")
    scores = [core.compare(a, T["p" + str(i)])[0] for i in (1, 2, 3)]
    return int(np.argmax(scores)) + 1 if max(scores) > 0.93 else 0


y, x = np.indices(T["on"].shape[:2])
RIM = np.abs(np.hypot(x - 45, y - 43) - 37) < 4


def auto(s):
    r, g, b = region(s, "on").transpose(2, 0, 1)
    # Golden ult animations behind the button can light the left edge.
    yellow = (r > 200) & (g > 150) & (b < 90)
    return bool((yellow & RIM).sum() > 96)


def hud(s):
    return ((s[35:75, 985:1050] < [90, 70, 50]).all(2)).sum() > 1000 and matches(
        s, "off", 0.72, 65
    )


def cards(s, count=4):
    hand = []
    for i, x in enumerate(XS):
        art = s[1690:1820, x - 45 : x + 45]
        v = core.card_feat(art)
        score, label = max((v @ w, l) for l, w in ART)
        if i < 8 - count * 2 or art.mean() < 32 or score < 0.45:
            label = "-"
        elif art.mean() < 78:
            label = "_"
        hand.append(label)
    return "".join(hand)


def slots(s, count):
    return "".join(
        "e" if core.compare(s[1405:1555, x : x + 86], T["slot"])[0] > 0.63 else "."
        for x in SLOTS[count]
    )


def prompt_slots(s):
    # The centre of each slot is obscured by the move/pass instruction.
    rows = np.r_[:34, 106:150]
    for n in (4, 3, 2, 1):
        if all(
            core.compare(s[1405:1555, x : x + 86][rows], T["slot"][rows])[0] > 0.68
            for x in SLOTS[n]
        ):
            return n
    return 0


def ready(s):
    # The middle two of four slots overlap the two-hero layout.
    if slots(s, 4) in (".eee", "..ee", "...e"):
        return 0
    for count in (4, 3, 2, 1):
        # During skill playback an isolated card on the far left and a
        # dark subtitle can look like one remaining slot. Require an actual
        # right-aligned hand before giving up for fallen heroes.
        if count <= 2 and (
            s[1690:1820, 91:181].std() > 32 or cards(s, 2)[4:].count("-") > 1
        ):
            continue
        if (
            (count != 1 or slots(s, 3) == ".e." and s[1700:1800, 90:425].mean() < 70)
            and slots(s, count) == "e" * count
            and cards(s, count).count("-") <= 9 - 2 * count
        ):
            return count
    return 0


def read(s):
    hp = []
    sel = []
    for x1, x2 in [(190, 360), (360, 560), (570, 750)]:
        a = s[550:660, x1:x2]
        r, g, bl = a.transpose(2, 0, 1)
        purple = (r > 150) & (bl > 150) & (g < 90)
        counts = ((a.sum(2) < 90) | purple).sum(1)
        hp.append(int(purple.sum(1).max() * 100 / 115) if counts.max() > 60 else -1)
        r, g, bl = s[560:800:2, x1:x2:2].astype(int).transpose(2, 0, 1)
        sel.append(int(((bl > 230) & (g > 150) & (r < 140) & (bl > g + 15)).sum()))
    return hp, int(np.argmax(sel)) if max(sel) > 80 else -1


def native(f, p):
    return f == 1 or (f == 2 and p == 1)


def choose(hand, priority):
    return next((hand.rindex(k) for k in priority if k in hand), -1)


def swap(hand, priority):
    for k in priority:
        for i in range(7, -1, -1):
            if hand[i] != k:
                continue
            for j in (i - 1, i + 1):
                if 0 <= j < 8 and hand[j] not in "_-" + k:
                    return i, j
    # Petrification may separate all active cards (c__p_b__). Slide
    # across locked cards only, never onto a dark or empty slot.
    for k in priority:
        for i, label in enumerate(hand):
            if label != k:
                continue
            for step in (-1, 1):
                j = i + step
                while 0 <= j < len(hand) and hand[j] == "_":
                    j += step
                if 0 <= j < len(hand) and hand[j] not in "-" + k:
                    return i, j
    # An unclassified card can separate two positively identified
    # endpoints. Do not use the unknown slot as a source or destination.
    if hand.endswith("-") or hand.lstrip("-").count("-") > 1:
        return None
    for k in priority:
        if k in hand:
            for j, label in enumerate(hand):
                if label not in "_-" + k:
                    return hand.index(k), j
    return None


def gauge(s, hero):
    """Locate five pips by their outlines. Portraits move with the camera."""
    x0, x1 = (548, 790) if hero == "G" else (790, 1080)
    # Search a 2px grid, then require four or more consistent icons.
    region = s[870:1110:2, x0:x1:2].astype(np.float32)
    patches = np.lib.stride_tricks.sliding_window_view(region, (13, 13), axis=(0, 1))
    scores = []
    for key in ("pip_empty", "pip_full"):
        ref = T[key][::2, ::2].transpose(2, 0, 1).astype(np.float32)
        scores.append(
            np.abs(patches[..., 1::3, 1::3] - ref[:, 1::3, 1::3]).mean(axis=(2, 3, 4))
        )
    distance = np.minimum(*scores)
    best = None
    for spacing in (14, 13.5, 14.5):
        offsets = np.rint(np.arange(5) * spacing).astype(int)
        width = distance.shape[1] - offsets[-1]
        total = sum(distance[:, x : x + width] for x in offsets)
        y, x = np.unravel_index(total.argmin(), total.shape)
        if best is None or total[y, x] < best[0]:
            best = total[y, x], y, x + offsets
    error, y, cols = best
    full = scores[1][y, cols] < scores[0][y, cols]
    if error > 230 or np.any(full[1:] & ~full[:-1]):
        return None
    return int(full.sum())


def charge_order(hand, ult, levels):
    # Don't spend another move charging a queued or already full ultimate.
    def score(k):
        if k in hand or k == ult or levels.get(k) == 5:
            return -1
        return levels.get(k) or 0

    return "ghpc" if score("G") > score("L") else CHARGE


def plan(p, t, hp, moved, hand, left, hits, ult, weak_open=False):
    """Return card index, or -1 to build gauge. Never queue a second lethal hit."""
    kill = 2 if p == 2 else 0
    if moved:
        # At the end of a long P3 the two saved ults can block draws
        # for many turns. Cycle them only after the centre is gone.
        if p == 3 and hp[1] < 0 and t >= 9 and not ult and ("G" in hand or "L" in hand):
            return choose(hand, "GL")
        # Use one support slot before attacking when petrified or deep in P2.
        if left >= 3 and hand.count("_") >= 2 and "c" in hand:
            return hand.rindex("c")
        if (
            left == 4
            and p in (2, 3)
            and t >= 4
            and "g" in hand
            and not any(k in hand for k in "ME")
        ):
            return hand.rindex("g")
        # Keep L/G for the following phase while the boss is on the correct side.
        return choose(hand, BURST + ("GL" if hp[1] <= 0 and not ult else ""))
    if p == 1 and t == 1 and "c" in hand:
        return choose(hand, "c") if left == 1 else -1
    if hp[kill] > 0:
        # Four stuck attempts followed t. Neither Elizabeth card is safe on a pillar.
        cap = min(3, (hp[kill] + 39) // 40) if p == 3 else 1
        # P2: p dealt 29–41% in the failed run. Open with it only
        # against a full stump and follow with one more single.
        if (
            p == 2
            and hp[kill] >= 90
            and not hits
            and "p" in hand
            and not any(k in hand for k in "ms")
            and sum(hand.count(k) for k in "ph") >= 2
            and left == 2
        ):
            return hand.rindex("p")
        if weak_open:
            cap = 2
        if hits < cap and left <= cap - hits:
            return choose(
                hand, SINGLES + ("L" if p == 2 and hp[kill] < 40 else "") + "cg"
            )
        if p == 2 and left == 3 and "g" in hand and t >= 2:
            return hand.rindex("g")
        if left == cap - hits + 1 and "c" in hand:
            return hand.rindex("c")
    else:
        if not ult and any(k in hand for k in "LG"):
            return choose(hand, "LG")
        # Rotate extra singles into the centre to free draw space for
        # L/G while the boss is still there. Never attack after an ult.
        if (
            p == 2
            and not ult
            and left == 2
            and sum(hand.count(k) for k in "msphgc") >= 2
        ):
            return choose(hand, "cgmsph")
        # An attack after an ult may switch to the only remaining pillar.
        if left == 1:
            return choose(hand, "gc" if ult else "gchpms")
    return -1


def floor_two_card(p, hp, burst, side, hand, hits):
    # F2 P3 timed out on AUTO. Break side stumps under the damage cap;
    # do not waste an attack on the middle while a side is exposed.
    if burst:
        if p == 3 and max(hp) < 0:
            return choose(hand, "MELaftbmsphGcg")
        return choose(hand, "MEaftbmsphLGcg")
    if side is not None:
        limit = min(3, (hp[side] + 32) // 33) if p == 3 else 1
        if hits < max(1, limit):
            return choose(hand, "msphgcG")
    return choose(hand, "Ggc")


def confirm_stumps(s, hp):
    # One remaining hit point rounds down to zero. The turquoise spiral
    # distinguishes a surviving stump from the black bar under the boss.
    hp = hp.copy()
    for z, x in enumerate((255, 440, 625)):
        if hp[z] == 0:
            r, g, b = s[645:775, x - 65 : x + 65].transpose(2, 0, 1)
            hp[z] = (
                1
                if ((r < 165) & (g > 170) & (b > 198)).sum() > 2450
                and (z != 1 or (hp[0] < 0 or hp[2] < 0))
                else -1
            )
    return hp


def attack_target(hp, kill):
    # The cyan boss reticle can look like a 1% centre stump (P1 T7).
    # Only redirect to the vacant side with a clear centre health bar.
    return kill if hp[kill] > 0 or hp[1] > 1 else 1


def floor_two(hp, p=2):
    # At 1 HP the bar rounds down to zero. A missing bar is -1.
    side = next((z for z in (2, 0) if hp[z] >= 0), None)
    # In P3 the remaining centre stump must also be broken. Waiting
    # for it to disappear led to eight turns with no attack on loop 6.
    return hp[1] < 0 or (p == 3 and side is None), side


def floor_list(s):
    return matches(s, "title") and matches(s, "party")


def entry(s):
    return matches(s, "start") and matches(s, "team", 0.78, 45)


def potion(s):
    return (
        matches(s, "pot", 0.94, 16)
        and matches(s, "use", 0.95, 14)
        and matches(s, "one", 0.90, 16)
    )


class ScreenTimeout(RuntimeError):
    pass


class Rat(core.Bot):
    def load(self):
        # Legacy cards.txt belongs to the C# Odin team.
        pass

    def frame(self):
        self.check_stop()
        self.check_ar()
        s = self.grab().astype(np.uint8)
        if matches(s, "sleep", 0.6, 70):
            self.press(540, 650, 2)
            return self.grab().astype(np.uint8)
        return s

    def press(self, x, y, delay=0.75):
        self.tap(x, y)
        time.sleep(delay)

    def wait_for(self, predicate, timeout, reason):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            s = self.frame()
            if predicate(s):
                return s
            time.sleep(0.45)
        raise ScreenTimeout(reason)

    def enter(self, f):
        self.wait_for(floor_list, 30, "라타토스크 목록·덱 확인 실패")
        for attempt in range(3):
            self.press(540, [0, 1350, 1045, 735][f], 1.5)
            try:
                self.wait_for(entry, 6, "입장 화면 또는 편성 불일치")
                break
            except ScreenTimeout:
                # The first tap after victory can leave the list unchanged.
                # Never tap through another screen or a different team.
                for _ in range(2):
                    time.sleep(0.4)
                    s = self.frame()
                    if entry(s):
                        break
                    if attempt == 2 or not floor_list(s):
                        raise
                if entry(s):
                    break
                self.log(f"{f}층 목록 유지, 층 선택 재시도 {attempt + 1}/2")
        # Same position is RESET on the list. Only a verified entry can reach it.
        self.press(540, 1820, 2)
        for _ in range(5):
            s = self.frame()
            if potion(s):
                if self.potions >= self.max_potions:
                    raise RuntimeError("무료 물약 한도")
                self.potions += 1
                self.log("보유 행동력 물약 1개 사용")
                self.press(540, 1443, 2)
                self.wait_for(entry, 6, "물약 사용 후 입장 화면 불일치")
                self.press(540, 1820, 2)
                # Refill animation can swallow START. Never retry a potion
                # purchase or tap at this coordinate on the floor list.
                if entry(self.frame()):
                    time.sleep(0.6)
                    if entry(self.frame()):
                        self.log("물약 사용 후 입장 버튼 재확인")
                        self.press(540, 1820, 1)
                break
            time.sleep(0.35)

    def giveup(self):
        self.wait_for(lambda s: hud(s) and phase(s), 10, "전투 HUD 없음")
        self.press(1025, 55, 1)
        self.wait_for(lambda s: matches(s, "pause"), 4, "일시 정지 실패")
        self.press(540, 1257, 1)
        self.wait_for(lambda s: matches(s, "give"), 4, "포기 확인창 불일치")
        self.press(700, 1142, 6)

    def target(self, s, z):
        for _ in range(2):
            if read(s)[1] == z:
                return s
            self.press((250, 445, 620)[z], 706)
            s = self.frame()
        if read(s)[1] != z:
            raise RuntimeError("대상 조준 미확인")
        return s

    def confirm_locked(self, count, left, p):
        # Three petrified allies can leave a single empty slot without the
        # move prompt. Only pass after a second stable all-dark reading.
        time.sleep(0.5)
        s = self.frame()
        hand = cards(s, count)
        return (
            hud(s)
            and phase(s) == p
            and not auto(s)
            and slots(s, count).endswith("e" * left)
            and set(hand) <= set("-_")
            and hand.count("_") >= 2
        )

    def turn(self, s, p, t, count, moved, floor):
        kill = 2 if p == 2 else 0
        hp, _ = read(s)
        hp = confirm_stumps(s, hp)
        self.log(f"P{p} T{t} hp={hp} hand={cards(s, count)}")
        # F2 differs from F3. Burst while the boss occupies centre.
        # When the centre stump reappears, preserve it and only hit sides.
        if floor == 2:
            moved, kill = floor_two(hp, p)
        # A centre pillar proves movement only if the intended side is now vacant.
        if floor == 3 and hp[1] > 0 and hp[2 - kill] <= 0:
            moved = True
        if floor == 3 and not moved and hp[2 - kill] <= 0:
            time.sleep(0.65)
            s = self.frame()
            hp, _ = read(s)
            hp = confirm_stumps(s, hp)
            if not ready(s) or phase(s) != p:
                raise RuntimeError("기둥 확인 중 화면 변경")
            if hp[1] > 0 and hp[2 - kill] <= 0:
                moved = True
            elif hp[2 - kill] <= 0:
                return None
        if floor == 3 and hp[2 - kill] > 0:
            moved = False
        # A visible centre and protected side mean the boss is on the wrong side.
        target = kill if floor == 2 else attack_target(hp, kill)
        levels = {}
        if floor == 3 and count == 4 and not moved:
            levels = {k: gauge(s, k) for k in "GL"}
            self.log(f"게이지 {levels}")
        if moved:
            r, g, b = s[1270:1340, 510:570].astype(int).transpose(2, 0, 1)
            if ((r > g + 70) | (b > g + 70)).sum() > 420:
                self.press(540, 1305, 4.6)
                # The ability itself can end the phase or win the fight.
                # Hand control back to battle() for result/phase recognition.
                s = self.frame()
                if not hud(s) or phase(s) != p or auto(s) or ready(s) != count:
                    return moved
            after, _ = read(s)
            order = ((2, 0, 1) if p == 3 else (2, 0)) if floor == 2 else (1,)
            for z in order:
                if after[z] > 0 or (floor == 2 and after[z] == 0):
                    s = self.target(s, z)
                    break
        elif floor == 2:
            if kill is not None:
                s = self.target(s, kill)
        else:
            s = self.target(s, target)
        hits = 0
        weak_open = False
        ult = ""
        for _ in range(count + 3):
            left = slots(s, count).count("e")
            hand = cards(s, count)
            if (
                not left
                or not hud(s)
                or phase(s) != p
                or auto(s)
                or hand.count("-") >= 7
            ):
                break
            if floor == 2:
                i = floor_two_card(p, hp, moved, kill, hand, hits)
            else:
                i = plan(p, t, hp, moved, hand, left, hits, ult, weak_open)
            if i < 0 and hand.count("_") >= 3 and "c" in hand:
                i = hand.rindex("c")
            if i >= 0:
                if not moved and hand[i] in SINGLES:
                    s = self.target(s, target)
                    if cards(s, count) != hand:
                        continue
                self.log(f"{left}칸 {hand} 사용 {hand[i]}@{i}")
                self.press(XS[i], 1750, 1.35)
            else:
                priority = charge_order(hand, ult, levels) if floor == 3 else CHARGE
                pair = swap(hand, priority + "msbtafMEGL")
                if pair:
                    a, b = pair
                    if levels:
                        self.log(f"{left}칸 충전 {hand[a]}@{a} → {b}")
                    self.check_stop()
                    core.adb(
                        "shell",
                        "input",
                        "swipe",
                        str(XS[a]),
                        "1750",
                        str(XS[b]),
                        "1750",
                        "420",
                    )
                    time.sleep(1.25)
                elif (
                    set(hand) <= set("-_")
                    and hand.count("_") >= 2
                    and self.confirm_locked(count, left, p)
                ):
                    self.press(SLOTS[count][count - left] + 43, 1475, 1)
                else:
                    # Cards can still be sliding when the slot fills.
                    time.sleep(0.85)
                    s = self.frame()
                    continue
            if left == 1:
                time.sleep(0.5)
                s = self.frame()
                # A merge changes the hand even if the last tap was ignored.
                # Only retry with the final slot still open on two frames.
                if slots(s, count) != "." * (count - 1) + "e":
                    break
                time.sleep(0.5)
                s = self.frame()
                if slots(s, count) != "." * (count - 1) + "e" or (
                    not moved and read(s)[1] == -1 and i >= 0 and hand[i] in SINGLES
                ):
                    break
            else:
                s = self.frame()
            if slots(s, count).count("e") >= left:
                continue
            action = hand[i] if i >= 0 else (hand[pair[0]] if pair else "")
            for hero, skills in (("G", "gh"), ("L", "cp")):
                if action in skills and levels.get(hero) is not None:
                    levels[hero] = min(5, levels[hero] + 1)
            if i >= 0:
                if (
                    floor == 3
                    and p == 2
                    and not moved
                    and not hits
                    and hp[2] >= 90
                    and left == 2
                    and hand[i] == "p"
                ):
                    weak_open = True
                hits += int(hand[i] in SINGLES)
                if hand[i] in "LG":
                    ult = hand[i]
        else:
            raise RuntimeError("카드 선택 미반영")
        return moved

    def battle(self, f, attempt):
        start = changed = progress = time.monotonic()
        ph = 0
        t = toggle = 0
        moved = False
        while time.monotonic() - start < 1800:
            s = self.frame()
            if matches(s, "vic_ok", 0.80, 32) and matches(s, "win", 0.7, 55):
                time.sleep(1)
                s = self.frame()
                if not (matches(s, "vic_ok", 0.80, 32) and matches(s, "win", 0.7, 55)):
                    continue
                result = "win"
            elif matches(s, "failed"):
                result = "lose"
            else:
                result = None
            if result:
                rewards.record(
                    self.here,
                    Image.fromarray(s),
                    "ratatoskr",
                    f,
                    outcome=result,
                    attempt=attempt,
                )
                self.log(f"{attempt} {result}")
                return result
            now = time.monotonic()
            if now - progress > 155:
                raise RuntimeError("전투 진행 화면 미확인")
            p = phase(s)
            # The combat HUD can precede the phase number. On F3 AUTO
            # must be off in every phase, including the intro before cards.
            if f == 3 and ph == 0 and toggle < 2 and hud(s) and auto(s):
                check = self.frame()
                if hud(check) and auto(check):
                    self.log("3층 입장 AUTO 해제")
                    self.press(830, 55, 1)
                    toggle += 1
                continue
            if not p or not hud(s) or p < ph or p > ph + 1:
                time.sleep(0.25)
                continue
            if p != ph:
                s = self.frame()
                if phase(s) != p or not hud(s):
                    continue
                ph = p
                changed = progress = now
                t = toggle = 0
                moved = False
                self.log(f"{f}층 P{p} " + ("AUTO" if native(f, p) else "수동"))
                self.snap("phase")
            if now - changed > 600 and f < 3:
                return "timeout"
            want = native(f, p)
            if auto(s) != want:
                # Switch off at the phase banner, before AUTO queues its first attack.
                # A tap during the opening banner can be ignored. Retry
                # once before the first hand, never during later animations.
                need_hand = want or t > 0 or toggle >= 2
                if need_hand and not ready(s):
                    time.sleep(0.25)
                    continue
                confirm = self.frame()
                if (
                    hud(confirm)
                    and phase(confirm) == p
                    and auto(confirm) != want
                    and (not need_hand or ready(confirm))
                ):
                    if toggle >= 3:
                        raise RuntimeError("AUTO 전환 실패")
                    toggle += 1
                    self.log(f"AUTO → {want}")
                    self.press(830, 55, 0.75)
                continue
            if want:
                progress = now
                time.sleep(0.24 if f == 2 and p == 1 else 1)
                continue
            count = ready(s)
            if count:
                time.sleep(0.55)
                s = self.frame()
                if ready(s) != count or phase(s) != p or auto(s) or not hud(s):
                    continue
                if count <= 2:
                    return "lost two"
                t += 1
                progress = now
                self.snap(f"f{f}_p{p}_t{t}")
                moved = self.turn(s, p, t, count, moved, f)
                if moved is None:
                    return "missing pillar"
                time.sleep(3)
            elif matches(s, "locked", 0.77, 46) or matches(s, "hidden", 0.74, 50):
                # A petrified hand cannot play cards. With no target the game
                # likewise requests an explicit move or pass. Verify each slot.
                name = "locked" if matches(s, "locked", 0.77, 46) else "hidden"
                n = prompt_slots(s)
                check = self.frame()
                if (
                    n
                    and prompt_slots(check) == n
                    and matches(check, name, 0.74, 50)
                    and phase(check) == p
                    and hud(check)
                    and not auto(check)
                    and (name == "locked" or max(read(check)[0]) < 0)
                ):
                    if n <= 2:
                        return "lost two"
                    self.log(f"{f}층 {name} 행동 불가 {n}칸")
                    for j, x in enumerate(SLOTS[n]):
                        if j:
                            check = self.frame()
                            if (
                                not hud(check)
                                or auto(check)
                                or phase(check) != p
                                or slots(check, n)[j] != "e"
                            ):
                                break
                        self.press(x + 43, 1475, 1)
            else:
                time.sleep(0.45)
        raise RuntimeError("30분 초과")

    def series(self, loops, f):
        run = uuid.uuid4().hex[:12]
        for c in range(1, loops + 1):
            while f <= 3:
                a = 0
                while True:
                    a += 1
                    attempt = f"{run}_c{c}_f{f}_a{a}"
                    self.log(f"{c}/{loops} {f}층 시도 {a} {attempt}")
                    self.enter(f)
                    result = self.battle(f, attempt)
                    if result in ("win", "lose"):
                        if result == "win" and c == loops and f == 3:
                            self.log("완료")
                            return
                        self.press(540, 1805, 6)
                        if result == "win":
                            break
                    else:
                        self.log(f"{attempt} retry {result}")
                        self.snap("retry")
                        self.giveup()
                f += 1
            f = 1


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("loops", type=int, nargs="?", default=1)
    parser.add_argument("floor", type=int, nargs="?", default=1, choices=(1, 2, 3))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.loops < 1:
        parser.error("횟수는 양수")
    bot = Rat(str(HERE))
    if args.check:
        s = bot.grab().astype(np.uint8)
        print(
            "list",
            matches(s, "title") and matches(s, "party"),
            "entry",
            entry(s),
            "phase",
            phase(s),
            "AUTO",
            auto(s),
            "slots",
            ready(s),
            "sleep",
            matches(s, "sleep", 0.6, 70),
        )
        return
    lock = HERE / "goddess.pid"
    try:
        with lock.open("x") as file:
            file.write(str(os.getpid()))
    except FileExistsError:
        parser.error("이미 실행 중이거나 goddess.pid 확인 필요")
    try:
        Path(bot.stop_path).unlink(missing_ok=True)
        bot.series(args.loops, args.floor)
    except core.Stop:
        bot.log("사용자 정지")
    except Exception as e:
        bot.log(f"중지 {e}: {bot.snap('error')}")
        raise
    finally:
        lock.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
