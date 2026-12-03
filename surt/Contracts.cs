using System.Drawing;

namespace RatBot
{
    // Vision reports only positively identified screens. Floor is the next available
    // floor on the list, or the selected/current floor on entry and battle screens.
    public enum Screen
    {
        Unknown, FloorList, AllFloorsCleared, FloorEntry, FloorEntryNeedsPotion, OwnedFreePotion, StaminaFull, Battle,
        Info, Victory, Defeat, Reward, ResetConfirmation, PartyRegistration
    }

    public partial class Scene
    {
        public Screen Screen;
        public int Floor;
    }

    public interface ISurtStrategy
    {
        // Return one battle tap, or null while there is no playable action.
        Point? Decide(Scene scene);
    }

    static class Layout
    {
        // 1080x1920 수르트 좌표. Missing(음수)은 그 화면에서 입력 없이 정지한다(프레임으로 확인 못 한 것은 일부러 비워 둠).
        // 근거 프레임은 surt/VISION_NOTES.md. 2026-12-03 claude 측정.
        public const int Width = 1080, Height = 1920;
        // 층 목록의 층 패널 가운데. 1층은 탭해서 입장 화면이 뜨는 것 확인(frames/floor_entry_f1).
        // 2·3층 패널은 (540,1045)/(540,735)로 보이지만 열린 상태를 본 적이 없어 Missing → maxFloor≥2면 2층 선택 직전에 정지(리뷰 반영).
        public static readonly Point[] Floors = { new Point(540, 1355), Missing, Missing };
        public static readonly Point
            Enter = new Point(540, 1830),        // 입장 화면 청록 "시작합니다!"(행동력 30) — 실전 전 미사용
            OpenPotion = Missing, Potion = Missing, FullOk = Missing,   // 행동력 부족·물약 창 프레임 없음
            Result = new Point(540, 1800),       // 승리(frames/w_0225)·패배(frames/stuck_2102) 화면 초록 "확인" — 같은 자리
            Reward = Missing,                    // 보상 화면 프레임 없음(승리 확인 뒤 로딩 → 층 목록으로 바로 감, w_0226~0228)
            Reset = new Point(540, 1836),        // 클리어 뒤 층 목록 하단 "초기화"(frames/w_0228, 위치 추정)
            ConfirmReset = Missing,              // 초기화 확인창 프레임 없음 → 여기서 정지
            CloseInfo = new Point(1000, 170),    // 케나즈 설명창 X(frames/w_0203)
            Register = new Point(540, 1615);     // 파티 화면 "등록하기"(frames/party_registration)
        static Point Missing { get { return new Point(-1, -1); } }
    }
}
