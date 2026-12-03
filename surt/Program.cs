using System;
using System.Drawing;
using System.IO;
using System.Threading;

namespace RatBot
{
    public partial class Program
    {
        static readonly LoopVision vision = new LoopVision();

        static int Main(string[] args)
        {
            Dir = AppDomain.CurrentDomain.BaseDirectory;
            Log.PathLog = Path.Combine(Dir, "log.txt");
            if (args.Length > 0 && args[0] == "panel-key")
            {
                if (args.Length != 6) return 1;
                Img sample = Img.Load(args[1]);
                var rect = new Rectangle(int.Parse(args[2]), int.Parse(args[3]), int.Parse(args[4]), int.Parse(args[5]));
                if (rect.Width <= 0 || rect.Height <= 0 || !new Rectangle(0, 0, sample.W, sample.H).Contains(rect)) return 1;
                Console.WriteLine(LoopPanels.Digest(sample, rect));
                return 0;
            }
            if (args.Length > 0 && args[0] == "test")
            {
                SurtStrategy strategy = new SurtStrategy { TestMode = true, AllowSwipe = true };
                for (int i = 1; i < args.Length; i++)
                {
                    string path = args[i];
                    Scene scene = vision.Read(Img.Load(path));
                    Console.WriteLine("{0}: {1} floor={2} decision={3}", path, scene.Screen,
                        scene.Floor, scene.Screen == Screen.Battle ? strategy.DecideAct(scene) : null);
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
                    bool resume = args.Length > 3 && args[3] == "resume";
                    if (args.Length > 4 || args.Length > 3 && !resume || args.Length > 1 && !int.TryParse(args[1], out loops)
                        || args.Length > 2 && !int.TryParse(args[2], out maxFloor)
                        || loops < 1 || maxFloor < 1 || maxFloor > 3)
                        return "usage: run [positive count] [maxFloor 1-3] [resume]";
                    if (autoThread != null && autoThread.IsAlive) return "already running";
                    stopAuto = false;
                    autoThread = new Thread(delegate() {
                        try { Run(loops, maxFloor, resume); }
                        catch (Exception ex) { Log.W("run stopped: " + ex); }
                    });
                    autoThread.IsBackground = true;
                    autoThread.Start();
                    return "run started " + loops + " maxFloor=" + maxFloor;
                default: return "unknown command";
            }
        }

        // SurtRun alone gates battle decisions by stage and floor. The adapter
        // keeps the gesture from that single decision for this frame.
        sealed class BattleInput : ISurtStrategy
        {
            readonly SurtStrategy strategy = new SurtStrategy { AllowSwipe = true };
            public SurtAct Gesture;

            public Point? Decide(Scene scene)
            {
                Gesture = strategy.DecideAct(scene);
                if (Gesture == null) return null;
                return new Point(Gesture.X, Gesture.Y);
            }
        }

        static void Run(int loops, int maxFloor, bool resume)
        {
            BattleInput battle = new BattleInput();
            SurtRun run = new SurtRun(loops, maxFloor, battle, resume);
            if (resume) vision.AssumeFloor(1);   // 전투 화면엔 층 표시가 없다 → 이어 하기는 1층으로 본다
            Scene lastScene = null;
            Img lastFrame = null;
            DateTime nextWake = DateTime.MinValue;
            DateTime deadline = DateTime.UtcNow.AddSeconds(60);
            DateTime checkArUntil = resume ? DateTime.UtcNow.AddSeconds(45) : DateTime.MinValue;
            DateTime nextArCheck = DateTime.MinValue;
            while (!stopAuto && run.Finished == null && DateTime.UtcNow < deadline)
            {
                if (DateTime.UtcNow < checkArUntil && DateTime.UtcNow >= nextArCheck)
                {
                    nextArCheck = DateTime.UtcNow.AddSeconds(2);
                    if (A.DismissArInstaller()) { run.Step(new Scene { Screen = Screen.ArInstall }); Thread.Sleep(1000); continue; }
                }
                Img frame = Grab();
                if (frame != null && frame.W == Layout.Width && frame.H == Layout.Height)
                {
                    Scene scene = vision.Read(frame);
                    lastFrame = frame;
                    lastScene = scene;
                    if (scene.Screen == Screen.ArInstall)
                    {
                        run.Step(scene);
                        checkArUntil = DateTime.UtcNow.AddSeconds(5);
                        Thread.Sleep(1000);
                        continue;
                    }
                    battle.Gesture = null;
                    Point? action = null;
                    if (scene.PowerSave)
                    {
                        run.Step(new Scene { Screen = Screen.Unknown });
                        if (DateTime.UtcNow >= nextWake) action = new Point(540, 960);
                    }
                    else action = run.Step(scene);
                    if (scene.Screen == Screen.Battle) checkArUntil = DateTime.MinValue;
                    if (action.HasValue && !stopAuto)
                    {
                        Point p = action.Value;
                        SurtAct gesture = battle.Gesture;
                        bool swipe = gesture != null && gesture.Swipe;
                        Rectangle bounds = new Rectangle(0, 0, frame.W, frame.H);
                        if (!bounds.Contains(p) || (swipe && !bounds.Contains(gesture.X2, gesture.Y2)))
                        {
                            SaveLoopFrame(frame, scene.Screen.ToString());
                            Log.W("stop: uncalibrated action for " + scene.Screen);
                            return;
                        }
                        if (swipe) A.Swipe(p.X, p.Y, gesture.X2, gesture.Y2, 900)   /* 실전 2026-12-03: 400ms 드래그는 게임이 카드 이동으로 안 받음 */;
                        else A.Tap(p.X, p.Y);
                        if (scene.PowerSave) nextWake = DateTime.UtcNow.AddSeconds(5);
                        if (scene.Screen == Screen.FloorEntry) checkArUntil = DateTime.UtcNow.AddSeconds(45);
                        deadline = DateTime.UtcNow.AddSeconds(90);
                    }
                }
                Thread.Sleep(1000);
            }
            if (!stopAuto && run.Finished == null && lastFrame != null)
            {
                SaveLoopFrame(lastFrame, "timeout");
                Log.W("timeout waiting in " + run.StageName + ", last screen " + lastScene.Screen + " (" + lastScene.Why + ")");
            }
            Log.W("run stopped: " + (run.Finished ?? (stopAuto ? "requested" : "screen/action timeout")));
        }

        static void SaveLoopFrame(Img frame, string reason)
        {
            string folder = Path.Combine(Dir, "frames");
            Directory.CreateDirectory(folder);
            string path = Path.Combine(folder, "loop_" + DateTime.Now.ToString("yyyyMMdd_HHmmss_fff") + "_" + reason + ".png");
            frame.SavePng(path);
            Log.W("saved " + path);
        }
    }
}
