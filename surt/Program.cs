using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Threading;
using System.Globalization;

namespace RatBot
{
    public partial class Program
    {
        static string StatePath { get { return Path.Combine(Dir, "run.state"); } }
        static readonly object stateLock = new object();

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
                var vision = new LoopVision();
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
            bool recover = args.Length == 2 && args[0] == "serve" && args[1] == "recover";
            if (!recover && (args.Length > 1 || args.Length == 1 && args[0] != "serve")) return 1;
            using (var owner = new FileStream(Path.Combine(Dir, "serve.lock"), FileMode.OpenOrCreate,
                FileAccess.ReadWrite, FileShare.ReadWrite))
            {
                try { owner.Lock(0, 1); }
                catch (IOException) { Log.W("server already active in this worktree"); return 76; }
                return ServeRun(recover);
            }
        }

        static int ServeRun(bool recover)
        {
            if (!recover) File.Delete(StatePath);
            if (!ConnectDevice()) return 1;
            File.WriteAllText(Path.Combine(Dir, "serve.pid"), Process.GetCurrentProcess().Id.ToString(CultureInfo.InvariantCulture));
            try
            {
                if (recover && File.Exists(StatePath))
                {
                    if (PendingStop()) File.Delete(StatePath);
                    else StartRun(0, 0, false, File.ReadAllText(StatePath));
                }
                Serve();
            }
            finally { File.Delete(Path.Combine(Dir, "serve.pid")); }
            return 0;
        }

        static bool PendingStop()
        {
            string path = Path.Combine(Dir, "cmd.txt");
            if (!File.Exists(path)) return false;
            foreach (string line in File.ReadAllLines(path))
                if (line.Trim() == "stop" || line.Trim() == "quit") return true;
            return false;
        }

        static void CancelRun()
        {
            lock (stateLock)
            {
                stopAuto = true;
                File.Delete(StatePath);
            }
        }

        static void StartRun(int loops, int maxFloor, bool resume, string checkpoint)
        {
            var battle = new BattleInput();
            SurtRun run = checkpoint == null ? new SurtRun(loops, maxFloor, battle, resume) :
                SurtRun.Restore(checkpoint, battle);
            stopAuto = false;
            RewardCapture.StartSession(Dir, checkpoint != null);
            SaveState(StatePath, run.Checkpoint());
            autoThread = new Thread(delegate() {
                try { Run(run, battle, resume || checkpoint != null, new RunIO()); }
                catch (Exception ex) { Log.W("run stopped: " + ex); }
                finally { lock (stateLock) File.Delete(StatePath); }
            });
            autoThread.IsBackground = true;
            autoThread.Start();
        }

        // Rename on the same filesystem so a process crash leaves a complete record.
        internal static void SaveState(string path, string state)
        {
            string tmp = path + ".tmp";
            File.WriteAllText(tmp, state);
            if (File.Exists(path)) File.Replace(tmp, path, null);
            else File.Move(tmp, path);
        }

        static string Exec(string line)
        {
            string[] args = line.Split(new char[] {' '}, StringSplitOptions.RemoveEmptyEntries);
            switch (args[0])
            {
                case "id": return args.Length > 1 ? "ID " + args[1] : "ID";
                case "stop": CancelRun(); return "stop requested";
                case "quit": CancelRun(); quit = true; return "bye";
                case "run":
                    int loops = 20, maxFloor = 1;
                    bool resume = args.Length > 3 && args[3] == "resume";
                    if (args.Length > 4 || args.Length > 3 && !resume || args.Length > 1 && !int.TryParse(args[1], out loops)
                        || args.Length > 2 && !int.TryParse(args[2], out maxFloor)
                        || loops < 1 || maxFloor < 1 || maxFloor > 3)
                        return "usage: run [positive count] [maxFloor 1-3] [resume]";
                    if (autoThread != null && autoThread.IsAlive) return "already running";
                    StartRun(loops, maxFloor, resume, null);
                    return "run started " + loops + " maxFloor=" + maxFloor;
                default: return "unknown command";
            }
        }

        // SurtRun alone gates battle decisions by stage and floor. The adapter
        // keeps the gesture from that single decision for this frame.
        internal sealed class BattleInput : ISurtStrategy
        {
            readonly SurtStrategy strategy = new SurtStrategy { AllowSwipe = true };
            public SurtAct Gesture;
            public string LastReason { get { return strategy.LastReason; } }

