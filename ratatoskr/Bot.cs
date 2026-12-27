// Battle policy (C# 5)
using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Threading;

namespace RatBot
{
    public class Act
    {
        public string Kind = "WAIT";   // CARD, MOVE, WAIT, RESTART
        public int Slot = -1;          // hand slot for CARD / move from
        public int To = -1;            // move to
        public int Target = -1;        // zone to tap before card (-1 none)
        public bool TargetBoss;
        public string Why = "";
        public override string ToString()
        {
            if (Kind == "CARD") return "CARD s" + Slot + (Target >= 0 ? " tgt=" + Scene.ZoneName(Target) + (TargetBoss ? "(boss)" : "(stump)") : "") + " : " + Why;
            if (Kind == "MOVE") return "MOVE " + Slot + "->" + To + " : " + Why;
            return Kind + " : " + Why;
        }
    }

    public partial class Program
    {
        static int Floor = 1, Phase = 1, startPhase = 1, aoeCount = 0, moveUltTurn = -1, centerGone = 0, centerGoneTurn = -1;
        static string curSel = "";
        // boss body sits a bit left of the zone centre (user saw R taps miss to the right)
        static readonly int[] BossTapX = { 250, 450, 615 };
        // pillar stumps sit at ~250 / ~440 / ~620 (R taps at 665 missed and the hits went to L)
        static readonly int[] StumpTapX = { 255, 440, 615 };
        public static string presetSel = "";
        static int killTurnPhase = -1, f1KillTurn = -1, f1KillHp = -1;     // floor1: phase in which kill turn was executed
        static int lastTargetTurn = -1, lastTargetZone = -1;
        static int turn = 0;
        static Dictionary<int, int> failTap = new Dictionary<int, int>();

        static readonly string[] Singles = { "GAW_S1", "ODIN_S1", "TYR_S1", "TYR_S2", "JOR_S1" };

        static bool Usable(Card c)
        {
            if (c == null || !c.Real || c.Dark) return false;
            int f; if (failTap.TryGetValue(c.Slot, out f) && f >= 2) return false;
            return true;
        }

        // pick best usable card by preference list (labels; "ULT" = any ult, "ULTJ" = jor ult)
        // heroes that already acted this turn; acting frees a petrified hero, so spread actions (user)
        static HashSet<string> usedHeroes = new HashSet<string>();
        static string[] Diverse(string[] prefs)
        {
            List<string> a = new List<string>(), b = new List<string>();
            foreach (string p in prefs) { string h = p.Split('_')[0]; if (usedHeroes.Contains(h)) b.Add(p); else a.Add(p); }
            a.AddRange(b); return a.ToArray();
        }

        static Card Pick(Scene sc, string[] prefs)
        {
            foreach (string p in prefs)
            {
                Card best = null;
                foreach (Card c in sc.Hand)
                {
                    if (!Usable(c)) continue;
                    bool ok = false;
                    if (p == "ULT") ok = c.Ult;
                    else if (p == "ULTJ") ok = c.Ult && c.JorUlt;
                    else if (p == "ULTX") ok = c.Ult && !c.JorUlt;   // any ult except Jor's (hers relocates the boss)
                    else ok = !c.Ult && c.Lab == p;
                    if (!ok) continue;
                    if (best == null || c.Stars > best.Stars) best = c;
                }
                if (best != null) return best;
            }
            return null;
        }

        // a sealed (dark) normal skill card to discard; rightmost first, never JOR_S2 or an ult
        static Card LockedBurn(Scene sc)
        {
            for (int i = 7; i >= 0; i--)
            {
                Card c = sc.Hand[i];
                if (c == null || !c.Real || c.Ult || !c.Dark || c.Lab == "JOR_S2" || c.Lab == "EMPTY") continue;
                int f; if (failTap.TryGetValue(c.Slot, out f) && f >= 2) continue;
                return c;
            }
            return null;
        }

        static Act MoveAct(Scene sc, string preferHero, string why)
        {
            Act a = new Act(); a.Kind = "MOVE"; a.Why = why;
            // 1) merge pair: same label & stars (<3), prefer adjacent, prefer hero
            int bi = -1, bj = -1, bscore = -1;
            for (int i = 0; i < 8; i++)
                for (int j = i + 1; j < 8; j++)
                {
                    Card x = sc.Hand[i], y = sc.Hand[j];
                    if (x == null || y == null || !x.Real || !y.Real || x.Ult || y.Ult) continue;
                    if (x.Lab != y.Lab || x.Stars != y.Stars || x.Stars >= 3) continue;
                    int s = 10 - (j - i);
                    if (preferHero != null && x.Lab.StartsWith(preferHero)) s += 20;
                    if (s > bscore) { bscore = s; bi = i; bj = j; }
                }
            bool heroMerge = bi >= 0 && preferHero != null && sc.Hand[bi].Lab.StartsWith(preferHero);
            if (bi >= 0 && (preferHero == null || heroMerge)) { a.Slot = bj; a.To = bi; a.Why += " merge " + sc.Hand[bj]; return a; }
            if (preferHero != null)
            {
                // charging a hero's ult: moving that hero's card beats merging someone else's
                for (int i = 7; i >= 1; i--)
                {
                    Card c = sc.Hand[i];
                    if (c == null || !c.Real || c.Ult || !c.Lab.StartsWith(preferHero)) continue;
                    if (sc.Hand[i - 1] == null || !sc.Hand[i - 1].Real || sc.Hand[i - 1].Ult) continue;   // can't swap onto an ult card
                    int ff; if (failTap.TryGetValue(i, out ff) && ff >= 2) continue;
                    a.Slot = i; a.To = i - 1; a.Why += " step " + c; return a;
                }
                if (sc.Hand[0] != null && sc.Hand[0].Real && !sc.Hand[0].Ult && sc.Hand[0].Lab.StartsWith(preferHero) && sc.Hand[1] != null && sc.Hand[1].Real && !sc.Hand[1].Ult)
                { a.Slot = 0; a.To = 1; a.Why += " step " + sc.Hand[0]; return a; }
            }
            if (bi >= 0) { a.Slot = bj; a.To = bi; a.Why += " merge " + sc.Hand[bj]; return a; }
            // 2) plain move: hero card one step left, else rightmost card one step left
            int from = -1;
            for (int i = 7; i >= 1; i--)
            {
                Card c = sc.Hand[i];
                if (c == null || !c.Real || c.Ult) continue;
                if (sc.Hand[i - 1] == null || !sc.Hand[i - 1].Real) continue;
                if (from < 0) from = i;
                if (preferHero != null && c.Lab.StartsWith(preferHero)) { from = i; break; }
            }
            if (from < 0) { a.Kind = "WAIT"; a.Why += " no move"; return a; }
            a.Slot = from; a.To = from - 1; a.Why += " step " + sc.Hand[from];
            return a;
        }

        static Act CardAct(Card c, int target, bool boss, string why)
        {
            Act a = new Act(); a.Kind = "CARD"; a.Slot = c.Slot; a.Target = target; a.TargetBoss = boss; a.Why = why + " " + c;
            return a;
        }

