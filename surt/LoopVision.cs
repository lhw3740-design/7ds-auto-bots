using System;

namespace RatBot
{
    // The fight reader owns the hand, phase and persistent floor context.
    // Navigation validates the final result button and recognises non-interactive overlays.
    class LoopVision
    {
        readonly SurtVision battle = new SurtVision();

        readonly LoopPanels panels = LoopPanels.Load();

        // w_0228: round reset icon and 초기화 glyphs, reduced to a 34 x 9 luminance grid.
        static readonly double[] resetTemplate = Array.ConvertAll(Convert.FromBase64String(
            "LUdnamtqamVBPUtKSUlGQkRCRENBQUNDQkNBRUY7LzVIUmFPMTEzMjAzWWJETk9PT09P" +
            "T09PT09PT09PT09QVWFeQEowLThCQUI5MCw2UiozNDQ0NDQ0NDQ0NDQ0NDQ0NDMwL1NJ" +
            "KT8yHh8eMUIsJzg4LjEyOjoyMTEyMjI5MzE3OzI6MC4oPTIvKEA8PyosNyUdTyMtSV9f" +
            "Ry0vUV5NWjY1XGVHYC0pJx8+Gz4kJDM+GkEsH2gbJTxvbjslJCRcNV0wKl5ZR2k/JCMg" +
            "PR49KSUtOhpAKFh6HC1YTUxYLClYVyZkMyteckVwNSYkSC47Hjk8PDlDMihNTCJIY3Fw" +
            "Y0cvRSkobDdAXFxUeS0oJzInND4tJUErKyklPCsoKioqKioqKioqKj4vKioqKkEsKSVF"), n => (double)n);

        static bool ResetButtonVisible(Img frame)
        {
            double[] patch = Program.Resample(frame, 448, 1811, 170, 54, 34, 9, true);
            // NCC: both clear lists > .99, party < .04. A modal can leave the same
            // shape behind it, dimmed to mean 17 instead of the normal 60–62.
            return Program.Mean(patch) > 42 && Program.Ncc(patch, resetTemplate) > .90;
        }

        public void AssumeFloor(int floor) { battle.AssumeFloor(floor); }

        public Scene Read(Img frame)
        {
            Scene scene = battle.Read(frame);
            if (frame == null || frame.W != Layout.Width || frame.H != Layout.Height || scene.PowerSave)
                return scene;

            panels.Read(frame, scene);
            if (scene.Screen == Screen.FloorList || scene.Screen == Screen.AllFloorsCleared)
                scene.ResetAvailable = ResetButtonVisible(frame);
            if (scene.Screen == Screen.Defeat)
            {
                // Pink "전투 패배 시 행동력(이)가 소비되지 않습니다" above the green button.
                int notice = Program.CountPix(frame, 240, 1670, 840, 1730,
                    (r, g, b) => r > 195 && r > g + 25 && g > 80 && g > b - 10);
                if (notice < 1200 || !ResultButtonReady(frame))
                {
                    scene.Screen = Screen.Unknown;
                    scene.Why = "defeat-transition";
                }
            }
            else if (scene.Screen == Screen.Victory && !ResultButtonReady(frame))
            {
                scene.Screen = Screen.Reward;
                scene.Why = "reward-animation";
            }
            else if (scene.Screen == Screen.Unknown && scene.Why == "no-phase")
            {
                if (Program.IsArInstallPanel(frame))
                {
                    scene.Screen = Screen.ArInstall;
                    scene.Why = "ar-install-panel";
                }
                else if (RewardAnimation(frame))
                {
                    scene.Screen = Screen.Reward;
                    scene.Why = "reward-animation";
                }
            }
            return scene;
        }

        static bool ResultButtonReady(Img frame)
        {
            // w_0225 / w_0834: over 18k green pixels. Fading w_0832: only 2641.
            return Program.CountPix(frame, 390, 1760, 690, 1850,
                (r, g, b) => g > 140 && r < 120 && g > r + 40) > 10000;
        }

        static bool RewardAnimation(Img frame)
        {
            // w_0224: rank XP strip and VICTORY lettering appear before 확인.
            int xp = Program.CountPix(frame, 340, 1170, 740, 1210,
                (r, g, b) => b > 180 && g > 170 && r < 150);
            if (xp < 2200) return false;
            return Program.CountPix(frame, 300, 330, 800, 470,
                (r, g, b) => r > 200 && g > 160 && b < 100) > 1600 && !ResultButtonReady(frame);
        }
    }
}
