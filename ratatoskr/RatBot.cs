using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Threading;

namespace RatBot
{
    public partial class Program
    {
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
            if (!ConnectDevice()) return 1;
            string mode = args.Length > 0 ? args[0] : "serve";
            if (mode == "serve")
            {
                // "serve recover" (tools/supervise.sh, after the server vanished): resume the checkpointed run
                string st = args.Length > 1 && args[1] == "recover" ? ReadState() : null;
                if (st != null)
                {
                    string[] q = st.Split(' ');
                    if (q.Length >= 4 && int.Parse(q[0]) > 0)
                    {
                        Log.W("RECOVER from run.state: " + st);
                        Log.W("recover -> " + Exec("run " + q[0] + " " + q[1] + " " + q[2] + " " + q[3]));
                    }
                }
                Serve();
            }
            else if (mode == "auto")
            {
                int loops = args.Length > 1 ? int.Parse(args[1]) : 20;
                RunAuto(loops);
            }
            Log.W("RatBot exit");
            return 0;
        }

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
                resumeFails = p.Length > 4 ? int.Parse(p[4]) : 0;   // recover: keep the 3-fails-in-a-row count
                if (autoThread != null && autoThread.IsAlive) return "already running";
                stopAuto = false;
                autoThread = new Thread(delegate () { try { RunAuto(loops); } catch (Exception ex) { Log.W("RUN EXC " + ex); } });
                autoThread.IsBackground = true;
                autoThread.Start();
                return "run started " + loops;
            }
            if (c == "stop") { stopAuto = true; ClearState(); return "stop requested"; }
            if (c == "quit") { quit = true; stopAuto = true; ClearState(); return "bye"; }
            if (c == "reload")
            {
                stopAuto = true;
                bool unix = Environment.OSVersion.Platform == PlatformID.Unix || Environment.OSVersion.Platform == PlatformID.MacOSX;
                ProcessStartInfo psi = unix
                    ? new ProcessStartInfo("/bin/bash", "'" + Path.Combine(Dir, "tools", "reload.sh") + "'")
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
