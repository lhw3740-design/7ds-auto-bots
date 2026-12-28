#!/usr/bin/env python3
"""초월의 스콜과 하티(4층) 봇 — 사용자 공략(12-19, skoll-hati/CLAUDE.md).

P1: 오른쪽 하티 지정. 도나르 1스킬(자세 해제) → 전체기 → 단일기, 센 카드 먼저. 도나르 2스킬은 안 씀.
P2: 왼쪽 스콜 지정. 같은 순서.
P3: 받는 피해 억제(상한) → 스콜·하티 필살기 게이지가 둘 다 3칸 이상일 때 3성 도나르 2스킬(모든 적 게이지 3칸 감소)로 해제.
    그 전엔 약한 카드·정화로 턴을 넘기고(전체기·필살기 아낌), 해제 뒤엔 전체기 우선.
사용: python3 bot.py run [횟수=5] / now / test x.png / mk
"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pybattle.core import Bot

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET = {1: (740, 760), 2: (279, 770)}     # 녹화에서 사용자가 누른 보스 위치(P1 오른쪽 하티, P2 왼쪽 스콜)


class Skoll(Bot):
    NAME = "스콜과 하티"
    LOOSE = {"need_move": 0.6, "phase1": 0.7, "phase2": 0.7, "phase3": 0.7, "sleep": 0.6, "victory": 0.6}
    LOOSE_MAD = {"sleep": 70, "phase1": 45, "phase2": 45, "phase3": 45, "victory": 60}
    NODE = (700, 725); REGISTER = (540, 1610); START = (548, 1830); RESULT_OK = (465, 1794)
    POTION_USE = (541, 1448); POTION_CLOSE = (891, 590)

    # ---- 3페이즈 필살기 게이지: 보스 레벨 원 오른쪽의 노란 점(윗줄 5 + 아랫줄) ----
    def unlock_popup(self):
        """12-28 사용자: 잠금 해제 창에서 안 넘어감 → 정해진 자리에서 못 알아보면 주변(상하 약 60px)을 찾아봄.
        다른 아이템·재화 창의 확인을 누르지 않게 일치 기준은 0.8 유지(맥 화면에서는 아직 검증 전)"""
        if super().unlock_popup(): return True
        return "unlock_pop" in self.tpl and self.find("unlock_pop", 904, 1116, 220, 860, step=4, ncc=0.8) is not None

    def gauges(self, samples=6):
        """필살기 게이지 칸 수. 12-19 사용자: 다음 턴에 찰 칸은 깜빡거림 → 여러 장 찍어 모든 장에서 켜진 칸만 셈"""
        locs = []
        for name, (cx, cy) in (("badge_l", (198, 578)), ("badge_r", (598, 578))):
            hit = self.find(name, cy - 50, cy + 50, cx - 60, cx + 60, step=2, ncc=0.7)
            locs.append((hit[0], hit[1]) if hit else None)
        lit = [None if l is None else [True] * 7 for l in locs]
        for k in range(samples):
            if k: time.sleep(0.25); self.grab()
            for j, l in enumerate(locs):
                if l is None: continue
                bx, by = l; idx = 0
                for dy, cnt in ((19, 5), (39, 2)):
                    for c in range(cnt):
                        x, y = bx + 44 + 20 * c, by + dy
                        p = self.scr[y - 3:y + 4, x - 3:x + 4].reshape(-1, 3).mean(0)
                        if not (p[0] > 170 and p[1] > 140 and p[2] < 120): lit[j][idx] = False
                        idx += 1
        return [None if l is None else sum(l) for l in lit]

    def read_gauges(self):
        """12-19 실전 3판째: 어빌리티 연출 직후 한 번 읽은 None + '지정 해제' 탭(실제로는 지정이 걸려 화면 확대)으로
        멀쩡한 판을 포기함(포기 직전 화면은 [7, 5]). → 여러 번 다시 읽고, 지정 탭이 안 통하면 되돌려 다시 읽음."""
        g = [None, None]
        for k in range(4):
            if k: time.sleep(1); self.grab()
            g = self.gauges()
            if None not in g: return g
        if not self.mem.get("p3_untarget"):
            self.mem["p3_untarget"] = True
            self.tap(*TARGET[2], "P3 대상 지정 해제(두 보스 게이지 보려고)")
            for k in range(3):
                time.sleep(1.2); self.grab()
                g2 = self.gauges()
                if None not in g2: return g2
            self.tap(*TARGET[2], "P3 지정 탭 되돌림(게이지가 그대로 안 보임)")
            for k in range(3):
                time.sleep(1.2); self.grab()
                g2 = self.gauges()
                if None not in g2: return g2
        return g

    def extra(self):
        try: return "게이지=%s" % (self.gauges(1),)
        except Exception as e: return "게이지 오류 %s" % e

    def order(self, ph, lifted):
        if ph in (1, 2):
            # 12-19 사용자: 1·2페이즈는 잡을 보스를 지정하고 단일기(전체기 안 씀). 자세 해제(도나르 1) → 센 단일기 순
            # 12-19 실전 2판: 넷째 장으로 나시엔스 1(약함)을 내서 1페이즈를 한 턴에 못 넘김(사용자는 한 턴) → 단일기 다음은
            # 사용자가 꼽은 센 카드(록시 2·에스카 2)를 나시엔스보다 먼저. 사용자 녹화 P1·P2도 넷째 장이 록시 플레임 그라인더.
            # donar2x = 3페이즈용 1장(가장 높은 등급)을 남기고 남는 천벌 강타(전체 150%) — 1·2페이즈를 한 턴에 못 넘겨
            # 빙결·봉인당하던 판(12-19 실전) 대응으로 나시엔스보다 먼저 씀
            # 12-19 6차: 2페이즈에 필살기 2장을 써서 상한 해제 턴에 몰아칠 화력이 없어 짐. 사용자 녹화도 1·2페이즈엔 필살기 안 씀
            # (해제 턴 = 천벌 강타 + 에스카노르 합기 + 전체기, 다음 턴 록시 필살기) → 1·2페이즈 필살기는 아낌
            return ["donar1", "breaknas", "roxy1", "merlin1", "roxy2", "esca2", "donar2x", "nas1", "nas2", "?"]
        if ph == 3 and not lifted:
            # 게이지가 찰 때까지 약한 카드로 턴 넘기기(전체기·필살기·도나르 2스킬 아낌)
            # 12-19 실전: 도나르가 봉인(회색 카드)되면 인식이 '?'가 되는데, 봇이 '?'를 내다가 봉인된 3성 천벌 강타를 버림
            # (봉인된 카드를 내면 효과 없이 사라짐) → 상한 해제 전엔 '?' 카드를 절대 안 냄
            return ["nas2", "nas1", "donar1", "merlin1", "roxy1", "roxy2", "esca2"]
        return ["ult", "esca2", "roxy2", "roxy1", "merlin1", "donar1", "nas1", "nas2", "?"]

    def pick(self, h, ph, lifted, first):
        order = self.order(ph, lifted)
        cand = []
        d2 = sorted([x for x in h if x[1] == "donar2" and x[2] not in ("u", 0)], key=lambda x: -x[2])
        keep = d2[0][0] if d2 else None
        for pos, name, rank in h:
            if rank in ("u", 0): continue
            if name == "donar2" and ph in (1, 2) and pos != keep: name = "donar2x"
            if name == "donar2" and not (ph == 3 and lifted): continue
            key = name if name in order else ("ult" if rank == "U" else "?")
            if name == "donar2x": name = "donar2"
            if key not in order: continue
            if key == "donar1" and ph in (1, 2) and not first: key = "nas1"   # 자세 해제는 턴 첫 장만, 나머지는 약한 단일기 취급
            # 도나르 1이 없으면 2성 이상 베노머스 댄스(자세 해제)를 첫 장으로
            if key == "nas1" and name == "nas1" and ph in (1, 2) and first and rank in (2, 3): key = "breaknas"
            r = 4 if rank == "U" else rank
            cand.append((order.index(key), -r, pos, name, rank))
        if not cand:
            # 단일기가 없으면 전체기(록시 2 → 에스카 2), 그것도 없으면 None → 카드 옮기기. 도나르 2스킬은 끝까지 아낌
            for want in ("roxy2", "esca2"):
                for pos, name, rank in h:
                    if name == want and rank not in ("u", 0): return pos, name, rank
            return None
        cand.sort()
        return cand[0][2:]

    def use_ability(self):
        """12-19 사용자: 에스카노르&멀린 어빌리티(라이트닝 플러리, 재사용 3턴)를 안 씀 → 빛나면 턴 처음에 누르고,
        연출이 끝난 뒤에도 그대로 빛나면(눌림이 씹힘) 한 번 더 누름. 녹화 0114: 한 번 탭으로 바로 발동."""
        for k in range(2):
            self.grab()
            ab = self.ability()
            if not ab:
                if k: self.log("  어빌리티 발동 확인(빛 꺼짐)")
                return
            self.tap(ab[0], ab[1], "에스카노르&멀린 어빌리티" + (" (다시)" if k else ""))
            t0 = time.time()
            time.sleep(2.5)
            while time.time() - t0 < 10:
                self.grab()
                if self.my_turn(): break
                time.sleep(0.7)
        self.grab()
        if self.ability(): self.snap("ability_still_lit"); self.log("  어빌리티가 아직 빛남(발동 안 됨?)")

    def turn(self, ph):
        lifted = self.mem.get("lifted", False)
        if ph in TARGET and not self.mem.get("tgt%d" % ph):
            self.tap(*TARGET[ph], "P%d 대상 지정" % ph); self.mem["tgt%d" % ph] = True; time.sleep(1)
        first = True
        self.grab()
        self.use_ability()
        for _ in range(8):
            self.grab()
            if not self.my_turn(): break
            h = self.hand()
            if ph == 3 and lifted and first:
                # 12-19 4차 1판: 해제 뒤 스콜만 쓰러지고 하티가 남아 30턴 정체(상한 해제는 2턴짜리 버프, 한쪽이 죽으면 다시 못 품)
                # → 해제 뒤 3턴이 지나도 3페이즈면 포기하고 다시 시작(사용자: 하나가 죽으면 다시 시작이 빠름)
                self.mem["lift_turns"] = self.mem.get("lift_turns", 0) + 1
                if self.mem["lift_turns"] > 3:
                    self.give_up("상한 해제 뒤 3턴이 지나도 3페이즈(보스 하나만 남아 정체)"); return
            if ph == 3 and not lifted:
                # 게이지는 턴 첫 화면에서만 읽음(카드를 놓으면 화면이 확대돼 점 위치가 어긋남 — 12-19 실전 0/4 오락가락)
                g = self.read_gauges() if first else self.mem.get("g_turn", [None, None])
                d2 = [x for x in h if x[1] == "donar2" and x[2] == 3]
                seen0 = [x for x in g if x is not None]
                if not d2 and len(seen0) == 2 and all(x >= 3 for x in seen0):
                    # 12-19 5차 1판: 턴 시작 손패엔 3성 천벌 강타가 있었는데 이 순간 읽기에서 빠져 게이지 [5,6]인 턴을 놓침
                    # → 게이지가 준비됐으면 손패를 몇 번 다시 읽어 봄
                    for _ in range(4):
                        time.sleep(0.6); self.grab(); h = self.hand()
                        d2 = [x for x in h if x[1] == "donar2" and x[2] == 3]
                        if d2: self.log("  (다시 읽어 3성 천벌 강타 찾음)"); break
                self.mem["g_turn"] = g
                self.log("  P3 게이지 %s, 3성 천벌 강타 %d장" % (g, len(d2)))
                seen = [x for x in g if x is not None]
                if first:   # 한 턴에 한 번만 셈(턴 안에서는 g_turn 재사용)
                    self.mem["miss"] = self.mem.get("miss", 0) + 1 if len(seen) == 1 else 0
                miss = self.mem.get("miss", 0)
                if first and len(seen) == 1 and miss < 2:
                    self.snap("gauge_one_missing"); self.log("  게이지 하나 안 보임 — 이번 턴은 포기 안 하고 다음 턴에 다시 확인")
                if len(seen) == 1 and miss >= 2:
                    # 12-19 사용자: 둘 중 하나가 쓰러지면 게이지를 3칸 줄여도 받는 피해 억제(최대 HP 5%)가 안 풀림 → 다시 시작이 빠름
                    self.give_up("3페이즈 상한 해제 전에 보스 하나가 쓰러짐(게이지 %s)" % g); return
                if d2 and len(seen) == 2 and all(x >= 3 for x in seen):
                    self.play(d2[0][0], "3성 천벌 강타 → 두 적 게이지 3칸 감소(상한 해제)")
                    lifted = self.mem["lifted"] = True; first = False; continue
            p = self.pick(h, ph, lifted, first)
            if p is None:
                if not self.move("낼 카드 없음 → 카드 옮기기"):
                    rest = [x for x in h if x[2] not in ("u", 0) and not (ph == 3 and not lifted and x[1] in ("?", "donar2"))]
                    if not rest: self.log("  낼 카드 없음"); break
                    self.play(rest[0][0], "어쩔 수 없이 %s" % rest[0][1])
                first = False; continue
            self.play(p[0], "%s %s" % (p[1], p[2])); first = False


if __name__ == "__main__":
    Skoll(HERE).main(sys.argv)