        static int p2FreeTurn = -1;
        static int stumpQTurn = -1, stumpQ = 0, stumpQHp = 100;
        static bool p2CenterSeen = false, p2CenterDown = false;
        static int lastBossZ = -1;
        static int bossSelFails = 0, f2Q = 0, f2QTurn = -1;   // consecutive failed boss-target confirmations (boss off the field)
        static int bleedTurn = -1, atTargetPhase = 0, waitStreak = 0, keepLost = 0, keepLastHp = 100, jorMoves = 0, lastJorUltTurn = -1;
        static Act Decide(Scene sc)
        {
            Card c;
            if (Floor == 1)
            {
                if (Phase == 2)
                {
                    if (sc.Boss < 0) return MoveAct(sc, null, "F1P2 boss hidden");
                    c = Pick(sc, new string[] { "GAW_S1", "ODIN_S1", "TYR_S1", "TYR_S2" });
                    if (c != null) return CardAct(c, sc.Boss, true, "F1P2 single");
                    if (aoeCount >= 2)
                    {
                        c = Pick(sc, new string[] { "JOR_S1" });
                        if (c != null) { aoeCount = 0; return CardAct(c, sc.Boss, true, "F1P2 dispel"); }
                    }
                    c = Pick(sc, new string[] { "ODIN_S2", "GAW_S2" });
                    if (c != null) { aoeCount++; return CardAct(c, sc.Boss, true, "F1P2 aoe"); }
                    c = Pick(sc, new string[] { "JOR_S1" });
                    if (c != null) { aoeCount = 0; return CardAct(c, sc.Boss, true, "F1P2 jor1"); }
                    return MoveAct(sc, null, "F1P2 no card");
                }
                // phase 1 / 3
                if (sc.Boss == 2)
                {
                    // 12-08 19:05~19:12 (x2 LOSE): P3 boss went straight to R without passing L/C, so its 80% damage cut stayed on;
                    // the bot fired ults at it every turn (hp 100 -> 99, 7+ turns) until the party died. If the last kill turn at R
                    // left the boss hp where it was, the cut is still on -> move it with the Jor ult instead (random spot).
                    // user 2026-12-10: "오른쪽으로 움직인 뒤 다음 턴에 보스를 바로 죽여야 해. 그렇지 않으면 그 바로 다음 턴에 디버프를 제외한
                    // 모든 스킬이 잠겨서 못 쓰는데, 데미지 센 디버프 스킬이 이 팀엔 없다 -> 못 죽였으면 바로 그 판 포기하고 다시 시작."
                    // (12-10 15:15·16:09 1층 3페이즈 2연패: R에서 17턴 동안 hp 100, 필살기도 잠겨 안 나감.
                    //  예전 12-08 규칙 '요르 필살기로 다시 옮기기'는 잠긴 뒤라 효과 없었음 -> 대체)
                    if (Phase == 3 && f1KillTurn >= 0 && f1KillTurn != turn)
                    {
                        Act rr = new Act(); rr.Kind = "RESTART"; rr.Why = "F1P3 boss survived the kill turn at R -> skills locked, give up (user rule)"; return rr;
                    }
                    if (f1KillTurn != turn) { f1KillTurn = turn; f1KillHp = sc.HpPct; }
                    killTurnPhase = Phase;
                    // user 2026-12-10: 보스가 오른쪽(R)에 있으면 근거리 스킬은 회피당한다 -> 원거리만.
                    //   원거리 = 오딘 전체기(ODIN_S2), 가웨인 전체기(GAW_S2), 요르 1·2스킬(약함 -> 마지막). 필살기는 회피 무시.
                    //   근거리 = 티르 1·2스킬, 오딘·가웨인 단일기(원거리 목록에 없음). ULTX: 요르 필살기는 보스를 다시 옮겨서 제외.
                    string[] prefs = new string[] { "ODIN_S2", "GAW_S2", "ULTX", "JOR_S1", "JOR_S2" };   // 12-06 loop: P3 kill turn used 2 ults then merged the singles away -> phase not cleared, restart x2   // ULTX: the Jor ult would move the boss off R again (live run 12-06)
                    c = Pick(sc, prefs);
                    if (c != null) return CardAct(c, 2, true, "F1 kill");
                    return MoveAct(sc, null, "F1 kill no card");
                }
                c = Pick(sc, new string[] { "JOR_S2" });
                if (c != null) return CardAct(c, -1, false, "F1 bleed->R");
                // 2026-12-06 mac live run: no bleed card for 12 turns in F1P3 -> burned cards while holding 2 Jor ults.
                // The user's own play (recording w_0094~) moved the boss with the Jor ult instead (random move) - do that first.
                c = Pick(sc, new string[] { "ULTJ" });
                if (c != null) return CardAct(c, sc.Boss, true, "F1 no bleed: jor ult to move boss");
                // skills sealed (dark cards): playing a sealed normal skill only adds 1 ult pip and discards
                // the card, so burn them to dig for the bleed card. Never sealed ults (gauge isn't spent, card returns).
                c = LockedBurn(sc);
                if (c != null) return CardAct(c, -1, false, "F1 locked: burn to dig bleed");
                return MoveAct(sc, null, "F1 wait bleed");
            }
            if (Floor == 2)
            {
                string[] aoe = { "ULT", "ODIN_S2", "GAW_S2" };
                string[] sing = { "GAW_S1", "ODIN_S1", "TYR_S1", "TYR_S2", "JOR_S1" };
                // 2026-12-06 mac live run (F2P3): the boss vanished from the field; "the zone without an HP bar" made it
                // read as boss=L and the bot retried targeting an empty spot forever. The user's play (recording w_0383~0401):
                // while the boss is gone, hit the remaining stump(s) until it comes back.
                if (sc.BossX <= 0 && bossSelFails >= 2) sc.Boss = -1;
                if (sc.Boss < 0)
                {
                    // 12-07 23:16: in P1/P2 the centre is the pillar to KEEP - the boss-gone rule (made for P3) broke it with 4 singles
                    int st = Phase == 3 ? (sc.Stump[1] ? 1 : sc.Stump[2] ? 2 : sc.Stump[0] ? 0 : -1) : (sc.Stump[2] ? 2 : sc.Stump[0] ? 0 : -1);
                    if (st >= 0)
                    {
                        c = Pick(sc, sing);
                        if (c != null) return CardAct(c, st, false, "F2 boss gone: single on stump " + Scene.ZoneName(st));
                    }
                    return MoveAct(sc, "JOR", "F2 hidden");
                }
                bool sidesAlive = sc.Stump[0] || sc.Stump[2];
                // 2026-12-06 mac live run: gave up a fine F2P3 (boss really at C) on a read where the fruit wasn't found
                // and the dying L pillar's empty bar made "boss=L". Only count it when the boss body itself was seen.
                if (sc.Boss != 1 && !sc.Stump[1] && sc.BossX > 0) { if (centerGoneTurn != turn) { centerGoneTurn = turn; centerGone++; } } else if (sc.BossX > 0) centerGone = 0;
                // disabled 2026-12-06 (mac live run): gave up 3 times on floors that were fine. P2: the centre stump is gone
                // whenever the boss walks off the centre after the sides fell, yet it can still be moved back there with the
                // Jor ult (no stump needed). P3: the user broke the centre stump, the boss came back and the floor was won
                // (recording w_0383~0421). Each give-up costs 30 stamina and counts as a fail.
                if (centerGone >= 2 && false) { Act rr = new Act(); rr.Kind = "RESTART"; rr.Why = "F2 center stump gone"; return rr; }
                // user 2026-12-06: F2P2 = break the RIGHT pillar, then fire the Jor ult (moves the boss) - got through
                // before the food poisoning piled up. Right pillar: Odin single first (one card kills a P1/P2 pillar,
                // user-confirmed on F3P1), stop queuing once the kill is queued so nothing spills elsewhere.
                if (Phase == 2)
                {
                    bool rKillQueued = f2QTurn == turn && f2Q >= (sc.PillarHp[2] < 0 ? 100 : sc.PillarHp[2]);
                    if (sc.Stump[2] && sc.Boss != 2 && !rKillQueued)
                    {
                        c = Pick(sc, new string[] { "ODIN_S1" });
                        if (c == null) c = Pick(sc, new string[] { "GAW_S1", "TYR_S1", "TYR_S2", "JOR_S1" });
                        if (c != null)
                        {
                            if (f2QTurn != turn) { f2QTurn = turn; f2Q = 0; }
                            f2Q += c.Lab == "ODIN_S1" ? 150 : c.Lab == "JOR_S1" ? 25 : c.Stars >= 3 ? 115 : c.Stars == 2 ? 85 : 58;
                            return CardAct(c, 2, false, "F2P2 kill right pillar (queued " + f2Q + ")");
                        }
                    }
                    if ((!sc.Stump[2] || rKillQueued) && sc.Boss != 1 && moveUltTurn != turn)
                    {
                        c = Pick(sc, new string[] { "ULTJ" });
                        if (c != null) { moveUltTurn = turn; return CardAct(c, sc.Boss, true, "F2P2 right pillar down -> jor ult"); }
                    }
                    if (moveUltTurn == turn && sc.Slots > 0)
                    {
                        c = Pick(sc, new string[] { "JOR_S1" });   // user: Jor S1 right after the ult refills 2 pips
                        if (c != null && sc.Boss >= 0) return CardAct(c, sc.Boss, true, "F2P2 after jor ult: jor S1 refill");
                    }
                }
                if (sc.Boss == 1)
                {
                    if (sidesAlive)
                    {
                        c = Pick(sc, aoe);
                        if (c != null) return CardAct(c, 1, true, "F2 boss C, aoe to clear sides");
                        int side = sc.Stump[0] ? 0 : 2;
                        c = Pick(sc, sing);
                        if (c != null) return CardAct(c, side, false, "F2 boss C, single on side " + Scene.ZoneName(side));
                        return MoveAct(sc, null, "F2 no card");
                    }
                    c = Pick(sc, new string[] { "ULT", "ODIN_S2", "GAW_S2", "GAW_S1", "ODIN_S1", "TYR_S1", "TYR_S2", "JOR_S1" });
                    if (c != null) return CardAct(c, 1, true, "F2 kill boss");
                    return MoveAct(sc, null, "F2 no card");
                }
                int other = 2 - sc.Boss;
                if (sc.Stump[other])
                {
                    c = Pick(sc, sing);
                    if (c != null) return CardAct(c, other, false, "F2 kill side stump " + Scene.ZoneName(other));
                }
                // 2026-12-06 mac live run (F2P3): boss on a side spot, every stump gone, no shield, ~70% hp - the bot only
                // shuffled Jor cards for 5+ turns. With no stump left to break, hit the boss itself (ults except Jor's, AoE, singles).
                if (Phase == 3 && !sc.Stump[0] && !sc.Stump[1] && !sc.Stump[2] && sc.Boss >= 0)
                {
                    c = Pick(sc, new string[] { "ULTX", "ODIN_S2", "GAW_S2", "GAW_S1", "ODIN_S1", "TYR_S1", "TYR_S2" });
                    if (c != null) return CardAct(c, sc.Boss, true, "F2P3 no stumps left: hit boss " + Scene.ZoneName(sc.Boss));
                }
                if (moveUltTurn == turn) return MoveAct(sc, null, "after move-ult");
                c = Pick(sc, new string[] { "ULTJ" });
                if (c != null) { moveUltTurn = turn; return CardAct(c, sc.Boss, true, "F2 jor ult -> move boss"); }
                c = Pick(sc, new string[] { "JOR_S1" });
                if (c != null) return CardAct(c, sc.Boss, true, "F2 charge jor");
                return MoveAct(sc, "JOR", "F2 charge jor");
            }
            // floor 3 phase 2 (user's revised plan): the goal is the CENTRE pillar.
            // boss at centre: keep it targeted, charge/fire Jor ult (random move), cycle the hand with singles on it.
            // boss off centre (L or R): non-Jor ults, then AoE, else target the centre pillar with singles.
            if (Floor == 3 && Phase == 2)
            {
                // boss zone flickers (bracing pose hides the fruit): if the boss is our selected target, the blue
                // reticle shows where it really is
                // only when the fruit itself is not found: after a move the reticle can stay on the old spot
                if (curSel == "B" && sc.Sel >= 0 && sc.Boss >= 0 && sc.Sel != sc.Boss && sc.BossX <= 0) sc.Boss = sc.Sel;
                // ...else trust the last confident read
                if (sc.BossX > 0 && sc.Boss >= 0) lastBossZ = sc.Boss;
                else if (lastBossZ >= 0 && sc.Boss >= 0) sc.Boss = lastBossZ;
                if (sc.Boss < 0) { lastBossZ = -1; return MoveAct(sc, "JOR", "F3P2 hidden"); }
                // user 2026-12-06 (said "2층" first, meant 3층 - corrected while watching the bot): P2 = break the RIGHT
                // pillar (Odin single first: one card kills it), then fire the Jor ult; Jor S1 right after the ult.
                // Got through before the food poisoning piled up.
                {
                    bool rq = f2QTurn == turn && f2Q >= (sc.PillarHp[2] < 0 ? 100 : sc.PillarHp[2]);
                    if (sc.Stump[2] && sc.Boss != 2 && !rq)
                    {
                        c = Pick(sc, new string[] { "ODIN_S1" });
                        if (c == null) c = Pick(sc, new string[] { "GAW_S1", "TYR_S1", "TYR_S2", "JOR_S1" });
                        if (c != null)
                        {
                            if (f2QTurn != turn) { f2QTurn = turn; f2Q = 0; }
                            f2Q += c.Lab == "ODIN_S1" ? 150 : c.Lab == "JOR_S1" ? 25 : c.Stars >= 3 ? 115 : c.Stars == 2 ? 85 : 58;
                            return CardAct(c, 2, false, "F3P2 kill right pillar (queued " + f2Q + ")");
                        }
                    }
                    if ((!sc.Stump[2] || rq || sc.Boss == 2) && sc.Boss != 0 && moveUltTurn != turn)
                    {
                        c = Pick(sc, new string[] { "ULTJ" });
                        if (c != null) { moveUltTurn = turn; lastJorUltTurn = turn; jorMoves = 0; lastBossZ = -1; return CardAct(c, sc.Boss, true, "F3P2 right pillar down -> jor ult"); }
                    }
                    if (moveUltTurn == turn && sc.Slots > 0)
                    {
                        c = Pick(sc, new string[] { "JOR_S1" });
                        if (c != null) return CardAct(c, sc.Boss, true, "F3P2 after jor ult: jor S1 refill");
                    }
                }
                if (sc.Boss == 0)   // LEFT is the goal (right = boss stacks +10% stats & heals every turn)
                {
                    atTargetPhase = Phase;
                    // user: boss in place -> ults (not Jor's: hers moves the boss again) and Odin/Gawain AoE first
                    c = Pick(sc, new string[] { "ULTX", "ODIN_S2", "GAW_S2" });
                    if (c != null) return CardAct(c, sc.Boss, true, "F3P2 boss at LEFT -> ult/aoe");
                    if (sc.Stump[1])
                    {
                        c = Pick(sc, new string[] { "GAW_S1", "ODIN_S1", "TYR_S1", "TYR_S2", "JOR_S1" });
                        if (c != null) return CardAct(c, 1, false, "F3P2 single on centre pillar");
                    }
                    c = Pick(sc, new string[] { "GAW_S1", "ODIN_S1", "TYR_S1", "TYR_S2", "JOR_S1" });
                    if (c != null) return CardAct(c, sc.Boss, true, "F3P2 single on boss");
                    return MoveAct(sc, null, "F3P2 off centre, no card");
                }
                // boss at centre or (bad) right: get it moving again with Jor ult
                int bz = sc.Boss;
                c = Pick(sc, new string[] { "ULTJ" });
                if (c != null && moveUltTurn != turn) { moveUltTurn = turn; lastJorUltTurn = turn; jorMoves = 0; lastBossZ = -1; return CardAct(c, bz, true, "F3P2 jor ult -> move boss (hp " + sc.HpPct + ")"); }
                // user: with more than one Jor card, just use them (cycles the hand + fills her gauge)
                if (JorCards(sc) >= 2 || (sc.JorGauge >= 3 && sc.JorGauge < 5))
                {
                    c = Pick(sc, new string[] { "JOR_S1" });
                    if (c != null) return CardAct(c, bz, true, "F3P2 use jor S1 (jor cards " + JorCards(sc) + ", gauge " + sc.JorGauge + ")");
                    // user 2026-12-07: no bleed in F3P2 - it is an AoE and chipped the LEFT pillar we must keep (98% -> 57%)
                    if (false && JorCards(sc) >= 2 && moveUltTurn != turn) { c = Pick(sc, new string[] { "JOR_S2" }); if (c != null) return CardAct(c, -1, false, "F3P2 use jor bleed (cycle)"); }
                }
                // user: charge Jor's ult by moving her cards (each move = 1 pip); singles only to make room.
                // a full hand draws nothing, so once the gauge is nearly full spend ONE single to free a slot
                if (HandCount(sc) >= 8 && sc.JorGauge >= 4 && p2FreeTurn != turn)
                {
                    c = Pick(sc, Diverse(new string[] { "GAW_S1", "ODIN_S1", "TYR_S1", "TYR_S2" }));
                    if (c != null) { p2FreeTurn = turn; return CardAct(c, bz, true, "F3P2 free a slot for jor ult (single on boss)"); }
                    Card w = null;
                    foreach (Card h in sc.Hand) if (Usable(h) && !h.Ult && h.Lab != "JOR_S2" && h.Lab != "ODIN_S2" && h.Lab != "GAW_S2" && !(h.Lab.StartsWith("JOR") && JorCards(sc) <= 1) && (w == null || h.Stars < w.Stars)) w = h;   // no AoE/bleed: they hit the left pillar too
                    if (w != null) { p2FreeTurn = turn; return CardAct(w, w.Lab.EndsWith("S2") && !w.Lab.StartsWith("TYR") ? -1 : bz, !(w.Lab.EndsWith("S2") && !w.Lab.StartsWith("TYR")), "F3P2 free a slot for jor ult"); }
                }
                Act js2 = JorStep(sc, "F3P2 charge jor");
                if (js2 != null) return js2;
                // no Jor card to move: cycle the hand with singles on the boss so a Jor card shows up
                c = Pick(sc, Diverse(new string[] { "GAW_S1", "ODIN_S1", "TYR_S1", "TYR_S2" }));
                if (c != null) return CardAct(c, bz, true, "F3P2 single on boss (cycle, no jor to move)");
                return MoveAct(sc, null, "F3P2 charge jor");
            }
            // floor 3: drive boss to target zone T then clear stumps then boss
            int T = Phase == 2 ? 0 : 2;
            if (sc.Boss < 0) return MoveAct(sc, "JOR", "hidden");
            if (sc.Boss == T)
            {
                atTargetPhase = Phase;
                int st = -1;
                for (int z = 0; z < 3; z++) if (sc.Stump[z] && z != T) st = z;
                // user 2026-12-06: P3, once the boss is on the RIGHT, spend the whole turn on the CENTRE pillar - ults and
                // attack cards (not Jor: too weak), 4 of them, no card moves. P3 pillars cap each hit (~40%), so it takes
                // several cards; anything less leaves a chance the boss walks back to the centre and the run is lost.
                if (Phase == 3 && sc.Stump[1])
                {
                    c = Pick(sc, new string[] { "ULTX", "ODIN_S1", "GAW_S1", "TYR_S1", "TYR_S2", "ODIN_S2", "GAW_S2" });
                    if (c != null) return CardAct(c, 1, false, "F3P3 boss on right -> all-in on centre pillar");
                }
                // gamewith: on floor 3 an ult makes the boss jump to a RANDOM spot -> no ults once it is in place
                c = Pick(sc, Phase == 1 ? new string[] { "ULTX", "ODIN_S2", "GAW_S2" } : new string[] { "ODIN_S2", "GAW_S2", "ULTX" });   // user: P1 at target -> ults + Odin/Gawain AoE; never bleed at target (it walks the boss off)
                if (c != null) return CardAct(c, T, true, "F3 atT aoe first");
                if (st >= 0)
                {
                    c = Pick(sc, new string[] { "GAW_S1", "ODIN_S1", "TYR_S1", "TYR_S2", "JOR_S1" });
                    if (c != null) return CardAct(c, st, false, "F3 atT clear stump " + Scene.ZoneName(st));
                    return MoveAct(sc, null, "F3 atT no single");
                }
                c = Pick(sc, new string[] { "ULTX", "ODIN_S2", "GAW_S2", "GAW_S1", "ODIN_S1", "TYR_S1", "TYR_S2", "JOR_S1" });
                if (c != null) return CardAct(c, T, true, "F3 atT kill boss");
                return MoveAct(sc, null, "F3 atT no card");
            }
            // user 2026-12-06 (watching F3P1: boss at centre, Jor ult only came on turn 3): charge Jor first - JOR_S1
            // on the boss gives 2 pips at once, so play it before bleeding/moving whenever her ult isn't in hand yet
            if (Pick(sc, new string[] { "ULTJ" }) == null && sc.JorGauge < 5 && moveUltTurn != turn && sc.Boss >= 0)
            {
                c = Pick(sc, new string[] { "JOR_S1" });
                if (c != null) { jorMoves = 0; return CardAct(c, sc.Boss, true, "F3 jor S1 first to charge ult (" + sc.JorGauge + "/5)"); }
            }
            // user: bleed (Jor S2, weak AoE) is fine to cycle the hand while the pillar we keep is >= half hp
            if (JorCards(sc) >= 2 && bleedTurn != turn && moveUltTurn != turn && sc.PillarHp[T] >= 50)   // user: only the LAST Jor card must be kept for moving
            {
                c = Pick(sc, new string[] { "JOR_S2" });
                if (c != null) { bleedTurn = turn; return CardAct(c, -1, false, "F3 bleed to cycle (keep-pillar " + sc.PillarHp[T] + "%)"); }
            }
            // gamewith: floor 3 boss walks to the debuff's spot once it carries 3 debuffs (bleed = RIGHT).
            // P1/P3 target is right -> stack bleed (deterministic) instead of gambling on Jor's random ult.
            if (false && T == 2)   // user: "3 debuffs" means all 3 types at once -> impossible with this deck; move by Jor ult
            {
                c = Pick(sc, new string[] { "JOR_S2" });
                if (c != null) return CardAct(c, -1, false, "F3 bleed -> right (3 stacks moves boss)");
            }
            int O = 3 - T - sc.Boss;
            // cards resolve at turn end: once lethal damage is queued on this pillar, stop hitting it -
            // target the boss instead (Jor ult first) so nothing spills onto the pillar we keep
            bool stumpKillQueued = O >= 0 && O <= 2 && sc.Stump[O] && stumpQTurn == turn && stumpQ >= (sc.PillarHp[O] < 0 ? stumpQHp : sc.PillarHp[O]);
            if (stumpKillQueued)
            {
                c = Pick(sc, new string[] { "ULTJ" });
                if (c != null && moveUltTurn != turn) { moveUltTurn = turn; lastJorUltTurn = turn; jorMoves = 0; return CardAct(c, sc.Boss, true, "F3 stump kill queued (" + stumpQ + "%) -> jor ult on boss"); }
            }
            if (O >= 0 && O <= 2 && sc.Stump[O] && !stumpKillQueued)
            {
                // user 2026-12-06: in F3P1 one Odin single kills the side pillar by itself -> use Odin first (P1/P2, no cap),
                // so the kill is queued in one card and nothing spills onto the pillar we keep (3 give-ups on the mac run:
                // GAW_S1 + ODIN_S1 both on L, L died to the first, the second auto-targeted R)
                c = Phase < 3 ? Pick(sc, new string[] { "ODIN_S1" }) : null;
                if (c == null) c = Pick(sc, ((sc.JorGauge >= 3 && sc.JorGauge < 5) || JorCards(sc) >= 2) ? new string[] { "JOR_S1", "GAW_S1", "ODIN_S1", "TYR_S1", "TYR_S2" } : new string[] { "GAW_S1", "ODIN_S1", "TYR_S1", "TYR_S2" });
                if (c != null)
                {
                    if (stumpQTurn != turn) { stumpQTurn = turn; stumpQ = 0; stumpQHp = sc.PillarHp[O] < 0 ? 100 : sc.PillarHp[O]; }
                    int dq = c.Stars >= 3 ? 115 : c.Stars == 2 ? 85 : 58;   // log: one 1-star single takes ~60-70% of a P1/P2 pillar
                    if (c.Lab == "ODIN_S1") dq = 150;   // user: one Odin single = pillar dead (P1)
                    if (c.Lab == "JOR_S1") dq = 25;     // mac run 12-06: Jor S1 took only 98% -> 75%
                    if (Phase == 3) dq = Math.Min(dq, 40);   // user: P3 pillars cap each hit at ~40%
                    stumpQ += dq;
                    return CardAct(c, O, false, "F3 kill other stump " + Scene.ZoneName(O) + " (queued " + stumpQ + "/" + stumpQHp + ")");
                }
                // no single in hand: merges free slots so new cards (singles) get drawn; moves alone draw nothing
                Act mg = MoveAct(sc, null, "F3 no single for stump");
                if (mg.Kind == "MOVE" && mg.Why.Contains(" merge ")) return mg;
                if (HandCount(sc) >= 8)
                {
                    c = Pick(sc, new string[] { "JOR_S2" });
                    if (c != null && moveUltTurn != turn && (sc.PillarHp[T] < 0 || sc.PillarHp[T] >= 50)) return CardAct(c, -1, false, "F3 cycle hand (bleed, keep " + sc.PillarHp[T] + "%)");
                    Card w = null;
                    foreach (Card h in sc.Hand) if (Usable(h) && !h.Ult && (h.Lab == "GAW_S2" || h.Lab == "ODIN_S2") && h.Stars <= 1 && (sc.PillarHp[T] < 0 || sc.PillarHp[T] >= 70)) { w = h; break; }
                    if (w != null) return CardAct(w, O, false, "F3 cycle hand (1-star aoe, keep " + sc.PillarHp[T] + "%)");
                }
                return MoveAct(sc, "JOR", "F3 no single for stump");
            }
            if (moveUltTurn == turn)
            {
                // user: don't waste the rest of the ult turn - keep hitting the boss with singles unless it is nearly dead
                // user (2026-12-06 play): right after the Jor ult, use JOR_S1 at once - its passive refills 2 pips,
                // so the next relocating ult comes sooner. Overrides "keep the last Jor card" on this turn.
                if (sc.Slots > 0)
                {
                    c = Pick(sc, new string[] { "JOR_S1" });
                    if (c != null && sc.Boss >= 0) return CardAct(c, sc.Boss, true, "after move-ult: jor S1 to refill gauge");
                }
                if (sc.Boss >= 0 && (sc.HpPct < 0 || sc.HpPct >= 20) && sc.Slots > 0)
                {
                    c = Pick(sc, Diverse(JorCards(sc) >= 2 ? new string[] { "JOR_S1", "GAW_S1", "ODIN_S1", "TYR_S1", "TYR_S2" } : new string[] { "GAW_S1", "ODIN_S1", "TYR_S1", "TYR_S2" }));
                    if (c != null) return CardAct(c, sc.Boss, true, "after move-ult: single on boss (hp " + sc.HpPct + ")");
                }
                return MoveAct(sc, null, "after move-ult");
            }
            // user-verified: boss relocates on Jor ult only once its HP bar is at/below half
            bool half = true;   // user: Jor ult whenever the boss is off its spot, no HP condition   // user saw a move at ~60%  // P2/P3: Jor ult only relocates the boss under half hp (P1 hp never drops: immune)
            c = Pick(sc, new string[] { "ULTJ" });
            // Jor ult also grants "detox" (food-poison immunity) - user keeps it up: recast every ~3 turns
            // even above half hp (it just won't move the boss then)
            bool detoxDue = lastJorUltTurn < 0 || turn - lastJorUltTurn >= 3;
            if (c != null) { moveUltTurn = turn; lastJorUltTurn = turn; jorMoves = 0; return CardAct(c, sc.Boss, true, "F3 jor ult -> move boss/detox (hp " + sc.HpPct + ")"); }
            // its own pillar takes no dmg while the boss stands on it: single-target the boss down to half,
            // keep 1 action for merging / moving Jor cards to charge her ult
            if (!half)   // P2/P3 under half: spend every action charging Jor (move is random, retry fast)
            {
                bool haveUltJ = Pick(sc, new string[] { "ULTJ" }) != null;   // ult already charged -> Jor S1 is free to use
                c = Pick(sc, (haveUltJ || JorCards(sc) >= 2) ? new string[] { "GAW_S1", "ODIN_S1", "TYR_S1", "TYR_S2", "JOR_S1" } : new string[] { "GAW_S1", "ODIN_S1", "TYR_S1", "TYR_S2" });
                if (c != null && sc.Slots > 1) return CardAct(c, sc.Boss, true, "F3 single on boss (hp " + sc.HpPct + ")");
            }
            // user: Jor S1 fills 2 pips (passive) -> at 3+ pips use it now so the ult is ready next turn
            if (Pick(sc, new string[] { "ULTJ" }) == null && sc.JorGauge >= 3 && sc.JorGauge < 5)
            {
                c = Pick(sc, new string[] { "JOR_S1" });
                if (c != null) { jorMoves = 0; return CardAct(c, sc.Boss, true, "F3 jor S1 to top up gauge (" + sc.JorGauge + "/5)"); }
            }
            // a full hand draws nothing, so the ult card can never show up: after a few Jor moves
            // (gauge filling) spend one card to free a slot for the new (ult) draw - user's method
            if (HandCount(sc) >= 8 && jorMoves >= 4)
            {
                c = Pick(sc, new string[] { "TYR_S1", "TYR_S2", "GAW_S1", "ODIN_S1", "JOR_S1" });
                if (c != null) { jorMoves = 0; return CardAct(c, sc.Boss, true, "F3 free a slot for jor ult"); }
                c = Pick(sc, new string[] { "JOR_S2" });
                if (c != null && moveUltTurn != turn && (sc.PillarHp[T] < 0 || sc.PillarHp[T] >= 50)) { jorMoves = 0; return CardAct(c, -1, false, "F3 free a slot (bleed)"); }
            }
            // charge Jor: move one of HER cards (either direction); if she has none to move, don't just
            // shuffle others - use a single on the boss (progress + new draws)
            if (JorCards(sc) >= 2)
            {
                c = Pick(sc, new string[] { "JOR_S1" });
                if (c != null) return CardAct(c, sc.Boss, true, "F3 use jor S1 (jor cards " + JorCards(sc) + ")");
            }
            Act js = JorStep(sc, "F3 charge jor");
            if (js != null) { jorMoves++; return js; }
            c = Pick(sc, Diverse(new string[] { "GAW_S1", "ODIN_S1", "TYR_S1", "TYR_S2", "JOR_S1" }));
            if (c != null) return CardAct(c, sc.Boss, true, "F3 no jor card to move -> single on boss");
            Act mv = MoveAct(sc, "JOR", "F3 charge jor");
            return mv;
        }

