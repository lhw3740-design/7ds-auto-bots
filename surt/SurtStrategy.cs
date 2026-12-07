// SurtStrategy: 수르트 & 태초의 불꽃 전투 판단 (C# 5).
// 덱(2026-12-03 사용자 파티): 조커 · 퀸 · 바이올렛 · 나시엔스.
//   조커     1 "시프 미스치프" 단일 200% 반역(공격)        2 "에이하" 전체 180~270% 추격(공격, 삼지창 아이콘)
//   퀸       1 "드리프트 블로우" 단일 200% 충돌(공격)      2 "철권 연격" 1성 자세 해제+단일(공격) / 2성부터 +기절(디버프 아이콘)
//   바이올렛 1 "미드나이트 피루엣" 단일 200% 연무(공격)    2 "공간살법" 전체 감염 + 피해(디버프)
//   나시엔스 1 "베노머스 댄스" 1성 단일 200%(공격) / 2성부터 자세 해제+기절(디버프)   2 "미스트 오브 리커버리" 전체 20% 회복+디버프 해제(회복)
//   조커 어빌리티 "다운 샷": 적 전체 버프 해제 + 1턴 적 피해 30% 감소 + 약점 공격(스킬 사용 불가·차단 무시), 재사용 3턴.
// 카드의 스킬 타입은 카드 오른쪽 위 아이콘으로 읽는다(별 수에 따라 바뀌는 타입도 아이콘이 따라 바뀜).
//
// 기믹 (frames/w_0203 게임 내 설명 + 사용자 확인):
//   "스펠 오브 케나즈" — 스킬 슬롯 하나에 타입(공격/버프/디버프/회복/자세) 카드를 미리 놓는다.
//   그 칸에 다른 타입의 스킬을 쓰면 불의 심판 + 무스펠의 화염 피해, 아군 버프·자세 해제, 폭발 부여.
//   "필살기 스킬은 위 타입에 포함되지 않는다" → 지정 칸에는 같은 타입 카드, 없으면 필살기를 넣는다.
//     (사용자가 3페이즈 자세 지정 칸에 필살기를 넣은 것을 근거로 함 — frames/w_0150~0154.
//      필살기가 정말 벌칙을 피하는지는 아직 확인 전 → 로그로 검증할 것)
//   이 덱엔 버프·자세 카드가 없다(사용자 확인) → 버프·자세 지정 칸은 필살기로만 맞출 수 있다 → 필살기 1장은 아껴 둔다.
//   2페이즈 [웹]: 사용한 스킬 타입에 따라 수르트 강화, 필살기는 강화를 일으키지 않음 → 필살기 위주.
//   2페이즈에도 주황 불꽃 카드가 칸에 놓인다(의미 미확인) → 그 칸엔 필살기 우선.
//   왼쪽 룬 문양 버튼: 사용자도 기능을 모름, 활성 상태를 본 적 없음 → 활성으로 보이면 턴당 1번만 눌러 보고 로그를 남긴다.
using System;
using System.Collections.Generic;
using System.Drawing;

namespace RatBot
{
    // 탭 하나 또는 스와이프 하나(카드 이동). codex 루프가 스와이프를 지원하면 DecideAct를 쓰도록 요청해 둠.
    public class SurtAct
    {
        public bool Swipe;
        public int X, Y, X2, Y2;
        public string Why;
        public static SurtAct Tap(int x, int y, string why) { SurtAct a = new SurtAct(); a.X = x; a.Y = y; a.Why = why; return a; }
        public override string ToString() { return (Swipe ? "swipe " + X + "," + Y + "->" + X2 + "," + Y2 : "tap " + X + "," + Y) + " : " + Why; }
    }

    public class SurtStrategy : ISurtStrategy
    {
        public bool TestMode;          // 오프라인 test: 시간 기반 대기 없이 바로 판단
        public bool AllowSwipe;        // 루프가 스와이프(카드 이동)를 실행할 수 있으면 true
        public string LastReason = "";

        // 턴 단위 상태. 슬롯 칸만 보고는 "우리가 낸 카드"와 "케나즈 지정 카드"를 늘 구분할 수는 없어서
        // (카드 이동의 파란 화살표, 날아가는 중인 카드 등) 이번 턴에 낸 행동 수를 직접 센다.
        // 카드는 왼쪽부터 빈 칸에 들어가고 잠긴 칸은 건너뛴다고 가정(frames/w_0205: 4번 잠김, 1~3번 사용).
        bool abilityUsed, runeTried;
        int actions, tapFails;
        DateTime lastCall = DateTime.MinValue, lastTap = DateTime.MinValue;
        string sigAtTap;              // 카드 탭 직전 손패 모양. 바뀌면 탭이 먹힌 것
        public bool TryRune = true;   // 초록 룬(회복의 형상)일 때만 RuneReady
        public int RedDanger = 600;   // 빨간 디버프 픽셀이 이보다 많으면 회복 우선(평소 ≤90, 위기 ≥900)
        bool healedThisTurn, nasCombo;
        DateTime turnSeen = DateTime.MinValue;
        static bool SaveNasUlt;

