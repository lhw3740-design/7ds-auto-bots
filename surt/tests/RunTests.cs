using System;
using System.Drawing;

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

            const string ar = "ActivityRecord{abc u0 com.netmarble.nanakr/com.google.ar.core.InstallActivity t5}";
            Check(Adb.ArInstallIsResumed("  topResumedActivity=" + ar), "AR foreground");
            Check(Adb.ArInstallIsResumed("mResumedActivity: " + ar), "legacy foreground");
            Check(!Adb.ArInstallIsResumed("Hist #0: " + ar), "background AR");
            Check(!Adb.ArInstallIsResumed("mResumedActivity: " + ar + "\ntopResumedActivity=game"), "top activity precedence");
            Console.WriteLine("Offline run and AR checks passed");
        }
    }
}