        static Act JorStep(Scene sc, string why)
        {
            // prefer merging two Jor cards, else step a Jor card left or right
            for (int i = 0; i < 8; i++)
                for (int j = i + 1; j < 8; j++)
                {
                    Card x = sc.Hand[i], y = sc.Hand[j];
                    if (x == null || y == null || !x.Real || !y.Real || x.Ult || y.Ult || x.Lab == null || !x.Lab.StartsWith("JOR")) continue;
                    if (x.Lab != y.Lab || x.Stars != y.Stars || x.Stars >= 3) continue;
                    Act m = new Act(); m.Kind = "MOVE"; m.Slot = j; m.To = i; m.Why = why + " merge " + y; return m;
                }
            for (int i = 7; i >= 0; i--)
            {
                Card c = sc.Hand[i];
                if (c == null || !c.Real || c.Ult || c.Lab == null || !c.Lab.StartsWith("JOR")) continue;
                // 2026-12-07 live F3P2: swiped a Jor card onto the Jor ULT card 440 times ("can't move that way").
                // Only step onto a real non-ult card, and give up on a card whose moves failed twice this turn.
                int ff; if (failTap.TryGetValue(i, out ff) && ff >= 2) continue;
                int to = -1;
                if (i > 0 && sc.Hand[i - 1] != null && sc.Hand[i - 1].Real && !sc.Hand[i - 1].Ult) to = i - 1;
                else if (i < 7 && sc.Hand[i + 1] != null && sc.Hand[i + 1].Real && !sc.Hand[i + 1].Ult) to = i + 1;
                if (to < 0) continue;
                Act m = new Act(); m.Kind = "MOVE"; m.Slot = i; m.To = to; m.Why = why + " step " + c; return m;
            }
            return null;
        }