            public Point? Decide(Scene scene)
            {
                Gesture = strategy.DecideAct(scene);
                if (Gesture == null) return null;
                return new Point(Gesture.X, Gesture.Y);
            }
        }

        internal sealed class RunIO
        {
            public Func<Img> Capture = Grab;
            public Action<Img, string> WritePng = (image, path) => image.SavePng(path);
            public Func<bool> DismissAr = () => A.DismissArInstaller();
            public Action<int> Wait = Thread.Sleep;
            public Func<long> Now;
            public Action<Img, int, string, string> RecordRewards = (frame, floor, outcome, attempt) =>
                RewardCapture.Save(Dir, frame, "surt", floor, outcome, attempt);
            public Action<Point, SurtAct> Send = delegate(Point p, SurtAct gesture)
            {
                if (gesture != null && gesture.Swipe) A.Swipe(p.X, p.Y, gesture.X2, gesture.Y2, 900);
                else A.Tap(p.X, p.Y);
            };

            public RunIO()
            {
                var clock = Stopwatch.StartNew();
                Now = () => clock.ElapsedMilliseconds;
            }
        }

        internal static void Run(SurtRun run, BattleInput battle, bool resume, RunIO io)
        {
            string saved = run.Checkpoint();
            var vision = new LoopVision();
            if (resume) vision.AssumeFloor(run.ExpectedFloor);
            var watch = new RunWatch();
            long nextWake = 0, nextArCheck = 0, checkArUntil = resume ? 45000 : -1;
            Img lastFrame = null;
            string observed = "no capture";
            int errors = 0;
            watch.Observe(run.StageName, null, 0);
            while (!stopAuto && run.Finished == null && !watch.Expired(io.Now()))
            {
                long now = io.Now();
                if (watch.NeedNotice(now))
                {
                    Log.W("still waiting in " + run.StageName + ": " + observed);
                    if (lastFrame != null) SaveLoopFrame(io, lastFrame, "waiting");
                }
                try
                {
                    Scene scene = null;
                    if (now < checkArUntil && now >= nextArCheck)
                    {
                        nextArCheck = now + 2000;
                        if (!stopAuto && io.DismissAr()) scene = new Scene { Screen = Screen.ArInstall };
                    }
                    if (scene == null)
                    {
                        Img frame = io.Capture();
                        if (frame == null || frame.W != Layout.Width || frame.H != Layout.Height)
                            throw new InvalidDataException(frame == null ? "no capture" : "unexpected capture size " + frame.W + "x" + frame.H);
                        lastFrame = frame;
                        scene = vision.Read(frame);
                    }

                    now = io.Now();
                    if (stopAuto || watch.Expired(now)) break;
                    battle.Gesture = null;
                    string beforeStep = run.Checkpoint();
                    bool wasFighting = run.StageName == "Fight" || run.StageName == "Enter";
                    int rewardFloor = run.ExpectedFloor;
                    if (wasFighting && (scene.Screen == Screen.Victory || scene.Screen == Screen.Defeat))
                        io.RecordRewards(lastFrame, rewardFloor,
                            scene.Screen == Screen.Victory ? "win" : "lose", RewardCapture.Attempt(beforeStep));
                    Point? action = run.Step(scene, now);
                    if (wasFighting && run.StageName == "Return" && scene.Screen != Screen.Victory && scene.Screen != Screen.Defeat)
                        io.RecordRewards(lastFrame, rewardFloor, "unknown", RewardCapture.Attempt(beforeStep));
                    lock (stateLock)
                    {
                        if (stopAuto) break;
                        if (run.Finished != null) { File.Delete(StatePath); break; }
                        string current = run.Checkpoint();
                        if (current != saved)
                        {
                            SaveState(StatePath, current);
                            saved = current;
                        }
                    }
                    if (scene.PowerSave && now >= nextWake)
                    {
                        action = new Point(540, 960);
                        nextWake = now + 5000;
                    }
                    if (scene.Screen == Screen.ArInstall) checkArUntil = now + 5000;
                    if (scene.Screen == Screen.Battle) checkArUntil = -1;
                    observed = scene.Screen + " (" + scene.Why + ")";
                    if (scene.Screen == Screen.Battle) observed += " " + battle.LastReason;
                    watch.Observe(run.StageName, scene.Floor == run.ExpectedFloor ? scene : null, now);
                    if (action.HasValue && !stopAuto)
                    {
                        Point p = action.Value;
                        SurtAct gesture = battle.Gesture;
                        bool swipe = gesture != null && gesture.Swipe;
                        Rectangle bounds = new Rectangle(0, 0, Layout.Width, Layout.Height);
                        if (!bounds.Contains(p) || (swipe && !bounds.Contains(gesture.X2, gesture.Y2)))
                        {
                            SaveLoopFrame(io, lastFrame, scene.Screen.ToString());
                            Log.W("run stopped: uncalibrated action for " + scene.Screen);
                            return;
                        }
                        if (scene.Screen == Screen.FloorEntry) checkArUntil = now + 45000;
                        io.Send(p, gesture);
                    }
                    errors = 0;
                }
                catch (Exception ex)
                {
                    if (ex is ThreadAbortException || ex is OutOfMemoryException || ex is AccessViolationException) throw;
                    // Delivery of the last gesture may be ambiguous. The next
                    // attempt always starts with a new capture and the same run.
                    errors++;
                    observed = ex.GetType().Name + ": " + ex.Message;
                    if (errors == 1 || errors % 10 == 0) Log.W("retry after " + observed + " (" + errors + ")");
                    run.Step(new Scene { Screen = Screen.Unknown }, now);
                }
                io.Wait(errors > 0 ? 2000 : 1000);
            }
            if (!stopAuto && run.Finished == null)
            {
                if (lastFrame != null) SaveLoopFrame(io, lastFrame, "timeout");
                Log.W("recovery limit in " + run.StageName + ", last observation " + observed);
            }
            Log.W("run stopped: " + (run.Finished ?? (stopAuto ? "requested" : "recovery limit")));
        }

