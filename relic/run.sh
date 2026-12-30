#!/bin/bash
set -e
cd "$(dirname "$0")"
common_dir=$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null || true)
main_relic="${common_dir%/.git}/relic"
if [ -n "$common_dir" ] && [ -f "$main_relic/run.sh" ] && [ "$(pwd -P)" != "$main_relic" ]; then
  exec bash "$main_relic/run.sh" "$@"
fi
if [ -f stop ] && [ "${1:-}" != report ] && [ "${1:-}" != --help ]; then
  echo 'stop 파일이 있습니다. 재개하려면 Python으로 stop 파일을 지우거나 이름을 바꾼 뒤 실행하세요.'
  exit 1
fi
if [ -n "${RELIC_PYTHON:-}" ]; then
  exec "$RELIC_PYTHON" bot.py "$@"
fi
for candidate in ../.venv/bin/python python3; do
  if "$candidate" -c 'import numpy, PIL' >/dev/null 2>&1; then
    exec "$candidate" bot.py "$@"
  fi
done
# Reuse an existing project worktree environment when main has no venv.
while IFS= read -r entry; do
  case "$entry" in
    "worktree "*)
      candidate="${entry#worktree }/.venv/bin/python"
      if [ -x "$candidate" ] && "$candidate" -c 'import numpy, PIL' >/dev/null 2>&1; then
        echo "Python 환경 사용: $candidate"
        exec "$candidate" bot.py "$@"
      fi
      ;;
  esac
done < <(git worktree list --porcelain)
echo 'NumPy/Pillow가 설치된 Python을 RELIC_PYTHON으로 지정하세요.' >&2
exit 1
