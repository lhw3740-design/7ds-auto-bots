using System;

namespace RatBot
{
    public delegate bool PixF(int r, int g, int b);

    public partial class Program
    {
        internal static double[] Resample(Img im, int x0, int y0, int w, int h, int ow, int oh, bool gray)
        {
            int ch = gray ? 1 : 3;
            double[] o = new double[ow * oh * ch];
            for (int oy = 0; oy < oh; oy++)
                for (int ox = 0; ox < ow; ox++)
                {
                    int sx0 = x0 + ox * w / ow, sx1 = x0 + (ox + 1) * w / ow;
                    int sy0 = y0 + oy * h / oh, sy1 = y0 + (oy + 1) * h / oh;
                    double r = 0, g = 0, b = 0; int n = 0;
                    for (int y = sy0; y < sy1; y++)
                        for (int x = sx0; x < sx1; x++)
                        {
                            int i = (y * im.W + x) * 4;
                            r += im.D[i]; g += im.D[i + 1]; b += im.D[i + 2]; n++;
                        }
                    if (n == 0) n = 1;
                    int k = (oy * ow + ox) * ch;
                    if (gray) o[k] = (r + g + b) / (3.0 * n);
                    else { o[k] = r / n; o[k + 1] = g / n; o[k + 2] = b / n; }
                }
            return o;
        }

        internal static double Ncc(double[] a, double[] b)
        {
            double ma = 0, mb = 0;
            for (int i = 0; i < a.Length; i++) { ma += a[i]; mb += b[i]; }
            ma /= a.Length; mb /= b.Length;
            double s = 0, sa = 0, sb = 0;
            for (int i = 0; i < a.Length; i++) { double x = a[i] - ma, y = b[i] - mb; s += x * y; sa += x * x; sb += y * y; }
            return s / Math.Sqrt(sa * sb + 1e-9);
        }

        internal static double Mean(double[] a) { double s = 0; foreach (double v in a) s += v; return s / a.Length; }

        internal static int CountPix(Img im, int x0, int y0, int x1, int y1, PixF f)
        {
            int n = 0;
            for (int y = y0; y < y1; y++)
                for (int x = x0; x < x1; x++)
                {
                    int i = (y * im.W + x) * 4;
                    if (f(im.D[i], im.D[i + 1], im.D[i + 2])) n++;
                }
            return n;
        }

        internal static double MeanBright(Img im, int x0, int y0, int x1, int y1)
        {
            double s = 0; int n = 0;
            for (int y = y0; y < y1; y += 2)
                for (int x = x0; x < x1; x += 2)
                {
                    int i = (y * im.W + x) * 4; s += im.D[i] + im.D[i + 1] + im.D[i + 2]; n++;
                }
            return s / (3.0 * Math.Max(1, n));
        }

        // w_0035 / w_0840: Android's white square, teal spinner and grey install text.
        // This is a wait signal only. The resumed activity check authorises Back.
        internal static bool IsArInstallPanel(Img im)
        {
            if (im.W != 1080 || im.H != 1920) return false;
            if (MeanBright(im, 305, 735, 355, 785) < 248 ||
                MeanBright(im, 715, 1130, 760, 1180) < 248 ||
                MeanBright(im, 260, 740, 280, 785) > 130) return false;
            int teal = CountPix(im, 490, 905, 590, 1010,
                (r, g, b) => r < 70 && g > 95 && b > 90 && g > r + 70);
            int text = CountPix(im, 335, 1105, 745, 1150,
                (r, g, b) => r > 90 && r < 200 && System.Math.Abs(r - b) < 10 && System.Math.Abs(r - g) < 10);
            return teal > 10 && text > 150;
        }

        // hero/boss info popup (opened by a stray tap on a unit): dark stat bar with white numbers
        // at y680-790 plus red/blue buff rows below. Closed by tapping the sky at the top.
        internal static bool IsInfoPopup(Img im)
        {
            int w = 0, d = 0, t = 0;
            for (int y = 680; y < 790; y += 3)
                for (int x = 60; x < 1030; x += 3)
                {
                    int o = (y * im.W + x) * 4; int r = im.D[o], g = im.D[o + 1], b = im.D[o + 2]; t++;
                    if (r > 235 && g > 235 && b > 235) w++;
                    if (r + g + b < 200) d++;
                }
            if (d < 0.6 * t || w < 0.012 * t) return false;
            int n = 0, t2 = 0;
            for (int y = 820; y < 1540; y += 6)
                for (int x = 150; x < 900; x += 6)
                {
                    int o = (y * im.W + x) * 4; int r = im.D[o], g = im.D[o + 1], b = im.D[o + 2]; t2++;
                    if ((r > 110 && r < 180 && g < 60 && b < 55 && r > g + 70) || (b > 150 && g > 120 && r < 90 && b > g + 10 && b - r > 90)) n++;
                }
            return n > 0.08 * t2;
        }

        internal static string ScreenName(Img im)
        {
            int red = CountPix(im, 100, 150, 980, 600, delegate (int r, int g, int b) { return r > 170 && g < 80 && b < 80; });
            int green = CountPix(im, 380, 1760, 700, 1850, delegate (int r, int g, int b) { return g > 160 && r < 140 && b < 170 && g > r + 40; });
            int teal = CountPix(im, 380, 1780, 700, 1870, delegate (int r, int g, int b) { return g > 170 && b > 160 && r < 120; });
            double all = MeanBright(im, 0, 0, 1080, 1920);
            if (red > 25000 && green > 3000) return "FAILED";
            if (teal > 6000) return "PARTY";
            if (green > 3000) return "OKBTN";
            if (all < 45) return "DARK";
            return "OTHER r" + red + " g" + green + " t" + teal + " b" + (int)all;
        }

    }
}
