#!/usr/bin/env python3
"""초월의 에이크쉬르니르(4층) 봇 — 사용자 공략(12-19, eikthyrnir/CLAUDE.md).

속성: 스쿨드·티르 = 체력(hp), 프레이 = 근력(str), 토르 = 속력(spd). 카드 색이 아니라 캐릭터로 판단.
P1: 시작 패 고정 → 스쿨드 크레센트 그레이스 → 티르 리벨리온 심볼 → 토르 라이트닝 시프트 → 토르 썬더스톰(한 턴 처치, 급류 회피).
P2: 한 턴에 한 속성만(섞으면 공격 불가). 스쿨드 자세는 한 턴에 하나씩 먼저 → 같은 속성 단일기·티르. 모자라면 카드 옮기기.
P3: 홀수 턴(가호 2턴 지속) = 가장 많은 속성 카드 3장 + 아무 카드(스쿨드 자세 추천). 짝수 턴 = 센 카드.
P4: 한 턴에 근력 1 → 체력 1 → 속력 1, 남은 행동은 카드 옮기기(합치기 우선). 순서에 맞는 카드가 없으면 합치기 → 아무 카드.
    체력 차례엔 티르 우선(개성: 적 1명일 때 스킬 사용 시 적 버프 해제 — 보스 회복 버프 대응).
    근→체→속 3사이클 뒤 근력 면역 풀림 → 4번째 사이클 시작에 프레이 필살기(절명).
"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pybattle.core import Bot

HERE = os.path.dirname(os.path.abspath(__file__))
ATTR = {"skuld": "hp", "tyr": "hp", "frey": "str", "thor": "spd"}
P1_FIXED = ["skuld1", "tyr2", "thor1", "thor2"]
DMG = ["ult_frey", "ult_thor", "ult_tyr", "ult_skuld", "frey1", "thor1", "thor2", "tyr2", "skuld1", "tyr1", "frey2", "skuld2"]


def char(name):
    n = name.replace("ult_", "")
    for k in ATTR:
        if n.startswith(k): return k
    return None


def attr(name):
    c = char(name)
    return ATTR.get(c) if c else None


class Eik(Bot):
    NAME = "에이크쉬르니르"
    LOOSE = {"need_move": 0.6, "phase1": 0.7, "phase2": 0.7, "phase3": 0.7, "phase4": 0.7, "sleep": 0.6, "victory": 0.6}
    LOOSE_MAD = {"sleep": 70, "phase1": 45, "phase2": 45, "phase3": 45, "phase4": 45, "victory": 60}
    NODE = (700, 725); REGISTER = (540, 1610); START = (552, 1830); RESULT_OK = (574, 1774)
    POTION_USE = (541, 1448); POTION_CLOSE = (891, 590)

    def usable(self):
        self.grab()
        return [x for x in self.hand() if x[2] not in ("u", 0) and x[1] != "?"]

    def rank(self, x):
        return 4 if x[2] == "U" else x[2]

    def play_name(self, names, why):
        """names 중 손패에 있는 첫 카드(등급 높은 것)를 냄"""
        h = self.usable()
        for n in names:
            m = sorted([x for x in h if x[1] == n], key=lambda x: -self.rank(x))
            if m: return self.play(m[0][0], "%s %s %s" % (why, m[0][1], m[0][2]))
        return False

    def finish(self, why="칸 채우기"):
        """남은 행동: 합치기·옮기기 (안 되면 아무 카드)"""
        for _ in range(5):
            self.grab()
            if not self.my_turn(): return
            if not self.move(why):
                # 12-19 실전: 옮기기 실패 때 아무 카드로 프레이 필살기를 써 버려 4사이클 절명용이 없어짐 → 필살기는 안 냄
                h = [x for x in self.usable() if not x[1].startswith("ult") and x[2] != "U"]
                if not h: return
                self.play(h[0][0], "%s(옮기기 실패) %s" % (why, h[0][1]))

    def turn(self, ph):
        key = "pt%d" % ph
        self.mem[key] = self.mem.get(key, 0) + 1
        n = self.mem[key]
        if ph == 1: self.p1()
        elif ph == 2: self.p2()
        elif ph == 3: self.p3(n)
        elif ph == 4: self.p4()
        else: self.dmg()

    def p1(self):
        for name in P1_FIXED:
            self.grab()
            if not self.my_turn(): return
            if not self.play_name([name], "P1 고정"):
                self.log("  P1 고정 카드 %s 없음 → 센 카드" % name); self.dmg(); return
        self.finish()

    def dmg(self, save=()):
        for _ in range(6):
            self.grab()
            if not self.my_turn(): return
            h = [x for x in self.usable() if x[1] not in save]
            if not h: self.finish(); return
            h.sort(key=lambda x: (DMG.index(x[1]) if x[1] in DMG else 99, -self.rank(x)))
            self.play(h[0][0], "%s %s" % (h[0][1], h[0][2]))

    def best_attr(self, h, need=1):
        cnt = {}
        for x in h:
            a = attr(x[1])
            if a: cnt[a] = cnt.get(a, 0) + 1
        if not cnt: return None, 0
        # 같으면 체력(스쿨드 자세·티르) 우선
        a = max(cnt, key=lambda k: (cnt[k], k == "hp"))
        return a, cnt[a]

    def p2(self):
        h = self.usable()
        a, c = self.best_attr(h)
        if any(x[1] == "skuld2" for x in h) and sum(1 for x in h if attr(x[1]) == "hp") >= 2: a = "hp"
        self.log("  P2 이번 턴 속성 %s (%d장)" % (a, c))
        used_stance = False
        for _ in range(4):
            self.grab()
            if not self.my_turn(): return
            h = [x for x in self.usable() if attr(x[1]) == a]
            if not used_stance:
                st = [x for x in h if x[1] == "skuld2"]
                if st:
                    self.play(st[0][0], "P2 스쿨드 자세(한 턴 1장)"); used_stance = True; continue
            # 12-19 실전: 2페이즈에 프레이 필살기를 써 버려 4페이즈 절명이 없었음 → 프레이 필살기는 제외
            h = [x for x in h if x[1] != "skuld2" and not x[1].startswith("ult")] or [x for x in h if x[1] not in ("skuld2", "ult_frey")]
            if not h: break
            h.sort(key=lambda x: (DMG.index(x[1]) if x[1] in DMG else 99, -self.rank(x)))
            self.play(h[0][0], "P2 %s %s %s" % (a, h[0][1], h[0][2]))
        self.finish("P2 같은 속성 없음 → 옮기기")

    def p3(self, n):
        if n % 2 == 0:
            # 12-19 실전: 여기서 프레이·토르 필살기를 써서 4페이즈(4사이클 절명, 속력 카드 부족)에 없었음 → 아껴 둠
            self.log("  P3 짝수 턴(가호 유지) → 센 카드(프레이·토르 필살기는 4페이즈용으로 아낌)"); self.dmg(save=("ult_frey", "ult_thor")); return
        h = self.usable()
        a, c = self.best_attr([x for x in h if x[1] != "skuld2"])
        self.log("  P3 홀수 턴: 가호용 %s 3장 (보유 %d)" % (a, c))
        done = 0
        for _ in range(4):
            if done >= 3: break
            self.grab()
            if not self.my_turn(): return
            h = [x for x in self.usable() if attr(x[1]) == a and x[1] != "skuld2"]
            if not h: break
            h.sort(key=lambda x: (x[1].startswith("ult"), DMG.index(x[1]) if x[1] in DMG else 99))
            if self.play(h[0][0], "P3 가호 %d/3 %s" % (done + 1, h[0][1])): done += 1
        if done < 3: self.log("  P3 같은 속성 %d장뿐(가호 못 받을 수 있음)" % done)
        self.grab()
        if self.my_turn() and not self.play_name(["skuld2"], "P3 남은 칸 스쿨드 자세"):
            self.finish("P3 남은 칸")

    def p4(self):
        cyc = self.mem.get("cycle", 0); done = 0
        # 완성 사이클 3번 뒤, 또는 4페이즈 6턴째부터(사이클이 계속 안 채워져도 필살기를 썩히지 않게) 프레이 필살기
        late = cyc >= 3 or self.mem.get("pt4", 0) >= 6
        seq = [("str", ["ult_frey"] if late else []), ("hp", []), ("spd", [])]
        for a, first in seq:
            self.grab()
            if not self.my_turn(): return
            h = [x for x in self.usable() if attr(x[1]) == a]
            pref = first + {"str": ["frey1", "frey2", "ult_frey"], "hp": ["tyr2", "tyr1", "skuld1", "ult_tyr", "ult_skuld", "skuld2"],
                            "spd": ["thor1", "thor2", "ult_thor"]}[a]
            # 12-19 실전: 근력 카드가 없을 때 2사이클에 프레이 필살기를 써 버려 4사이클(근력 면역 풀린 뒤) 절명이 없었음
            # → 3사이클까지는 프레이 필살기를 아예 안 냄(사용자: 4번째 사이클 시작에 프레이 필살기)
            if a == "str" and not late: pref = [p for p in pref if p != "ult_frey"]
            ok = False
            for attempt in range(2):
                if attempt:
                    # 한 번 '안 참'이면 손패를 다시 읽어 한 번 더(정렬 중 오탭 대비)
                    time.sleep(0.8); self.grab(); self.bad = set()
                    if not self.my_turn(): return
                    h = [x for x in self.usable() if attr(x[1]) == a]
                for nm in pref:
                    m = [x for x in h if x[1] == nm]
                    if m:
                        ok = self.play(sorted(m, key=lambda x: -self.rank(x))[0][0], "P4 사이클 %d %s %s" % (cyc + 1, a, nm)); break
                if ok or not any(x[1] in pref for x in h): break
            if ok: done += 1
            if not ok:
                # 사용자: 순서 카드가 없으면 합치기 우선 → 그다음 풀린 속성 → 아무 스킬. 12-19 실전: 프레이가 쓰러지면 근력 카드가
                # 영영 없어 매 턴 옮기기만 함 → 합치기 한 번 해 보고 다음 속성으로 넘어감
                # 12-19 저녁 사용자: 4페이즈는 최대한 스킬을 넘기지 말 것 → 합치기로 행동을 쓰지 않고 다음 속성으로(남는 칸은 스킬로 채움)
                self.log("  P4 %s 카드 없음 → 다음 속성(남는 칸은 스킬로)" % a)
        # 12-19 실전: 근력이 빠진 사이클도 세서 실제로는 2사이클 뒤에 프레이 필살기를 씀 → 세 장을 다 낸 사이클만 셈
        # 12-19 저녁 6연패 분석: 이긴 판은 4페이즈 4~6턴에 끝남. '세 장 다 낸 사이클만 세기'로 바꾼 뒤 프레이 필살기가 늦어져
        # 보스 턴이 늘고 아군이 쓰러짐 → 원래대로 4페이즈 턴마다 1사이클로 셈(4번째 턴 시작에 필살기)
        self.mem["cycle"] = cyc + 1
        self.log("  P4 이번 턴 %d/3장 → 완성 사이클 %d" % (done, self.mem["cycle"]))
        if False and done < 3:   # 12-19: 패 돌리기는 6연패 구간에 들어간 변경이라 끔(사용자 규칙: 남은 행동은 카드 옮기기)
            # 12-19 실전: 근력(프레이) 카드가 5턴 내내 안 들어옴 — 옮기기만 하면 새 카드를 거의 못 받음
            # → 사이클이 이미 깨진 턴엔 남은 칸에 필살기 아닌 카드를 내서 패를 돌림(사용자: 아무 스킬로 패 돌리기)
            for _ in range(3):
                self.grab()
                if not self.my_turn(): return
                h = [x for x in self.usable() if not x[1].startswith("ult") and x[2] != "U" and attr(x[1]) != "str"]
                if not h: break
                h.sort(key=lambda x: self.rank(x))
                self.play(h[0][0], "P4 패 돌리기 %s %s" % (h[0][1], h[0][2]))
        # 12-19 저녁 사용자: 근력 피해 면역이 풀린 상태에서 프레이 스킬을 썼으면 더 빨리 깼을 것 → 남는 칸은 옮기기 대신 스킬.
        # 프레이(근력) 단일기 우선 → 티르·스쿨드 공격 → 토르 → 스쿨드 자세. 필살기는 위 순서 규칙대로만 씀
        fill = ["frey1", "frey2", "tyr2", "tyr1", "skuld1", "thor1", "thor2", "skuld2"]
        for _ in range(4):
            self.grab()
            if not self.my_turn(): return
            h = [x for x in self.usable() if x[1] in fill]
            if not h: break
            h.sort(key=lambda x: (fill.index(x[1]), -self.rank(x)))
            self.play(h[0][0], "P4 남는 칸 스킬 %s %s" % (h[0][1], h[0][2]))
        self.finish("P4 남는 칸(낼 스킬 없음)")


if __name__ == "__main__":
    Eik(HERE).main(sys.argv)