        // s 다음으로 열린(자물쇠·잠금 아닌) 칸. 콤보 2단계를 낼 칸이 남아 있는지 확인용
        int NextOpenAfter(Scene sc, int s)
        {
            for (int j = s + 1; j < 4; j++)
                if (!skipSlot[j] && sc.Slot[j] != SlotKind.Lock && sc.Slot[j] != SlotKind.Closed) return j;
            return -1;
        }
        bool cardPending, otherPending, turnDone, stanceBroken, lastWasBreak;   // stanceBroken: 이번 턴에 자세 해제 카드를 냄
        string blockedSig;

        // 앞에서 n칸(잠긴 칸 제외)이 모두 "빈 칸"으로 보이면 true = 이번 턴에 아무것도 안 낸 모양.
        // 지정 칸(Marker)은 세지 않는다: 카드 이동의 파란 화살표·아이콘 없는 카드도 Marker로 읽혀서
        // 턴 실행 중에 새 턴으로 오판하면 안 되기 때문. 지정 칸이 앞쪽에 있는 턴은 10초 규칙으로 넘어간다.
        static bool SlotsLookFresh(Scene sc, int n)
        {
            for (int i = 0; i < 4 && n > 0; i++)
            {
                if (sc.Slot[i] == SlotKind.Lock || sc.Slot[i] == SlotKind.Closed) continue;
                if (sc.Slot[i] != SlotKind.Empty) return false;
                n--;
            }
            return true;
        }

        public Point? Decide(Scene sc)
        {
            SurtAct a = DecideAct(sc);
            if (a == null) return null;
            if (a.Swipe) { LastReason = "swipe unsupported: " + a.Why; return null; }
            return new Point(a.X, a.Y);
        }

        static int HandCount(Scene sc)
        {
            int n = 0; foreach (SurtCard c in sc.Hand) if (c != null && !c.Empty) n++; return n;
        }
        string stableSig; DateTime stableSince = DateTime.MinValue;
        int handAtTap; bool swipePending, movedThisTurn;   // 카드 이동은 손패 수가 안 줄 수 있어 손패 모양 변화로 성공 판정
        DateTime handWaitSince = DateTime.MinValue;

        static string Sig(Scene sc)
        {
            System.Text.StringBuilder b = new System.Text.StringBuilder();
            foreach (SurtCard c in sc.Hand) b.Append(c == null ? "?" : c.ToString()).Append('|');
            return b.ToString();
        }

        // 왼쪽부터 아이콘·필살기 테두리로 "확실히 찬" 칸 수
        static int FilledPrefix(Scene sc)
        {
            int n = 0;
            for (int i = 0; i < 4; i++)
            {
                if (sc.Slot[i] == SlotKind.Lock || sc.Slot[i] == SlotKind.Closed) continue;
                if (sc.Slot[i] == SlotKind.Filled) n++; else break;
            }
            return n;
        }

        // 이번 턴에 한 번이라도 자물쇠/잠금(X)으로 읽힌 칸. 마지막 칸을 채우면 칸 표시가 사라져 빈 칸처럼 보이므로 기억해 둔다
        // (실전 2026-12-03 23:42:06·23:44:41: 턴이 끝났는데 빈 칸으로 보고 한 장 더 누름)
        bool[] skipSlot = new bool[4];

        // actions번째(0부터) 사용 가능한 칸의 번호. 없으면 -1
        int SlotForAction(Scene sc, int k)
        {
            for (int i = 0; i < 4; i++)
            {
                if (skipSlot[i] || sc.Slot[i] == SlotKind.Lock || sc.Slot[i] == SlotKind.Closed) continue;
                if (k == 0) return i;
                k--;
            }
            return -1;
        }

