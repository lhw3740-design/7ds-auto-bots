// SurtVision: 수르트 & 태초의 불꽃 화면 인식 (C# 5, 1080x1920 세로).
// 기준값은 2026-12-03 BlueStacks Air에서 사용자가 직접 1층을 클리어할 때 찍은 프레임(surt/frames/w_*.png)에서 잡았다.
// codex 쪽 계약(surt/Contracts.cs: Screen, Scene.Screen/Floor, ISurtStrategy)에 맞춘다.
// Scene의 전투 필드는 이 파일의 partial Scene에 있다(Contracts.cs는 codex 담당이라 건드리지 않음).
using System;
using System.Text;
using System.IO;
using System.Collections.Generic;

namespace RatBot
{
    // 카드·슬롯의 스킬 타입. "스펠 오브 케나즈" 설명창(frames/w_0203)에 나온 5종 + 필살기.
    public enum SkillType { None, Attack, Buff, Debuff, Heal, Stance, Ult, Unknown }

    // 스킬 슬롯 4칸 상태.
    //  Empty  = 빈 칸(회색 테두리)
    //  Marker = 수르트 기믹 "스펠 오브 케나즈"가 미리 놓은 타입 카드 (이 칸에 다른 타입 스킬을 쓰면
    //           불의 심판 + 무스펠의 화염 피해, 버프·자세 해제, 폭발 부여. 필살기는 타입에 포함되지 않음)
    //  Fire   = 2페이즈에 놓이는 주황 불꽃 카드(의미 미확인, frames/w_0082·w_0138)
    //  Lock   = 빨간 자물쇠(봉인된 칸, frames/w_0205 4번 칸)
    //  Filled = 우리가 낸 카드
    public enum SlotKind { Empty, Marker, Fire, Lock, Filled, Unknown, Closed }   // Closed: 우리가 칸을 눌러 X로 잠근 칸(건너뜀)

    public class SurtCard
    {
        public int Index;          // 손패 칸 0..7
        public int X;              // 탭 x
        public SkillType Type;     // 오른쪽 위 원형 아이콘 색으로 판별
        public int Stars;          // 1..3 (필살기는 0)
        public bool Empty;
        public string Art = "?";   // 카드 그림 템플릿 라벨(cards_surt.txt). QUEEN_S2, NAS_S1 등
        public double ArtDist = 9;
        // 자세 해제 카드 [스킬 정보 화면 확인]: 퀸 철권 연격(1성부터), 나시엔스 베노머스 댄스(2성부터)
        public bool BreaksStance { get { return !Empty && Type != SkillType.Ult && (Art == "QUEEN_S2" || (Art == "NAS_S1" && Stars >= 2)); } }
        public bool DimSeal;       // 어둡기만 한 봉인 추정(연출로 화면 전체가 어두울 때와 구분 필요)
        public bool Sealed;        // 봉인(검게 잠김) 카드
        public bool Dim;           // 어두운 카드(사용 불가/봉인 추정)
        public bool Real { get { return !Empty && Type != SkillType.Unknown; } }
        public override string ToString()
        {
            if (Empty) return "-";
            string t = Type == SkillType.Attack ? "A" : Type == SkillType.Debuff ? "D" : Type == SkillType.Heal ? "H"
                : Type == SkillType.Buff ? "B" : Type == SkillType.Stance ? "S" : Type == SkillType.Ult ? "U" : "?";
            return t + (Stars > 1 ? Stars.ToString() : "") + (BreaksStance ? "!" : "") + (Dim ? "(d)" : "");
        }
    }

    public partial class Scene
    {
        // --- 전투(내 턴) 정보: Screen == Battle 일 때만 채운다 ---
        public int Phase;                                   // 1..3, 0 = 못 읽음
        public SurtCard[] Hand = new SurtCard[8];
        public SlotKind[] Slot = new SlotKind[4];
        public SkillType[] SlotType = new SkillType[4];    // Marker 칸의 지정 타입
        public int RedDebuff;     // 영웅 머리 위 빨간 디버프 아이콘(불꽃·폭발 등) 픽셀 수. 평소 0~90, 3페이즈 위기 900~1560
        public bool BossStance;   // 보스 버프 줄에 주황 자세(반격) 아이콘 [사용자: 자세 중 공격·어빌리티는 반격당함]
        public bool AbilityReady;                           // 조커 어빌리티 "다운 샷"(총 아이콘) 빨갛게 빛남
        public int RuneGreen;
        public bool RuneReady;                              // 왼쪽 룬 문양 버튼 활성(아직 활성 상태를 본 적 없음 → 추정)
        public int RuneSat, AbilityGlow;                    // 로그·보정용 원시값
        public bool StaminaBelowMax;   // 층 목록 상단 행동력 옆에 회복 타이머가 보임(= 최대치 239 미만)
        public bool PowerSave;                              // "호크를 깨워서 절전 모드 해제" 화면
        public string Why = "";                             // 화면 판별 근거(로그용)

        public int FilledCount { get { int n = 0; foreach (SlotKind k in Slot) if (k == SlotKind.Filled) n++; return n; } }
        public int OpenSlot
        {
            // 다음 카드가 들어갈 칸 = 왼쪽부터 첫 번째 빈 칸/지정 칸 (잠긴 칸은 건너뜀)
            get { for (int i = 0; i < 4; i++) if (Slot[i] == SlotKind.Empty || Slot[i] == SlotKind.Marker || Slot[i] == SlotKind.Fire) return i; return -1; }
        }

