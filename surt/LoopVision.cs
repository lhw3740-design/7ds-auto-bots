namespace RatBot
{
    // The fight reader owns the hand, phase and persistent floor context.
    // Navigation validates the final result button and recognises non-interactive overlays.
    class LoopVision
    {
        readonly SurtVision battle = new SurtVision();

        readonly LoopPanels panels = LoopPanels.Load();

        public void AssumeFloor(int floor) { battle.AssumeFloor(floor); }

        public Scene Read(Img frame)
        {
            Scene scene = battle.Read(frame);
            if (frame == null || frame.W != Layout.Width || frame.H != Layout.Height || scene.PowerSave)
                return scene;

            panels.Read(frame, scene);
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
