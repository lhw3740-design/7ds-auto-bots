#!/bin/bash
# usage: ./start_bot.sh [loops=20] [floor=0] [phase=1]
#   floor 0 = start from the floor list, 1/2/3 = already inside that floor's battle
cd "$(dirname "$0")"
LOOPS=${1:-20}; FLOOR=${2:-0}; PHASE=${3:-1}
if ! pgrep -f "mono .*RatBot.exe" > /dev/null; then
  echo "starting bot server..."
  bash ./dev_serve.sh || exit 1   # launchd job (survives closing this terminal)
  sleep 15
else
  printf 'id %s\nstop\nend\n' "$RANDOM" > cmd.txt; sleep 5
fi
printf 'id %s\nrun %s %s %s\nend\n' "$RANDOM" "$LOOPS" "$FLOOR" "$PHASE" > cmd.txt
echo "sent: run $LOOPS $FLOOR $PHASE  (progress: log.txt)"
