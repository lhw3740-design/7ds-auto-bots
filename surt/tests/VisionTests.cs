using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;

namespace RatBot
{
    class VisionTests
    {
        static string Slot(Scene scene, int i)
        {
            switch (scene.Slot[i])
            {
                case SlotKind.Empty: return "_";
                case SlotKind.Filled: return "X";
                case SlotKind.Lock: return "L";
                case SlotKind.Closed: return "x";
                case SlotKind.Fire: return "F";
                case SlotKind.Marker: return "M:" + scene.SlotType[i];
                default: return "?";
            }
        }

        static string Card(SurtCard card)
        {
            if (card == null) return "?";
            if (card.Empty) return "-";
            switch (card.Type)
            {
                case SkillType.Attack: return "A";
                case SkillType.Debuff: return "D";
                case SkillType.Heal: return "H";
                case SkillType.Ult: return "U";
                default: return "?";
            }
        }

        static string[] Read(string path)
        {
            Scene scene = new LoopVision().Read(Img.Load(path));
            var strategy = new SurtStrategy { TestMode = true };
            string slots = string.Join(",", Enumerable.Range(0, scene.Slot.Length).Select(i => Slot(scene, i)));
            string hand = string.Join(",", scene.Hand.Select(Card));
            Point? tap = scene.Screen == Screen.Battle ? strategy.Decide(scene) : null;
            return new[] { scene.Screen.ToString(), scene.Floor.ToString(), scene.Phase.ToString(),
                slots, hand, tap.HasValue ? tap.Value.X + "," + tap.Value.Y : "-" };
        }

        static bool Matches(string field, string expected, string actual)
        {
            if (expected == "*" || expected == actual) return true;
            if (field == "screen" && expected == "NotBattle") return actual != "Battle";
            if (field != "slots" && field != "hand") return false;
            string[] tokens = expected.Split(',');
            string[] values = actual.Split(',');
            return tokens.Length == values.Length &&
                tokens.Select((t, i) => t.Trim() == "*" || t.Trim() == values[i]).All(match => match);
        }

        static int Main(string[] args)
        {
            string labels = args.Length > 0 ? args[0] : "tests/vision_labels.txt";
            string frames = args.Length > 1 ? args[1] : "frames";
            string[] fields = { "screen", "floor", "phase", "slots", "hand", "decision" };
            int pass = 0, fail = 0, skip = 0;
            foreach (string line in File.ReadLines(labels))
            {
                string row = line.Trim();
                if (row.Length == 0 || row.StartsWith("#")) continue;
                string[] parts = row.Split('|').Select(p => p.Trim()).ToArray();
                try
                {
                    if (parts.Length != fields.Length + 1 || parts[0].Length == 0)
                        throw new FormatException("Expected filename and six label fields");
                    string path = Path.Combine(frames, parts[0]);
                    if (!File.Exists(path))
                    {
                        Console.WriteLine("SKIP {0} (missing frame)", parts[0]);
                        skip++;
                        continue;
                    }
                    string[] actual = Read(path);
                    var differences = new List<string>();
                    for (int i = 0; i < fields.Length; i++)
                        if (!Matches(fields[i], parts[i + 1], actual[i]))
                            differences.Add(fields[i] + " expected=" + parts[i + 1] + " actual=" + actual[i]);
                    bool ok = differences.Count == 0;
                    Console.WriteLine("{0} {1} | {2}{3}", ok ? "PASS" : "FAIL", parts[0],
                        string.Join(" | ", actual), ok ? "" : " :: " + string.Join("; ", differences));
                    if (ok) pass++;
                    else fail++;
                }
                catch (Exception ex)
                {
                    Console.WriteLine("FAIL {0} | {1}", row, ex.Message);
                    fail++;
                }
            }
            Console.WriteLine("VisionTests PASS={0} FAIL={1} SKIP={2}", pass, fail, skip);
            return fail == 0 ? 0 : 1;
        }
    }
}