        // ---------------- battle loop ----------------
        static string rewardAttempt;

        static string Fight(int floor)
        {
            rewardAttempt = Guid.NewGuid().ToString("N");
            Floor = floor; Phase = startPhase; startPhase = 1; aoeCount = 0; centerGone = 0; centerGoneTurn = -1; moveUltTurn = -1; atTargetPhase = 0; p2CenterSeen = false; p2CenterDown = false; lastBossZ = -1; keepLost = 0; jorMoves = 0; lastJorUltTurn = -1; bleedTurn = -1; curSel = presetSel; presetSel = ""; killTurnPhase = -1; f1KillTurn = -1; f1KillHp = -1; turn = 0; phaseRef = null;
            lastTargetTurn = -1; failTap.Clear(); stumpQTurn = -1; keepLastHp = 100;
            f2Q = 0; f2QTurn = -1; bossSelFails = 0;   // 12-07 23:14: f2QTurn left over from the previous F2 fight (same turn no.) -> "right pillar kill already queued" -> skipped the P2 rule
            int prevSlots = 0, zeroReads = 2, phaseVotes = 0, noBattle = 0, lockedReads = 0;
            bool seenBattle = false, seenHud = false; int unstable = 0, autoReads = 0, autoOnReads = 0, autoOffReads = 0, autoTaps = 0; DateTime lastAutoTap = DateTime.MinValue;
            Log.W("=== FIGHT floor " + floor + " phase " + Phase);
            DateTime lastTouch = DateTime.Now, fightStart = DateTime.Now;
            while (!stopAuto)
            {
                if (!seenHud && (DateTime.Now - fightStart).TotalSeconds < 45 && A.DismissArInstaller()) continue;
                Img im = Grab();
                if (im == null) { Thread.Sleep(2000); continue; }
                if (CloseInfoPopup(im, true)) { lastTouch = DateTime.Now; Thread.Sleep(1200); continue; }
                Scene sc = See(im);
                if (!sc.Battle)
                {
                    string scr = ScreenName(im);
                    string result = ReadBattleResult(im, scr, seenBattle, ref noBattle,
                        delegate { return PhaseDigit(im) > 0 && HandReal(sc) >= 3; },
                        delegate(string outcome) { RewardCapture.Save(Dir, im, "ratatoskr", floor, outcome, rewardAttempt); });
                    if (result != null) return result;
                    if (scr == "DARK") { A.Tap(540, 300); lastTouch = DateTime.Now; Thread.Sleep(1500); continue; }
                    if (!seenHud && scr.StartsWith("OTHER") && noBattle % 4 == 3 && (DateTime.Now - fightStart).TotalSeconds < 45) { A.Tap(540, 1850); lastTouch = DateTime.Now; } // SKIP intro
                    if (!seenHud && (DateTime.Now - fightStart).TotalSeconds > 120) { Log.W("battle never started"); SaveSnap(im, "nostart"); return "NOSTART"; }
                    Thread.Sleep(1000);
                    continue;
                }
                noBattle = 0; seenHud = true;
                // 2026-12-07 loss x3 (16:16 run): the game's AUTO was ON - the game played the cards itself, the bot's taps never
                // registered and floor 1 was lost three times.
                // user 2026-12-07 (ratatoskr only): "auto 끄는 기능도 넣어줘" -> after 3 consecutive AUTO-ON battle reads, tap the
                // AUTO button once, then wait for 2 consecutive OFF reads before any card input. Never tap while it reads OFF.
                // Max 3 taps (>= 5 s apart); still ON after that -> stop.
                // 2026-12-07 loop run: 3 false pairs of AUTO taps (19:21, 19:32, 20:23), all during bright skill cutscenes
                // (yellow light on the AUTO rim) - tap 1 turned AUTO ON, tap 2 turned it back off. Only trust the read on a
                // calm "my turn" screen: all 4 action slots shown and at least 3 cards recognised in hand.
                if (sc.AutoOn && sc.Slots == 4 && HandReal(sc) >= 3)
                {
                    autoOnReads++; autoOffReads = 0;
                    if (autoOnReads >= 3 && (DateTime.Now - lastAutoTap).TotalSeconds >= 5)
                    {
                        if (autoTaps >= 3) { Log.W("AUTO still ON after 3 taps -> stop"); SaveSnap(im, "autoon"); stopAuto = true; return "STOP"; }
                        autoTaps++; lastAutoTap = DateTime.Now; autoOnReads = 0;
                        Log.W("  AUTO is ON (3 reads) -> tap AUTO to turn it off (try " + autoTaps + ")"); SaveSnap(im, "autoon");
                        A.Tap(830, 55); lastTouch = DateTime.Now;
                    }
                    Thread.Sleep(900);
                    continue;   // no card input while AUTO reads ON
                }
                autoOnReads = 0;
                if (autoTaps > 0 && autoOffReads < 2) { autoOffReads++; if (autoOffReads == 2) Log.W("  AUTO off confirmed -> resume cards"); Thread.Sleep(600); continue; }
                if (sc.Slots > 0) seenBattle = true;
                if (sc.Slots == 0)
                {
                    // locked turn check: all real cards dark
                    int real = 0, dark = 0;
                    foreach (Card h in sc.Hand) if (h.Real) { real++; if (h.Dark) dark++; }
                    if (real >= 4 && dark == real) lockedReads++; else lockedReads = 0;
                    if (lockedReads == 15) { Log.W("LOCKED? all cards dark. " + sc); SaveSnap(im, "locked"); }
                    if ((DateTime.Now - lastTouch).TotalSeconds > 100) { A.Tap(540, 300); lastTouch = DateTime.Now; }
                    prevSlots = 0; zeroReads++;
                    Thread.Sleep(700);
                    continue;
                }
                lockedReads = 0;
                // stability: hand + slots must be identical across two reads
                Thread.Sleep(450);
                Img imB = Grab(); if (imB == null) continue;
                Scene scB = See(imB);
                if (Key(scB) != Key(sc) && unstable < 6) { unstable++; if (unstable % 10 == 0) { Log.W("  unstable x" + unstable + " " + scB); SaveSnap(imB, "unst"); } continue; }
                if (unstable >= 6) { Log.W("  unstable -> act anyway"); sc = scB; im = imB; }
                unstable = 0;
                sc = scB; im = imB;
                // phase advance: digit on every stable read (turn starts are sometimes missed), plus a
                // floor-3 fallback: boss was at this phase's target, now back at centre with both side pillars up
                {
                    int pdx = PhaseDigit(im);
                    if (Floor == 3 && Phase == 2 && sc.Boss == 0)
                    {
                        if (sc.Stump[1]) p2CenterSeen = true;
                        else if (p2CenterSeen) p2CenterDown = true;
                    }
                    bool fb = Floor == 3 && Phase < 3 && atTargetPhase == Phase && sc.Boss == 1 && sc.Stump[0] && sc.Stump[2]
                              && (Phase != 2 || p2CenterDown);   // P2: L/R pillars stay up now, so only after the centre pillar fell
                    if (pdx > Phase || fb)
                    {
                        curSel = ""; Phase = pdx > Phase ? pdx : Phase + 1;
                        Log.W("PHASE -> " + Phase + (fb && pdx <= Phase ? " (fallback)" : "")); SaveSnap(im, "phase" + Phase); SaveState(Floor, Phase); keepLastHp = 100; keepLost = 0; f1KillTurn = -1; f1KillHp = -1;
                    }
                }
                // new player turn: all 4 slots empty after a no-slot period
                if (zeroReads >= 2 && sc.Slots == 4)
                {
                    turn++; failTap.Clear(); usedHeroes.Clear(); zeroReads = 0;
                    if (curSel.StartsWith("S") && !sc.Stump[curSel[1] - '0']) curSel = "";
                    if (curSel == "B" && sc.Boss < 0) curSel = "";
                    int pd = PhaseDigit(im);
                    if (pd > Phase) { curSel = ""; Phase = pd; Log.W("PHASE -> " + Phase); SaveSnap(im, "phase" + Phase); SaveState(Floor, Phase); keepLastHp = 100; keepLost = 0; f1KillTurn = -1; f1KillHp = -1; }
                    if (moveUltTurn == turn - 1 && moveUltTurn >= 0)
                    {
                        // boss may still be landing after Jor's ult: its position read now is unreliable
                        Thread.Sleep(2200);
                        Img imL = Grab();
                        if (imL != null) { im = imL; sc = See(imL); }
                    }
                    Log.W("TURN " + turn + " F" + Floor + "P" + Phase + " (digit " + pd + ") " + sc);
                    if (sc.OdinAbility)
                    {
                        // user: Odin's ability (purple skull orb above the slots) - use whenever it is lit (3-turn cooldown)
                        A.Tap(540, 1320); Log.W("  odin ability used"); lastTouch = DateTime.Now; Thread.Sleep(1800);
                        Img ia = Grab(); if (ia != null) SaveSnap(ia, "odin");
                    }
                    // user 2026-12-06: when the pillar that must survive is broken, give up and retry at once (the bot used to
                    // keep shuffling cards for many turns). F3: keep R in P1/P3, L in P2 (boss target spots).
                    // F2 P1/P2: keep the centre (boss must come back to it; live run: centre broken in P2 -> endless card moves).
                    // F2 P3 left out: the user broke the centre there while the boss was gone and still won (recording w_0383~0421).
                    if (Floor == 3 || (Floor == 2 && Phase != 3))
                    {
                        int keepZ = Floor == 2 ? 1 : Phase == 2 ? 0 : 2;
                        // only on a confident boss read (body seen): a missing fruit used to read as a wrong zone
                        bool lost = !sc.EnemyTurn && sc.Boss >= 0 && sc.BossX > 0 && sc.Boss != keepZ && (!sc.Stump[keepZ] || (sc.PillarHp[keepZ] >= 0 && sc.PillarHp[keepZ] <= 3));
                        // 12-07 23:16 (F2P2): centre hit down to 5% while the boss was gone, then gone for good - the boss read was
                        // never confident 2 turns running (bxy=-1), so the rule above never fired. Also count it when the pillar was
                        // last seen low (<=35%) and is now gone, unless the boss body is standing on it (it hides the stump).
                        if (sc.Stump[keepZ] && sc.PillarHp[keepZ] >= 0) keepLastHp = sc.PillarHp[keepZ];
                        if (!sc.EnemyTurn && !sc.Stump[keepZ] && sc.PillarHp[keepZ] < 0 && keepLastHp <= 35 && !(sc.Boss == keepZ && sc.BossX > 0)) lost = true;
                        keepLost = lost ? keepLost + 1 : 0;
                        if (keepLost >= 2) { Log.W("pillar to keep (" + Scene.ZoneName(keepZ) + ") is gone -> RESTART"); return "RESTART"; }
                    }
                    SaveSnap(im, "t" + turn);
                    // 12-06 loop: restarting here cost 2 fails in a row (one more = stop). If the boss is still on the right,
                    // just hit it again this turn instead of giving up.
                    if (Floor == 1 && killTurnPhase == Phase && Phase != 2 && sc.Boss >= 0 && sc.Boss != 2 && PhaseDigit(im) == Phase)   // 12-07 21:50: fired on a phase-change frame (digit 0, boss unseen) of a WON kill turn -> "gave up" a fight that had moved to P2, give-up failed, bot stuck
                    {
                        Log.W("kill turn did not clear phase -> RESTART needed");
                        return "RESTART";
                    }
                }
                prevSlots = sc.Slots;
                int unk = 0; foreach (Card h in sc.Hand) if (h.Lab == "UNK") unk++;
                if (unk > 2) { Log.W("  hand unclear (" + unk + " UNK), waiting"); SaveSnap(im, "unk"); Thread.Sleep(1500); continue; }
                Act a = Decide(sc);
                Log.W("  act: " + a + "   [" + sc.Slots + " slots]");
                if (a.Kind == "RESTART") return "RESTART";
                if (a.Kind == "WAIT")
                {
                    waitStreak++;
                    if (waitStreak >= 4 && sc.Slots > 0)
                    {
                        // dead hand (nothing to move, only AoE/ults left): spend the weakest AoE if the pillar we
                        // must keep can take it, otherwise restart the floor rather than stall into food poisoning
                        int keep = Floor == 3 ? (Phase == 2 ? 0 : 2) : -1;
                        int kh = keep >= 0 ? sc.PillarHp[keep] : 100;
                        Card best = null;
                        // only weak AoE: bleed, or a 1-star S2 (a 3-star Gawain S2 one-shot a full pillar)
                        foreach (Card h in sc.Hand)
                            if (Usable(h) && !h.Ult && ((h.Lab == "JOR_S2" && !(Floor == 3 && (sc.Boss == keep || moveUltTurn == turn))) || ((h.Lab == "GAW_S2" || h.Lab == "ODIN_S2") && h.Stars <= 1)) && (best == null || h.Stars < best.Stars)) best = h;
                        if (best != null && (keep < 0 || kh < 0 || kh >= 60 || sc.Boss == keep))
                        {
                            Log.W("  dead hand -> spend " + best + " (keep-pillar " + kh + "%)");
                            a = CardAct(best, -1, false, "dead hand");
                            waitStreak = 0;
                        }
                        else if (waitStreak >= 8) { Log.W("  dead hand, pillar too weak -> RESTART"); return "RESTART"; }
                        else { Thread.Sleep(1500); continue; }
                    }
                    else { Thread.Sleep(1500); continue; }
                }
                else waitStreak = 0;
                if (a.Kind == "CARD" && a.Target >= 0 && !a.TargetBoss && sc.PillarHp[a.Target] >= 0 && sc.PillarHp[a.Target] <= 3)
                {
                    Log.W("  pillar " + Scene.ZoneName(a.Target) + " bar empty -> treat as dead, re-read"); Thread.Sleep(1200); continue;
                }
                if (a.Target >= 0)
                {
                    // verify the blue reticle instead of trusting memory: the game drops selections, and tapping
                    // an already-selected target deselects it -> only tap when two reads agree it is not selected
                    bool ok = false;
                    for (int tr = 0; tr < 4 && !ok; tr++)
                    {
                        Img ic = Grab(); if (ic == null) break;
                        Scene q1 = See(ic);
                        if (q1.Sel == a.Target) { ok = true; break; }
                        Thread.Sleep(350);
                        Img ic2 = Grab(); if (ic2 == null) break;
                        Scene q2 = See(ic2);
                        if (q2.Sel == a.Target) { ok = true; break; }
                        int tx, ty;
                        if (a.TargetBoss)
                        {
                            if (tr == 0 && q2.Boss == a.Target && q2.BossX > 0) { tx = q2.BossX - 45; ty = q2.BossY - 20; }
                            else { tx = BossTapX[a.Target]; ty = tr % 2 == 0 ? 700 : BossTapY; }
                        }
                        else { tx = StumpTapX[a.Target] + (tr == 2 ? 20 : 0); ty = tr % 2 == 0 ? StumpTapY : 720; }
                        A.Tap(tx, ty);
                        Log.W("  select " + (a.TargetBoss ? "boss " : "pillar ") + Scene.ZoneName(a.Target) + " try " + (tr + 1) + " at " + tx + "," + ty + " (sel was " + Scene.ZoneName(q2.Sel) + ")");
                        Thread.Sleep(900);
                    }
                    if (!ok)
                    {
                        Img icf = Grab();
                        ok = icf != null && See(icf).Sel == a.Target;
                        if (!ok) { if (a.TargetBoss) bossSelFails++; Log.W("  could not confirm target " + Scene.ZoneName(a.Target) + " -> skip card" + (a.TargetBoss ? " (boss fails " + bossSelFails + ")" : "")); if (icf != null) SaveSnap(icf, "selfail"); Thread.Sleep(800); continue; }
                    }
                    if (a.TargetBoss) bossSelFails = 0;
                    curSel = a.TargetBoss ? "B" : "S" + a.Target;
                }
                if (a.Kind == "CARD" && sc.Hand[a.Slot] != null && !sc.Hand[a.Slot].Ult)
                {
                    // cards slide left after each play: re-read the slot right before tapping so a
                    // stale index never lands on an ult (or another card) that just moved in
                    Thread.Sleep(350);
                    Img ivf = Grab(); if (ivf == null) continue;
                    Card nowC = See(ivf).Hand[a.Slot];
                    if (nowC == null || nowC.Ult || nowC.Lab != sc.Hand[a.Slot].Lab)
                    {
                        Log.W("  slot " + a.Slot + " changed (" + sc.Hand[a.Slot] + " -> " + nowC + ") -> re-decide");
                        Thread.Sleep(700); continue;
                    }
                }
                if (a.Kind == "CARD") { A.Tap(HandX[a.Slot], HandY); Card uc = sc.Hand[a.Slot]; if (uc != null && uc.Lab != null && !uc.Ult) usedHeroes.Add(uc.Lab.Split('_')[0]); }
                else if (a.Kind == "MOVE") A.Swipe(HandX[a.Slot], HandY, HandX[a.To], HandY, 450);
                lastTouch = DateTime.Now;
                Thread.Sleep(1100);
                Img im2 = Grab();
                if (im2 == null) continue;
                Scene s2 = See(im2);
                if (s2.Slots >= sc.Slots && s2.Battle)
                {
                    int f; failTap.TryGetValue(a.Slot, out f); failTap[a.Slot] = f + 1;
                    Log.W("  (no slot consumed, fail " + (f + 1) + " on s" + a.Slot + ")");
                    // 2026-12-07 live F3P2: the Jor ult tap didn't register, moveUltTurn was already set -> never retried
                    // that turn (only card moves after). Re-arm it so the ult is tried again.
                    if (a.Kind == "CARD" && sc.Hand[a.Slot] != null && sc.Hand[a.Slot].Ult && moveUltTurn == turn) moveUltTurn = -1;
                }
                prevSlots = s2.Slots;
                for (int z = 0; z < 3; z++)
                    if (sc.Stump[z] && !s2.Stump[z]) { Log.W("  pillar " + Scene.ZoneName(z) + " gone after " + a); SaveSnap(im2, "pgone"); }
                if (a.Kind == "CARD" && a.Target >= 0 && !a.TargetBoss)
                {
                    // hit a pillar: let the hit/crumble animation finish so a dead pillar is not
                    // read as alive (further singles would auto-retarget onto the pillar we must keep)
                    Thread.Sleep(1600);
                    Img im3 = Grab();
                    // a false "down" here clears curSel, and re-tapping a still-selected pillar DEselects it
                    // (hits then land on the pillar we must keep) -> require two reads 1.2s apart
                    Scene s3x = im3 != null ? See(im3) : null;
                    if (s3x != null && (!s3x.Stump[a.Target] || (s3x.PillarHp[a.Target] >= 0 && s3x.PillarHp[a.Target] <= 3)))
                    {
                        Thread.Sleep(1200);
                        Img im4 = Grab();
                        Scene s4x = im4 != null ? See(im4) : null;
                        if (s4x != null && (!s4x.Stump[a.Target] || (s4x.PillarHp[a.Target] >= 0 && s4x.PillarHp[a.Target] <= 3))) { Log.W("  pillar " + Scene.ZoneName(a.Target) + " down"); curSel = ""; }
                        else Log.W("  pillar " + Scene.ZoneName(a.Target) + " flicker, still up");
                    }
                }
            }
            return "STOP";
        }

