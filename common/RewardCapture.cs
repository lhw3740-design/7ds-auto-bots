using System;
using System.Diagnostics;
using System.IO;
using System.Security.Cryptography;
using System.Text;

namespace RatBot
{
    // Capture before acknowledging a result. The pending receipt survives OCR/runtime failures.
    internal static class RewardCapture
    {
        static string session;
        internal static void StartSession(string folder, bool recover)
        {
            string path = Path.Combine(folder, "reward-session.txt");
            session = recover && File.Exists(path) ? File.ReadAllText(path).Trim() : Guid.NewGuid().ToString("N");
            File.WriteAllText(path, session);
        }

        internal static string Attempt(string checkpoint)
        {
            using (var sha = SHA256.Create())
                return (session ?? "offline") + "-" + BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes(checkpoint))).Replace("-", "");
        }

        static string Quote(string text) { return "\"" + text.Replace("\\", "\\\\").Replace("\"", "\\\"") + "\""; }
        internal static void Save(string folder, Img image, string boss, int floor, string outcome, string attempt)
        {
            if (image == null) return;
            try
            {
                string pending = Path.Combine(folder, "reward-pending");
                Directory.CreateDirectory(pending);
                string path = Path.Combine(pending, attempt + ".png");
                string receipt = Path.ChangeExtension(path, ".json");
                if (!File.Exists(path)) image.SavePng(path);
                // Values are controlled IDs/numbers, never UI strings or arbitrary paths.
                if (!File.Exists(receipt)) File.WriteAllText(receipt,
                    "{\"boss\":\"" + boss + "\",\"floor\":" + floor + ",\"outcome\":\"" + outcome +
                    "\",\"attempt\":\"" + attempt + "\"}", Encoding.UTF8);
                string root = Path.GetFullPath(Path.Combine(folder, ".."));
                string script = Path.Combine(root, "tools", "reward_report.py");
                string python = Environment.GetEnvironmentVariable("RB_PYTHON");
                if (string.IsNullOrEmpty(python))
                {
                    python = Path.Combine(root, ".venv", "bin", "python3");
                    if (!File.Exists(python)) python = "python3";
                }
                var info = new ProcessStartInfo(python, Quote(script) + " --drain " + Quote(folder));
                info.UseShellExecute = false;
                // Inherit stdout/stderr: no redirected pipe can deadlock the bot.
                using (var process = Process.Start(info))
                {
                    if (!process.WaitForExit(45000)) { process.Kill(); Log.W("reward analysis timeout; pending evidence retained"); }
                    else if (process.ExitCode != 0) Log.W("reward analysis failed; pending evidence retained: " + pending);
                }
            }
            catch (Exception ex) { Log.W("reward capture needs review: " + ex.Message); }
        }
    }
}
