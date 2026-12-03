using System;
using System.Drawing;
using System.IO;
using System.Threading;

namespace RatBot
{
    public partial class Program
    {
        static readonly SurtVision vision = new SurtVision();

        static int Main(string[] args)
        {
            Dir = AppDomain.CurrentDomain.BaseDirectory;
            Log.PathLog = Path.Combine(Dir, "log.txt");
            if (args.Length > 0 && args[0] == "test")
            {
                ISurtStrategy strategy = new SurtStrategy();
                for (int i = 1; i < args.Length; i++)
                {
                    string path = args[i];
                    Scene scene = vision.Read(Img.Load(path));
                    Console.WriteLine("{0}: {1} floor={2} decision={3}", path, scene.Screen,
                        scene.Floor, scene.Screen == Screen.Battle ? strategy.Decide(scene) : null);
                }
                return 0;
            }
            if (args.Length > 1 || args.Length == 1 && args[0] != "serve") return 1;
            if (!ConnectDevice()) return 1;
            Serve();
            return 0;
        }

        static string Exec(string line)
        {
            string[] args = line.Split(new char[] {' '}, StringSplitOptions.RemoveEmptyEntries);
            switch (args[0])
            {
                case "id": return args.Length > 1 ? "ID " + args[1] : "ID";
                case "stop": stopAuto = true; return "stop requested";
                case "quit": stopAuto = quit = true; return "bye";
                case "run":
                    int loops = 20, maxFloor = 1;
                    if (args.Length > 3 || args.Length > 1 && !int.TryParse(args[1], out loops)
                        || args.Length > 2 && !int.TryParse(args[2], out maxFloor)
                        || loops < 1 || maxFloor < 1 || maxFloor > 3)
                        return "usage: run [positive count] [maxFloor 1-3]";
                    if (autoThread != null && autoThread.IsAlive) return "already running";
                    stopAuto = false;
                    autoThread = new Thread(delegate() {
                        try { Run(loops, maxFloor); }
                        catch (Exception ex) { Log.W("run stopped: " + ex); }
                    });
                    autoThread.IsBackground = true;
                    autoThread.Start();
                    return "run started " + loops + " maxFloor=" + maxFloor;
                default: return "unknown command";
            }
        }

        static void Run(int loops, int maxFloor)
        {
            SurtRun run = new SurtRun(loops, maxFloor, new SurtStrategy());
            DateTime deadline = DateTime.UtcNow.AddSeconds(60);
            DateTime checkArUntil = DateTime.MinValue;
            while (!stopAuto && run.Finished == null && DateTime.UtcNow < deadline)
            {
                if (DateTime.UtcNow < checkArUntil && A.DismissArInstaller()) continue;
                Img frame = Grab();
                if (frame != null && frame.W == Layout.Width && frame.H == Layout.Height)
                {
                    Scene scene = vision.Read(frame);
                    Point? action = run.Step(scene);
                    if (scene.Screen == Screen.Battle) checkArUntil = DateTime.MinValue;
                    if (action.HasValue && !stopAuto)
                    {
                        Point p = action.Value;
                        if (p.X < 0 || p.Y < 0 || p.X >= frame.W || p.Y >= frame.H)
                        {
                            Log.W("stop: uncalibrated action for " + scene.Screen);
                            return;
                        }
                        A.Tap(p.X, p.Y);
                        if (scene.Screen == Screen.FloorEntry) checkArUntil = DateTime.UtcNow.AddSeconds(45);
                        deadline = DateTime.UtcNow.AddSeconds(90);
                    }
                }
                Thread.Sleep(1000);
            }
            Log.W("run stopped: " + (run.Finished ?? (stopAuto ? "requested" : "screen/action timeout")));
        }
    }
}
