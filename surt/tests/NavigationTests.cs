using System;
using System.Drawing;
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
            Check(run.Step(read("floorlist_f1_ready.png")) == Layout.Floors[0], "F1 select");
            Check(run.Step(read("floor_entry_f1.png")) == Layout.Enter, "F1 enter");
            Check(run.Step(read("w_0035_163638.png")) == null, "no tap on AR");
            Check(run.Step(read("w_0224_164331.png")) == null, "wait for chests");
            Check(run.Step(read("w_0225_164409.png")) == Layout.Result, "victory button");
            Check(run.Step(read("w_0225_164409.png")) == null, "duplicate victory");
            Scene reset = read("w_0228_164451.png");
            Check(reset.ResetAvailable && run.Step(reset) == Layout.Reset, "verified reset button");
            Check(!read("w_0229_164519.png").ResetAvailable, "party button");
            Check(run.Step(new Scene { Screen = Screen.ResetConfirmation }) == null, "unverified confirmation");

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
            Check(run.Step(read("w_0837_210356.png")) == Layout.Floors[0], "retry floor one");
            Console.WriteLine("NavigationTests passed");
        }
    }
}