        public SurtAct DecideAct(Scene sc)
        {
            DateTime now = DateTime.UtcNow;
            // 턴 경계 (리뷰 반영):
            //  - 10초 넘게 Decide가 안 불림(적 턴·연출이 끼면 15~20초) / 오프라인 test는 프레임마다
            //  - 이번 턴에 칸을 다 채웠고(turnDone) 이제 칸이 비어 보임
            //  - 이미 낸 칸이 전부 빈 칸으로 보이고 마지막 탭 뒤 4초 이상(짧은 적 턴)
            bool newTurn = TestMode || (now - lastCall).TotalSeconds > 10
                // ANALYSIS.md 제안1: 턴을 다 채운 뒤엔 공격 연출 중 칸이 비어 보여도 8초 전엔 새 턴으로 보지 않는다(21:11:38→40 재입력)
                || (turnDone && FilledPrefix(sc) == 0 && SlotsLookFresh(sc, 4) && (now - lastTap).TotalSeconds > 8)
                || (!turnDone && actions > 0 && !cardPending && SlotsLookFresh(sc, actions) && (now - lastTap).TotalSeconds > 4)
                // 마지막 카드 탭이 확인되기 전에 턴이 끝나고 10초 안에 다음 턴이 열린 경우(리뷰 반영):
                // 4초 넘게 지났는데 칸이 전부 비어 있으면 새 턴. 카드가 날아가는 중(4초 이내)엔 적용 안 함 → 중복 탭 없음.
                || (cardPending && SlotsLookFresh(sc, 4) && (now - lastTap).TotalSeconds > 4);
            if (newTurn)
            {
                turnSeen = now;
                abilityUsed = runeTried = false; actions = 0; tapFails = 0; cardPending = otherPending = false;
                turnDone = false; blockedSig = null; closePending = -1; skipSlot = new bool[4]; nasCombo = false; stanceBroken = false; movedThisTurn = false; healedThisTurn = false;
            }
            lastCall = now;

            // 3번 연속 탭이 안 먹혔으면 손패가 바뀌거나 새 턴이 될 때까지 아무것도 안 누른다(같은 탭 무한 반복 방지)
            if (blockedSig != null)
            {
                if (Sig(sc) == blockedSig) { LastReason = "blocked after 3 failed taps"; return null; }
                blockedSig = null; tapFails = 0;
            }

            if (cardPending)
            {
                double dt = (now - lastTap).TotalSeconds;
                // 탭 성공 = 손패 카드 수가 줄었거나 칸이 더 찼을 때만. 손패 모양만 바뀐 건(카드 합치기 A→A2 등) 성공으로 안 센다
                // (2026-12-03 실전: 합치기를 성공으로 세서 3장만 내고 "턴 완료"로 멈춘 버그)
                if (HandCount(sc) < handAtTap || FilledPrefix(sc) > actions || (swipePending && Sig(sc) != sigAtTap)) { actions++; cardPending = false; swipePending = false; tapFails = 0; }
                else if (dt < 3.0) { LastReason = "wait card anim"; return null; }
                else
                {
                    cardPending = false; tapFails++;
                    if (lastWasBreak) stanceBroken = false;
                    nasCombo = false;   // 콤보 1단계(회복) 탭이 안 먹혔으면 2단계도 취소   // 해제 카드 탭이 안 먹혔으면 다시 시도하게
                    Log.W("surt: card tap not registered (" + tapFails + ")");
                    if (tapFails >= 3) { blockedSig = Sig(sc); LastReason = "card taps keep failing - blocked"; return null; }
                }
            }
            if (closePending >= 0)
            {
                if (sc.Slot[closePending] == SlotKind.Closed) closePending = -1;
                else if ((now - lastTap).TotalSeconds < 2.5) { LastReason = "wait slot close"; return null; }
                else { Log.W("surt: slot close not registered"); closePending = -1; }
            }
            if (otherPending)
            {
                if ((now - lastTap).TotalSeconds < 2.0) { LastReason = "wait ability anim"; return null; }
                otherPending = false;
            }
            for (int i = 0; i < 4; i++) if (sc.Slot[i] == SlotKind.Lock || sc.Slot[i] == SlotKind.Closed) skipSlot[i] = true;
            actions = Math.Max(actions, FilledPrefix(sc));

            SurtAct act = Choose(sc);
            if (act != null)
            {
                lastTap = now;
                LastReason = act.Why;
                Log.W("surt " + sc.BattleString() + " act#" + actions + " => " + act);
            }
            return act;
        }

