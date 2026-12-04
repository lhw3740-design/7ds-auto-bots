using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;

namespace RatBot
{
    // One observation at a time so entry, free recovery and reset confirmations
    // cannot be accidentally reused on a different dialog.
    class SurtRun
    {
        enum Stage { Select, Enter, Fight, Return, ConfirmReset, AfterReset }
        Stage stage = Stage.Select;
        readonly int loops, maxFloor;
        readonly ISurtStrategy strategy;
        int floor = 1, cleared, losses;
        bool won, potionUsed, potionTried;
        long potionOpenAt;
        readonly Stopwatch clock = Stopwatch.StartNew();
        long entryFirstSeen = -1, entryLastSeen = -1, lastEntryTap;
        int entryAttempts;
        const int EntrySettleMs = 2000, EntryRetryMs = 5000, SlowRetryMs = 30000;
        int observedListFloor = -1;
        long listSince, lastListSeen;
        public int ExpectedFloor { get { return floor; } }
        Screen lastTap = Screen.Unknown;
        long lastNavTap; int navRetries;
        public string StageName { get { return stage.ToString(); } }
        public string Finished { get; private set; }

        // resume: 봇을 전투 도중에 다시 켰을 때 바로 Fight 단계(1층)부터 이어서 싸운다
        public SurtRun(int loops, int maxFloor, ISurtStrategy strategy, bool resume) : this(loops, maxFloor, strategy)
        {
            if (resume) stage = Stage.Fight;
        }

        public SurtRun(int loops, int maxFloor, ISurtStrategy strategy)
        {
            this.loops = loops;
            this.maxFloor = maxFloor;
            this.strategy = strategy;
        }

        // Persist logical state before sending the gesture. Relative timers
        // restart on a new process, so an ambiguous delivery gets a fresh delay.
        public string Checkpoint()
        {
            return string.Join(" ", "v1", loops, maxFloor, stage, floor, cleared, losses,
                won, potionUsed, entryAttempts, lastTap);
        }

        public static SurtRun Restore(string value, ISurtStrategy strategy)
        {
            string[] p = value.Trim().Split(' ');
            if (p.Length != 11 || p[0] != "v1") throw new InvalidDataException("unknown run checkpoint");
            var run = new SurtRun(int.Parse(p[1]), int.Parse(p[2]), strategy);
            run.stage = (Stage)Enum.Parse(typeof(Stage), p[3]);
            run.floor = int.Parse(p[4]);
            run.cleared = int.Parse(p[5]);
            run.losses = int.Parse(p[6]);
            run.won = bool.Parse(p[7]);
            run.potionUsed = bool.Parse(p[8]);
            run.entryAttempts = int.Parse(p[9]);
            run.lastTap = (Screen)Enum.Parse(typeof(Screen), p[10]);
            if (run.loops < 1 || run.maxFloor < 1 || run.maxFloor > 3 || run.floor < 1 ||
                run.floor > run.maxFloor || run.cleared < 0 || run.cleared >= run.loops ||
                run.losses < 0 || run.losses >= 3 || run.entryAttempts < 0 ||
                !Enum.IsDefined(typeof(Stage), run.stage) || !Enum.IsDefined(typeof(Screen), run.lastTap))
                throw new InvalidDataException("invalid run checkpoint");
            return run;
        }

        public Point? Step(Scene scene)
        {
            return Step(scene, clock.ElapsedMilliseconds);
        }

        bool ClearedList(Scene scene)
        {
            return scene.ResetAvailable && (floor == 3 ? scene.Screen == Screen.AllFloorsCleared :
                scene.Screen == Screen.FloorList && scene.Floor == floor + 1);
        }

