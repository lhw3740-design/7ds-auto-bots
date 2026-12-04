using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Security.Cryptography;

namespace RatBot
{
    // Signed-off crops include the complete offer (item, price, stock, buttons).
    // Exact pixels deliberately reject changes in price, quantity or button state.
    class LoopPanels
    {
        class Panel
        {
            public string Kind;
            public Rectangle Region;
            public Point Button;
            public string Digest;
        }

        readonly List<Panel> panels = new List<Panel>();

        public LoopPanels(IEnumerable<string> lines)
        {
            foreach (string line in lines)
            {
                string row = line.Trim();
                if (row.Length == 0 || row.StartsWith("#")) continue;
                string[] p = row.Split((char[])null, StringSplitOptions.RemoveEmptyEntries);
                if (p.Length != 8 || Array.IndexOf(new[] { "ResetConfirmation",
                    "FloorEntryNeedsPotion", "OwnedFreePotion", "StaminaFull" }, p[0]) < 0)
                    throw new InvalidDataException("invalid loop panel: " + row);
                var region = new Rectangle(int.Parse(p[1]), int.Parse(p[2]), int.Parse(p[3]), int.Parse(p[4]));
                var button = new Point(int.Parse(p[5]), int.Parse(p[6]));
                if (region.Width <= 0 || region.Height <= 0 ||
                    !new Rectangle(0, 0, Layout.Width, Layout.Height).Contains(region) ||
                    !region.Contains(button) || !System.Text.RegularExpressions.Regex.IsMatch(p[7], "^[0-9a-f]{64}$"))
                    throw new InvalidDataException("invalid region, button or digest: " + row);
                panels.Add(new Panel { Kind = p[0], Region = region, Button = button, Digest = p[7] });
            }
        }

        internal static LoopPanels Load()
        {
            string path = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "loop_panels.txt");
            return new LoopPanels(File.Exists(path) ? File.ReadAllLines(path) : new string[0]);
        }

        internal static string Digest(Img frame, Rectangle rect)
        {
            using (var sha = SHA256.Create())
            {
                // Ignore capture alpha: adb raw and PNG use the same visible RGB.
                byte[] rgb = new byte[rect.Width * rect.Height * 3];
                int dst = 0;
                for (int y = rect.Top; y < rect.Bottom; y++)
                    for (int x = rect.Left; x < rect.Right; x++)
                    {
                        int src = 4 * (y * frame.W + x);
                        rgb[dst++] = frame.D[src]; rgb[dst++] = frame.D[src + 1]; rgb[dst++] = frame.D[src + 2];
                    }
                return BitConverter.ToString(sha.ComputeHash(rgb)).Replace("-", "").ToLowerInvariant();
            }
        }

        public void Read(Img frame, Scene scene)
        {
            // claude 2026-12-04: 초기화 확인창은 재화·가격이 없는 고정 창인데 실기 렌더링 ±1 차이로 정확 해시가 실패했다
            // (frames/reset_confirm.png vs now2.png, 최대 차이 1). 이 창만 형태로 판정: 양피지 + 빨간 취소(370,1100) + 초록 확인(715,1100).
            // 측정: 확인창 2180/3590/22449, 전투 포기창 445/1464/23966(제외), 층 목록·승리·패배 ≤7/0/891. 물약·구매 창은 계속 정확 해시만.
            {
                int red = Program.CountPix(frame, 250, 1065, 490, 1135, delegate (int r, int g, int b) { return r > 140 && g < 90 && b < 80; });
                int grn = Program.CountPix(frame, 595, 1065, 835, 1135, delegate (int r, int g, int b) { return g > 130 && r < 110 && g > r + 40; });
                int parch = Program.CountPix(frame, 200, 840, 880, 1000, delegate (int r, int g, int b) { return r > 200 && g > 180 && b > 140; });
                if (red > 4000 && grn > 7000 && parch > 60000)
                {
                    scene.Screen = Screen.ResetConfirmation; scene.Why = "ResetConfirmation(shape)";
                    scene.PanelButton = new Point(715, 1100);
                    return;
                }
            }
            // claude 2026-12-04: 행동력 회복 물약 창(보유 물약 사용, frames/stamina_plus_window.png). 재화가 다이아가 아니라 보유 물약이고
            // "사용"(540,1447)은 1개(+120) 사용. 다이아·구매 창을 막기 위해 창 안에 다이아(파랑) 픽셀이 하나도 없어야 한다.
            // 측정: 사용 버튼 금색 2993, 양피지 29405, 물약 아이콘 535, 초록 + 130, 다이아 0. 초기화·포기 확인창은 금색·아이콘 0
            {
                int gold = Program.CountPix(frame, 420, 1410, 660, 1480, delegate (int r, int g, int b) { return r > 200 && g > 140 && g < 200 && b < 80; });
                int parch = Program.CountPix(frame, 150, 920, 930, 1080, delegate (int r, int g, int b) { return r > 200 && g > 180 && b > 140; });
                int potion = Program.CountPix(frame, 470, 600, 610, 730, delegate (int r, int g, int b) { return r > 200 && g > 150 && b < 90; });
                int plus = Program.CountPix(frame, 680, 1255, 745, 1320, delegate (int r, int g, int b) { return g > 150 && r < 150 && b < 80; });
                int diam = Program.CountPix(frame, 120, 560, 960, 1500, delegate (int r, int g, int b) { return b > 200 && g > 150 && r < 90; });
                if (gold > 6000 && parch > 60000 && potion > 1000 && plus > 250 && diam == 0)
                {
                    scene.Screen = Screen.OwnedFreePotion; scene.Why = "OwnedFreePotion(shape)";
                    scene.PanelButton = new Point(540, 1447);
                    return;
                }
            }
            foreach (Panel p in panels)
            {
                // Skip hashing a large parchment when its bright upper corner is absent.
                if (p.Kind == "ResetConfirmation" && Program.MeanBright(frame, 210, 805, 240, 835) < 185) continue;
                if (Digest(frame, p.Region) != p.Digest) continue;
                scene.Screen = (Screen)Enum.Parse(typeof(Screen), p.Kind);
                scene.Why = p.Kind;
                scene.PanelButton = p.Button;
                return;
            }
        }
    }
}