        public string BattleString()
        {
            StringBuilder sb = new StringBuilder();
            sb.Append("P" + Phase + " slots=[");
            for (int i = 0; i < 4; i++)
            {
                if (i > 0) sb.Append(",");
                SlotKind k = Slot[i];
                sb.Append(k == SlotKind.Empty ? "_" : k == SlotKind.Filled ? "X" : k == SlotKind.Closed ? "x" : k == SlotKind.Lock ? "L" : k == SlotKind.Fire ? "F"
                    : k == SlotKind.Marker ? "M:" + SlotType[i] : "?");
            }
            sb.Append("] hand=[");
            for (int i = 0; i < 8; i++) { if (i > 0) sb.Append(","); sb.Append(Hand[i] == null ? "?" : Hand[i].ToString()); }
            sb.Append("] red=" + RedDebuff + " stance=" + (BossStance ? "YES" : "no") + " ability=" + (AbilityReady ? "ready" : "cd") + "(" + AbilityGlow + ") rune=" + (RuneReady ? "ON" : "off") + "(" + RuneSat + ")");
            return sb.ToString();
        }
    }

    public class SurtVision
    {
        // ---------------- 좌표 (1080x1920) ----------------
        // 손패 8칸 중심 x. 타입 아이콘은 카드 중심 +50, y=1655 (frames/w_0044에서 측정)
        public static readonly int[] HandX = { 140, 257, 375, 493, 611, 729, 846, 964 };
        public const int HandY = 1760;
        // 스킬 슬롯 4칸 중심 (frames/w_0046·w_0072·w_0205 격자로 측정). 카드 영역 약 x±50, y 1390~1560
        public static readonly int[] SlotX = { 340, 475, 610, 745 };
        public const int SlotY = 1470;
        // 조커 어빌리티 "다운 샷" 총 아이콘 (재사용 대기 3턴). 준비되면 빨간 빛 + 은색 총
        public const int AbilityX = 535, AbilityY = 1310;
        // 왼쪽 룬 문양 버튼(사용자: 카드 선택창 왼쪽 위에 뜨는 버튼, 기능 미확인)
        public const int RuneX = 85, RuneY = 1330;
        // 페이즈 해골 3개(남은 페이즈만큼 밝게 빛남: P1=3, P2=2, P3=1)
        static readonly int[] SkullX = { 40, 105, 170 };
        const int SkullY = 262;
        // 층 목록: 현재 층 앞 하늘색 화살표 (x 50~105). 1층 y≈1355, 2층 ≈1045, 3층 ≈735 (frames/w_0229)
        static readonly int[] FloorArrowY = { 1355, 1045, 735 };

        public static System.Text.StringBuilder Dbg;   // 오프라인 보정용 원시값 기록(null이면 안 씀)
        public void AssumeFloor(int f) { lastListFloor = f; }
        int lastListFloor;   // 층 목록에서 마지막으로 본 현재 층 → 입장/전투 화면의 Floor로 쓴다(전투 화면엔 층 표시가 없음)

