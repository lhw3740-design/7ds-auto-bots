// RatBot - Ratatoskr demon battle helper (C# 5 / .NET Framework 4)
// Build: see build_and_run.bat (uses Windows built-in csc.exe)
using System;
using System.Collections.Generic;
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
                // BlueStacks Air: try its own hd-adb first (Homebrew adb 37.x connected but shell/install
                // failed with "error: closed" on 2026-12-03; hd-adb not yet confirmed working either)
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

    public partial class Program
    {
        public static string Dir;
        public static Adb A;
        static volatile bool quit = false;

        static int Main(string[] args)
        {
            Dir = AppDomain.CurrentDomain.BaseDirectory;
            Log.PathLog = Path.Combine(Dir, "log.txt");
            Directory.CreateDirectory(Path.Combine(Dir, "frames"));
            Console.OutputEncoding = Encoding.UTF8;
            Log.W("RatBot start, args=" + string.Join(" ", args));
            if (args.Length > 0 && args[0] == "test")
            {
                for (int i = 1; i < args.Length; i++)
                {
                    Img im = Img.Load(args[i]);
                    Console.WriteLine(Path.GetFileName(args[i]) + ": " + DescribeFrame(im));
                    string fp = Environment.GetEnvironmentVariable("RB_FP");
                    if (fp != null) { Floor = int.Parse(fp.Split(',')[0]); Phase = int.Parse(fp.Split(',')[1]); Scene dsc = See(im); string bb = Environment.GetEnvironmentVariable("RB_BOSS"); if (bb != null) dsc.Boss = int.Parse(bb); Console.WriteLine("  decide: " + Decide(dsc)); }
                }
                return 0;
            }
            A = new Adb();
            A.Exe = Adb.Find(Dir);
            string ser = Environment.GetEnvironmentVariable("RB_SERIAL");   // e.g. BlueStacks Air may use another port
            if (!string.IsNullOrEmpty(ser)) A.Serial = ser;
            if (A.Exe == null) { Log.W("ERROR: adb not found (BlueStacks HD-Adb.exe)"); Thread.Sleep(15000); return 1; }
            Log.W("adb: " + A.Exe);
            Log.W("connect: " + A.Connect());
            string mode = args.Length > 0 ? args[0] : "serve";
            if (mode == "serve") Serve();
            else if (mode == "auto")
            {
                int loops = args.Length > 1 ? int.Parse(args[1]) : 20;
                RunAuto(loops);
            }
            Log.W("RatBot exit");
            return 0;
        }

        // ---------------- harness: command file loop ----------------
        static void Serve()
        {
            string cmdPath = Path.Combine(Dir, "cmd.txt");
            string outPath = Path.Combine(Dir, "out.txt");
            File.WriteAllText(Path.Combine(Dir, "status.txt"), "serving " + DateTime.Now.ToString("s"));
            Log.W("serve: waiting for cmd.txt");
            while (!quit)
            {
                try
                {
                    if (File.Exists(cmdPath))
                    {
                        string[] lines = File.ReadAllLines(cmdPath);
                        bool complete = lines.Length > 0 && lines[lines.Length - 1].Trim() == "end";
                        if (!complete) { Thread.Sleep(300); continue; }
                        File.Delete(cmdPath);
                        StringBuilder sb = new StringBuilder();
                        foreach (string raw in lines)
                        {
                            string line = raw.Trim();
                            if (line.Length == 0 || line == "end") continue;
                            string res;
                            try { res = Exec(line); } catch (Exception ex) { res = "EXC " + ex.Message; }
                            sb.AppendLine("> " + line);
                            if (res.Length > 0) sb.AppendLine(res);
                        }
                        sb.AppendLine("DONE " + DateTime.Now.ToString("HH:mm:ss.fff"));
                        File.WriteAllText(outPath, sb.ToString(), Encoding.UTF8);
                    }
                }
                catch (Exception ex) { Log.W("serve err: " + ex.Message); }
                Thread.Sleep(250);
            }
        }

        static Thread autoThread;
        public static volatile bool stopAuto = false;

        static string Exec(string line)
        {
            string[] p = line.Split(new char[] { ' ' }, StringSplitOptions.RemoveEmptyEntries);
            string c = p[0].ToLowerInvariant();
            if (c == "id") return "ID " + (p.Length > 1 ? p[1] : "");
            if (c == "snap")
            {
                Img im = A.Screencap();
                if (im == null) return "snap FAILED " + A.LastErr;
                string name = p.Length > 1 ? p[1] : DateTime.Now.ToString("HHmmss");
                string fmt = p.Length > 2 ? p[2] : "png";
                string path = Path.Combine(Dir, "frames", name + (fmt == "jpg" ? ".jpg" : ".png"));
                if (fmt == "jpg") im.SaveJpg(path, 90); else im.SavePng(path);
                return "snap " + name + " " + im.W + "x" + im.H;
            }
            if (c == "tap") { A.Tap(int.Parse(p[1]), int.Parse(p[2])); return "ok"; }
            if (c == "swipe") { A.Swipe(int.Parse(p[1]), int.Parse(p[2]), int.Parse(p[3]), int.Parse(p[4]), p.Length > 5 ? int.Parse(p[5]) : 300); return "ok"; }
            if (c == "key") { A.Key(int.Parse(p[1])); return "ok"; }
            if (c == "sleep") { Thread.Sleep(int.Parse(p[1])); return ""; }
            if (c == "shell") { return A.Run("-s " + A.Serial + " shell " + line.Substring(6), 15000).Trim(); }
            if (c == "connect") return A.Connect();
            if (c == "detect")
            {
                Img im = A.Screencap();
                if (im == null) return "no frame";
                return DescribeFrame(im);
            }
            if (c == "auto")
            {
                int loops = p.Length > 1 ? int.Parse(p[1]) : 1;
                if (autoThread != null && autoThread.IsAlive) return "auto already running";
                stopAuto = false;
                autoThread = new Thread(delegate () { RunAuto(loops); });
                autoThread.IsBackground = true;
                autoThread.Start();
                return "auto started " + loops;
            }
            if (c == "fight")
            {
                int fl = p.Length > 1 ? int.Parse(p[1]) : 1;
                startPhase = p.Length > 2 ? int.Parse(p[2]) : 1;
                if (autoThread != null && autoThread.IsAlive) return "already running";
                stopAuto = false;
                autoThread = new Thread(delegate () { try { string r = Fight(fl); Log.W("fight result: " + r); } catch (Exception ex) { Log.W("FIGHT EXC " + ex); } });
                autoThread.IsBackground = true;
                autoThread.Start();
                return "fight started floor " + fl;
            }
            if (c == "sel") { presetSel = p.Length > 1 ? p[1] : ""; return "presetSel=" + presetSel; }
            if (c == "giveup") { GiveUp(); return "gave up"; }
            if (c == "potion") { UsePotion(); return "potion"; }
            if (c == "run")
            {
                int loops = p.Length > 1 ? int.Parse(p[1]) : 1;
                resumeFloor = p.Length > 2 ? int.Parse(p[2]) : 0;
                resumePhase = p.Length > 3 ? int.Parse(p[3]) : 1;
                if (autoThread != null && autoThread.IsAlive) return "already running";
                stopAuto = false;
                autoThread = new Thread(delegate () { try { RunAuto(loops); } catch (Exception ex) { Log.W("RUN EXC " + ex); } });
                autoThread.IsBackground = true;
                autoThread.Start();
                return "run started " + loops;
            }
            if (c == "stop") { stopAuto = true; return "stop requested"; }
            if (c == "quit") { quit = true; stopAuto = true; return "bye"; }
            if (c == "reload")
            {
                stopAuto = true;
                bool unix = Environment.OSVersion.Platform == PlatformID.Unix || Environment.OSVersion.Platform == PlatformID.MacOSX;
                ProcessStartInfo psi = unix
                    ? new ProcessStartInfo("/bin/bash", "-c \"nohup bash '" + Path.Combine(Dir, "dev_serve.sh") + "' > /dev/null 2>&1 &\"")
                    : new ProcessStartInfo("cmd.exe", "/c start \"RatBot\" \"" + Path.Combine(Dir, "dev_serve.bat") + "\"");
                psi.UseShellExecute = false; psi.CreateNoWindow = true; psi.WorkingDirectory = Dir;
                Process.Start(psi);
                quit = true;
                return "reloading";
            }
            return "unknown command";
        }
    }
}
