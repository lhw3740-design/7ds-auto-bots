// Vision: screen reading (C# 5)
using System;
using System.Collections.Generic;
using System.IO;
using System.Text;

namespace RatBot
{
    public class Card
    {
        public int Slot;      // 0..7
        public int X;         // tap x
        public string Lab;    // ODIN_S1 ... , ULT, EMPTY, UNK
        public bool Dark;
        public bool Ult;
        public bool JorUlt;
        public int Mag;
        public int Stars;
        public double Dist;
        public double Bright;
        public bool Is(string l) { return Lab == l; }
        public bool Real { get { return Lab != "EMPTY" && Lab != "UNK"; } }
        public override string ToString()
        {
            if (Lab == "EMPTY") return "-";
            string s = Lab;
            if (Ult) s = JorUlt ? "ULTJ" : "ULT";
            return s + (Stars > 1 ? "*" + Stars : "") + (Dark ? "(d)" : "");
        }
    }

    public class Scene
    {
        public int Slots;
        public List<int> SlotX = new List<int>();
        public Card[] Hand = new Card[8];
        public int Boss = -1;      // 0=L 1=C 2=R, -1 unknown/hidden
        public bool[] Stump = new bool[3];
        public int[] Yellow = new int[3];
        public int[] Cyan = new int[3];
        public bool Battle;
        public bool AutoOn;
        public int HpPct = -1;
        public int Sel = -1;
        public bool Prompt;
        public bool EnemyTurn;   // "ENEMY TURN" banner over the slots
        public bool OdinAbility;   // Odin's ability orb above the slots is lit (ready)
        public int JorGauge = -1;   // filled ult pips under Jormungandr (3rd hero), 0-5   // "move a skill or close the slot" hint visible   // zone carrying the blue target reticle (selected target), -1 none
        public int[] PillarHp = { -1, -1, -1 };   // % fill of each pillar's HP bar
        public int BossX = -1, BossY = -1;   // centroid of the boss's yellow fruit (tap point)   // % of the top boss HP-bar layer (blue > purple > red)
        public override string ToString()
        {
            StringBuilder sb = new StringBuilder();
            sb.Append("slots=" + Slots + " boss=" + ZoneName(Boss) + " stumps=");
            for (int i = 0; i < 3; i++) sb.Append(Stump[i] ? "1" : "0");
            sb.Append(" odin=" + (OdinAbility ? "ready" : "cd") + " jg=" + JorGauge + " sel=" + ZoneName(Sel) + " php=" + PillarHp[0] + "/" + PillarHp[1] + "/" + PillarHp[2] + " bxy=" + BossX + "," + BossY + " hp=" + HpPct + " auto=" + (AutoOn ? "ON" : "off") + " battle=" + Battle + " hand=[");
            for (int i = 0; i < 8; i++) { if (i > 0) sb.Append(","); sb.Append(Hand[i] == null ? "?" : Hand[i].ToString()); }
            sb.Append("] Y=" + Yellow[0] + "/" + Yellow[1] + "/" + Yellow[2] + " C=" + Cyan[0] + "/" + Cyan[1] + "/" + Cyan[2]);
            return sb.ToString();
        }
        public static string ZoneName(int z) { return z == 0 ? "L" : z == 1 ? "C" : z == 2 ? "R" : "?"; }
    }

    public partial class Program
    {
        // 2026-12-06 mac (BlueStacks Air) recording: card 0 centre is x=158 (Windows build used 140)
        static readonly int[] HandX = { 158, 272, 391, 510, 629, 748, 867, 986 };
        const int HandY = 1760;
        static readonly int[] ZoneX = { 260, 460, 665 };
        static readonly int[][] ZoneRange = { new int[] { 170, 350 }, new int[] { 370, 550 }, new int[] { 570, 760 } };
        const int BossTapY = 760, StumpTapY = 790;

