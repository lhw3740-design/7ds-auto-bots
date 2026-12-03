using System;
using System.Collections.Generic;
using System.IO;

namespace RatBot
{
    public partial class Program
    {
        static List<string> refLab = new List<string>();
        static List<double[]> refVec = new List<double[]>();
        static double[] slotT;

        internal static void LoadData()
        {
            if (refLab.Count > 0) return;
            foreach (string line in File.ReadAllLines(Path.Combine(Dir, "cards.txt")))
            {
                string[] p = line.Trim().Split(' ');
                if (p.Length < 10) continue;
                double[] v = new double[p.Length - 1];
                for (int i = 1; i < p.Length; i++) v[i - 1] = double.Parse(p[i]);
                refLab.Add(p[0]); refVec.Add(v);
            }
            string[] s = File.ReadAllText(Path.Combine(Dir, "slot.txt")).Trim().Split(' ');
            slotT = new double[s.Length];
            for (int i = 0; i < s.Length; i++) slotT[i] = double.Parse(s[i]);
            Log.W("data loaded: refs=" + refLab.Count + " slotT=" + slotT.Length);
        }

        internal static List<int> ReadSlotPositions(Img im, double[] slotT)
        {
            List<int> positions = new List<int>();
            List<double[]> found = new List<double[]>();
            for (int x = 240; x <= 860; x += 4)
            {
                double[] p = Resample(im, x - 44, 1395, 88, 165, 22, 41, true);
                double s = Ncc(p, slotT);
                if (s >= 0.7) found.Add(new double[] { s, x });
            }
            found.Sort(delegate (double[] a, double[] b) { return b[0].CompareTo(a[0]); });
            foreach (double[] f in found)
            {
                bool far = true;
                foreach (int px in positions) if (Math.Abs(px - (int)f[1]) < 80) far = false;
                if (far) positions.Add((int)f[1]);
            }
            positions.Sort();
            return positions;
        }

        internal static string MatchCardTemplate(double[] v, double brightness, out double bestD)
        {
            double mv = brightness + 1;
            bestD = 1e9; string bestL = "UNK";
            for (int i = 0; i < refVec.Count; i++)
            {
                double[] r = refVec[i];
                double mr = Mean(r) + 1, d = 0;
                for (int j = 0; j < v.Length; j++) d += Math.Abs(v[j] / mv - r[j] / mr);
                d /= v.Length;
                if (d < bestD) { bestD = d; bestL = refLab[i]; }
            }
            return bestL;
        }
    }
}