        internal Point? Step(Scene scene, long now)
        {
            if (Finished != null) return null;
            Screen screen = scene.Screen;
            // A result can disappear between two captures. Reconcile only from a
            // stable selectable floor, never from a modal or a loading frame.
            if (stage == Stage.Fight && (screen == Screen.FloorList || screen == Screen.AllFloorsCleared))
            {
                bool advanced = ClearedList(scene);
                bool same = screen == Screen.FloorList && scene.Floor == floor && !scene.ResetAvailable;
                int observed = advanced ? floor + 1 : same ? floor : -1;
                if (observed < 0 || observed != observedListFloor || now - lastListSeen > EntryRetryMs)
                    listSince = now;
                observedListFloor = observed;
                lastListSeen = now;
                if (observed < 0 || now - listSince < EntrySettleMs) return null;
                Log.W("missed result, stable floor list: " + observed + (advanced ? ", clear verified" : ", count as one failed attempt"));
                RecordResult(advanced);
                lastTap = Screen.Unknown;
                if (Finished != null) return null;
            }
            observedListFloor = -1;
            if (screen != Screen.FloorEntry || scene.Floor != floor) entryFirstSeen = -1;
            if (stage == Stage.Enter && entryAttempts > 0 &&
                (screen == Screen.Battle || screen == Screen.ArInstall || screen == Screen.Info ||
                 screen == Screen.Victory || screen == Screen.Defeat))
                stage = Stage.Fight;
            if (stage == Stage.Enter && screen == Screen.FloorEntry && scene.Floor == floor)
            {
                if (entryFirstSeen < 0 || now - entryLastSeen > EntryRetryMs) entryFirstSeen = now;
                entryLastSeen = now;
                int delay = entryAttempts < 3 ? EntryRetryMs : SlowRetryMs;
                if (now - entryFirstSeen < EntrySettleMs || (entryAttempts > 0 && now - lastEntryTap < delay))
                    return null;
                entryAttempts++;
                lastEntryTap = now;
                lastTap = screen;
                Log.W("floor " + floor + " start tap " + entryAttempts);
                return Layout.Enter;
            }
            if (screen == Screen.Unknown) return null;
            // Retry only the control still approved for the current stage. In
            // particular, accepting a result twice must never count it twice.
            bool firstFloorReady = screen == Screen.FloorList && scene.Floor == 1 && !scene.ResetAvailable;
            if (firstFloorReady && (stage == Stage.ConfirmReset || stage == Stage.AfterReset))
                return ResetDone(scene, now);
            if (lastTap == screen)
            {
                if (now - lastNavTap < (navRetries < 3 ? EntryRetryMs : SlowRetryMs)) return null;
                Point retry;
                if (stage == Stage.Enter && screen == Screen.FloorList && scene.Floor == floor && entryAttempts == 0)
                    retry = Layout.Floors[floor - 1];
                else if (stage == Stage.ConfirmReset && ClearedList(scene))
                    retry = Layout.Reset;
                else if (stage == Stage.AfterReset && screen == Screen.ResetConfirmation && scene.PanelButton.HasValue)
                    retry = scene.PanelButton.Value;
                else if (stage == Stage.Return && screen == (won ? Screen.Victory : Screen.Defeat))
                    retry = Layout.Result;
                else if (stage == Stage.AfterReset && screen == Screen.PartyRegistration)
                    retry = Layout.Register;
                else if (stage == Stage.Fight && screen == Screen.Info)
                    retry = Layout.CloseInfo;
                else if ((stage == Stage.Enter || stage == Stage.Fight) && scene.PanelButton.HasValue &&
                    (screen == Screen.StaminaFull && potionUsed || screen == Screen.FloorEntryNeedsPotion &&
                    !potionUsed && (scene.Floor == 0 || scene.Floor == floor)))
                    retry = scene.PanelButton.Value;
                else return null;
                navRetries++;
                lastNavTap = now;
                Log.W("retap " + screen + " (" + navRetries + ")");
                return retry;
            }
            if ((screen == Screen.ResetConfirmation || screen == Screen.OwnedFreePotion ||
                screen == Screen.FloorEntryNeedsPotion || screen == Screen.StaminaFull) && !scene.PanelButton.HasValue)
                return null;
            Point target;
            if (stage == Stage.Fight && screen == Screen.Battle && scene.Floor == floor)
            {
                lastTap = Screen.Unknown;
                return strategy.Decide(scene);
            }
            if (stage == Stage.Fight && screen == Screen.Info) target = Layout.CloseInfo;
            // claude 2026-12-04: 회차 시작(1층 선택 전)에 행동력이 최대치 미만이면 상단 + (403,95)로 물약 창을 열어 1개(+120) 사용.
            // 한 번 고를 때 한 번만 연다(potionTried). 물약 창에서 "사용"은 아래 OwnedFreePotion 분기가 누른다.
            else if (stage == Stage.Select && screen == Screen.FloorList && scene.Floor == floor && scene.StaminaBelowMax && !potionTried)
            {
                potionTried = true; potionUsed = false; potionOpenAt = now;
                Log.W("stamina below max -> open potion window");
                return new Point(403, 95);   // lastTap을 남기지 않음: 창이 안 열려도 5초 뒤 층 선택으로 넘어간다
            }
            else if (stage == Stage.Select && screen == Screen.FloorList && potionTried && !potionUsed && now - potionOpenAt < 5000)
                return null;   // 물약 창이 뜨기를 잠깐 기다림
            else if (stage == Stage.Select && screen == Screen.OwnedFreePotion && potionTried && !potionUsed)
            {
                potionUsed = true;
                Log.W("use 1 free stamina potion (+120)");
                target = scene.PanelButton.Value;
            }
            else if (stage == Stage.Select && screen == Screen.FloorList && scene.Floor == floor)
            {
                potionTried = false;
                potionUsed = false;
                entryFirstSeen = -1;
                entryAttempts = 0;
                stage = Stage.Enter;
                target = Layout.Floors[floor - 1];
            }
            else if ((stage == Stage.Enter || stage == Stage.Fight) && screen == Screen.FloorEntryNeedsPotion &&
                     (scene.Floor == 0 || scene.Floor == floor) && !potionUsed)
                target = scene.PanelButton.Value;
            else if ((stage == Stage.Enter || stage == Stage.Fight) && screen == Screen.OwnedFreePotion && !potionUsed)
            {
                potionUsed = true;
                target = scene.PanelButton.Value;
            }
            else if ((stage == Stage.Enter || stage == Stage.Fight) && screen == Screen.StaminaFull && potionUsed)
                target = scene.PanelButton.Value;
            else if (stage == Stage.Fight && (screen == Screen.Victory || screen == Screen.Defeat))
            {
                RecordResult(screen == Screen.Victory);
                if (Finished != null) return null;
                target = Layout.Result;
            }
            else if (stage == Stage.Return && (screen == Screen.FloorList || screen == Screen.AllFloorsCleared))
            {
                if (won && floor == maxFloor)
                {
                    // A list already offering floor 1 positively confirms automatic reset.
                    if (firstFloorReady) return ResetDone(scene, now);
                    if (!ClearedList(scene)) return null;
                    stage = Stage.ConfirmReset;
                    target = Layout.Reset;
                }
                else
                {
                    if (won) floor++;
                    stage = Stage.Select;
                    lastTap = Screen.Unknown;
                    return Step(scene, now);
                }
            }
            else if (stage == Stage.ConfirmReset && screen == Screen.ResetConfirmation)
            {
                stage = Stage.AfterReset;
                target = scene.PanelButton.Value;
            }
            else if ((stage == Stage.AfterReset || stage == Stage.ConfirmReset || stage == Stage.Return && won && floor == maxFloor)
                     && screen == Screen.PartyRegistration)
            {
                stage = Stage.AfterReset;
                target = Layout.Register;
            }
            else return null;
            if (lastTap != screen) navRetries = 0;
            lastTap = screen; lastNavTap = now;
            return target;
        }

        void RecordResult(bool victory)
        {
            won = victory;
            losses = won ? 0 : losses + 1;
            Log.W("floor " + floor + " " + (won ? Screen.Victory : Screen.Defeat) + ", consecutive losses=" + losses);
            if (losses == 3) Finished = "same floor lost three times";
            stage = Stage.Return;
        }

        Point? ResetDone(Scene scene, long now)
        {
            cleared++;
            Log.W("reset complete, runs " + cleared + "/" + loops);
            if (cleared == loops) { Finished = "complete"; return null; }
            floor = 1;
            stage = Stage.Select;
            lastTap = Screen.Unknown;
            return Step(scene, now);
        }
    }
}