        public Scene Read(Img im)
        {
            Scene sc = new Scene();
            sc.Screen = Screen.Unknown;
            if (im == null || im.W != 1080 || im.H != 1920) { sc.Why = "size"; return sc; }

            if (IsPowerSave(im)) { sc.PowerSave = true; sc.Why = "powersave"; return sc; }
            if (IsKenazInfo(im)) { sc.Screen = Screen.Info; sc.Why = "kenaz-info"; sc.Floor = lastListFloor; return sc; }
            if (IsDefeat(im)) { sc.Screen = Screen.Defeat; sc.Why = "defeat"; sc.Floor = lastListFloor; return sc; }
            if (IsVictory(im)) { sc.Screen = Screen.Victory; sc.Why = "victory"; sc.Floor = lastListFloor; return sc; }
            int fl = FloorListFloor(im);
            if (fl > 0)
            {
                lastListFloor = fl; sc.Screen = Screen.FloorList; sc.Floor = fl; sc.Why = "floorlist";
                // 행동력이 최대(239) 미만이면 "01:41 212/239"처럼 타이머가 붙어 글자가 x≈207부터 시작, 이상이면 "400/239"가 x≈266부터
                // (frames/floorlist_f1_ready·floorlist_after_reset vs now·loop_..._140631). x 200~255의 밝은 글자로 판별
                sc.StaminaBelowMax = Count(im, 200, 78, 255, 112, 1, delegate (int r, int g, int b) { return r > 150 && b < 140 && Math.Abs(r - g) < 60; }) > 40;
                return sc;
            }
            if (fl < 0)
            {
                // 화살표 없는 층 목록 = 방금 깬 층 다음으로 못 가고 하단 버튼이 "초기화"인 상태(frames/w_0228).
                // SurtRun은 클리어 뒤 "다음 층(Floor=깬 층+1)이 보이는 목록" 또는 AllFloorsCleared에서 초기화를 누른다 →
                // 마지막으로 들어간 층 기준으로 맞춰 준다(가정, QUESTIONS.md Q4). 들어간 층을 모르면 0(루프는 기다리다 시간 초과로 멈춤).
                if (lastListFloor >= 3) { sc.Screen = Screen.AllFloorsCleared; sc.Floor = 0; }
                else { sc.Screen = Screen.FloorList; sc.Floor = lastListFloor > 0 ? lastListFloor + 1 : 0; }
                sc.Why = "floorlist-no-arrow(after clear, reset button)";
                return sc;
            }
            if (IsFloorEntry(im)) { sc.Screen = Screen.FloorEntry; sc.Floor = lastListFloor; sc.Why = "entry"; return sc; }
            if (IsPartyScreen(im)) { sc.Screen = Screen.PartyRegistration; sc.Why = "party"; return sc; }

            // 화면 전체가 하얗게/노랗게 번쩍이는 연출(frames/w_2888 입장 연출)은 전투 입력 화면이 아님
            if (Bright(im, 0, 300, 1080, 1300) > 170) { sc.Why = "flash"; return sc; }
            sc.Phase = ReadPhase(im);
            if (sc.Phase == 0) { sc.Why = "no-phase"; return sc; }
            sc.Floor = lastListFloor;
            // 전투 중. 손패가 보이고(아래 설명창·적 턴에 가려지지 않음) 슬롯 줄이 보일 때만 Battle(=입력 가능)
            for (int k = 0; k < 8; k++) sc.Hand[k] = ReadCard(im, k);
            int handOk = 0;
            // 어둡기만 한 카드는 같은 손패에 정상 카드(봉인 아님)가 있을 때만 봉인으로 인정 — 전부 어두우면 연출로 화면이 어두워진 것
            // (실전 12-04 15:27: 필살기 연출 중 전부 어두운 손패를 "전부 봉인"으로 읽고 카드 이동)
            {
                bool anyNormal = false;
                foreach (SurtCard c in sc.Hand) if (!c.Empty && c.Type != SkillType.Unknown && c.Type != SkillType.Heal && !c.Sealed) anyNormal = true;   // 회복만 밝은 경우도 연출(15:27:01)
                if (!anyNormal) foreach (SurtCard c in sc.Hand) if (c.DimSeal) { c.Type = SkillType.Unknown; c.Sealed = false; c.Dim = false; }
            }
            foreach (SurtCard c in sc.Hand) if (!c.Empty && c.Type != SkillType.Unknown) handOk++;
            int visible = 0;
            for (int i = 0; i < 4; i++)
            {
                SkillType t;
                sc.Slot[i] = ReadSlot(im, i, out t);
                sc.SlotType[i] = t;
                if (sc.Slot[i] != SlotKind.Unknown) visible++;
            }
            sc.BossStance = BossStance(im);
            sc.RedDebuff = Count(im, 140, 1130, 780, 1200, 2, delegate (int r, int g, int b) { return r > 200 && g < 60 && b < 60; });
            sc.AbilityGlow = AbilityGlow(im);
            // 준비 상태의 붉은 빛이 깜빡여 1,100~2,500 사이를 오감(실전 12-04 로그). 재사용 대기 중은 0~450 → 기준 700
            sc.AbilityReady = sc.AbilityGlow > 700;
            sc.RuneSat = RuneSaturation(im);
            // 회색 상태 채도 ~10~20(측정). 활성 상태는 아직 못 봤다 → 채도가 크게 오르면 활성으로 추정.
            // [사용자 플레이 2026-12-04 00:40, frames/rune_spell_heal_used.png] 룬 스펠 "회복의 형상"(아군 과열 해제 + 생명력 50% 회복)은
            // 버튼이 초록색으로 빛날 때 쓸 수 있다(초록 픽셀 58~66). 붉은 상태(빨강 116~160)는 "사용할 수 없는 상태"(frames/rune_unusable_msg.png).
            sc.RuneGreen = Count(im, 45, 1290, 125, 1370, 2, delegate (int r, int g, int b) { return g > 170 && r < 170 && g > b + 40; });
            sc.RuneReady = sc.RuneGreen >= 30;
            bool enemyTurn = EnemyTurnBanner(im);
            if (handOk >= 3 && visible == 4 && sc.OpenSlot >= 0 && !enemyTurn)
            {
                sc.Screen = Screen.Battle;
                sc.Why = "myturn";
            }
            else sc.Why = "battle-busy hand=" + handOk + " slots=" + visible + " enemy=" + enemyTurn;
            return sc;
        }

        // ---------------- 픽셀 도우미 ----------------
        static void Px(Img im, int x, int y, out int r, out int g, out int b)
        {
            int o = (y * im.W + x) * 4; r = im.D[o]; g = im.D[o + 1]; b = im.D[o + 2];
        }
        delegate bool Pf(int r, int g, int b);
        static int Count(Img im, int x0, int y0, int x1, int y1, int step, Pf f)
        {
            int n = 0;
            for (int y = Math.Max(0, y0); y < Math.Min(im.H, y1); y += step)
                for (int x = Math.Max(0, x0); x < Math.Min(im.W, x1); x += step)
                {
                    int r, g, b; Px(im, x, y, out r, out g, out b);
                    if (f(r, g, b)) n++;
                }
            return n;
        }
        static double Bright(Img im, int x0, int y0, int x1, int y1)
        {
            long s = 0; int n = 0;
            for (int y = y0; y < y1; y += 2)
                for (int x = x0; x < x1; x += 2) { int r, g, b; Px(im, x, y, out r, out g, out b); s += r + g + b; n++; }
            return s / (3.0 * Math.Max(1, n));
        }

        // ---------------- 전투 ----------------
        public static int ReadPhase(Img im)
        {
            // 밝은 금색 해골 개수 → 남은 페이즈 수. 어두운 해골은 올리브색(r<150).
            int lit = 0, any = 0;
            for (int i = 0; i < 3; i++)
            {
                int n = Count(im, SkullX[i] - 22, SkullY - 22, SkullX[i] + 22, SkullY + 22, 1,
                    delegate (int r, int g, int b) { return r > 215 && g > 175 && b < 140; });
                int d = Count(im, SkullX[i] - 22, SkullY - 22, SkullX[i] + 22, SkullY + 22, 1,
                    delegate (int r, int g, int b) { return r > 60 && r < 170 && g > 45 && g < 140 && b < 70 && r > b + 30; });
                // 실전 2026-12-03: 3페이즈 후반 남은 해골이 금색 대신 붉게 빛남(frames/phase3_red_skull.png, 빨강 224 / 금색 해골 0)
                int rd = Count(im, SkullX[i] - 22, SkullY - 22, SkullX[i] + 22, SkullY + 22, 1,
                    delegate (int r, int g, int b) { return r > 150 && g < 90 && b < 70 && r > g + 70; });
                if (rd > 150) n = 999;
                if (n > 120) lit++;
                if (n > 120 || d > 250) any++;
            }
            // 해골 칸 3개가 모두 보여야 전투 화면으로 인정 (다른 화면 오인 방지)
            if (any < 3 || lit == 0) return 0;
            // "Phase N" 배너(금색 리본) 확인
            int banner = Count(im, 30, 180, 190, 215, 2, delegate (int r, int g, int b) { return r > 150 && g > 120 && b > 60 && b < 170 && r > b + 30; });
            if (banner < 150) return 0;
            return 4 - lit;
        }