        static void SaveLoopFrame(RunIO io, Img frame, string reason)
        {
            try
            {
                string folder = Path.Combine(Dir, "frames");
                Directory.CreateDirectory(folder);
                string path = Path.Combine(folder, "loop_" + DateTime.Now.ToString("yyyyMMdd_HHmmss_fff") + "_" + reason + ".png");
                try { io.WritePng(frame, path); }
                catch (Exception ex)
                {
                    Exception cause = ex.GetBaseException();
                    if (!(cause is DllNotFoundException || cause is EntryPointNotFoundException ||
                          cause is BadImageFormatException)) throw;
                    path = Path.ChangeExtension(path, ".bmp");
                    Log.W("PNG encoder unavailable, saving BMP: " + cause.Message);
                    SaveDiagnosticBmp(frame, path);
                }
                Log.W("saved " + path);
            }
            catch (IOException ex) { Log.W("capture save failed: " + ex.Message); }
            catch (UnauthorizedAccessException ex) { Log.W("capture save failed: " + ex.Message); }
            catch (System.Runtime.InteropServices.ExternalException ex) { Log.W("capture save failed: " + ex.Message); }
        }

        // Uncompressed 32-bit BMP needs no native encoder. Negative height
        // stores scan lines top to bottom, in the same order as the capture.
        static void SaveDiagnosticBmp(Img frame, string path)
        {
            byte[] row = new byte[frame.W * 4];
            int bytes = row.Length * frame.H;
            using (var writer = new BinaryWriter(File.Create(path)))
            {
                writer.Write((ushort)0x4d42);
                writer.Write(54 + bytes);
                writer.Write(0);
                writer.Write(54);
                writer.Write(40);
                writer.Write(frame.W);
                writer.Write(-frame.H);
                writer.Write((ushort)1);
                writer.Write((ushort)32);
                writer.Write(0);
                writer.Write(bytes);
                writer.Write(new byte[16]); // resolution and palette counts
                for (int y = 0; y < frame.H; y++)
                {
                    int offset = y * row.Length;
                    for (int x = 0; x < row.Length; x += 4)
                    {
                        row[x] = frame.D[offset + x + 2];
                        row[x + 1] = frame.D[offset + x + 1];
                        row[x + 2] = frame.D[offset + x];
                    }
                    writer.Write(row);
                }
            }
        }
    }
}
