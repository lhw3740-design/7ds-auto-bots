#!/usr/bin/env python3
"""초월의 에이크쉬르니르(4층) 봇 — 사용자 공략(12-19, eikthyrnir/CLAUDE.md).

속성: 스쿨드·티르 = 체력(hp), 프레이 = 근력(str), 토르 = 속력(spd). 카드 색이 아니라 캐릭터로 판단.
P1: 시작 패 고정 → 스쿨드 크레센트 그레이스 → 티르 리벨리온 심볼 → 토르 라이트닝 시프트 → 토르 썬더스톰(한 턴 처치, 급류 회피).
P2: 한 턴에 한 속성만(섞으면 공격 불가). 스쿨드 자세는 한 턴에 하나씩 먼저 → 같은 속성 단일기·티르. 모자라면 카드 옮기기.
P3: 홀수 턴 = 같은 속성 3장(다른 속성으로 가능하면 토르 보존) + 자세/이동. 짝수 턴 = 토르 2장·프레이 1장 보존 후 공격.
P4: 한 턴에 근력 1 → 체력 1 → 속력 1, 남은 행동은 카드 옮기기(합치기 우선). 순서에 맞는 카드가 없으면 합치기 → 아무 카드.
    체력 차례엔 티르 우선(개성: 적 1명일 때 스킬 사용 시 적 버프 해제 — 보스 회복 버프 대응).
    근→체→속 3사이클 뒤 근력 면역 풀림 → 4번째 사이클 시작에 프레이 필살기(절명).
"""
import json, os, sys, time
from collections import Counter
from pathlib import Path
from datetime import datetime
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pybattle.core import Bot
from eikthyrnir.recovery import FreezeRecoveryMixin, HostResumed
from eikthyrnir.supply import SupplyMixin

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


