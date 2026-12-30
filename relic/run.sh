#!/bin/bash
set -e
cd "$(dirname "$0")"
common_dir=$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null || true)
main_relic="${common_dir%/.git}/relic"
if [ -n "$common_dir" ] && [ -f "$main_relic/run.sh" ] && [ "$(pwd -P)" != "$main_relic" ]; then
  exec bash "$main_relic/run.sh" "$@"
fi
if [ -f stop ]; then
  echo 'stop 파일이 있습니다. 재개하려면 Python으로 stop 파일을 지우거나 이름을 바꾼 뒤 실행하세요.'
  exit 1
fi
exec "${RELIC_PYTHON:-python3}" bot.py "$@"