        // ---- 카드 그림 템플릿 (cards_surt.txt, ratatoskr cards.txt와 같은 방식: 평균 밝기로 나눈 L1 거리) ----
        static List<string> artLab;
        static List<double[]> artVec;
        public static string DataDir;   // null이면 실행 파일 폴더 → 없으면 현재 폴더
        static void LoadArt()
        {
            if (artLab != null) return;
            artLab = new List<string>(); artVec = new List<double[]>();
            string[] dirs = { DataDir, AppDomain.CurrentDomain.BaseDirectory, Directory.GetCurrentDirectory(), Path.Combine(Directory.GetCurrentDirectory(), "surt") };
            foreach (string d in dirs)
            {
                if (d == null) continue;
                string f = Path.Combine(d, "cards_surt.txt");
                if (!File.Exists(f)) continue;
                foreach (string line in File.ReadAllLines(f))
                {
                    if (line.StartsWith("#")) continue;
                    string[] p = line.Trim().Split(' ');
                    if (p.Length < 100) continue;
                    double[] v = new double[p.Length - 1];
                    for (int i = 1; i < p.Length; i++) v[i - 1] = double.Parse(p[i], System.Globalization.CultureInfo.InvariantCulture);
                    artLab.Add(p[0]); artVec.Add(v);
                }
                break;
            }
        }
        static double[] Resample12x18(Img im, int x0, int y0, int w, int h)
        {
            const int ow = 12, oh = 18;
            double[] o = new double[ow * oh * 3];
            for (int oy = 0; oy < oh; oy++)
                for (int ox = 0; ox < ow; ox++)
                {
                    int sx0 = x0 + ox * w / ow, sx1 = x0 + (ox + 1) * w / ow, sy0 = y0 + oy * h / oh, sy1 = y0 + (oy + 1) * h / oh;
                    double r = 0, g = 0, b = 0; int n = 0;
                    for (int y = sy0; y < sy1; y++)
                        for (int x = sx0; x < sx1; x++) { int rr, gg, bb; Px(im, x, y, out rr, out gg, out bb); r += rr; g += gg; b += bb; n++; }
                    if (n == 0) n = 1;
                    int k = (oy * ow + ox) * 3; o[k] = r / n; o[k + 1] = g / n; o[k + 2] = b / n;
                }
            return o;
        }
        static void MatchArt(Img im, SurtCard c)
        {
            LoadArt();
            if (artVec.Count == 0) return;
            double[] v = Resample12x18(im, c.X - 46, 1680, 92, 150);
            double mv = 1; foreach (double d in v) mv += d / v.Length;
            for (int i = 0; i < artVec.Count; i++)
            {
                // 필살기는 *_ULT 템플릿끼리만, 일반 카드는 일반 템플릿끼리만 비교
                if (artLab[i].EndsWith("_ULT") != (c.Type == SkillType.Ult)) continue;
                double[] r = artVec[i]; double mr = 1; foreach (double d in r) mr += d / r.Length;
                double s = 0; for (int j = 0; j < v.Length; j++) s += Math.Abs(v[j] / mv - r[j] / mr);
                s /= v.Length;
                if (s < c.ArtDist) { c.ArtDist = s; c.Art = artLab[i]; }
            }
            if (c.ArtDist > 0.25) c.Art = "?";   // 군집화 기준 0.18, 별 수에 따른 테두리 차이 여유
        }

