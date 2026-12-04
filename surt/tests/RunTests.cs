using System;
using System.Drawing;
using System.IO;

namespace RatBot
{
    // Build with -main:RatBot.RunTests alongside the normal sources. No device I/O.
    class RunTests : ISurtStrategy
    {
        int decisions;
        public Point? Decide(Scene scene) { decisions++; return new Point(10, 10); }

        static void Check(bool ok, string reason)
        {
            if (!ok) throw new Exception(reason);
        }

        static void Observe(SurtRun run, Screen screen, int floor, bool expectAction)
        {
            var scene = new Scene { Screen = screen, Floor = floor, ResetAvailable = floor > 1, PanelButton = new Point(540, 900) };
            if (screen == Screen.FloorEntry)
                Check(run.Step(scene, 0) == null, "wait for entry transition");
            Point? tap = run.Step(scene, 2000);
            Check(tap.HasValue == expectAction, "unexpected action on " + screen + " floor " + floor);
        }

        static void Main()
        {
            RunTests strategy = new RunTests();
            SurtRun run = new SurtRun(2, 2, strategy);
            Observe(run, Screen.FloorList, 1, true);
            for (int cycle = 0; cycle < 2; cycle++)
            {
                for (int floor = 1; floor <= 2; floor++)
                {
                    Observe(run, Screen.FloorEntryNeedsPotion, floor, true);
                    Observe(run, Screen.Unknown, floor, false);
                    Observe(run, Screen.OwnedFreePotion, floor, true);
                    Observe(run, Screen.OwnedFreePotion, floor, false);
                    Observe(run, Screen.StaminaFull, floor, true);
                    Observe(run, Screen.FloorEntry, floor, true);
                    Observe(run, Screen.Battle, floor, true);
                    Observe(run, Screen.Victory, floor, true);
                    Observe(run, Screen.Reward, floor, false);
                    Observe(run, Screen.FloorList, floor + 1, true);
                }
                Observe(run, Screen.ResetConfirmation, 0, true);
                Observe(run, Screen.PartyRegistration, 0, true);
                Observe(run, Screen.FloorList, 1, cycle == 0);
            }
            Check(run.Finished == "complete" && strategy.decisions == 4, "reset or battle count");
            run = new SurtRun(20, 1, strategy);
            for (int loss = 1; loss <= 3; loss++)
            {
                Observe(run, Screen.FloorList, 1, true);
                Observe(run, Screen.FloorEntry, 1, true);
                Observe(run, Screen.Defeat, 1, loss < 3);
            }
            Check(run.Finished == "same floor lost three times", "loss limit");

            var list = new Scene { Screen = Screen.FloorList, Floor = 1 };
            run = new SurtRun(2, 1, strategy, true);
            Check(run.Step(list, 0) == null, "one list frame is inconclusive");
            run.Step(new Scene(), 1000);
            Check(run.Step(list, 2000) == null, "unknown interrupts list confirmation");
            Check(run.Step(list, 4000) == Layout.Floors[0], "missed result on the same floor");
            run = SurtRun.Restore(run.Checkpoint(), strategy);
            for (int loss = 2; loss <= 3; loss++)
            {
                Observe(run, Screen.FloorEntry, 1, true);
                Observe(run, Screen.Defeat, 1, loss < 3);
                if (loss < 3)
                {
                    run = SurtRun.Restore(run.Checkpoint(), strategy);
                    Check(run.Step(new Scene { Screen = Screen.Defeat }, 6000) == Layout.Result, "recovered result tap");
                    Observe(run, Screen.FloorList, 1, true);
                }
            }
            Check(run.Finished == "same floor lost three times", "loss limit survives restart");

            run = new SurtRun(1, 1, strategy, true);
            var next = new Scene { Screen = Screen.FloorList, Floor = 2, ResetAvailable = true };
            Check(run.Step(next, 0) == null && run.Step(next, 2000) == Layout.Reset, "confirmed advance after missed result");
            run = SurtRun.Restore(run.Checkpoint(), strategy);
            Check(run.Step(new Scene { Screen = Screen.ResetConfirmation }, 3000) == null, "no unverified modal after restart");
            Observe(run, Screen.ResetConfirmation, 0, true);
            run = SurtRun.Restore(run.Checkpoint(), strategy);
            Check(run.Step(list, 4000) == null && run.Finished == "complete", "resume reset without repeating run");

            var watch = new RunWatch();
            watch.Observe("Fight", null, 0);
            watch.Observe("Fight", new Scene(), 91000);
            Check(watch.NeedNotice(91000) && !watch.Expired(91000), "long animation remains recoverable");
            var turn = new Scene { Screen = Screen.Battle, Phase = 1 };
            watch.Observe("Fight", turn, 200000);
            watch.Observe("Fight", turn, 499999);
            Check(!watch.Expired(499999) && watch.Expired(500000), "identical turns do not renew timeout");
            watch.Observe("Fight", new Scene { Screen = Screen.Battle, Phase = 2 }, RunWatch.StageLimitMs);
            Check(watch.Expired(RunWatch.StageLimitMs), "absolute limit even with fluctuating reads");

            string path = Path.GetTempFileName();
            try
            {
                Program.SaveState(path, "first");
                Program.SaveState(path, "second");
                Check(File.ReadAllText(path) == "second", "atomic checkpoint replacement");
            }
            finally { File.Delete(path); File.Delete(path + ".tmp"); }

            const string ar = "ActivityRecord{abc u0 com.netmarble.nanakr/com.google.ar.core.InstallActivity t5}";
            Check(Adb.ArInstallIsResumed("  topResumedActivity=" + ar), "AR foreground");
            Check(Adb.ArInstallIsResumed("mResumedActivity: " + ar), "legacy foreground");
            Check(!Adb.ArInstallIsResumed("Hist #0: " + ar), "background AR");
            Check(!Adb.ArInstallIsResumed("mResumedActivity: " + ar + "\ntopResumedActivity=game"), "top activity precedence");
            Console.WriteLine("Offline run and AR checks passed");
        }
    }
}
