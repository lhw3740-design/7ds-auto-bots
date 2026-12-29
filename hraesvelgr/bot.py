#!/usr/bin/env python3
"""초월의 흐레스벨그(4층) 봇 — 사용자 공략(12-19, hraesvelgr/CLAUDE.md).

P1: 2페이즈용 2성 카드 3장을 남긴다. 1성 카드를 약한 것부터(발키리 1·2 → 멀린 전체 → 티르 1·2 → 멀린 단일), 토르는 마지막.
    2성 이상이 이미 3장 넘게 있으면 남는 것은 써도 됨. 2성 3장이 모였으면 토르도 상관없음(사용자 확인).
P2: 첫 턴에 2성 3장(흐레스벨그의 가호) → 다음 턴부터 피해 순위(토르 → 필살기(티르 먼저) → 티르 → 멀린 단일 → 멀린 전체 → 발키리 단일).
P3: 불사 스택은 토르 공격·강격·증폭(티르 1, 발키리 1·필살기, 멀린 1)으로만 제거.
    치명타가 안 나면 보스에 '주는 피해 증가' → 치명 확률 낮은 캐릭터부터(발키리 → 멀린 → 티르 → 토르) 내서 마지막에 치명으로 지움.
P4: 피해 순위.
사용: python3 bot.py run [횟수=5] / now / test x.png / mk
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pybattle.core import Bot

HERE = os.path.dirname(os.path.abspath(__file__))

WEAK = ["valk1", "valk2", "merlin2", "tyr1", "tyr2", "merlin1", "thor1", "thor2"]          # P1: 약한 것부터
DMG = ["thor1", "thor2", "ult_thor", "ult_tyr", "ult_merlin", "ult_valk", "ult",
       "tyr1", "tyr2", "merlin1", "merlin2", "valk1", "valk2"]                            # P2 둘째 턴·P4
BREAK = {"thor1", "thor2", "ult_thor", "tyr1", "valk1", "ult_valk", "merlin1"}           # P3 불사 제거
CRIT = {"valk": 0, "merlin": 1, "tyr": 2, "thor": 3}                                       # 치명 확률 낮은 순


def who(name):
    n = name.replace("ult_", "")
    for k in CRIT:
        if n.startswith(k): return k
    return None


class Hraes(Bot):
    NAME = "흐레스벨그"
    STOP_AFTER_LOSSES = None  # 사용자 2026-12-29: 연패로 종료하지 않고 지정 횟수까지
    LOOSE = {"need_move": 0.6, "phase1": 0.7, "phase2": 0.7, "phase3": 0.7, "phase4": 0.7, "sleep": 0.6, "victory": 0.6}
    LOOSE_MAD = {"sleep": 70, "phase1": 45, "phase2": 45, "phase3": 45, "phase4": 45, "victory": 60}
    NODE = (700, 725); REGISTER = (540, 1610); START = (552, 1830); RESULT_OK = (527, 1774)
    POTION_USE = (541, 1448); POTION_CLOSE = (891, 590)

    def unlock_popup(self):
        # Current Normal dialog spends the owned weekly challenge opportunity.
        return super().unlock_popup() or self.has("weekly_unlock")

    def usable(self, h):
        return [x for x in h if x[2] not in ("u", 0)]

    def turn(self, ph):
        if ph == 2 and not self.mem.get("p2_open"):
            self.mem["p2_open"] = True; self.p2_first()
        elif ph == 3: self.p3()
        elif ph == 1: self.p1()
        else: self.by_order(DMG)

    def fill(self, n=4):
        return 4 - self.slots().count("c")

    def by_order(self, order, avoid=()):
        for _ in range(6):
            self.grab()
            if not self.my_turn(): return
            h = [x for x in self.usable(self.hand()) if x[0] not in avoid]
            if not h: h = self.usable(self.hand())
            if not h: self.log("  낼 카드 없음"); return
            h.sort(key=lambda x: (order.index(x[1]) if x[1] in order else len(order), -(4 if x[2] == "U" else x[2])))
            p = h[0]; self.play(p[0], "%s %s" % (p[1], p[2]))

    def p1(self):
        for _ in range(6):
            self.grab()
            if not self.my_turn(): return
            h = self.usable(self.hand())
            if not h: self.log("  낼 카드 없음"); return
            # 12-19 실전 패배(2성 2장 + 3성 1장 → 봉인돼 짐)에서 추측: 기믹이 "랭크2 카드 3장"이라 3성은 안 침 → 2성만 셈(사용자 확인 전)
            twos = [x for x in h if x[2] == 2]
            keep = 3 if len(twos) >= 3 else len(twos)
            # 2성 카드 중 센 것 3장은 남김(DMG 순서 앞쪽이 셈)
            twos.sort(key=lambda x: DMG.index(x[1]) if x[1] in DMG else 99)
            kept = {x[0] for x in twos[:keep]}
            enough = len(twos) >= 3
            # 12-19 6차: 턴 중간에 손패 읽기가 흔들려(봉인 깜빡임) 남겨 둘 2성을 내 버림 → 1성(이름 아는 것)만 냄.
            # 2성은 3장 넘게 있을 때 남는 것만. 낼 게 없으면 카드 옮기기(턴 넘김)
            cand = [x for x in h if x[2] == 1 and x[1] != "?"]
            if not cand and len(twos) > 3: cand = [x for x in twos[3:]]
            if not cand:
                if not self.move("P1 1성 카드 없음 → 카드 옮기기"): self.log("  P1 낼 1성 없음"); return
                continue
            order = WEAK if not enough else ["valk1", "valk2", "merlin2", "tyr1", "tyr2", "merlin1", "thor1", "thor2"]
            cand.sort(key=lambda x: (order.index(x[1]) if x[1] in order else len(order), x[2] if x[2] != "U" else 4))
            self.log("  P1 2성 이상 %d장(남김 %s)" % (len(twos), sorted(kept)))
            # 1성끼리만 합침(2성끼리 합치면 3성이 돼 가호용 2성이 줄어듦)
            if not enough and self.move("P1 2성 만들기(같은 1성 카드 합치기)", merge_only=True, max_rank=1): continue
            p = cand[0]
            self.play(p[0], "%s %s" % (p[1], p[2]))

    def p2_first(self):
        """2페이즈 첫 턴: 2성 카드 3장(가호) → 나머지 한 칸은 피해 순위"""
        used = 0
        for _ in range(6):
            self.grab()
            if not self.my_turn(): return
            h = self.usable(self.hand())
            twos = [x for x in h if x[2] == 2]
            if used < 3 and not twos and self.move("P2 2성 만들기(1성 합치기)", merge_only=True, max_rank=1): continue
            if used < 3 and twos:
                twos.sort(key=lambda x: DMG.index(x[1]) if x[1] in DMG else 99)
                p = twos[0]
                if self.play(p[0], "P2 가호용 2성 %d/3: %s" % (used + 1, p[1])): used += 1
                continue
            if used < 3: self.log("  P2 2성 카드가 %d장뿐" % used)
            self.by_order(DMG); return

    def p3(self):
        """불사 제거 카드 우선, 치명 낮은 캐릭터 먼저 → 토르는 마지막"""
        self.grab()
        h = self.usable(self.hand())
        n = self.fill()
        br = [x for x in h if x[1] in BREAK]
        # 12-19 실전: 멀린 더블 마나 퓨전(쇄도)은 3페이즈 불사 스택 +2 → 절대 안 냄(그 판 18턴 끌다 짐). 남는 칸은 카드 옮기기
        other = [x for x in h if x[1] not in BREAK and x[1] not in ("merlin2", "?")]
        br.sort(key=lambda x: (DMG.index(x[1]) if x[1] in DMG else 99))
        pick = br[:n]
        if len(pick) < n:
            other.sort(key=lambda x: (DMG.index(x[1]) if x[1] in DMG else 99))
            pick = other[:n - len(pick)] + pick          # 제거 못 하는 카드는 먼저
        # 치명 낮은 순(같은 캐릭터면 그대로), 제거 못 하는 카드는 맨 앞
        pick.sort(key=lambda x: (x[1] in BREAK, CRIT.get(who(x[1]), -1)))
        names = [p[1] for p in pick]
        self.log("  P3 순서 %s" % names)
        for name in names:
            self.grab()
            if not self.my_turn(): return
            h = self.usable(self.hand())
            m = [x for x in h if x[1] == name]
            if not m: continue
            self.play(m[0][0], "P3 %s %s" % (m[0][1], m[0][2]))
        # 남은 칸: 쇄도 카드 대신 카드 옮기기(합치기 우선 → 다음 턴 손패가 바뀜)
        for _ in range(4):
            self.grab()
            if not self.my_turn(): return
            h = [x for x in self.usable(self.hand()) if x[1] in BREAK]
            if h:
                h.sort(key=lambda x: CRIT.get(who(x[1]), -1)); self.play(h[0][0], "P3 남은 칸 %s" % h[0][1]); continue
            if not self.move("P3 쇄도(멀린 2) 대신 카드 옮기기"): break


if __name__ == "__main__":
    Hraes(HERE).main(sys.argv)