class Eik(SupplyMixin, FreezeRecoveryMixin, Bot):
    def grab(self):
        super().grab()
        # Sunday entry warning: positively match its unique text AND confirmation.
        # Restrict this to the entry observation loop; never confirm arbitrary dialogs.
        if getattr(self, "freeze_mode", None) == "enter" and self.has_any(["weekly_reset_text"]) and self.has_any(["weekly_reset_ok"]):
            self.check_stop()
            self.tap(710, 1190, "주간 초기화 임박 안내 확인")
            time.sleep(.8)
            super().grab()
        return self.scr

    def initial_streak(self):
        # 수정 후 사용자가 새 묶음을 요청했을 때만 명시적으로 한 번 초기화한다.
        if getattr(self, "new_batch", False):
            self.new_batch = False
            self.log("새 묶음: 이전 승패 기록 보존, 연패 카운터만 0부터 시작")
            return 0
        # 묶음 경계에서도 연속 실패 제한을 유지한다.
        try:
            with open(os.path.join(self.here, "results.json"), encoding="utf-8") as f:
                recent = json.load(f)[-3:]
        except FileNotFoundError:
            return 0
        for count, result in enumerate(reversed(recent)):
            if result["r"] == "win":
                return count
        return len(recent)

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
        try:
            return self._turn(ph)
        except HostResumed:
            self.log("  잠자기 전 카드 선택 중단 → 새 턴 관측으로 복귀")

    def _turn(self, ph):
        # 마지막 칸 입력 지연으로 같은 턴이 다시 반환될 수 있다(12-20 16:28 ccce).
        # 페이즈 턴/신호등 사이클을 다시 세지 않고 남은 행동만 처리한다.
        if "c" in self.slots():
            self.log("  이미 낸 칸이 있음 → 같은 턴 남은 칸만 처리")
            self.fill_rest()
            return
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

    def dmg(self, save=(), reserve=None, phase=None):
        for _ in range(6):
            self.grab()
            if not self.my_turn(): return
            if phase is not None and self.phase() != phase: return
            h = self.spare_cards([x for x in self.usable() if x[1] not in save], reserve or {})
            if not h:
                if reserve: self.fill_rest()
                else: self.finish()
                return
            h.sort(key=lambda x: (DMG.index(x[1]) if x[1] in DMG else 99, -self.rank(x)))
            self.play(h[0][0], "%s %s" % (h[0][1], h[0][2]))

    @staticmethod
    def spare_cards(hand, reserve):
        """Keep normal attribute cards for the next signal cycle, preserving ult policy."""
        counts = {a: sum(attr(x[1]) == a and not x[1].startswith("ult") for x in hand)
                  for a in reserve}
        return [x for x in hand if x[1].startswith("ult") or attr(x[1]) not in reserve
                or counts[attr(x[1])] > reserve[attr(x[1])]]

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
        if any(x[1] == "skuld2" for x in h) and (sum(attr(x[1]) == "hp" for x in h) >= 2
                or self.mem.get("p2_last_attr") in ("str", "spd")):
            a = "hp"  # 공격 턴 뒤 자세 1장뿐이어도 보호: P2 프레이 조기 사망 보완.
        c = sum(attr(x[1]) == a for x in h)
        self.mem["p2_last_attr"] = a
        self.log("  P2 이번 턴 속성 %s (%d장)" % (a, c))
        used_stance = False
        for _ in range(4):
            self.grab()
            if not self.my_turn() or self.phase() != 2: return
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
        self.fill_rest()  # 같은 속성 부족 시 자세 재사용·임의 공격 없이 이동/닫기로 종료

    def blessing_attr(self, attacks):
        counts = Counter(attr(x[1]) for x in attacks)
        feasible = [a for a in ('hp', 'str', 'spd') if counts[a] >= 3]
        if not feasible: return self.best_attr(attacks)
        # Blessing first; among valid choices avoid exhausting either signal color.
        # User-approved Thor reserve wins ties, but not at the cost of zero STR.
        def score(a):
            left = dict(counts); left[a] -= 3
            strength, speed = left.get('str', 0), left.get('spd', 0)
            return (min(strength, 1)+min(speed, 1), min(strength, 1)+min(speed, 2),
                    a == 'hp', a != 'spd', counts[a])
        chosen = max(feasible, key=score)
        return chosen, counts[chosen]

    def p3(self, n):
        if n % 2 == 0:
            # 12-19 실전: 여기서 프레이·토르 필살기를 써서 4페이즈(4사이클 절명, 속력 카드 부족)에 없었음 → 아껴 둠
            # 12-27 3연패 중 두 판: 마지막 토르 일반기 2장까지 소모해 P4 속력 순서가 막힘.
            # 가호용 홀수 턴은 기존 규칙 유지. 짝수 턴만 토르 2장·프레이 1장을 남긴다.
            self.log("  P3 짝수 턴 → 토르 일반기 2장·프레이 1장 및 두 필살기 보존")
            self.grab()
            if self.my_turn() and self.phase() == 3:
                self.play_name(["skuld2"], "P3 짝수 턴 방어 자세(한 턴 1장)")
            self.dmg(save=("ult_frey", "ult_thor"), reserve={"spd": 2, "str": 1}, phase=3)
            return
        h = self.usable()
        attacks = [x for x in h if x[1] != "skuld2"]
        a, c = self.blessing_attr(attacks)
        self.log("  P3 홀수 턴: 가호용 %s 3장 (보유 %d)" % (a, c))
        done = 0
        for _ in range(4):
            if done >= 3: break
            self.grab()
            if not self.my_turn() or self.phase() != 3: return
            h = [x for x in self.usable() if attr(x[1]) == a and x[1] != "skuld2"]
            if not h: break
            h.sort(key=lambda x: (x[1].startswith("ult"), DMG.index(x[1]) if x[1] in DMG else 99))
            if self.play(h[0][0], "P3 가호 %d/3 %s" % (done + 1, h[0][1])): done += 1
        if done < 3: self.log("  P3 같은 속성 %d장뿐(가호 못 받을 수 있음)" % done)
        self.grab()
        if self.my_turn() and self.phase() == 3 and not self.play_name(["skuld2"], "P3 남은 칸 스쿨드 자세"):
            self.fill_rest()  # 이동 실패 시 임의 공격으로 보존한 토르를 쓰지 않는다.

    def need_attr(self):
        # 12-21: 방패와 칼 사이에 버프가 끼면 고정 오프셋은 버프 색을 읽는다.
        # 칼 형태와 속성 공을 함께 확인하고 모호하면 저장한 순서를 따른다.
        from eikthyrnir.signal_vision import next_attribute
        return next_attribute(self.scr)

    def boss_stance(self):
        """보스 반격 자세(주황 사각 + 꺾인 화살표, 디펜시브 혼: 맞으면 1500% 반격). 12-20 실전 jpg: 자세 턴 주황 68~201, 평소 0~33"""
        a = self.scr[20:100:2, 180:760:2].astype(int)
        R, G, B = a[..., 0], a[..., 1], a[..., 2]
        return int(((R > 200) & (G > 120) & (G < 190) & (B < 70)).sum()) > 55

    def str_immune(self):
        """Confirmed removal is permanent, but absence needs repeated evidence."""
        if self.mem.get("str_immunity_removed"): return False
        from eikthyrnir.signal_vision import strength_immunity
        readings = []
        for sample in range(3):
            if sample:
                time.sleep(.6)
                self.grab()
                if not self.my_turn() or self.phase() != 4: return None
            detail = {}
            observed = strength_immunity(self.scr, detail)
            signal = self.need_attr()
            screenshot = self.snap("p4_immunity_%d" % sample)
            readings.append({"observed": observed, "signal": signal, "screenshot": screenshot, **detail})
            if observed is True:
                self.mem["str_immunity_seen"] = True
                break
        confirmed = (len(readings) == 3 and all(r['observed'] is False and r['signal'] for r in readings)
                     and (self.mem.get('str_immunity_seen') or self.mem.get('full', 0) >= 3))
        result = True if any(r['observed'] is True for r in readings) else (False if confirmed else None)
        if confirmed:
            self.mem["str_immunity_removed"] = True
            self.log("  P4 근력 면역 해제 3회 확인 → 이번 전투 동안 유지")
        self._immunity_event({"t": datetime.now().astimezone().isoformat(), "result": result,
                              "full_cycles": self.mem.get('full', 0), "readings": readings})
        return result

    def _immunity_event(self, event):
        with (Path(self.here) / "immunity_checks.jsonl").open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(event, ensure_ascii=False) + "\n")

    def p4(self):
        """사용자 12-19 저녁: 신호등은 턴을 넘어 이어짐(1턴 근·체·속·근 → 2턴 체·속·근·체). 보스 HP바 위 '속성+칼' 아이콘이
        다음에 쓸 속성. 스킬은 최대한 넘기지 않음. 3사이클(4페이즈 4번째 턴)부터 근력 차례에 프레이 필살기."""
        CYC = ["str", "hp", "spd"]
        cyc = self.mem.get("cycle", 0)
        self.grab()
        imm = self.str_immune()
        # 사용자 12-19 저녁: 근력 면역(빨간 방패)이 사라지면 바로 프레이 필살기(보통 근·체·속 3사이클 뒤 4번째 근력 카드).
        # 불명확한 판독으로 순서 밖 공격을 허용하지 않는다. 3사이클 뒤 추가 절명은 아래에서 별도 처리.
        late = imm is False
        if imm and cyc >= 2: self.snap("p4_imm_check")     # 면역 판정 확인용 원본 화면(12-19)
        self.log("  P4 근력 면역 %s → 프레이 필살기 %s" % ({True: "있음", False: "풀림", None: "모름"}[imm], "우선" if late else "일반기 우선 후 필요시 사용"))
        seen = self.need_attr()
        start = seen or self.mem.get("seq_next", "str")
        self.log("  P4 다음 속성 %s(아이콘 %s)" % (start, seen))
        i = CYC.index(start); broken = False; played = 0
        # 12-20 정오: 한 턴에 4장(근·체·속·근)을 내면 근력(프레이) 카드가 모자라 다음 턴들이 막히고, 프레이 필살기도 4번째 칸에 써 버림
        # → 한 턴에 3장(근·체·속)만 순서대로 + 4번째는 옮기기(7/8승 하던 방식). 3장씩이면 다음 턴도 같은 속성부터라 순서가 이어짐.
        #   중간에 끊기면 다음 턴 아이콘이 이어갈 속성을 알려 줌
        for k in range(3):
            self.grab()
            if not self.my_turn(): break
            a = CYC[i % 3]
            h = [x for x in self.usable() if attr(x[1]) == a]
            # 사용자 12-20: 근력 카드가 프레이 필살기뿐이면 면역이 있어도 필살기를 써서 순서를 지킴(순서 지키기가 우선)
            # 일반 근력 카드가 있으면 면역 중에는 그 카드를 먼저 쓴다.
            # 다른 캐릭터 필살기는 순서 지키는 데 씀(사용자 12-20)
            pref = {"str": (["ult_frey", "frey1", "frey2"] if late else ["frey1", "frey2", "ult_frey"]), "hp": ["tyr2", "tyr1", "skuld1", "ult_tyr", "ult_skuld"],
                    "spd": ["thor1", "thor2", "ult_thor"]}[a]
            # 12-19 21시: 체력 차례에 스쿨드 자세(공격 아님)를 냈더니 다음 턴 아이콘이 이어지지 않고 같은 속성(속력)으로 돌아감
            # → 신호등엔 공격 스킬만
            ok = False
            for attempt in range(2):
                if attempt:
                    time.sleep(0.8); self.grab(); self.bad = set()
                    if not self.my_turn(): break
                    h = [x for x in self.usable() if attr(x[1]) == a]
                for nm in pref:
                    m = [x for x in h if x[1] == nm]
                    if m:
                        ok = self.play(sorted(m, key=lambda x: -self.rank(x))[0][0], "P4 %s 차례 %s" % (a, nm)); break
                if ok or not any(x[1] in pref for x in h): break
            if not ok:
                self.log("  P4 %s 카드 없음 → 신호등은 여기서 멈춤, 남는 칸은 스킬로" % a); broken = True; break
            i += 1
            played += 1
        self.mem["seq_next"] = CYC[i % 3]
        self.mem["cycle"] = cyc + 1
        if not broken and played == 3:
            self.mem["stuck"] = 0
            self.mem["full"] = self.mem.get("full", 0) + 1
            # 사용자 12-20(흔한 공략): 근체속 ×3사이클이 끝나면 근력 면역이 풀리니 3사이클을 끝낸 그 턴 4번째 칸에 바로 프레이 필살기
            if self.mem["full"] >= 3 and self.mem["seq_next"] == "str" and imm is not True:
                self.grab()
                if self.my_turn() and self.play_name(["ult_frey"], "P4 %d사이클 완료 → 4번째 칸 프레이 필살기(절명)" % self.mem["full"]):
                    self.mem["seq_next"] = "hp"
            # 12-21 패배 로그: 순서를 완성한 턴에도 자세를 손에 두고 이동만 한 뒤
            # 프레이가 이탈했다. 원인은 미확정이나, 남는 칸에 피해 감소 자세를
            # 한 장 쓰는 방어적 보완. 절명 마무리 우선순위는 유지한다.
            self.grab()
            if self.my_turn():
                self.play_name(["skuld2"], "P4 남은 칸 방어 자세(한 턴 1장)")
        if broken:
            # 사용자 규칙: 순서 카드가 없으면 합치기로 패 정리를 먼저 한다.
            # 12-21 18:02: 티르 1성 두 장이 떨어져 있었지만 대체 공격부터
            # 소비했다. 합칠 수 없을 때만 아래 대체 스킬 판단으로 넘어간다.
            for _ in range(4):
                self.grab()
                if not self.my_turn(): return
                if not self.move("P4 순서 카드 부족 → 합치기 우선", merge_only=True):
                    break
            # 12-20 실전 분석: 진 판은 4페이즈 4~5턴째 보스가 버프(공격·방어·회복, 파란 아이콘)·반격 자세를 건 뒤 아군 2명이 한꺼번에 쓰러짐.
            # 남는 칸(순서는 이미 깨짐): ① 스쿨드 자세(아군 받는 피해 -35%, 한 번에 최대 HP 50% 상한) ② 티르(적 버프 해제)
            # ③ 보스가 반격 자세가 아니면 다른 공격. 반격 자세면 추가 공격 안 함(맞을 때마다 1500% 반격) → 옮기기
            st = self.boss_stance()
            # 12-20 승률 비교: 남는 칸을 옮기기로 채우던 판 7/8 승, 공격으로 채운 뒤 8/19 승. 보스 '생명의 씨앗'은 맞을 때마다
            # 풀리며 30만 회복 + 리프레시 때 풀린 수만큼 능력치 증가(웹 공략) → 순서 밖 공격은 오히려 보스를 키움.
            # 남는 칸 = 스쿨드 자세(피해 감소)·티르(버프 해제)만, 나머지는 옮기기(사용자 원래 규칙)
            fill = ["skuld2", "tyr2", "tyr1"]
            # 12-20 12:14 패배: 토르가 쓰러져 속력 차례에서 4턴 내내 옮기기만 함 — 근력 면역이 풀리고 프레이 필살기·카드가 손에 있었는데도.
            # 사용자 규칙: 합칠 게 없으면 '풀린 속성' 스킬 → 그래도 안 되면 아무 스킬로 패 돌리기.
            if late: fill = ["skuld2", "ult_frey", "frey1", "frey2", "tyr2", "tyr1"]          # 근력 면역 풀림 → 프레이 공격이 통함
            stuck = self.mem.get("stuck", 0) + 1; self.mem["stuck"] = stuck
            if stuck >= 2 and not st: fill += ["frey1", "frey2", "skuld1", "thor1", "thor2"]   # 2턴 연속 막힘 → 아무 공격으로 패 돌리기
            if st:
                self.log("  P4 보스 반격 자세 → 남는 칸에 추가 공격 안 함")
                fill = ["skuld2"]
            used_stance = False
            used_attack = False
            for _ in range(4):
                self.grab()
                if not self.my_turn(): return
                h = [x for x in self.usable() if x[1] in fill
                     and not (used_stance and x[1] == "skuld2")]
                if not h: break
                # 순서 밖 패 정리로 다음 근력/속력 카드까지 전부 소모하지 않는다.
                # 근력 면역이 실제로 풀린 경우에는 기존 마무리 공격을 허용한다.
                # Even after immunity opens, keep a normal STR/SPD card for the
                # next signal; permit at most one out-of-sequence attack per turn.
                h = self.spare_cards(h, {"spd": 1, "str": 1})
                if used_attack: h = [x for x in h if x[1] == "skuld2"]
                if not h: break
                h.sort(key=lambda x: (fill.index(x[1]), -self.rank(x)))
                if self.play(h[0][0], "P4 남는 칸 스킬 %s %s" % (h[0][1], h[0][2])):
                    if h[0][1] == "skuld2": used_stance = True
                    else: used_attack = True
        # 순서 밖 공격은 회복/반격을 유발할 수 있다. 이동 실패 시에도
        # finish()의 임의 공격 대체를 쓰지 않고 공통 이동/칸 닫기로 끝낸다.
        self.fill_rest()

if __name__ == "__main__":
    bot = Eik(HERE)
    bot.new_batch = "--new-batch" in sys.argv
    bot.main(sys.argv)
