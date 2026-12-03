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
        // TODO: verified 1080x1920 Surt coordinates. Negative values stop before input.
        public const int Width = 1080, Height = 1920;
        public static readonly Point[] Floors = { Missing, Missing, Missing };
        public static readonly Point Enter = Missing, OpenPotion = Missing, Potion = Missing, FullOk = Missing,
            Result = Missing, Reward = Missing, Reset = Missing, ConfirmReset = Missing,
            CloseInfo = Missing, Register = Missing;
        static Point Missing { get { return new Point(-1, -1); } }
    }
}