        SurtAct Choose(Scene sc)
        {
            // 턴 시작인데 손패가 덜 깔렸으면(빈 칸) 기다린다 — 적 턴 연출 중 카드를 누르던 문제(2026-12-03 실전)
            // 턴 시작은 손패가 다 깔린 뒤에만 — 적 턴·공격 연출 중(손패 일부만 보임) 카드를 누르던 문제(2026-12-03 실전, frames/w_0653).
            // 8장이면 바로, 8장 미만이면(영웅이 죽어 손패가 줄어든 경우, frames/stuck_2059) 손패 모양이 2초 이상 그대로일 때.
            if (actions == 0 && HandCount(sc) < 8)
            {
                // 안정 판정은 빈 칸 위치만 본다: 번개로 바랜 봉인 카드가 매 프레임 A(d)/?/U로 깜빡여 전체 손패 모양은 영영 안정되지 않음
                // (실전 12-04 20:29~20:30 "wait hand dealt (7/8)" 1분 대기 → 정지)
                string sig = "";
                foreach (SurtCard c in sc.Hand) sig += (c == null || c.Empty) ? "-" : "o";
                if (sig != stableSig) { stableSig = sig; stableSince = DateTime.UtcNow; }
                if (TestMode || (DateTime.UtcNow - stableSince).TotalSeconds < 2) { LastReason = "wait hand dealt (" + HandCount(sc) + "/8)"; return null; }
            }
            // 턴 시작 뒤 케나즈 지정 카드가 약 3초 늦게 놓인다(실전 12-04: 손패 00:59:23 → 지정 카드 00:59:25 → 정착 00:59:30).
            // 그 전에 누르면 탭이 무시되고 지정 칸을 모른 채 카드를 고른다 → 턴 첫 행동 전에 4.5초 기다린다.
            if (!TestMode && actions == 0 && (DateTime.UtcNow - turnSeen).TotalSeconds < 4.5) { LastReason = "wait kenaz marker"; return null; }
            int s = SlotForAction(sc, actions);
            // 턴을 다 채웠다고 셌는데 내 턴 화면에서 일부 칸만 차 있고 빈 칸이 6초 넘게 그대로면 세기 오류로 보고 복구한다
            // (실전 12-04 02:55:56: 카드 합치기로 손패가 늦게 줄어 마지막 탭을 성공으로 잘못 셈 → 마지막 칸을 비운 채 시간 초과).
            // 턴이 끝나 넘어가는 중이면 칸이 전부 비거나 적 턴이 되므로 이 조건에 걸리지 않는다.
            if (s < 0 && turnDone && !cardPending && (DateTime.UtcNow - lastTap).TotalSeconds > 6)
            {
                int filledNow = 0, emptyIdx = -1;
                for (int i = 0; i < 4; i++)
                {
                    if (skipSlot[i] || sc.Slot[i] == SlotKind.Lock || sc.Slot[i] == SlotKind.Closed) continue;
                    if (sc.Slot[i] == SlotKind.Filled) filledNow++;
                    else if (emptyIdx < 0 && (sc.Slot[i] == SlotKind.Empty || sc.Slot[i] == SlotKind.Marker || sc.Slot[i] == SlotKind.Fire)) emptyIdx = i;
                }
                if (filledNow > 0 && emptyIdx >= 0)
                {
                    Log.W("surt: turn counted full but slot" + (emptyIdx + 1) + " still open for 6s -> recount " + actions + " -> " + filledNow);
                    actions = filledNow; turnDone = false; s = SlotForAction(sc, actions);
                }
            }
            // 다 냈다고 셌는데 빈 칸이 4초 넘게 남아 있으면 칸 기준으로 다시 센다(세기 오류 복구)
            if (s < 0 && !turnDone && (DateTime.UtcNow - lastTap).TotalSeconds > 4)   // 턴을 다 채운 뒤에는 다시 세지 않음(23:40:50 적 턴 중 재입력)
            {
                int k = 0;
                for (int i = 0; i < 4; i++)
                {
                    if (skipSlot[i] || sc.Slot[i] == SlotKind.Lock || sc.Slot[i] == SlotKind.Closed) continue;
                    if (sc.Slot[i] == SlotKind.Empty) { Log.W("surt: recount actions " + actions + " -> " + k); actions = k; turnDone = false; s = i; break; }
                    k++;
                }
            }
            if (s < 0 || sc.Phase == 0) { turnDone = s < 0; LastReason = "turn full (" + actions + " actions)"; return null; }

            // 1) 턴 시작에 조커 어빌리티(다운 샷): 적 버프 해제 + 피해 감소. 준비되면 매번 쓴다(라타토스크 오딘과 같은 방식).
            // [사용자 확인 2026-12-03] 보스가 자세(주황 반격 아이콘) 중이면 공격하면 반격당한다. 어빌리티도 공격으로 쳐서 반격 → 자세 중엔 안 쓴다.
            // (어빌리티는 바로 발동하고 카드는 턴 끝에 발동하므로, 이번 턴에 자세 해제 카드를 냈어도 어빌리티는 여전히 반격당함)
            // 어빌리티는 턴 어느 시점이든 준비돼 보이면 쓴다(예전엔 첫 행동 전만 확인해 깜빡임에 놓침). 보스 자세 중엔 반격이라 안 씀(사용자 확인)
            if (sc.AbilityReady && !abilityUsed && sc.BossStance) LastReason = "ability skipped: boss stance";
            if (sc.AbilityReady && !abilityUsed && !sc.BossStance)
            {
                abilityUsed = true; otherPending = true;
                return SurtAct.Tap(SurtVision.AbilityX, SurtVision.AbilityY, "joker ability (down shot)");
            }
            // 2) 룬 문양 버튼: 활성으로 보이면 턴당 1번만 시도(기능 미확인, 로그로 확인)
            // 실전 2026-12-03: 룬 버튼이 붉게 바뀌어도 누르면 "룬 스펠을 사용할 수 없는 상태입니다"(frames/rune_unusable_msg.png).
            // 쓸 수 있는 모양을 모르므로 탭하지 않는다(TryRune=false). 확인되면 켠다.
            if (TryRune && sc.RuneReady && !runeTried)
            {
                runeTried = true; otherPending = true;
                return SurtAct.Tap(SurtVision.RuneX, SurtVision.RuneY, "rune spell (green, heal 50% + overheat cleanse) g=" + sc.RuneGreen);
            }

            curSig = Sig(sc); curHand = HandCount(sc);
            // 나시엔스 필살기는 디버프가 쌓였을 때 쓰려고 아낀다(가정: QUESTIONS Q17). 빨간 디버프가 많으면 위 블록에서 바로 씀.
            SaveNasUlt = sc.RedDebuff <= RedDanger;
            lastWasBreak = false;
            List<SurtCard> hand = new List<SurtCard>();
            foreach (SurtCard c in sc.Hand) if (c != null && c.Real) hand.Add(c);
            if (hand.Count == 0) { LastReason = "no readable card"; return null; }

            // [사용자 확인 2026-12-04] 회복 외 스킬이 전부 검게 봉인되는 경우: 회복도 쓰지 말고
            // 카드를 옆으로 옮겨 패를 정리하거나 칸을 잠가서 턴을 넘긴다.
            int usable = 0, sealed_ = 0;
            foreach (SurtCard c in hand) { if (c.Sealed) sealed_++; else if (c.Type != SkillType.Heal && !c.Dim) usable++; }
            if (sealed_ > 0 && usable == 0)
            {
                if (AllowSwipe && !movedThisTurn)
                {
                    SurtAct mv = MoveAct(sc, true);
                    if (mv != null)
                    {
                        movedThisTurn = true;
                        cardPending = true; sigAtTap = curSig; handAtTap = curHand; swipePending = true;
                        mv.Why = "ALL SEALED (" + sealed_ + ") <- " + mv.Why; return mv;
                    }
                }
                return CloseSlot(s, "slot" + (s + 1) + " ALL SEALED except heal <- close slot (X), pass turn");
            }

            // 지금 칸이 지정 칸인지: 아직 안 채운 칸(s 이후)에 보이는 색 카드는 지정 카드로 본다.
            SlotKind kind = sc.Slot[s];
            SkillType want = sc.SlotType[s];

            // ---- 보스 자세: 자세 해제 카드를 먼저(카드는 칸 순서대로 발동 → 앞 칸일수록 먼저 맞음) ----
            bool stanceUp = sc.BossStance && !stanceBroken;
            if (stanceUp && nasCombo)
            {
                // 콤보 2단계: 방금 나시엔스 회복을 냈다 → 나시엔스 1스킬(개성으로 랭크업돼 자세 해제)을 바로 낸다
                SurtCard nas = null;
                foreach (SurtCard c in hand) if (c.Art == "NAS_S1" && !c.Dim && (nas == null || c.Stars > nas.Stars)) nas = c;
                nasCombo = false;
                if (nas != null && (kind != SlotKind.Marker || nas.Type == want))
                {
                    stanceBroken = true; lastWasBreak = true;
                    return CardTap(nas, "slot" + (s + 1) + " BOSS STANCE <- nasiens combo step2: S1 (ranked up by heal) breaks stance");
                }
            }
            if (stanceUp)
            {
                SurtCard brk = null;
                // 뒤쪽 케나즈 지정 칸이 원하는 타입의 해제 카드는 아껴 둔다(실전 2026-12-03 P3: 나시엔스(디버프)를 해제에 써서 디버프 칸을 못 맞춤)
                HashSet<SkillType> needed = new HashSet<SkillType>();
                for (int j = s + 1; j < 4; j++) if (sc.Slot[j] == SlotKind.Marker) needed.Add(sc.SlotType[j]);
                foreach (SurtCard c in hand)
                {
                    if (!c.BreaksStance || c.Dim) continue;
                    bool cn = needed.Contains(c.Type), bn = brk != null && needed.Contains(brk.Type);
                    if (brk == null || (bn && !cn) || (bn == cn && c.Stars > brk.Stars)) brk = c;
                }
                // 지정 칸이면 타입이 맞을 때만 해제 카드를 넣고, 아니면 지정 칸 규칙을 따른다(가정, QUESTIONS Q12)
                if (brk != null && (kind != SlotKind.Marker || brk.Type == want))
                {
                    stanceBroken = true; lastWasBreak = true;
                    return CardTap(brk, "slot" + (s + 1) + " BOSS STANCE <- stance break first (" + brk.Art + ")");
                }
                // [사용자 확인 2026-12-04] 나시엔스가 회복(2스킬)을 쓰면 개성으로 나시엔스 스킬이 랭크업 →
                // 1스킬이 2성 "베노머스 댄스"(자세 해제)가 된다. 해제 카드가 없으면 회복 → 바로 나시엔스 1스킬.
                if (brk == null && (kind != SlotKind.Marker || want == SkillType.Heal) && s < 3)
                {
                    SurtCard heal = Best(hand, SkillType.Heal, null);
                    bool hasS1 = false;
                    foreach (SurtCard c in hand) if (c.Art == "NAS_S1" && !c.Dim) hasS1 = true;
                    if (heal != null && hasS1 && NextOpenAfter(sc, s) >= 0)
                    {
                        nasCombo = true;
                        return CardTap(heal, "slot" + (s + 1) + " BOSS STANCE, no breaker <- nasiens combo step1: heal (ranks up S1)");
                    }
                }
                if (brk == null && kind != SlotKind.Marker)
                {
                    // 해제 카드가 없으면 반격 안 받는 행동: 필살기([사용자 확인] 자세 중에도 반격 없음) → 회복 → 칸 잠그기
                    SurtCard ultS = Best(hand, SkillType.Ult, null);
                    if (ultS != null) return CardTap(ultS, "slot" + (s + 1) + " BOSS STANCE, no breaker <- ult (no counter)");
                    SurtCard heal = Best(hand, SkillType.Heal, null);
                    if (heal != null) return CardTap(heal, "slot" + (s + 1) + " BOSS STANCE, no breaker <- heal (no attack)");
                    return CloseSlot(s, "slot" + (s + 1) + " BOSS STANCE, no breaker/ult/heal <- close slot (no attack)");
                }
            }

            // ---- 파티에 빨간 디버프가 잔뜩 쌓임: 나시엔스 회복(전체 20% 회복 + 디버프 해제)을 일반 칸에 먼저 ----
            // 근거: 실전 2026-12-03 두 판 모두 3페이즈에 불꽃 디버프가 전원에게 쌓인 뒤 전멸(frames/w_0745, w_1004, red 1300~1560).
            // 폭발(케나즈 벌칙)이 이 회복으로 지워지는지는 미확인(QUESTIONS Q14) — 회복 자체만으로도 버티는 데 도움이 된다고 보고 넣음.
            if (sc.RedDebuff > RedDanger && !healedThisTurn && kind != SlotKind.Marker)
            {
                // [사용자 플레이 2026-12-04 00:40] 3페이즈 빨간 디버프 1429에서 나시엔스 필살기 "파워드 도핑"
                // (전원 디버프 해제 + 4턴 디버프 면역 + 공격 45%·방어 70% 증가)을 써서 버티고 승리 → 회복보다 먼저
                SurtCard nu = null;
                foreach (SurtCard c in hand) if (c.Art == "NAS_ULT") nu = c;
                if (nu != null)
                {
                    healedThisTurn = true;
                    return CardTap(nu, "slot" + (s + 1) + " PARTY DEBUFFED (red=" + sc.RedDebuff + ") <- NASIENS ULT (cleanse+immunity)");
                }
                // 실전 2026-12-07 17:51: 회복 지정 칸이 있는데 하나뿐인 회복 카드를 일반 칸 해제에 써 버려 지정 칸을 닫음.
                // 회복 카드가 지정 칸 수보다 많지 않으면 여기서 쓰지 않는다 → 그 카드는 회복 지정 칸에 들어가 해제도 같이 된다.
                int healMarkers = 0, healCards = 0;
                for (int j = 0; j < 4; j++) if (sc.Slot[j] == SlotKind.Marker && sc.SlotType[j] == SkillType.Heal) healMarkers++;
                foreach (SurtCard c in hand) if (c.Type == SkillType.Heal && !c.Sealed) healCards++;
                SurtCard heal = healCards > healMarkers ? Best(hand, SkillType.Heal, null) : null;
                if (heal != null)
                {
                    healedThisTurn = true;
                    return CardTap(heal, "slot" + (s + 1) + " PARTY DEBUFFED (red=" + sc.RedDebuff + ") <- heal/cleanse");
                }
            }

            // [웹 gamewith 2026-12-04 재확인] 2층은 순서가 반대: P1 = 타입별 강화(1층 P2와 같음), P2·P3 = 타입 제시(지정 칸 2개).
            // 그래서 "강화 페이즈"는 1층 P2, 2층 P1. 지정 칸이 하나라도 보이면 지정 칸 규칙이 우선.
            bool anyMarker = false;
            for (int j = 0; j < 4; j++) if (sc.Slot[j] == SlotKind.Marker) anyMarker = true;
            bool enhancePhase = (sc.Floor == 2) ? sc.Phase == 1 : sc.Phase == 2;
            if (enhancePhase && !anyMarker) return Phase2(sc, hand, s, kind);

            // ---- 1·3페이즈: 케나즈 지정 칸 맞추기 ----
            if (kind == SlotKind.Marker)
            {
                SurtCard m = Best(hand, want, null);
                if (m != null) return CardTap(m, "slot" + (s + 1) + " kenaz " + want + " <- matching card");
                // [사용자 확인 2026-12-03] 필살기는 지정 칸 규칙을 "못 지킨" 것으로 판정된다 → 지정 칸에 필살기 금지.
                // [사용자 확인] 칸을 누르면 X로 잠기고 아무것도 안 하고 넘길 수 있다 → 맞는 카드가 없으면 그 칸을 잠근다(벌칙 회피).
                // [사용자 확인 2026-12-04] 자세 지정 칸은 넘기지 말고 공격 카드를 낸다
                // [사용자 확인 2026-12-04] 버프(파란색) 지정 칸도 이 덱엔 카드가 없으니 공격 카드를 낸다
                if (want == SkillType.Stance || want == SkillType.Buff || want == SkillType.Unknown)   // Unknown = "?" 지정 칸(가정: 공격 카드)
                {
                    SurtCard atk = Best(hand, SkillType.Attack, null);
                    if (atk == null) atk = BestDamage(hand, null, false);
                    if (atk != null) return CardTap(atk, "slot" + (s + 1) + " kenaz " + want + " (no such cards) <- attack card (user rule)");
                }
                return CloseSlot(s, "slot" + (s + 1) + " kenaz " + want + " no matching card <- close slot (X)");
            }

            // 일반 칸: 이번 턴 뒤쪽 지정 칸에 쓸 카드를 먼저 떼어 둔다
            HashSet<SurtCard> reserved = new HashSet<SurtCard>();
            for (int j = s + 1; j < 4; j++)
            {
                if (sc.Slot[j] != SlotKind.Marker) continue;
                SurtCard m = Best(hand, sc.SlotType[j], reserved);
                if (m != null) reserved.Add(m);
            }
            // 버프·자세 지정은 필살기로만 맞출 수 있으니 필살기 1장은 남겨 둔다(지정 칸이 없는 턴에도)
            int ults = 0;
            foreach (SurtCard c in hand) if (c.Type == SkillType.Ult && !reserved.Contains(c)) ults++;
            // ANALYSIS.md 제안2: 이번 턴 남은 열린 칸이 이 칸 하나뿐이면 필살기를 아끼지 않는다(21:00:42 필살기 보유 중 일반 공격)
            int openLeft = 0;
            for (int j = s; j < 4; j++) if (sc.Slot[j] != SlotKind.Lock && sc.Slot[j] != SlotKind.Closed) openLeft++;
            bool useUlt = true;   // [사용자 확인] 필살기는 바로 쓴다(지정 칸엔 못 넣으니 아낄 이유가 없음). openLeft는 로그용
            SurtCard pick = BestDamage(hand, reserved, useUlt);
            if (pick == null) pick = BestDamage(hand, null, true);
            if (pick == null) { LastReason = "nothing to play"; return null; }
            return CardTap(pick, "slot" + (s + 1) + " normal" + (reserved.Count > 0 ? " (reserved " + reserved.Count + " for kenaz)" : ""));
        }