        static int HandReal(Scene s) { int n = 0; foreach (Card c in s.Hand) if (c.Real) n++; return n; }
        static int JorCards(Scene s) { int n = 0; foreach (Card c in s.Hand) if (c != null && !c.Ult && c.Lab != null && c.Lab.StartsWith("JOR")) n++; return n; }
        static int HandCount(Scene s) { int n = 0; foreach (Card c in s.Hand) if (c != null && c.Lab != "EMPTY") n++; return n; }

        static string Key(Scene s)
        {
            StringBuilder k = new StringBuilder();
            k.Append(s.Slots).Append('|').Append(s.Boss).Append('|');
            foreach (Card c in s.Hand) k.Append(c.ToString()).Append(',');
            return k.ToString();
        }

        static void GiveUp()
        {
            Log.W("giving up battle");
            A.Tap(1032, 62); Thread.Sleep(1800);
            Img a1 = Grab(); if (a1 != null) SaveSnap(a1, "pause");
            A.Tap(540, 1257); Thread.Sleep(1800);
            Img a2 = Grab(); if (a2 != null) SaveSnap(a2, "giveup");
            A.Tap(700, 1143); Thread.Sleep(3000);
        }

        static bool WaitList(int seconds)
        {
            DateTime t0 = DateTime.Now; int k = 0;
            while ((DateTime.Now - t0).TotalSeconds < seconds && !stopAuto)
            {
                Img im = Grab();
                if (im == null) { Thread.Sleep(1500); continue; }
                if (IsFloorList(im)) { Thread.Sleep(800); return true; }
                if (CloseInfoPopup(im, false)) { Thread.Sleep(1200); continue; }
                if (HandleTeamScreen(im)) { k++; continue; }
                string scr = ScreenName(im);
                k++;
                Scene sw = See(im); if (sw.Battle || (PhaseDigit(im) > 0 && HandReal(sw) >= 3)) { if (k % 10 == 0) Log.W("WaitList: still in battle?"); Thread.Sleep(1500); continue; }
                if (scr == "FAILED" || scr == "OKBTN") A.Tap(540, 1805);
                else if (scr == "DARK") A.Tap(540, 300);
                else if (k % 2 == 0) A.Tap(540, 1500);   // result / reward screens
                if (k % 5 == 0) SaveSnap(im, "nav");
                Thread.Sleep(1500);
            }
            return false;
        }