        static Scene See(Img im)
        {
            LoadData();
            Scene sc = new Scene();
            sc.SlotX = ReadSlotPositions(im, slotT);
            sc.Slots = sc.SlotX.Count;
            if (sc.Slots == 0)
            {
                // "move a skill or close the slot" prompt covers the slots (e.g. whole party petrified)
                int wt = 0, red = 0;
                for (int y = 1440; y < 1500; y += 2)
                    for (int x = 180; x < 900; x += 2)
                    {
                        int o = (y * im.W + x) * 4;
                        if (im.D[o] > 225 && im.D[o + 1] > 225 && im.D[o + 2] > 215) wt++;
                        if (im.D[o] > 200 && im.D[o + 1] < 120 && im.D[o + 2] < 140) red++;
                    }
                // 12-08 F3 17:58/18:07: the red-rimmed "ENEMY TURN" banner also has white letters here (wt 530~990) ->
                // read as the prompt -> slots=4 on the enemy turn, pillar HP bars hidden -> "pillar to keep gone" -> 2 false
                // give-ups. The real prompt is plain white (red 0); the banner has red 280~360.
                sc.EnemyTurn = red > 120;
                if (wt > 400 && !sc.EnemyTurn) { sc.Slots = 4; sc.Prompt = true; }
            }
            int gold = CountPix(im, 760, 20, 1075, 105, delegate (int r, int g, int b) { return r > 150 && g > 110 && b < 90 && r > b + 80; });
            sc.Battle = gold > 1500;
            {
                int hb = 0, hpu = 0, hr = 0;
                for (int x = 165; x < 622; x++)
                {
                    int o = (102 * im.W + x) * 4; int r = im.D[o], g = im.D[o + 1], b = im.D[o + 2];
                    if (b > 150 && r < 90) hb++;
                    else if (b > 100 && r > 60 && r < 150 && g < 60) hpu++;
                    else if (r > 150 && b < 130 && g < 80) hr++;
                }
                int tot = hb + hpu + hr;
                if (tot > 300) sc.HpPct = (hb > 0 ? hb : hpu > 0 ? hpu : hr) * 100 / tot;
            }
            // 2026-12-07: the old wide box also caught the X3 button's gold rim (AUTO "ON" on 1/3 of reads while it was off).
            // AUTO on = gold rim on the AUTO button's own left edge (x 780-815): on 62~245 px, off 0~13 px (frames a0180~a0191 vs 12-06).
            int arim = CountPix(im, 780, 15, 815, 100, delegate (int r, int g, int b) { return r > 200 && g > 150 && b < 90; });
            // 2026-12-07 18:15 false ON during an ult cinematic (HUD hidden) -> the bot tapped AUTO. Count it only while the
            // pause button's dark body is on screen (HUD visible: ~1850 px, cinematic: 67 px).
            int pauseBody = CountPix(im, 985, 35, 1050, 75, delegate (int r, int g, int b) { return r < 90 && g < 70 && b < 50; });
            sc.AutoOn = arim > 40 && pauseBody > 1000;
            for (int k = 0; k < 8; k++) sc.Hand[k] = ClassifyCard(im, k);
            int[][] barR = { new int[] { 190, 360 }, new int[] { 360, 560 }, new int[] { 570, 750 } };
            int nb = 0, miss = -1;
            for (int z = 0; z < 3; z++)
            {
                int rows = 0, bestN = 0, bestP = 0;
                for (int y = 550; y < 660; y++)
                {
                    int n = 0, np2 = 0;
                    for (int x = barR[z][0]; x < barR[z][1]; x++)
                    {
                        int i = (y * im.W + x) * 4;
                        int r = im.D[i], g = im.D[i + 1], b = im.D[i + 2];
                        bool pur = r > 150 && b > 150 && g < 90;
                        if (r + g + b < 90 || pur) n++;
                        if (pur) np2++;
                    }
                    if (n > 70) rows++;
                    if (n > bestN) { bestN = n; bestP = np2; }
                }
                sc.PillarHp[z] = bestN > 60 ? bestP * 100 / bestN : -1;
                sc.Cyan[z] = rows;
                sc.Stump[z] = rows >= 5 && rows <= 14;
                if (sc.Stump[z]) nb++; else miss = z;
            }
            {
                // blue target reticle (selected target) per zone
                int bz = -1, bc = 80;
                for (int z = 0; z < 3; z++)
                {
                    int x0 = 160 + 200 * z, cnt = 0;
                    for (int y = 560; y < 800; y += 2)
                        for (int x = x0; x < x0 + 200; x += 2)
                        {
                            int o = (y * im.W + x) * 4; int r = im.D[o], g = im.D[o + 1], b = im.D[o + 2];
                            if (b > 230 && g > 150 && r < 140 && b > g + 15) cnt++;
                        }
                    if (cnt > bc) { bc = cnt; bz = z; }
                }
                sc.Sel = bz;
            }
            {
                // Jor's ult gauge: yellow pips in a row under the 3rd hero's HP bar
                int runs = 0, run = 0;
                for (int x = 615; x < 800; x++)
                {
                    int n = 0;
                    for (int y = 965; y < 1000; y++)
                    {
                        int o = (y * im.W + x) * 4;
                        if (im.D[o] > 200 && im.D[o + 1] > 160 && im.D[o + 2] < 100) n++;
                    }
                    if (n > 8) run++; else { if (run >= 10) runs++; run = 0; }
                }
                if (run >= 10) runs++;
                sc.JorGauge = Math.Min(5, runs);
            }
            {
                int wsk = 0;
                for (int y = 1280; y < 1360; y += 2)
                    for (int x = 500; x < 580; x += 2)
                    {
                        int o = (y * im.W + x) * 4;
                        if (im.D[o] > 215 && im.D[o + 1] > 205 && im.D[o + 2] > 215) wsk++;
                    }
                sc.OdinAbility = wsk > 300;
            }
            int best = -1, bs = 400;
            for (int z = 0; z < 3; z++)
            {
                int wh = CountPix(im, ZoneRange[z][0], 600, ZoneRange[z][1], 820, delegate (int r, int g, int b) { return r > 190 && g > 235 && b > 240; });
                int ye = CountPix(im, ZoneRange[z][0], 600, ZoneRange[z][1], 820, delegate (int r, int g, int b) { return r > 230 && g > 190 && b < 80; });
                int sco = ye + Math.Max(0, wh - 600);
                if (sco > bs) { bs = sco; best = z; }
            }
            if (nb == 3) best = -1;
            else if (best < 0 && nb == 2) best = miss;
            sc.Boss = best;
            for (int z = 0; z < 3; z++) if (sc.PillarHp[z] >= 0 && sc.PillarHp[z] <= 3) sc.Stump[z] = false;   // empty bar = dying pillar
            if (best >= 0)
            {
                long sx = 0, sy = 0; int n = 0;
                for (int y = 600; y < 820; y += 2)
                    for (int x = ZoneRange[best][0]; x < ZoneRange[best][1]; x += 2)
                    {
                        int o = (y * im.W + x) * 4; int r = im.D[o], g = im.D[o + 1], b = im.D[o + 2];
                        if (r > 230 && g > 190 && b < 80) { sx += x; sy += y; n++; }
                    }
                if (n >= 40) { sc.BossX = (int)(sx / n); sc.BossY = (int)(sy / n); }
            }
            return sc;
        }

