using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

namespace RatBot
{
    public class Img
    {
        public int W, H;
        public byte[] D; // RGBA

        public Img(int w, int h, byte[] d) { W = w; H = h; D = d; }

        public static Img FromBitmap(Bitmap src)
        {
            Bitmap bmp = src;
            bool own = false;
            if (src.PixelFormat != PixelFormat.Format32bppArgb)
            {
                bmp = new Bitmap(src.Width, src.Height, PixelFormat.Format32bppArgb);
                using (Graphics g = Graphics.FromImage(bmp)) g.DrawImage(src, 0, 0, src.Width, src.Height);
                own = true;
            }
            int w = bmp.Width, h = bmp.Height;
            BitmapData bd = bmp.LockBits(new Rectangle(0, 0, w, h), ImageLockMode.ReadOnly, PixelFormat.Format32bppArgb);
            byte[] raw = new byte[w * h * 4];
            for (int y = 0; y < h; y++)
                Marshal.Copy(new IntPtr(bd.Scan0.ToInt64() + (long)y * bd.Stride), raw, y * w * 4, w * 4);
            bmp.UnlockBits(bd);
            if (own) bmp.Dispose();
            // BGRA -> RGBA
            for (int i = 0; i < raw.Length; i += 4) { byte t = raw[i]; raw[i] = raw[i + 2]; raw[i + 2] = t; }
            return new Img(w, h, raw);
        }

        public Bitmap ToBitmap()
        {
            Bitmap bmp = new Bitmap(W, H, PixelFormat.Format32bppArgb);
            BitmapData bd = bmp.LockBits(new Rectangle(0, 0, W, H), ImageLockMode.WriteOnly, PixelFormat.Format32bppArgb);
            byte[] row = new byte[W * 4];
            for (int y = 0; y < H; y++)
            {
                int o = y * W * 4;
                for (int x = 0; x < W; x++)
                {
                    int i = o + x * 4;
                    row[x * 4] = D[i + 2]; row[x * 4 + 1] = D[i + 1]; row[x * 4 + 2] = D[i]; row[x * 4 + 3] = 255;
                }
                Marshal.Copy(row, 0, new IntPtr(bd.Scan0.ToInt64() + (long)y * bd.Stride), W * 4);
            }
            bmp.UnlockBits(bd);
            return bmp;
        }

        public void SavePng(string path)
        {
            using (Bitmap b = ToBitmap()) b.Save(path, ImageFormat.Png);
        }

        public void SaveJpg(string path, long quality)
        {
            using (Bitmap b = ToBitmap())
            {
                ImageCodecInfo codec = null;
                foreach (ImageCodecInfo c in ImageCodecInfo.GetImageEncoders()) if (c.MimeType == "image/jpeg") codec = c;
                EncoderParameters ep = new EncoderParameters(1);
                ep.Param[0] = new EncoderParameter(System.Drawing.Imaging.Encoder.Quality, quality);
                b.Save(path, codec, ep);
            }
        }

        public static Img Load(string path)
        {
            using (Bitmap b = new Bitmap(path)) return FromBitmap(b);
        }

        public Img Crop(int x, int y, int w, int h)
        {
            byte[] d = new byte[w * h * 4];
            for (int yy = 0; yy < h; yy++)
                Buffer.BlockCopy(D, ((y + yy) * W + x) * 4, d, yy * w * 4, w * 4);
            return new Img(w, h, d);
        }
    }

    public class Adb
    {
        public string Exe;
        public string Serial = "127.0.0.1:5555";

        public static string Find(string baseDir)
        {
            // RB_ADB env var overrides (e.g. macOS: /opt/homebrew/bin/adb)
            string env = Environment.GetEnvironmentVariable("RB_ADB");
            if (!string.IsNullOrEmpty(env) && File.Exists(env)) return env;
            string[] cands = {
                // BlueStacks Air: its own hd-adb first (confirmed working 2026-12-03 once the ADB toggle was on)
                "/Applications/BlueStacks.app/Contents/MacOS/hd-adb",
                "/opt/homebrew/bin/adb", "/usr/local/bin/adb",
                @"C:\Program Files\BlueStacks_nxt\HD-Adb.exe",
                @"C:\Program Files\BlueStacks_nxt\adb.exe",
                @"C:\Program Files\BlueStacks\HD-Adb.exe",
                Path.Combine(baseDir, "adb.exe")
            };
            foreach (string c in cands) if (File.Exists(c)) return c;
            return null;
        }

