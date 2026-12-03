namespace RatBot
{
    public class SurtVision
    {
        public Scene Read(Img frame)
        {
            // TODO: calibrate Surt screen regions and thresholds from labelled frames.
            // OwnedFreePotion requires a positive owned count and a free use button.
            // Paid/diamond prompts must stay Unknown. Battle is safe for strategy input.
            return new Scene { Screen = Screen.Unknown };
        }
    }
}
