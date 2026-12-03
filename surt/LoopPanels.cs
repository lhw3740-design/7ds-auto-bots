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
                if (p.Length != 8 || Array.IndexOf(new[] { "ResetButton", "ResetConfirmation",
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
            foreach (Panel p in panels)
            {
                if (p.Kind == "ResetButton" && scene.Screen != Screen.FloorList &&
                    scene.Screen != Screen.AllFloorsCleared) continue;
                if (Digest(frame, p.Region) != p.Digest) continue;
                if (p.Kind == "ResetButton") scene.ResetAvailable = true;
                else
                {
                    scene.Screen = (Screen)Enum.Parse(typeof(Screen), p.Kind);
                    scene.Why = p.Kind;
                    scene.PanelButton = p.Button;
                }
                return;
            }
        }
    }
}
