using System;
using System.IO;
using System.Text;
using System.Threading;

namespace RatBot
{
    public partial class Program
    {
        public static string Dir;
        public static Adb A;
        static volatile bool quit = false;

        static bool ConnectDevice()
        {
            A = new Adb();
            A.Exe = Adb.Find(Dir);
            string ser = Environment.GetEnvironmentVariable("RB_SERIAL");   // e.g. BlueStacks Air may use another port
            if (!string.IsNullOrEmpty(ser)) A.Serial = ser;
            if (A.Exe == null) { Log.W("ERROR: adb not found (BlueStacks HD-Adb.exe)"); Thread.Sleep(15000); return false; }
            Log.W("adb: " + A.Exe);
            Log.W("connect: " + A.Connect());
            return true;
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

    }
}