        SurtAct Phase2(Scene sc, List<SurtCard> hand, int s, SlotKind kind)
        {
            // 필살기는 수르트 강화를 일으키지 않음 [웹] → 있으면 전부 필살기
            SurtCard u = Best(hand, SkillType.Ult, null);
            if (u != null) return CardTap(u, "P2 slot" + (s + 1) + (kind == SlotKind.Fire ? " fire" : "") + " <- ult");
            // 카드 이동은 턴당 1번, 같은 카드 합치기(랭크업)일 때만. 이동만 하면 피해가 0이라 페이즈가 안 끝난다
            // (실전 2026-12-03: 2페이즈에서 이동만 4번 해서 피해 없이 턴을 넘김)
            if (AllowSwipe && !movedThisTurn)
            {
                SurtAct mv = MoveAct(sc);
                if (mv != null && mv.Why.Contains("merge"))
                {
                    movedThisTurn = true;
                    cardPending = true; sigAtTap = curSig; handAtTap = curHand; swipePending = true; return mv;
                }
            }
            // 어쩔 수 없이 일반 스킬: 빨리 3페이즈로 넘기도록 가장 센 카드
            SurtCard p = BestDamage(hand, null, false);
            if (p == null) return null;
            return CardTap(p, "P2 slot" + (s + 1) + " normal skill (no ult" + (AllowSwipe ? "/move" : ", swipe unsupported") + ")");
        }