        static SurtCard ReadCard(Img im, int k)
        {
            SurtCard c = new SurtCard();
            c.Index = k; c.X = HandX[k];
            int x = HandX[k];
            double br = Bright(im, x - 45, 1690, x + 45, 1840);
            if (br < 30) { c.Empty = true; c.Type = SkillType.None; return c; }
            // 조커 2스킬처럼 원래 어두운 그림이 있어 밝기로는 봉인을 못 가린다(조커 2스킬 br≈50). 봉인 카드는 아직 못 봄 → 아주 어두울 때만.
            c.Dim = br < 35;
            // 필살기: 연보라 테두리, 타입 아이콘 없음 (frames/w_0148·w_0204)
            int lav = Count(im, x - 58, 1640, x + 58, 1900, 2, delegate (int r, int g, int b) { return b > 170 && r > 120 && b > g + 25 && g > 90; });
            // 타입 아이콘: 카드 중심 +50, y 1655, 반지름 16
            int ix = x + 50, iy = 1655;
            int red = 0, pink = 0, green = 0, blue = 0, gold = 0, ring = 0;
            for (int y = iy - 16; y <= iy + 16; y++)
                for (int xx = ix - 16; xx <= ix + 16; xx++)
                {
                    if ((xx - ix) * (xx - ix) + (y - iy) * (y - iy) > 256) continue;
                    int r, g, b; Px(im, xx, y, out r, out g, out b);
                    if (r > 140 && g < 70 && b < 70) red++;
                    if (r > 150 && b > 110 && g < 110) pink++;
                    if (g > 140 && r < 120) green++;
                    if (b > 170 && r < 120) blue++;
                    if (r > 190 && g > 150 && b < 90) gold++;
                    if (r > 90 && r < 200 && g < 60 && b < 60) ring++;
                }
            if (Dbg != null) Dbg.Append(" c" + k + "(br" + (int)br + " lav" + lav + " r" + red + " p" + pink + " g" + green + " ring" + ring + ")");
            // 필살기 먼저: 연보라 테두리가 넓고 타입 아이콘 테두리(ring)가 없다 (필살기 lav 970~2400 ring 0~1, 바이올렛 2스킬 lav 350~900 ring ~160)
            if (lav > 700 && ring < 40) c.Type = SkillType.Ult;
            else if (green > 40) c.Type = SkillType.Heal;
            else if (pink > 12) c.Type = SkillType.Debuff;
            else if (red > 40) c.Type = SkillType.Attack;
            else if (blue > 40) c.Type = SkillType.Buff;      // 이 덱엔 없음(색 추정)
            else if (gold > 60 && ring > 20) c.Type = SkillType.Stance;  // 이 덱엔 없음(색 추정)
            else c.Type = SkillType.Unknown;
            // 봉인된 카드(실전 12-04 02:16, frames/all_sealed_but_heal.png): 카드가 어둡고(br 40~78) 타입 아이콘이 회색(색 0, ring ≤17).
            // 사용 불가로 표시하되 카드 칸은 차 있는 것으로 센다(타입 미상이라 전투 화면 판정에서 빠지던 문제).
            // 회색 아이콘 테두리 ring 5~17, 연출 중 어두운 카드(w_0198)는 0
            if (c.Type == SkillType.Unknown && lav < 100 && ring >= 4 && ring < 40 && br < 90) { c.Type = SkillType.Attack; c.Dim = true; c.Sealed = true; }
            // 기절 등으로 영웅 카드가 어둡게 잠긴 경우(실전 12-04 15:20, 나시엔스 기절, frames/nasiens_stunned_dim.png):
            // 일반 카드 br 57~58 ring 0, 필살기 br 85 lav 195~273. 쓸 수 없으니 봉인으로 표시
            if (c.Type == SkillType.Unknown && br < 90 && lav < 400) { c.Type = SkillType.Attack; c.Dim = true; c.Sealed = true; c.DimSeal = true; }
            // 하얗게 바랜 카드(번개 효과, 실전 12-04 02:38, frames/white_sealed_hand.png): 밝은데(br 130~170) 아이콘 색·테두리가 전혀 없음 → 봉인으로 본다
            if (c.Type == SkillType.Unknown && lav < 700 && ring < 4 && br >= 110 && red + pink + green == 0) { c.Type = SkillType.Attack; c.Dim = true; c.Sealed = true; }
            if (c.Type == SkillType.Ult) { c.Stars = 0; c.Dim = false; MatchArt(im, c); return c; }
            int st = Count(im, x - 60, 1845, x + 40, 1885, 1, delegate (int r, int g, int b) { return r > 200 && g > 150 && b < 100; });
            c.Stars = st < 170 ? 1 : st < 280 ? 2 : 3;
            MatchArt(im, c);
            return c;
        }

