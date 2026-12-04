using System.Diagnostics;
using System.Drawing;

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
        bool won, potionUsed;
        readonly Stopwatch clock = Stopwatch.StartNew();
        long entryFirstSeen = -1, entryLastSeen = -1, lastEntryTap;
        int entryAttempts;
        const int EntrySettleMs = 2000, EntryRetryMs = 5000, MaxEntryAttempts = 3;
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

        public Point? Step(Scene scene)
        {
            return Step(scene, clock.ElapsedMilliseconds);
        }

        internal Point? Step(Scene scene, long now)
        {
            Screen screen = scene.Screen;
            if (screen != Screen.FloorEntry || scene.Floor != floor) entryFirstSeen = -1;
            if (stage == Stage.Enter && entryAttempts > 0 &&
                (screen == Screen.Battle || screen == Screen.ArInstall || screen == Screen.Info ||
                 screen == Screen.Victory || screen == Screen.Defeat))
                stage = Stage.Fight;
            if (stage == Stage.Enter && screen == Screen.FloorEntry && scene.Floor == floor && Finished == null)
            {
                if (entryFirstSeen < 0 || now - entryLastSeen > EntryRetryMs) entryFirstSeen = now;
                entryLastSeen = now;
                if (now - entryFirstSeen < EntrySettleMs || (entryAttempts > 0 && now - lastEntryTap < EntryRetryMs))
                    return null;
                if (entryAttempts >= MaxEntryAttempts)
                {
                    Finished = "entry still visible after three start taps";
                    return null;
                }
                entryAttempts++;
                lastEntryTap = now;
                lastTap = screen;
                Log.W("floor " + floor + " start tap " + entryAttempts + "/" + MaxEntryAttempts);
                return Layout.Enter;
            }
            if (Finished != null || screen == Screen.Unknown) return null;
            // claude 2026-12-04 실전: 초기화 버튼·확인 탭을 게임이 가끔 무시해 같은 화면에서 영원히 대기 →
            // 같은 화면이 5초 넘게 그대로면 최대 3번까지 다시 누른다(재화가 드는 버튼이 아님).
            if (lastTap == screen && now - lastNavTap > 5000 && navRetries < 3 &&
                ((stage == Stage.Enter && screen == Screen.FloorList && scene.Floor == floor && entryAttempts == 0) ||   // 층 패널 탭 무시(실전 12-04 14:05)
                 (stage == Stage.ConfirmReset && screen == Screen.FloorList && scene.ResetAvailable) ||
                 (stage == Stage.AfterReset && screen == Screen.ResetConfirmation && scene.PanelButton.HasValue)))
            {
                navRetries++; lastNavTap = now;
                Log.W("retap " + screen + " (" + navRetries + "/3)");
                if (stage == Stage.Enter) return Layout.Floors[floor - 1];
                return screen == Screen.FloorList ? Layout.Reset : scene.PanelButton.Value;
            }
            if ((screen == Screen.ResetConfirmation || screen == Screen.OwnedFreePotion ||
                screen == Screen.FloorEntryNeedsPotion || screen == Screen.StaminaFull) && !scene.PanelButton.HasValue)
                return null;
            if (screen == lastTap) return null; // wait for navigation to take effect
            lastTap = Screen.Unknown;
            Point target;
            if (stage == Stage.Fight && screen == Screen.Battle && scene.Floor == floor)
                return strategy.Decide(scene);
            if (stage == Stage.Fight && screen == Screen.Info) target = Layout.CloseInfo;
            else if (stage == Stage.Select && screen == Screen.FloorList && scene.Floor == floor)
            {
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
                won = screen == Screen.Victory;
                losses = won ? 0 : losses + 1;
                Log.W("floor " + floor + " " + screen + ", consecutive losses=" + losses);
                if (losses == 3) { Finished = "same floor lost three times"; return null; }
                stage = Stage.Return;
                target = Layout.Result;
            }
            else if (stage == Stage.Return && (screen == Screen.FloorList || screen == Screen.AllFloorsCleared))
            {
                if (won && floor == maxFloor)
                {
                    // A list already offering floor 1 positively confirms automatic reset.
                    if (screen == Screen.FloorList && scene.Floor == 1 && !scene.ResetAvailable) return ResetDone(scene);
                    if (screen == Screen.AllFloorsCleared ? floor != 3 : scene.Floor != floor + 1)
                        return null;
                    if (!scene.ResetAvailable) return null;
                    stage = Stage.ConfirmReset;
                    target = Layout.Reset;
                }
                else
                {
                    if (won) floor++;
                    stage = Stage.Select;
                    return Step(scene);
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
            else if ((stage == Stage.AfterReset || stage == Stage.ConfirmReset) &&
                     screen == Screen.FloorList && scene.Floor == 1 && !scene.ResetAvailable)
                return ResetDone(scene);
            else return null;
            if (lastTap != screen) navRetries = 0;
            lastTap = screen; lastNavTap = now;
            return target;
        }

        Point? ResetDone(Scene scene)
        {
            cleared++;
            Log.W("reset complete, runs " + cleared + "/" + loops);
            if (cleared == loops) { Finished = "complete"; return null; }
            floor = 1;
            stage = Stage.Select;
            return Step(scene);
        }
    }
}
