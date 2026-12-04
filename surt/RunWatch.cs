namespace RatBot
{
    // Only a stage transition or a change on a playable turn is progress.
    // Sending the same input, an animation or a failed capture cannot extend a run.
    class RunWatch
    {
        string stage;
        int phase, filled = -1;
        long stageSince, progress, nextNotice;
        public const long NoticeMs = 90000, IdleLimitMs = 300000, StageLimitMs = 1800000;

        public void Observe(string current, Scene scene, long now)
        {
            if (stage != current)
            {
                stage = current;
                stageSince = now;
                MarkProgress(now);
                phase = 0;
                filled = -1;
            }
            if (stage == "Fight" && scene != null && scene.Screen == Screen.Battle &&
                (phase != scene.Phase || filled != scene.FilledCount))
            {
                phase = scene.Phase;
                filled = scene.FilledCount;
                MarkProgress(now);
            }
        }

        void MarkProgress(long now)
        {
            progress = now;
            nextNotice = now + NoticeMs;
        }

        public bool NeedNotice(long now)
        {
            if (now < nextNotice) return false;
            nextNotice = now + NoticeMs;
            return true;
        }

        public bool Expired(long now)
        {
            return now - progress >= IdleLimitMs || now - stageSince >= StageLimitMs;
        }
    }
}