        static SlotKind ReadSlot(Img im, int i, out SkillType t)
        {
            t = SkillType.None;
            int x = SlotX[i];
            int x0 = x - 40, x1 = x + 40, y0 = 1420, y1 = 1530;
            int tot = ((x1 - x0) / 2) * ((y1 - y0) / 2);
            // 잠긴 칸: 어두운 빨강 바탕 + 가운데 밝은 주황 자물쇠, 금테 없음
            int lockOr = Count(im, x - 25, 1440, x + 25, 1500, 1, delegate (int r, int g, int b) { return r > 200 && g > 60 && g < 150 && b < 70; });
            int darkRed = Count(im, x0, y0, x1, y1, 2, delegate (int r, int g, int b) { return r > 70 && r < 190 && g < 45 && b < 45; });
            // 지정 칸 / 낸 카드는 위 테두리가 금색 또는 은색. 지정 칸은 테두리 위쪽에 톱니 장식 + 타입 아이콘 없음.
            int blue = Count(im, x0, y0, x1, y1, 2, delegate (int r, int g, int b) { return b > r + 60 && b > 150; });
            int gold = Count(im, x0, y0, x1, y1, 2, delegate (int r, int g, int b) { return r > 170 && g > 130 && b < 90 && r - b > 100; });
            int green = Count(im, x0, y0, x1, y1, 2, delegate (int r, int g, int b) { return g > r + 50 && g > 130 && g > b + 20; });
            int purple = Count(im, x0, y0, x1, y1, 2, delegate (int r, int g, int b) { return r > 100 && b > 120 && g < 80 && b > g + 50; });
            int orange = Count(im, x0, y0, x1, y1, 2, delegate (int r, int g, int b) { return r > 220 && g > 90 && g < 190 && b < 80; });
            int dark = Count(im, x0, y0, x1, y1, 2, delegate (int r, int g, int b) { return r + g + b < 200 && Math.Abs(r - b) < 40; });
            bool icon = HasTypeIcon(im, x);   // 낸 카드엔 오른쪽 위 원형 타입 아이콘이 있다
            bool lavender = Count(im, x - 55, 1385, x + 55, 1565, 3, delegate (int r, int g, int b) { return b > 170 && r > 120 && b > g + 25 && g > 90; }) > 250;

            if (Dbg != null) Dbg.Append(" s" + i + "(lock" + lockOr + " dr" + darkRed + " bl" + blue + " go" + gold + " gr" + green + " pu" + purple + " or" + orange + " dk" + dark + "/" + tot + " ic" + icon + " lav" + lavender + ")");
            // 측정값(frames): 빈 칸 dk≈2080/2200 · 자물쇠(w_0205 4번) lock220 dr955 go0 · 공격 지정(w_0205 2번) dr1017
            //  불꽃(w_0082 3번) lock434 dr407 go183 · 버프 지정(w_0046 3번) bl1747 · 자세 지정(w_0072 4번) go405
            // 카드 이동 칸: 가운데 하늘색 화살표 아이콘(빈 칸·불꽃 칸 위 모두). 측정: 이동 칸 366~368, 버프 지정 칸 279(파랑이 넓어 아래 조건으로 제외), 필살기 ≤98
            int moveIcon = Count(im, x - 35, 1445, x + 35, 1500, 2, delegate (int r, int g, int b) { return b > 235 && g > 200 && r < 235; });
            // 칸을 눌러 X로 잠근 칸: 주황 테두리 + 하늘색 카드 + 주황 X (실전 2026-12-03, frames/slot_closed_x.png: 주황 108, 하늘색 307).
            // 다른 칸은 주황≥60 & 하늘색≥200을 동시에 만족하지 않음(자세 지정 561/0, 이동 칸 0~22/314~329)
            int closeOr = Count(im, x - 55, 1385, x + 55, 1565, 2, delegate (int r, int g, int b) { return r > 220 && g > 90 && g < 180 && b < 60; });
            int closeCy = Count(im, x - 40, 1420, x + 40, 1530, 2, delegate (int r, int g, int b) { return b > 200 && g > 200 && r < 200; });
            if (closeOr >= 60 && closeCy >= 200) return SlotKind.Closed;
            // 자물쇠는 낸 카드 판정보다 먼저: 막 잠긴 자물쇠 칸은 금빛 테두리가 반짝여 타입 아이콘으로 오판됨(실전 frames/w_1907·w_1928)
            if (lockOr > 150 && darkRed > 600 && gold < 50) return SlotKind.Lock;
            if (moveIcon > 300 && blue < tot * 0.3) return SlotKind.Filled;
            // 회복 지정 칸은 어두운 초록 바탕(g 60~85) + 밝은 별(실전 3페이즈 frames/w_2770: 초록 1102) → 어둡다고 빈 칸으로 오판하던 것 수정.
            // 빈 칸·다른 지정 칸·낸 카드의 초록 카드는 이 조건(대부분이 진한 초록) 근처도 안 감
            int dkGreen = Count(im, x0, y0, x1, y1, 2, delegate (int r, int g, int b) { return g > r + 30 && g > 45 && g < 140 && b < g; });
            if (dkGreen > tot * 0.35 && !icon && !lavender) { t = SkillType.Heal; return SlotKind.Marker; }
            // "?" 지정 칸(실전 12-04 03:45, frames/kenaz_question_marker.png): 갈색·주황 바탕(166,82,0)에 물음표. 타입 미공개 → Unknown 지정으로 보고 전략이 공격 카드를 낸다
            int qBrown = Count(im, x0, y0, x1, y1, 2, delegate (int r, int g, int b) { return r > 105 && r < 200 && g > 40 && g < 110 && b < 30; });
            if (qBrown > tot * 0.45 && !icon && !lavender) { t = SkillType.Unknown; return SlotKind.Marker; }
            if (dark > tot * 0.6) return SlotKind.Empty;
            // 하얗게 바랜 낸 카드(같은 프레임 3번 칸: 모든 색·어두움 0) → 낸 칸
            if (dark < tot / 20 && blue < 50 && green < 50 && purple < 50 && gold < 50 && darkRed < 50 && orange < 50 && lockOr < 50) return SlotKind.Filled;
            // "스킬을 이동, 등록, 사용하거나 슬롯을 닫아 주세요." 안내 글자가 빈 칸 위에 겹친 경우(실전 2번 칸: dk974 go128)
            if (dark > tot * 0.4 && blue < 50 && green < 50 && purple < 50 && gold < 200 && darkRed < 100 && orange < 150 && lockOr < 200) return SlotKind.Empty;
            if (icon || lavender) return SlotKind.Filled;
            // 불꽃 칸: 어두운 빨강이 적게 잡히는 경우도 있음(실전 frames/all_sealed_but_heal.png 3번 칸: lock534 dr111 go512 or401 → 자세 지정으로 오판)
            if (lockOr > 300 && gold > 100 && (darkRed > 200 || (orange > 300 && darkRed > 80 && gold < 800))) return SlotKind.Fire;   // 자세 지정 칸: go1416 dr0   // 빛나는 금색 자세 지정 칸은 dr≈0
            // 지정 칸(케나즈) 후보: 단색 계열이 넓게 차지. 카드 이동(파란 화살표)·애니메이션 중 카드도 여기 걸릴 수 있어
            // 전략 쪽에서 "이번 턴에 이미 채운 칸 수"와 함께 해석한다.
            if (blue > tot * 0.3) { t = SkillType.Buff; return SlotKind.Marker; }
            // 밝은 초록 = 우리가 낸 나시엔스 회복 카드(실전 12-04 20:29, frames/hand7_1.png: gr1485). 회복 지정 칸은 어두운 초록(위 dkGreen).
            // 예전엔 이걸 회복 지정 칸으로 읽어, 회복을 낸 턴마다 낸 카드를 못 세고 대기했다(00:51:20, 20:29~20:30 정지)
            if (green > tot * 0.3) return SlotKind.Filled;
            if (purple > tot * 0.15) { t = SkillType.Debuff; return SlotKind.Marker; }   // 실전 2026-12-03: 어두운 보라 지정 칸 432/2200 (프레임 stuck_2049)
            if (gold > tot * 0.12) { t = SkillType.Stance; return SlotKind.Marker; }
            if (darkRed > tot * 0.35) { t = SkillType.Attack; return SlotKind.Marker; }   // 빨강 바탕 + 흰 삼지창
            return SlotKind.Unknown;
        }

