#!/usr/bin/env python3
"""초월의 스콜과 하티(4층) 봇 — 사용자 공략(12-19, skoll-hati/CLAUDE.md).

P1/P2: 지정 보스 공격. 나시엔스 정화와 최고 도나르 2스킬은 P3용 보존.
P2: 왼쪽 스콜 지정. 같은 순서.
P3: 받는 피해 억제(상한) → 스콜·하티 필살기 게이지가 둘 다 3칸 이상일 때 3성 도나르 2스킬(모든 적 게이지 3칸 감소)로 해제.
    해제 턴은 나시엔스 정화/필살기 → 천벌 강타. 마엘의 게이지 감소 단일기는 해제 전 금지.
사용: python3 bot.py run [횟수=5] / now / test x.png / mk
"""
import os, sys, time
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pybattle.core import Bot, Stop, adb, compare, card_feat, HAND_X, SLOT_X

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET = {1: (740, 760), 2: (279, 770)}     # 녹화에서 사용자가 누른 보스 위치(P1 오른쪽 하티, P2 왼쪽 스콜)


class Skoll(Bot):
    NAME = "스콜과 하티"
    STOP_AFTER_LOSSES = None  # 사용자 2026-12-29: 연패로 종료하지 않고 지정 횟수까지
    LOOSE = {"need_move": 0.6, "phase1": 0.7, "phase2": 0.7, "phase3": 0.7, "sleep": 0.6, "victory": 0.6}
    LOOSE_MAD = {"sleep": 70, "phase1": 45, "phase2": 45, "phase3": 45, "victory": 60}
    NODE = (700, 725); REGISTER = (540, 1610); START = (548, 1830); RESULT_OK = (465, 1794)
    POTION_USE = (541, 1448); POTION_CLOSE = (891, 590)

    def load(self):
        super().load()
        from PIL import Image
        self.gray_cards={}
        for name,ref in self.cards:
            # Same reduction as card_feat, retaining shape while ignoring tint.
            rgb=ref.reshape(13,9,3)
            gray=np.repeat(rgb.mean(2,keepdims=True),3,axis=2).ravel()
            gray-=gray.mean();gray/=np.linalg.norm(gray)+1e-6
            self.gray_cards[name]=gray
        self.donar_gold_stars=np.asarray(Image.open(os.path.join(self.here,"anchors","donar_gold_stars.png")).convert("RGB"),dtype=np.float32)
        self.donar_sealed_refs = [np.asarray(Image.open(os.path.join(self.here,"anchors",n+".png")).convert("RGB"),dtype=np.float32)
                                  for n in ("donar_sealed","donar_cracked")]
        self.donar_gold_refs = [self.donar_gold_stars] + [np.asarray(Image.open(os.path.join(self.here,"anchors",n+"_gold_stars.png")).convert("RGB"),dtype=np.float32) for n in ("donar_sealed","donar_cracked","donar_dark","donar_released")]
        self.blocked_donar=set()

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

    def move_prompt(self, scr=None):
        image=self.scr if scr is None else scr
        n,m=self.score("need_move_air",image)
        return n>=.80 and m<=32

    def has(self, name, scr=None):
        if name == "need_move" and self.move_prompt(scr): return True
        return super().has(name,scr)

    def _slot_read(self, scr, xs):
        slots=list(super()._slot_read(scr,xs))
        if self.move_prompt(scr):
            # New prompt lights the frame and overlays text on the lower half.
            # Inspect the dark card-back above the letters, not the whole slot.
            for i,x in enumerate(xs):
                top=scr[1405:1445,x+12:x+88]
                if top.mean()<115 and top.std()<25: slots[i]="e"
        return "".join(slots)

    def allied_hp_visible(self, scr=None):
        image=self.scr if scr is None else scr
        area=image[900:1150,:]
        green=(area[...,1]>130)&(area[...,1]>1.3*area[...,0])&(area[...,1]>1.5*area[...,2])
        # Attack cinematics can leave an empty action row on screen, but hide
        # allied HP bars. Require a long horizontal HP band as well as slots.
        return green.sum()>1000 and green.sum(axis=1).max()>120

    def my_turn(self, scr=None):
        return self.allied_hp_visible(scr) and super().my_turn(scr)

    def hand(self, scr=None):
        hand=super().hand(scr);image=self.scr if scr is None else scr
        out=[];self.blocked_donar=set()
        for pos,name,rank in hand:
            x=HAND_X[pos];art=image[1700:1830,x-45:x+45]
            feature=card_feat(np.repeat(art.mean(2,keepdims=True),3,axis=2))
            if rank in ("U","u"):
                scores=sorted((float(feature @ ref),key) for key,ref in self.gray_cards.items() if key.startswith("ult_"))
                if scores and scores[-1][0]>=.88 and (len(scores)==1 or scores[-1][0]-scores[-2][0]>=.04):
                    name=scores[-1][1]
            else:
                # Attack-seal desaturates Donar art AND darkens gold into the
                # bronze threshold. Identify art by shape, then verify gold stars.
                score=float(feature @ self.gray_cards["donar2"])
                sealed_score=max(compare(art,ref)[0] for ref in self.donar_sealed_refs)
                if name=="donar2" or score>=.90 or sealed_score>=.90:
                    name="donar2"
                    band=image[1860:1890,x-45:x+45]
                    n=max(compare(band,ref)[0] for ref in self.donar_gold_refs)
                    if rank!=3 and n>=.90:
                        rank=3;self.blocked_donar.add(pos)
            # The right-aligned hand leaves battlefield scenery in used slots.
            # Core may label that scenery ?1/?2; it must never be a move source.
            if name != "?": out.append((pos,name,rank))
        return out

    def move(self, why="", merge_only=False, max_rank=2):
        """Only drag between positively identified, occupied card positions."""
        if self.mem.get("thunderclap_pending"): return False
        self.grab()
        h = self.hand()
        occupied = {c[0] for c in h if c[1] != "?"}
        pair = None
        normal = [c for c in h if c[2] in (1,2,3)]
        for a in normal:
            for b in normal:
                dest = a[0]+1
                if (b[0] > dest and dest in occupied and a[1:] == b[1:]
                        and a[2] <= max_rank):
                    pair = (b[0],dest); break
            if pair: break
        if pair is None:
            if merge_only or len(occupied)<2: return False
            pair = tuple(sorted(occupied)[:2])
        before = self.slots().count("c")
        self.check_stop()
        adb("shell","input","swipe",str(HAND_X[pair[0]]),"1760",
            str(HAND_X[pair[1]]),"1760","900")
        self.log("  카드 옮김 %d→%d %s" % (*pair,why))
        time.sleep(1.5); self.grab()
        return self.slots().count("c") > before or not self.my_turn()

    def ready_cleanse(self):
        g=self.mem.get("g_turn",[])
        return (self.phase()==3 and not self.mem.get("lifted") and len(g)==2
                and all(x is not None and x>=3 for x in g)
                and self.cleanse_card(self.hand()) is not None)

    def fill_rest(self):
        # Even inherited recovery must not close a slot reserved for Thunderclap.
        if self.mem.get("thunderclap_pending") or self.ready_cleanse():
            self.snap("p3_pending_before_fill")
            self.log("  정화 뒤 천벌 강타 미확인 → 남은 칸을 소모하지 않고 중지")
            raise Stop()
        if self.move_prompt(): return self.unstick()
        return super().fill_rest()

    def unstick(self):
        if self.mem.get("thunderclap_pending") or self.ready_cleanse():
            self.snap("p3_pending_before_unstick")
            raise Stop()
        self.grab()
        if not self.move_prompt(): return super().unstick()
        ph=self.phase();slots=self.slots()
        xs={4:SLOT_X,3:self.SLOT_X3,2:self.SLOT_X2,1:self.SLOT_X1}[len(slots)]
        empty=[xs[i]+50 for i,c in enumerate(slots) if c=="e"]
        self.log("  새 슬롯 안내 확인 → 확인된 빈 칸 %d개 닫기" % len(empty))
        self.snap("close_prompt_before")
        # The text disappears after the first X; finish the initially verified
        # empty slots, without dragging cards or guessing a different layout.
        for x in empty:
            self.grab()
            if self.phase()!=ph or self.result_screen(): break
            self.tap(x,1480,"안내 화면의 빈 칸 닫기")
            time.sleep(.8)
        self.grab();self.snap("close_prompt_after")

    @staticmethod
    def rank_value(card):
        return 4 if card[2] in ("U","u") else card[2]

    def protected(self, hand, ph, lifted):
        """Keep a cleanse and the strongest Thunderclap through the unlock turn."""
        keep = set()
        if ph in (1,2) or (ph == 3 and not lifted):
            for name in ("nas2","donar2"):
                cards = [c for c in hand if c[1] == name]
                if cards: keep.add(max(cards,key=self.rank_value)[0])
            keep.update(c[0] for c in hand if c[1] == "ult_nas")
            if ph in (2,3):
                aoe=[c for c in hand if c[1] in ("escanor2","mael2","roxy2")]
                if aoe: keep.add(max(aoe,key=lambda c:(self.rank_value(c),c[1]!="roxy2"))[0])
        return keep

    AOE = {"ult_duo","escanor2","mael2","roxy2","donar2"}
    SUPPORT = {"nas2","ult_nas"}

    def candidates(self, hand, ph, lifted):
        keep=self.protected(hand,ph,lifted)
        out=[]
        for c in hand:
            pos,name,rank=c
            cleansed=ph==3 and self.mem.get("cleanse_queued",False)
            if pos in keep or name=="?": continue
            if pos in getattr(self,"blocked_donar",set()) and not cleansed: continue
            if rank in ("u",0) and not (lifted and cleansed and name in self.AOE): continue
            if ((ph in (1,2) or not lifted) and rank=="U"): continue
            if ph==3:
                # Both wolves must survive until the finishing AoEs. A single
                # target ultimate/normal was killing one and trapping the other.
                allowed=(self.AOE|self.SUPPORT) if lifted else {"escanor2","mael2","roxy2","nas2"}
                if name not in allowed: continue
            out.append(c)
        return out

    def order(self, ph, lifted):
        if ph in (1,2):
            return ["donar1","breaknas","escanor1","roxy1","mael1",
                    "escanor2","mael2","roxy2","donar2","nas1","nas2"]
        if not lifted:
            # Mael1 reduces the boss gauge: never use it while waiting for 3+3.
            return ["nas2","escanor2","mael2","roxy2"]
        # Two bosses must fall together after Thunderclap. Prioritize AoE.
        return ["ult_duo","escanor2","mael2","roxy2","donar2","ult_nas","nas2"]

    def pick(self, h, ph, lifted, first):
        order = self.order(ph,lifted)
        cand = []
        for pos,name,rank in self.candidates(h,ph,lifted):
            key = name if name.startswith("ult_") else "ult" if rank == "U" else name
            if key == "donar1" and ph in (1,2) and not first: key = "nas1"
            if name == "nas1" and ph in (1,2) and first and rank in (2,3): key = "breaknas"
            if key in order: cand.append((order.index(key),-self.rank_value((pos,name,rank)),pos,name,rank))
        return sorted(cand)[0][2:] if cand else None

    @staticmethod
    def cleanse_card(hand):
        # The ultimate adds four turns of debuff immunity; use it when available.
        ults = [c for c in hand if c[1] == "ult_nas" and c[2] == "U"]
        heals = [c for c in hand if c[1] == "nas2" and c[2] in (1,2,3)]
        return ults[0] if ults else max(heals,key=lambda c:c[2]) if heals else None

    def unlock_step(self, hand, gauges):
        """Queue cleanse before Thunderclap. Return True only if a card was queued."""
        if len(gauges) != 2 or any(g is None or g < 3 for g in gauges): return False
        # Sealed GOLD can read as bronze 1, not just rank 0. Queue the real
        # cleanse before requiring a gold reading; the cracked card is verified
        # afterwards. Never fall back to moving/closing while this is pending.
        if not self.mem.get("cleanse_queued"):
            cleanse = self.cleanse_card(hand)
            if cleanse:
                self.snap("p3_before_cleanse")
                if self.play(cleanse[0],"P3 정화 먼저: "+cleanse[1]):
                    self.mem["cleanse_queued"] = True
                    self.mem["thunderclap_pending"] = True
                    self.snap("p3_cleanse_queued")
                    return True
                return False
        gold = [c for c in hand if c[1] == "donar2" and c[2] == 3]
        if not gold: return False
        blocked=getattr(self,"blocked_donar",set())
        if gold[0][0] in blocked and not self.mem.get("cleanse_queued"):return False
        # When all relevant cards are active and no cleanse exists, Thunderclap
        # may still work. A rank-0 sealed attack is never used as a gold card.
        if self.play(gold[0][0],"3성 천벌 강타 → 정화 뒤 두 적 게이지 3칸 감소"):
            self.mem["lifted"] = True
            self.mem.pop("thunderclap_pending",None)
            self.snap("p3_thunderclap_queued")
            return True
        self.log("  천벌 강타 선택 실패 → 상한 해제 처리하지 않음")
        return False

    def ability(self):
        # Match the actual icon and its colour. Red damage effects during a tag
        # animation used to trigger a second tap at an arbitrary location.
        for name in ("ability_escanor","ability_mael"):
            hit=self.find(name,1240,1380,440,700,step=4,ncc=.86)
            if hit and self.score_at_ability(hit,name)[1]<=25: return hit[:2]
        return None

    def score_at_ability(self,hit,name="ability_mael"):
        x,y=hit[:2]
        return compare(self.scr[y-36:y+36,x-36:x+36],self.tpl[name])

    def use_ability(self):
        """Use a real ready tag button once, then await its full animation."""
        self.grab();ab=self.ability()
        if not ab: return
        self.tap(*ab,"마엘&에스카노르 어빌리티")
        time.sleep(2.5);stable=0
        deadline=time.monotonic()+25
        while time.monotonic()<deadline:
            self.grab()
            if self.result_screen() or self.move_prompt(): return
            if self.my_turn() and self.ability() is None:
                stable+=1
                if stable>=3:
                    self.log("  어빌리티 연출 종료·손패 입력 가능 확인")
                    return
            else: stable=0
            time.sleep(.6)
        self.snap("ability_wait_unsettled")
        self.log("  어빌리티 뒤 화면 미안정 → 다음 화면 판독에서 재확인")

    def finish_cleanse_needed(self, hand):
        if self.mem.get("cleanse_queued"): return None
        if any(c[1] in self.AOE and (c[2] in (0,"u") or c[0] in self.blocked_donar) for c in hand):
            return self.cleanse_card(hand)
        return None

    def check_finish_progress(self):
        """Count only real turn starts, before an ability can hide boss HUDs."""
        self.mem["lift_turns"]=self.mem.get("lift_turns",0)+1
        visible=sum(self.find(n,528,628,cx-60,cx+60,step=2,ncc=.7) is not None
                    for n,cx in (("badge_l",198),("badge_r",598)))
        self.mem["one_boss_turns"]=self.mem.get("one_boss_turns",0)+1 if visible==1 else 0
        if self.mem["one_boss_turns"]>=2:
            self.give_up("상한 해제 뒤 보스 한 마리만 남은 상태를 실제 2턴 연속 확인")
            return False
        if self.mem["lift_turns"]>8:
            self.give_up("상한 해제 뒤 실제 8턴 동안 마무리 못 함")
            return False
        return True

    def turn(self, ph):
        lifted = self.mem.get("lifted", False)
        if ph in TARGET and not self.mem.get("tgt%d" % ph):
            self.tap(*TARGET[ph], "P%d 대상 지정" % ph); self.mem["tgt%d" % ph] = True; time.sleep(1)
        self.grab()
        first = "c" not in self.slots()
        if first:
            self.mem["cleanse_queued"] = False
            self.mem.pop("thunderclap_pending",None)
        if first and ph==3 and lifted and not self.check_finish_progress(): return
        if first:self.use_ability()
        for _ in range(8):
            self.grab()
            if not self.my_turn() or self.phase() != ph or self.move_prompt(): break
            h = self.hand()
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
                if self.unlock_step(h,g):
                    lifted = self.mem.get("lifted",False)
                    first = False
                    continue
            if self.mem.get("thunderclap_pending"):
                # A cleanse is already queued: the cracked/dark gold Donar is
                # next. Never burn that action by moving or closing a slot.
                for _ in range(5):
                    time.sleep(.5); self.grab()
                    if self.unlock_step(self.hand(),self.mem["g_turn"]): break
                if not self.mem.get("lifted"):
                    self.snap("p3_pending_thunderclap_unreadable")
                    self.log("  정화 뒤 천벌 강타 선택 미확인 → 이동/빈 칸 닫기 없이 안전 중지")
                    raise Stop()
                lifted=True;first=False
                continue
            cleanse=self.finish_cleanse_needed(h) if ph==3 and lifted else None
            p=cleanse or self.pick(h, ph, lifted, first)
            if p is None:
                if not self.move("낼 카드 없음 → 카드 옮기기"):
                    # No arbitrary fallback: it used to spend the last cleanse,
                    # unknown/grey skills and even damage ultimates before unlock.
                    self.log("  보호 카드만 남음 → 빈 칸 닫기로 턴 종료")
                    break
                first = False; continue
            if self.play(p[0], "%s %s" % (p[1], p[2])):
                if ph==3 and p[1] in ("nas2","ult_nas"):
                    self.mem["cleanse_queued"]=True
            first = False


if __name__ == "__main__":
    Skoll(HERE).main(sys.argv)