        static readonly int[] FloorY = { 0, 1366, 1053, 740 };

        public static int resumeFloor = 0, resumePhase = 1, resumeFails = 0;
        // 12-07: the server process vanished twice with no error (16:12, 22:24) -> checkpoint for tools/supervise.sh.
        // run.state = "<loops left incl. current> <floor> <phase> <fails>"; phase 0 = on the floor list, -1 = loop cleared, reset pending.
        // Written before each step, deleted whenever RunAuto returns (done / stop / 3 fails / error), so a file that
        // survives means the process was killed mid-run and the supervisor may resume it.
        static int stLoops = 0, stFails = 0;
        static string StatePath { get { return Path.Combine(Dir, "run.state"); } }
        static void SaveState(int floor, int phase)
        {
            if (stLoops <= 0 || stopAuto) return;   // only inside a "run" (not the standalone "fight" command)
            try { string t = StatePath + ".tmp"; File.WriteAllText(t, stLoops + " " + floor + " " + phase + " " + stFails + "\n"); if (File.Exists(StatePath)) File.Delete(StatePath); File.Move(t, StatePath); }
            catch (Exception ex) { Log.W("state save failed: " + ex.Message); }
        }
        public static void ClearState() { try { if (File.Exists(StatePath)) File.Delete(StatePath); } catch { } }
        public static string ReadState() { try { return File.Exists(StatePath) ? File.ReadAllText(StatePath).Trim() : null; } catch { return null; } }