        // 낸 카드의 타입 아이콘: 카드 오른쪽 위(칸 중심 +26~+41, y≈1386~1410) 적갈색 원판 + 흰/분홍 그림.
        // 지정 칸은 그 자리가 금색·회색 톱니라 적갈색이 적고, 빈 칸은 흰 그림이 없다. (frames/w_0191·w_0085·w_0049로 측정)
        static bool HasTypeIcon(Img im, int sx)
        {
            for (int dx = 26; dx <= 41; dx += 3)
                for (int dy = -12; dy <= 12; dy += 3)
                {
                    int cx = sx + dx, cy = 1398 + dy, mar = 0, wh = 0;
                    for (int y = cy - 11; y <= cy + 11; y++)
                        for (int x = cx - 11; x <= cx + 11; x++)
                        {
                            if ((x - cx) * (x - cx) + (y - cy) * (y - cy) > 121) continue;
                            int r, g, b; Px(im, x, y, out r, out g, out b);
                            if (r > 60 && r < 200 && g < 60 && b < 75) mar++;
                            if ((r > 200 && g > 170 && b > 170) || (r > 200 && b > 150 && g < 170)) wh++;
                        }
                    if (mar >= 60 && wh >= 35) return true;
                }
            return false;
        }

        // 보스 버프 줄(y 40~80, 아이콘 x=190+50k, 폭 40)의 주황 자세 아이콘(흰 되돌이 화살표).
        // 측정: 자세 아이콘 주황 158~174 / 흰색 54~57, 다른 아이콘 주황 0. w_0046의 보스 불꽃은 주황 139 / 흰색 0 → 흰색 조건으로 제외.
        static bool BossStance(Img im)
        {
            for (int i = 0; i < 8; i++)
            {
                int x0 = 190 + 50 * i, o = 0, w = 0;
                for (int y = 40; y < 80; y += 2)
                    for (int x = x0; x < x0 + 40; x += 2)
                    {
                        int r, g, b; Px(im, x, y, out r, out g, out b);
                        if (r > 215 && g > 120 && g < 190 && b < 70) o++;
                        if (r > 235 && g > 225 && b > 215) w++;
                    }
                if (o >= 100 && w >= 30) return true;
            }
            return false;
        }

        static int AbilityGlow(Img im)
        {
            // 준비: 빨간 빛(r>200,g<90) + 은색 총. 대기: 반투명 회색.
            return Count(im, AbilityX - 70, AbilityY - 70, AbilityX + 70, AbilityY + 70, 1,
                delegate (int r, int g, int b) { return r > 200 && g < 90 && b < 90; });
        }

        static int RuneSaturation(Img im)
        {
            long s = 0; int n = 0;
            for (int y = RuneY - 40; y < RuneY + 40; y += 2)
                for (int x = RuneX - 40; x < RuneX + 40; x += 2)
                {
                    int r, g, b; Px(im, x, y, out r, out g, out b);
                    s += Math.Max(r, Math.Max(g, b)) - Math.Min(r, Math.Min(g, b)); n++;
                }
            return (int)(s / Math.Max(1, n));
        }

        static bool EnemyTurnBanner(Img im)
        {
            // "ENEMY TURN" 연분홍 글자(x 310~770, y 1460~1540) + 아래 빨간 줄(y≈1565).
            // 측정: 적 턴 글자 880~2190 / 줄 113~484, 내 턴 글자 ≤65 / 줄 ≤16 (frames/w_0061·0128·0164 vs w_0043·0205)
            int t = Count(im, 310, 1460, 770, 1540, 2, delegate (int r, int g, int b) { return r > 235 && g > 165 && g < 235 && b > 165 && b < 235 && Math.Abs(g - b) < 30; });
            int l = Count(im, 250, 1556, 850, 1580, 2, delegate (int r, int g, int b) { return r > 190 && g < 100 && b < 140; });
            return t > 400 || l > 120;
        }

        // ---------------- 전투 밖 화면 ----------------
        static bool IsPowerSave(Img im)
        {
            // 전체가 어둡고 가운데 "호크를 깨워서 절전 모드 해제" 흰 글자 + 아래 큰 흰 시계 숫자
            double all = Bright(im, 0, 300, 1080, 1800);
            if (all > 70) return false;
            int txt = Count(im, 260, 870, 820, 930, 2, delegate (int r, int g, int b) { return r > 230 && g > 230 && b > 230; });
            int clock = Count(im, 380, 1530, 700, 1640, 2, delegate (int r, int g, int b) { return r > 220 && g > 220 && b > 220; });
            return txt > 400 && clock > 400;
        }

        static bool IsKenazInfo(Img im)
        {
            // 붉은 설명창 + 5개 타입 카드 줄(y 740~920) + 오른쪽 위 X (frames/w_0197·w_0203)
            int red = Count(im, 0, 520, 1080, 640, 4, delegate (int r, int g, int b) { return r > 120 && g < 50 && b < 50; });
            int xBtn = Count(im, 970, 140, 1035, 200, 1, delegate (int r, int g, int b) { return r > 220 && g > 220 && b > 220; });
            int green = Count(im, 700, 750, 790, 920, 2, delegate (int r, int g, int b) { return g > r + 60; });
            int blue = Count(im, 295, 750, 385, 920, 2, delegate (int r, int g, int b) { return b > r + 60; });
            // 측정(w_0197·w_0203): red ~2200, X ~95, green ~878, blue ~2265
            return red > 1500 && xBtn > 60 && green > 300 && blue > 300;
        }