        // 카드 이동: 같은 스킬 2장이 나란히 붙도록 옮기면 랭크업도 된다. 우선 같은 타입·같은 별 카드끼리 붙이기.
        SurtAct MoveAct(Scene sc) { return MoveAct(sc, false); }
        SurtAct MoveAct(Scene sc, bool allowSealed)
        {
            for (int i = 0; i < 8; i++)
            {
                SurtCard a = sc.Hand[i];
                if (a == null || !a.Real || a.Type == SkillType.Ult || (a.Dim && !(allowSealed && a.Sealed))) continue;
                for (int j = i + 2; j < 8; j++)
                {
                    SurtCard b = sc.Hand[j];
                    if (b == null || !b.Real || (b.Dim && !(allowSealed && b.Sealed)) || b.Type != a.Type || b.Stars != a.Stars || b.Stars >= 3) continue;
                    if (a.Art == "?" || a.Art != b.Art) continue;   // 같은 스킬(같은 그림)끼리만 합쳐진다
                    SurtAct m = new SurtAct();
                    m.Swipe = true; m.X = SurtVision.HandX[j]; m.Y = SurtVision.HandY; m.X2 = SurtVision.HandX[i + 1]; m.Y2 = SurtVision.HandY;
                    m.Why = "P2 move card " + j + "->" + (i + 1) + " (no skill type, maybe merge)";
                    return m;
                }
            }
            // 붙일 게 없으면 맨 오른쪽 카드를 한 칸 왼쪽으로
            for (int j = 7; j >= 1; j--)
            {
                SurtCard b = sc.Hand[j];
                if (b == null || !b.Real || b.Type == SkillType.Ult || (b.Dim && !(allowSealed && b.Sealed))) continue;
                SurtAct m = new SurtAct();
                m.Swipe = true; m.X = SurtVision.HandX[j]; m.Y = SurtVision.HandY; m.X2 = SurtVision.HandX[j - 1]; m.Y2 = SurtVision.HandY;
                m.Why = "P2 move card " + j + "->" + (j - 1);
                return m;
            }
            return null;
        }