        static Card ClassifyCard(Img im, int k)
        {
            Card c = new Card();
            c.Slot = k; c.X = HandX[k];
            int x = HandX[k];
            int barDark = CountPix(im, x - 50, 1850, x + 30, 1885, delegate (int r, int g, int b) { return r + g + b < 150; });
            if (barDark >= 0.97 * 80 * 35) { c.Lab = "EMPTY"; c.Stars = 0; return c; }
            double[] v = Resample(im, x - 46, 1680, 92, 150, 12, 18, false);
            c.Bright = Mean(v);
            int purple = CountPix(im, x - 58, 1660, x + 58, 1890, delegate (int r, int g, int b) { return b > r + 25 && b > 140; });
            // 2026-12-06 mac live run: a neighbouring ult's purple lightning frame spills over normal cards and made
            // them read as ULT (hand "unstable", wrong taps). Normal cards have a dark brown star plate at the bottom
            // (>1000 px here, sealed ~2900), ult cards a silver plate with a gem (<500 px) -> require the silver plate.
            int brownPlate = CountPix(im, x - 35, 1840, x + 35, 1885, delegate (int r, int g, int b) { return r < 110 && g < 90 && b < 70; });
            int silverPlate = CountPix(im, x - 35, 1840, x + 35, 1885, delegate (int r, int g, int b) { return r > 150 && g > 140 && b > 180; });
            // dimmed screen (turn animation): the ult frame's purple drops under the threshold but the silver plate stays
            c.Ult = brownPlate < 700 && (purple > 0.04 * 116 * 230 || silverPlate > 150);
            double bestD;
            string bestL = MatchCardTemplate(v, c.Bright, out bestD);
            c.Dist = bestD;
            c.Dark = c.Bright < 85;
            if (c.Ult)
            {
                c.Lab = "ULT";
                // Jor ult art: dark teal, no gold. Odin ult art: gold light + some teal.
                int teal = CountPix(im, x - 40, 1690, x + 40, 1830, delegate (int r, int g, int b) { return g > r + 10 && b > r; });
                int gold = CountPix(im, x - 40, 1690, x + 40, 1830, delegate (int r, int g, int b) { return r > 180 && g > 150 && b < 120; });
                c.Mag = gold;
                c.JorUlt = teal > 0.30 * 80 * 140 && gold < 300;   // mac: Jor ~5000 teal px, the grey-gold ult ~1900-2900 (its gold vanishes on a dimmed screen)
                c.Dark = false; // bright purple frame only shows when the ult is usable
            }
            else if (bestD < 0.42) c.Lab = bestL;
            else c.Lab = c.Bright < 40 ? "EMPTY" : "UNK";
            int st = CountPix(im, x - 60, 1845, x + 40, 1885, delegate (int r, int g, int b) { return r > 200 && g > 150 && b < 100; });
            c.Stars = st < 170 ? 1 : st < 280 ? 2 : 3;
            return c;
        }