        static bool IsVictory(Img im)
        {
            // 금색 VICTORY 글자(y 330~470) + 아래 초록 "확인" 버튼 (frames/w_0225). 보상 상자가 뜨는 중간 화면(w_0224)은 버튼이 없어 제외.
            int gold = Count(im, 300, 330, 800, 470, 2, delegate (int r, int g, int b) { return r > 200 && g > 160 && b < 100; });
            int btn = Count(im, 390, 1760, 690, 1850, 2, delegate (int r, int g, int b) { return g > 140 && r < 120 && g > r + 40; });
            // 결과 화면 고유 표식: 랭크 경험치 막대(y 1170~1210). 채워진 하늘색 + 빈 부분의 어두운 바탕을 함께 센다
            // (랭크업 직후 막대가 거의 비어도 잡히게, 리뷰 반영). 측정 w_0225: 하늘색만 1188.
            // 실전 2026-12-03: 전투 공격 연출(금색 고리 + 아래 초록 회복 카드, frames/w_0651·w_0653)을 승리로 오판 → 손패 줄을 탭함.
            // 하늘색 경험치 막대만 세고(어두운 바탕 제외), 전투 화면의 페이즈 표시(해골+Phase 배너)가 없어야 승리로 본다.
            int exp = Count(im, 340, 1170, 740, 1210, 2, delegate (int r, int g, int b) { return b > 180 && g > 170 && r < 150; });
            return gold > 400 && btn > 1500 && exp > 500 && ReadPhase(im) == 0;   // 측정(w_0225): gold 545, btn 4608. w_0224(버튼 전): btn 0
        }

        static bool IsDefeat(Img im)
        {
            // 패배 화면(실전 2026-12-03, frames/stuck_2102): 붉은 위쪽 + 가운데 회갈색 두루마리(118,111,96) + 초록 "확인"(540,1800).
            // "전투 패배 시 행동력이 소비되지 않습니다". 승리 화면·전투 연출은 두루마리 색이 거의 없다.
            int scroll = Count(im, 150, 760, 930, 1100, 4, delegate (int r, int g, int b) { return r > 100 && r < 140 && g > 95 && g < 130 && b > 80 && b < 115 && r > b + 10; });
            int red = Count(im, 0, 0, 1080, 300, 4, delegate (int r, int g, int b) { return r > 150 && g < 60 && b < 60; });
            int btn = Count(im, 390, 1760, 690, 1850, 2, delegate (int r, int g, int b) { return g > 140 && r < 120 && g > r + 40; });
            return scroll > 8000 && red > 1000 && btn > 1500 && ReadPhase(im) == 0;
        }

        static bool IsFloorEntry(Img im)
        {
            // 층 입장 화면(frames/floor_entry_f1.png): 베이지 위쪽 + 아래 갈색 "마수 패시브" 판 + 청록 "시작합니다!" 버튼(행동력 30).
            // 측정: teal 4460, 패시브 판 밝기 79, 위쪽 186. 층 목록·파티 화면은 teal 0.
            // 행동력이 모자랄 때 모양(FloorEntryNeedsPotion)은 프레임이 없어 구분하지 못한다 → QUESTIONS.md
            int teal = Count(im, 360, 1770, 720, 1890, 2, delegate (int r, int g, int b) { return g > 120 && b > 120 && r < 90; });
            double panel = Bright(im, 40, 1400, 1040, 1700);
            double top = Bright(im, 100, 300, 980, 400);
            // 영웅 능력치 줄도 베이지(밝기 196). 전투 연출 w_0198(필살기)이 위 조건을 다 만족해 오판했던 것을 막는다(그 프레임 69).
            double stats = Bright(im, 100, 1120, 800, 1240);
            return teal > 2000 && panel < 120 && top > 150 && stats > 150;
        }

        int FloorListFloor(Img im)
        {
            // "태초의 전당 N층" 세 줄 + 금색 용 장식. 제목 띠·층 이름 띠는 진한 갈색 바탕에 분홍빛 흰 글자.
            int labels = 0;
            foreach (int ly in new int[] { 618, 928, 1238 })
            {
                int t = Count(im, 440, ly - 15, 650, ly + 15, 2, delegate (int r, int g, int b) { return r > 200 && g > 170 && b > 170; });
                int bg = Count(im, 340, ly - 15, 440, ly + 15, 2, delegate (int r, int g, int b) { return r + g + b < 150; });
                if (t > 60 && bg > 300) labels++;
            }
            if (labels < 3) return 0;
            for (int f = 0; f < 3; f++)
            {
                int cy = FloorArrowY[f];
                int cyan = Count(im, 45, cy - 30, 110, cy + 30, 1, delegate (int r, int g, int b) { return g > 190 && b > 200 && r < 140; });
                if (cyan > 200) return f + 1;
            }
            // 층 목록인데 화살표가 없음: 1층 클리어 직후 하단 버튼이 "초기화"로 바뀐 상태(frames/w_0228, 나시엔스 사망 상태였음)
            return -1;
        }

        static bool IsPartyScreen(Img im)
        {
            // 베이지 바탕 + "MAIN" + 영웅 카드 4장(보라 테두리) + 아래 "등록하기" 갈색 버튼 (frames/party_registration.png)
            double top = Bright(im, 100, 350, 980, 500);
            int purple = Count(im, 60, 580, 1020, 1030, 4, delegate (int r, int g, int b) { return r > 150 && b > 150 && g < 100; });
            int btn = Count(im, 400, 1580, 680, 1660, 2, delegate (int r, int g, int b) { return r > 70 && r < 140 && g > 35 && g < 90 && b < 60; });
            return top > 180 && purple > 500 && btn > 1500;   // 측정: top 213, purple 737, btn 3983
        }
    }
}
