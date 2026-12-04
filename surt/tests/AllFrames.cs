using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;

namespace RatBot
{
    // Read a fixed inventory even if the capture owner is still adding frames.
    class AllFrames
    {
        static int Main(string[] args)
        {
            string[] paths = Directory.GetFiles(args[0]).Where(p =>
                new[] { ".jpg", ".jpeg", ".png", ".bmp" }.Contains(Path.GetExtension(p).ToLowerInvariant()))
                .OrderBy(p => p, StringComparer.Ordinal).ToArray();
            if (paths.Length == 0) { Console.Error.WriteLine("No frames: " + args[0]); return 1; }
            var counts = new SortedDictionary<Screen, int>();
            var vision = new LoopVision();
            int failed = 0;
            foreach (string path in paths)
            {
                try
                {
                    Img frame = Img.Load(path);
                    if (frame.W != Layout.Width || frame.H != Layout.Height)
                        throw new InvalidDataException("expected 1080x1920");
                    Scene scene = vision.Read(frame);
                    Console.WriteLine("{0}\t{1}\t{2}\t{3}", Path.GetFileName(path), scene.Screen, scene.Floor, scene.Why);
                    int n;
                    counts.TryGetValue(scene.Screen, out n);
                    counts[scene.Screen] = n + 1;
                }
                catch (Exception e) { failed++; Console.Error.WriteLine(path + ": " + e.Message); }
            }
            Console.WriteLine("Scanned {0} frames, errors={1}. {2}", paths.Length, failed,
                string.Join(", ", counts.Select(kv => kv.Key + "=" + kv.Value)));
            return failed == 0 ? 0 : 1;
        }
    }
}