        static void RunAuto(int loops)
        {
            try { RunAutoInner(loops); }
            finally { stLoops = 0; ClearState(); }
        }

        static void RunAutoInner(int loops)
        {
            Log.W("##### AUTO RUN loops=" + loops + " resume=" + resumeFloor + "/" + resumePhase + (resumeFails > 0 ? " fails=" + resumeFails : ""));
            for (int loop = 1; loop <= loops && !stopAuto; loop++)
            {
                Log.W("##### LOOP " + loop + "/" + loops);
                stLoops = loops - loop + 1; stFails = 0;
                int startFl = 1, firstFails = 0;
                bool inBattle = false;
                if (resumeFloor > 0)
                {
                    startFl = resumeFloor; inBattle = resumePhase > 0; firstFails = resumeFails; resumeFloor = 0; resumeFails = 0;
                    if (resumePhase < 0) { SaveState(1, -1); if (!DoReset()) { Log.W("reset failed -> stop"); return; } startFl = 1; inBattle = false; }
                    if (!inBattle) { SaveState(startFl, 0); if (!WaitList(60)) { Log.W("floor list not found -> stop"); return; } if (startFl == 1 && resumePhase >= 0) UsePotion(); }
                }
                else
                {
                    SaveState(1, 0);
                    if (!WaitList(60)) { Log.W("floor list not found -> stop"); return; }
                    UsePotion();
                }
                for (int fl = startFl; fl <= 3 && !stopAuto; fl++)
                {
                    int fails = fl == startFl ? firstFails : 0;
                    while (!stopAuto)
                    {
                        stFails = fails;
                        if (inBattle) { inBattle = false; startPhase = resumePhase; }
                        else
                        {
                            SaveState(fl, 0);
                            if (!WaitList(90)) { Log.W("floor list not found -> stop"); return; }
                            if (!EnterFloor(fl, FloorY[fl], delegate(Img frame) { return !IsFloorList(frame); })) return;
                        }
                        SaveState(fl, startPhase);
                        string r = Fight(fl);
                        Log.W("floor " + fl + " result " + r);
                        if (r == "END") break;
                        if (r == "STOP") return;
                        if (r == "NOSTART") { Log.W("could not enter battle -> stop"); return; }
                        if (r == "RESTART") GiveUp();
                        fails++; stFails = fails; SaveState(fl, 0);
                        // user 2026-12-10: 라타토스크는 운으로 지는 일이 많아 '3연패 정지' 규칙 삭제 -> 같은 층 계속 재도전.
                        // 행동력이 떨어지면 입장 실패(NOSTART)로 멈춘다.
                        Log.W("fails in a row on floor " + fl + ": " + fails + " (no stop rule)");
                    }
                }
                if (stopAuto) return;
                Log.W("loop " + loop + " cleared; reset needed");
                stFails = 0; SaveState(1, -1);
                if (!DoReset()) { Log.W("reset failed -> stop"); return; }
                stLoops = loops - loop; if (stLoops > 0) SaveState(1, 0);
            }
            Log.W("##### AUTO RUN done");
        }

