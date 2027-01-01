#!/bin/bash
# 일일 퀘스트 봇 실행. 주점(메인) 화면에서 시작하는 게 가장 안전하다(다른 화면이면 뒤로 가서 주점으로 돌아감).
#   ./run.sh                    전체 (오늘 이미 한 작업은 건너뜀)
#   ./run.sh --only guild,friends
#   ./run.sh --dry              소모 버튼 직전에 취소하는 시험 실행
#   ./run.sh --force            오늘 한 기록 무시하고 다시
cd "$(dirname "$0")"
# A worktree may contain an older bot. Always use the shared main checkout.
common_dir=$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null)
main_daily="${common_dir%/.git}/daily"
if [ -n "$common_dir" ] && [ "$common_dir" != "$main_daily" ] && [ -f "$main_daily/run.sh" ] && [ "$(pwd -P)" != "$main_daily" ]; then
  echo "최신 메인 일퀘봇으로 전환: $main_daily"
  exec bash "$main_daily/run.sh" "$@"
fi

for b in ../ratatoskr ../surt; do
  if [ -f "$b/run.state" ]; then echo "다른 봇($b)이 진행 중(run.state 있음) → 먼저 멈추세요 (./stop_bot.sh)"; exit 1; fi
done
if pgrep -f "daily_bot.py run" >/dev/null; then echo "일일 봇이 이미 돌고 있음"; exit 1; fi
for python in ../.venv/bin/python python3 "$HOME/miniconda3/bin/python3"; do
  if "$python" -c 'import numpy, PIL' 2>/dev/null; then
    exec "$python" daily_bot.py run "$@"
  fi
done
echo "Python 3, numpy, Pillow가 필요합니다." >&2
exit 1
