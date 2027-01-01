#!/bin/bash
set -eu
cd "$(dirname "$0")"
if [[ -f run.state || -f ../surt/run.state ]] || pgrep -f 'daily_bot.py run|[ /]bot.py run|[ /]goddess.py [0-9]' >/dev/null; then
  echo '다른 봇 실행 중. 먼저 중지하세요.' >&2
  exit 1
fi
for python in ../.venv/bin/python python3 "$HOME/miniconda3/bin/python3"; do
  if "$python" -c 'import numpy,PIL' 2>/dev/null; then
    exec "$python" -u goddess.py "$@"
  fi
done
echo 'numpy, Pillow가 설치된 Python 3 필요' >&2
exit 1
