using System;
using System.IO;
using System.Threading;

namespace RatBot
{
    public partial class Program
    {
        static bool EnterFloor(int fl, int floorY, Func<Img, bool> popupOpen)
        {
            // open the floor popup; only press its start button once the list is gone
            // (pressing 535,1819 on the list hits the 초기화 reset button)
            bool opened = false;
            for (int t = 0; t < 4 && !opened; t++)
            {
                A.Tap(533, floorY); Thread.Sleep(2500);
                Img chk = Grab();
                opened = chk != null && popupOpen(chk);
                if (!opened) Log.W("floor " + fl + " popup not open, retry");
            }
            if (!opened) { Log.W("floor popup never opened -> stop"); return false; }
            A.Tap(535, 1819); Thread.Sleep(2500);
            return true;
        }

        // Keep the established result-screen timing. A recognisable battle HUD
        // cancels the missing-frame count even when the usual battle marker is gone.
        static string ReadBattleResult(Img im, string screen, bool seenBattle,
            ref int missingFrames, Func<bool> battleHudVisible, Action<string> captureRewards = null)
        {
            if (screen == "FAILED")
            {
                Log.W("battle FAILED");
                SaveSnap(im, "failed");
                if (captureRewards != null) captureRewards("lose");
                A.Tap(540, 1805);
                Thread.Sleep(3000);
                return "LOSE";
            }
            if (screen == "DARK") return null;
            missingFrames = battleHudVisible() ? 0 : missingFrames + 1;
            if (!seenBattle || missingFrames < 20) return null;
            Log.W("battle ended (" + screen + ")");
            SaveSnap(im, "end");
            if (captureRewards != null) captureRewards("win"); // Reader still validates an actual, fully revealed victory screen.
            return "END";
        }

        static bool CloseInfoPopup(Img im, bool snapshot)
        {
            if (!IsInfoPopup(im)) return false;
            Log.W("  info popup open -> close");
            if (snapshot) SaveSnap(im, "infopop");
            A.Tap(540, 250);
            return true;
        }

        static bool PotionOpen(Img im)
        {
            return CountPix(im, 865, 560, 925, 620, delegate (int r, int g, int b) { return r > 170 && g < 90 && b < 80; }) > 300;
        }

        static void UsePotion()
        {
            A.Tap(400, 93); Thread.Sleep(1800);
            Img a = Grab(); if (a != null) SaveSnap(a, "potion");
            if (a == null || !PotionOpen(a)) { Log.W("potion popup not open"); return; }
            A.Tap(540, 1443); Thread.Sleep(2000);
            for (int i = 0; i < 5; i++)
            {
                Img b2 = Grab(); if (b2 == null) break;
                int[] gb = GreenButton(b2);   // e.g. "stamina already full" notice
                if (gb[0] >= 0) { SaveSnap(b2, "potionmsg"); Log.W("potion notice -> ok"); A.Tap(gb[0], gb[1]); Thread.Sleep(1500); continue; }
                if (!PotionOpen(b2)) break;
                SaveSnap(b2, "potion2");
                A.Tap(893, 590); Thread.Sleep(1500);
            }
            Log.W("potion used");
        }

        // green "확인" button centroid inside a centred dialog, or (-1,-1)
        static int[] GreenButton(Img im)
        {
            long sx = 0, sy = 0; int n = 0;
            for (int y = 700; y < 1400; y += 2)
                for (int x = 100; x < 980; x += 2)
                {
                    int o = (y * im.W + x) * 4; int r = im.D[o], g = im.D[o + 1], b = im.D[o + 2];
                    if (g > 150 && r < 120 && b < 120 && g > r + 60) { sx += x; sy += y; n++; }
                }
            return n > 400 ? new int[] { (int)(sx / n), (int)(sy / n) } : new int[] { -1, -1 };
        }

        // party-registration screen (beige page with 등록하기), opened by 파티 편성
        static bool IsTeamScreen(Img im)
        {
            int beige = 0;
            for (int y = 200; y < 500; y += 4)
                for (int x = 100; x < 980; x += 4)
                {
                    int o = (y * im.W + x) * 4; int r = im.D[o], g = im.D[o + 1], b = im.D[o + 2];
                    if (r > 210 && g > 195 && b > 160 && r > b + 15) beige++;
                }
            return beige > 7000;   // of ~16500 samples (team 15k, artifact panel 9.4k)
        }

        // bring the team screen / artifact panel back to the floor list, registering the party
        static bool HandleTeamScreen(Img im)
        {
            if (!IsTeamScreen(im)) return false;
            string scr = ScreenName(im);
            if (scr == "OKBTN") { Log.W("team screen: artifact panel -> 확인"); A.Tap(540, 1820); Thread.Sleep(1800); return true; }
            Log.W("team screen -> 등록하기"); A.Tap(540, 1615); Thread.Sleep(2500);
            return true;
        }

        static int snapN = 0;
        static void SaveSnap(Img im, string tag)
        {
            try
            {
                snapN++;
                string path = Path.Combine(Dir, "frames", "a" + snapN.ToString("D4") + "_" + tag + ".jpg");
                im.SaveJpg(path, 60);
            }
            catch { }
        }

        static Img Grab()
        {
            Img im = A.Screencap();
            if (im == null) Log.W("screencap failed");
            return im;
        }
    }
}