        static bool DoReset()
        {
            if (!WaitList(90)) return false;
            Img im = Grab(); if (im != null) SaveSnap(im, "beforereset");
            A.Tap(540, 1840); Thread.Sleep(2000);
            im = Grab(); if (im == null) return false;
            SaveSnap(im, "resetdlg");
            if (IsTeamScreen(im))
            {
                // after a floor-3 clear the dungeon resets by itself: only the party needs registering
                Log.W("auto-reset detected: registering party");
                for (int i = 0; i < 6; i++)
                {
                    im = Grab(); if (im == null) break;
                    if (IsFloorList(im)) { Log.W("reset done (party registered)"); SaveSnap(im, "afterreset"); return true; }
                    if (HandleTeamScreen(im)) continue;
                    SaveSnap(im, "afterreset");
                    int[] g2 = GreenButton(im);
                    if (g2[0] >= 0) { Log.W("confirm at " + g2[0] + "," + g2[1]); A.Tap(g2[0], g2[1]); }
                    Thread.Sleep(2500);
                }
                return WaitList(60);
            }
            int[] gb = GreenButton(im);
            if (gb[0] < 0) { Log.W("reset dialog: no confirm button found"); return false; }
            Log.W("reset confirm at " + gb[0] + "," + gb[1]);
            A.Tap(gb[0], gb[1]); Thread.Sleep(3000);
            for (int i = 0; i < 5; i++)
            {
                im = Grab(); if (im == null) break;
                if (IsFloorList(im)) { Log.W("reset done"); return true; }
                SaveSnap(im, "afterreset");
                if (HandleTeamScreen(im)) continue;
                gb = GreenButton(im);
                if (gb[0] >= 0) { A.Tap(gb[0], gb[1]); Thread.Sleep(2500); } else Thread.Sleep(2000);
            }
            return WaitList(60);
        }

    }
}