        // 칸 잠그기(X): 칸 자체를 누른다. 다시 눌러도 풀리지 않음(실전 확인) → 반복 탭 위험 없음.
        // 잠근 칸은 SlotKind.Closed로 읽혀 SlotForAction이 건너뛴다 → actions는 늘리지 않는다.
        SurtAct CloseSlot(int s, string why)
        {
            closePending = s; otherPending = false; lastTap = DateTime.UtcNow;
            return SurtAct.Tap(SurtVision.SlotX[s], SurtVision.SlotY, why);
        }
        int closePending = -1;

        SurtAct CardTap(SurtCard c, string why)
        {
            if (c == null) return null;
            cardPending = true; sigAtTap = curSig; handAtTap = curHand; swipePending = false;
            return SurtAct.Tap(c.X, SurtVision.HandY, why + " [card" + c.Index + " " + c + "]");
        }
        string curSig; int curHand;

        // 지정 타입 중 별이 가장 높은 카드(어두운 카드 제외)
        static SurtCard Best(List<SurtCard> hand, SkillType t, HashSet<SurtCard> skip)
        {
            SurtCard best = null;
            foreach (SurtCard c in hand)
            {
                if (c.Type != t || c.Dim || (skip != null && skip.Contains(c))) continue;
                if (SaveNasUlt && c.Art == "NAS_ULT") continue;
                if (best == null || c.Stars > best.Stars) best = c;
            }
            return best;
        }