        public byte[] RunBytes(string args, int timeoutMs)
        {
            ProcessStartInfo psi = new ProcessStartInfo(Exe, args);
            psi.UseShellExecute = false;
            psi.RedirectStandardOutput = true;
            psi.RedirectStandardError = true;
            psi.CreateNoWindow = true;
            Process p = Process.Start(psi);
            MemoryStream ms = new MemoryStream();
            Thread t = new Thread(delegate () { try { p.StandardOutput.BaseStream.CopyTo(ms); } catch { } });
            t.IsBackground = true;
            t.Start();
            StringBuilder err = new StringBuilder();
            p.ErrorDataReceived += delegate (object s, DataReceivedEventArgs e) { if (e.Data != null) lock (err) err.AppendLine(e.Data); };
            p.BeginErrorReadLine();
            if (!p.WaitForExit(timeoutMs)) { try { p.Kill(); } catch { } }
            t.Join(3000);
            try { p.Dispose(); } catch { }
            LastErr = err.ToString();
            return ms.ToArray();
        }

        public string LastErr = "";

        public string Run(string args, int timeoutMs)
        {
            byte[] b = RunBytes(args, timeoutMs);
            return Encoding.UTF8.GetString(b) + LastErr;
        }

        public string Connect()
        {
            return Run("connect " + Serial, 10000).Trim();
        }

        public Img Screencap()
        {
            Img im = ScreencapOnce();
            if (im == null) { Connect(); Thread.Sleep(1500); im = ScreencapOnce(); }
            return im;
        }

        Img ScreencapOnce()
        {
            byte[] b = RunBytes("-s " + Serial + " exec-out screencap", 10000);
            if (b.Length >= 16)
            {
                int w = BitConverter.ToInt32(b, 0), h = BitConverter.ToInt32(b, 4);
                if (w > 0 && h > 0 && w < 5000 && h < 5000)
                {
                    long hdr = (long)b.Length - (long)w * h * 4;
                    if (hdr == 12 || hdr == 16)
                    {
                        byte[] d = new byte[w * h * 4];
                        Buffer.BlockCopy(b, (int)hdr, d, 0, w * h * 4);
                        return new Img(w, h, d);
                    }
                }
            }
            // fallback: PNG
            byte[] png = RunBytes("-s " + Serial + " exec-out screencap -p", 15000);
            if (png.Length > 100)
            {
                try
                {
                    using (MemoryStream ms = new MemoryStream(png))
                    using (Bitmap bmp = new Bitmap(ms)) return Img.FromBitmap(bmp);
                }
                catch { }
            }
            return null;
        }

        public void Tap(int x, int y)
        {
            Run("-s " + Serial + " shell input swipe " + x + " " + y + " " + x + " " + y + " 90", 8000);
        }

        public void Swipe(int x1, int y1, int x2, int y2, int ms)
        {
            Run("-s " + Serial + " shell input swipe " + x1 + " " + y1 + " " + x2 + " " + y2 + " " + ms, 8000 + ms);
        }


        public static bool ArInstallIsResumed(string activities)
        {
            const string component = "com.netmarble.nanakr/com.google.ar.core.InstallActivity";
            // Prefer the top-resumed activity over legacy per-stack records.
            foreach (string name in new string[] { "topResumedActivity", "mResumedActivity" })
                foreach (string line in activities.Split('\n'))
                    if (System.Text.RegularExpressions.Regex.IsMatch(line, @"^\s*" + name + @"\s*[:=]"))
                        // 12-10: 플레이 스토어가 다시 켜져 있으면 게임 안 창 대신 스토어의 "Google Play Services for AR" 설치 페이지
                        // (com.android.vending/...SystemServicesActivity)로 넘어간다 → 봇은 스토어를 쓸 일이 없으니 스토어 화면이면 같이 뒤로가기.
                        return System.Text.RegularExpressions.Regex.IsMatch(line,
                            @"\s(" + System.Text.RegularExpressions.Regex.Escape(component) + @"|com\.android\.vending/\S+)(?=\s|})");
            return false;
        }

        public bool DismissArInstaller()
        {
            if (!ArInstallIsResumed(Run("-s " + Serial + " shell dumpsys activity activities", 5000))) return false;
            Key(4);
            Log.W("AR install activity dismissed");
            return true;
        }

        public void Key(int code)
        {
            Run("-s " + Serial + " shell input keyevent " + code, 8000);
        }
    }

    public static class Log
    {
        public static string PathLog;
        static object lk = new object();
        public static void W(string msg)
        {
            string line = DateTime.Now.ToString("MM-dd HH:mm:ss") + "  " + msg;
            lock (lk)
            {
                Console.WriteLine(line);
                try { File.AppendAllText(PathLog, line + Environment.NewLine, Encoding.UTF8); } catch { }
            }
        }
    }

}
