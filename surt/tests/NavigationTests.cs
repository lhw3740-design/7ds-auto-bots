using System;
using System.Drawing;
using System.Collections.Generic;
using System.IO;

namespace RatBot
{
    class NavigationTests
    {
        static void Check(bool ok, string msg)
        {
            if (!ok) throw new Exception(msg);
        }

        static void Main(string[] args)
        {
            string frames = args[0];
            var vision = new LoopVision();
            Func<string, Scene> read = name => vision.Read(Img.Load(Path.Combine(frames, name)));
            var run = new SurtRun(1, 1, new SurtStrategy());
            // floorlist_f1_ready는 행동력 212/239(최대 미만) → 먼저 물약 창을 연다(claude 2026-12-04)
            Check(run.Step(read("floorlist_f1_ready.png")) == new Point(403, 95), "F1 open potion");
            Check(run.Step(read("stamina_plus_window.png")) == new Point(540, 1447), "F1 use potion");
            Check(run.Step(read("floorlist_f1_ready.png")) == Layout.Floors[0], "F1 select");
            Scene entry = read("w_2881_005124.png");
            Check(run.Step(entry, 0) == null, "wait for entry slide");
            Check(run.Step(read("loop_20261204_005254_272_timeout.png"), 2000) == Layout.Enter, "F1 start");
            Check(run.Step(entry, 6000) == null, "allow loading time");
            Check(run.Step(entry, 7000) == Layout.Enter, "retry missed start");
            Check(run.Step(read("w_0035_163638.png")) == null, "no tap on AR");
            Check(run.Step(entry, 15000) == null, "no retry after AR");
            Check(run.Step(read("w_0224_164331.png")) == null, "wait for chests");
            Check(run.Step(read("w_0225_164409.png")) == Layout.Result, "victory button");
            Check(run.Step(read("w_0225_164409.png")) == null, "duplicate victory");
            Scene reset = read("w_0228_164451.png");
            Check(reset.ResetAvailable, "reset without F2 arrow");
            Scene afterClear = read("floorlist_after_clear_f2arrow.png");
            Check(afterClear.ResetAvailable && afterClear.Floor == 2 && run.Step(afterClear) == Layout.Reset, "F2 arrow reset");
            Check(read("loop_20261204_004951_358_timeout.png").ResetAvailable, "real reset timeout");
            Check(!read("w_0229_164519.png").ResetAvailable, "party button");
            Check(run.Step(new Scene { Screen = Screen.ResetConfirmation }) == null, "unverified confirmation");

            Check(run.Step(read("giveup_confirm.png")) == null, "ignore give-up dialog");
            Check(run.Step(read("reset_confirm.png")) == new Point(715, 1100), "reset confirmation");
            Check(run.Step(read("reset_confirm.png")) == null, "single confirmation");
            run.Step(read("floorlist_after_reset.png"));
            Check(run.Finished == "complete", "verified F1 after reset");

            run = new SurtRun(1, 1, new SurtStrategy());
            run.Step(read("floorlist_after_reset.png"));     // 행동력 최대 미만 → 물약 창 열기
            run.Step(read("stamina_plus_window.png"));       // 물약 사용
            Check(run.Step(read("floorlist_after_reset.png")) == Layout.Floors[0], "select after potion");
            Check(run.Step(entry, 0) == null, "first entry frame");
            run.Step(new Scene { Screen = Screen.Unknown }, 1000);
            Check(run.Step(entry, 2000) == null, "interrupted transition");
            Check(run.Step(entry, 4000) == Layout.Enter, "settled entry");
            Check(run.Step(entry, 9000) == Layout.Enter, "retry once");
            Check(run.Step(entry, 14000) == Layout.Enter, "retry twice");
            Check(run.Step(entry, 19000) == null && run.Finished == null, "back off after three start taps");

            Check(run.Step(entry, 44000) == null, "recheck entry after capture gap");
            Check(run.Step(entry, 46000) == Layout.Enter, "slow retry on verified entry");
            Check(run.Step(read("w_0035_163638.png"), 47000) == null, "entry accepted after recovery");

            // Synthetic static panel: changing one RGB channel (including a price or stock digit)
            // invalidates the entire reviewed region. Actual paid/free examples remain uncalibrated.
            Img img = new Img(1080, 1920, new byte[1080 * 1920 * 4]);
            var rect = new Rectangle(150, 600, 780, 820);
            string row = "OwnedFreePotion 150 600 780 820 540 1250 " + LoopPanels.Digest(img, rect);
            var panels = new LoopPanels(new[] { row });
            Scene modal = new Scene();
            panels.Read(img, modal);
            Check(modal.Screen == Screen.OwnedFreePotion && modal.PanelButton == new Point(540, 1250), "reviewed region");
            img.D[(800 * img.W + 320) * 4] = 1;
            modal = new Scene();
            panels.Read(img, modal);
            Check(modal.Screen == Screen.Unknown && !modal.PanelButton.HasValue, "changed panel");

            run = new SurtRun(1, 1, new SurtStrategy(), true);
            Check(run.Step(read("w_0832_210100.png")) == null, "unready defeat");
            Check(run.Step(read("stuck_2102.png")) == Layout.Result, "defeat confirm");
            Check(run.Step(read("w_0834_210349.png")) == null, "duplicate defeat");
            Check(run.Step(read("loop_20261204_010502_932_timeout.png"), 9000) == Layout.Result, "retap ignored defeat confirmation");
            Check(run.Step(read("w_0837_210356.png")) == Layout.Floors[0], "retry floor one");
            // Run the real polling loop against frames and a monotonic fake
            // clock. An ambiguous delivery must be checked against a fresh frame.
            string tmp = Path.Combine(Path.GetTempPath(), Guid.NewGuid().ToString());
            Directory.CreateDirectory(tmp);
            Program.Dir = tmp;
            try
            {
                var battle = new Program.BattleInput();
                run = new SurtRun(1, 1, battle, true);
                var io = new Program.RunIO();
                var rewards = new List<string>();
                io.RecordRewards = (frame, floor, outcome, attempt) => rewards.Add(outcome);
                long now = 0;
                int poll = 0, resultTaps = 0;
                var controls = new List<Point>();
                io.Now = () => now;
                io.Wait = ms => now += ms;
                io.DismissAr = () => false;
                io.WritePng = delegate {
                    throw new TypeInitializationException("System.Drawing.GDIPlus", new DllNotFoundException("libgdiplus.dylib"));
                };
                Img fading = Img.Load(Path.Combine(frames, "w_0832_210100.png"));
                Img victory = Img.Load(Path.Combine(frames, "w_0225_164409.png"));
                Img list = Img.Load(Path.Combine(frames, "floorlist_after_clear_f2arrow.png"));
                Img modalFrame = Img.Load(Path.Combine(frames, "reset_confirm.png"));
                Img done = Img.Load(Path.Combine(frames, "floorlist_after_reset.png"));
                io.Capture = delegate {
                    if (++poll == 1) throw new IOException("capture interrupted");
                    if (poll == 2) return null;
                    if (poll == 3) { now += 95000; return fading; }
                    if (resultTaps < 2) return victory;
                    if (controls.Count == 2) return list;
                    return controls.Count == 3 ? modalFrame : done;
                };
                io.Send = delegate(Point point, SurtAct gesture) {
                    controls.Add(point);
                    if (point == Layout.Result && ++resultTaps == 1) throw new IOException("delivery uncertain");
                };
                Program.Run(run, battle, true, io);
                Check(run.Finished == "complete" && controls.Count == 4 && controls[0] == Layout.Result &&
                    controls[1] == Layout.Result && controls[2] == Layout.Reset && controls[3] == new Point(715,1100),
                    "recover transient failures, then complete exactly once");
                Check(rewards.Count == 1 && rewards[0] == "win", "capture rewards once before result retries");

                string[] captures = Directory.GetFiles(Path.Combine(tmp, "frames"), "*_waiting.bmp");
                Check(captures.Length == 1, "diagnostic survives missing PNG encoder");
                Img saved = Img.Load(captures[0]);
                Check(saved.W == fading.W && saved.H == fading.H, "diagnostic frame dimensions");
                for (int i = 0; i < saved.D.Length; i += 4)
                    if (saved.D[i] != fading.D[i] || saved.D[i + 1] != fading.D[i + 1] || saved.D[i + 2] != fading.D[i + 2])
                        throw new Exception("diagnostic pixel mismatch at " + i);

                run = new SurtRun(1, 1, battle, true);
                now = 0;
                controls.Clear();
                io.Capture = () => null;
                Program.Run(run, battle, true, io);
                Check(now >= RunWatch.IdleLimitMs && controls.Count == 0, "persistent capture failure stops without input");
            }
            finally { Directory.Delete(tmp, true); }
            Console.WriteLine("NavigationTests passed");
        }
    }
}