        // 일반 칸용 점수: 필살기 > 디버프(바이올렛 전체 감염, 2성↑ 기절) > 공격 > 회복(채울 게 없을 때만)
        static SurtCard BestDamage(List<SurtCard> hand, HashSet<SurtCard> skip, bool allowUlt)
        {
            SurtCard best = null; int bs = int.MinValue;
            foreach (SurtCard c in hand)
            {
                if (skip != null && skip.Contains(c)) continue;
                if (c.Type == SkillType.Ult && !allowUlt) continue;
                if (SaveNasUlt && c.Art == "NAS_ULT") continue;
                if (c.Dim) continue;   // 리뷰 반영: 사용 불가로 보이는 카드는 아예 후보에서 뺀다
                int sco = c.Type == SkillType.Ult ? 100 : c.Type == SkillType.Debuff ? 60 + 10 * c.Stars
                    : c.Type == SkillType.Attack ? 50 + 10 * c.Stars : c.Type == SkillType.Heal ? 10 : 0;
                // 자세 해제 카드는 보스 자세 때 쓰도록 아껴 둔다(2026-12-03 실전: 1턴에 써 버려 2턴 자세 때 없었음)
                if (c.BreaksStance) sco -= 45;
                if (sco > bs) { bs = sco; best = c; }
            }
            return best;
        }
    }
}