        static int[][] phaseT;
        static double[] listT;
        static void LoadExtra()
        {
            if (phaseT != null) return;
            string[] l = File.ReadAllLines(Path.Combine(Dir, "phase.txt"));
            phaseT = new int[2][];
            for (int k = 0; k < 2; k++)
            {
                string[] p = l[k].Trim().Split(' ');
                phaseT[k] = new int[p.Length];
                for (int i = 0; i < p.Length; i++) phaseT[k][i] = int.Parse(p[i]);
            }
            string[] q = File.ReadAllText(Path.Combine(Dir, "list.txt")).Trim().Split(' ');
            listT = new double[q.Length];
            for (int i = 0; i < q.Length; i++) listT[i] = double.Parse(q[i]);
        }

        // returns 1,2,3 or 0 if unreadable
        static int PhaseDigit(Img im)
        {
            LoadExtra();
            int[] m = new int[40 * 40]; int sum = 0;
            for (int y = 0; y < 40; y++)
                for (int x = 0; x < 40; x++)
                {
                    int i = ((176 + y) * im.W + 136 + x) * 4;
                    int s = im.D[i] + im.D[i + 1] + im.D[i + 2];
                    m[y * 40 + x] = s < 330 ? 1 : 0; sum += m[y * 40 + x];
                }
            if (sum < 250 || sum > 600) return 0;
            int d1 = 0, d2 = 0;
            for (int i = 0; i < m.Length; i++) { d1 += Math.Abs(m[i] - phaseT[0][i]); d2 += Math.Abs(m[i] - phaseT[1][i]); }
            if (d1 < 70 && d1 < d2) return 1;
            if (d2 < 70 && d2 < d1) return 2;
            if (d1 > 110 && d2 > 110) return 3;
            return 0;
        }

        static bool IsFloorList(Img im)
        {
            LoadExtra();
            double[] p = Resample(im, 330, 195, 420, 70, 42, 7, true);
            return Ncc(p, listT) > 0.85;
        }

        static double[] phaseRef;
        static double PhaseLabelDiff(Img im)
        {
            if (phaseRef == null) return 0;
            double[] p = Resample(im, 40, 180, 150, 48, 50, 16, true);
            return 1 - Ncc(p, phaseRef);
        }
        static void PhaseSetRef(Img im) { phaseRef = Resample(im, 40, 180, 150, 48, 50, 16, true); }

        static string DescribeFrame(Img im)
        {
            Scene sc = See(im);
            return sc.ToString() + " phaseDigit=" + PhaseDigit(im) + " list=" + IsFloorList(im) + " screen=" + ScreenName(im);
        }
    }
}
