#!/bin/bash
# 꺼진 봇을 저장된 진행 기록(run.state)에서 이어서 다시 띄운다(새로 빌드하지 않음, 회차·연패 유지).
# 사용: surt/ 에서  ./recover_bot.sh
set -eu
cd "$(dirname "$0")"
if pgrep -f 'mono .*SurtBot[.]exe serve' >/dev/null; then echo "봇이 이미 실행 중입니다"; exit 0; fi
if [[ ! -f run.state ]]; then echo "이어 할 기록(run.state)이 없습니다. 새로 시작: ./start_bot.sh 20 1"; exit 1; fi
rm -f cmd.txt status.txt
export DYLD_FALLBACK_LIBRARY_PATH="/opt/homebrew/lib:${DYLD_FALLBACK_LIBRARY_PATH:-/usr/local/lib:/usr/lib}"
echo "---- recover $(date +%T) by recover_bot.sh ----" >> log.txt
nohup mono SurtBot.exe serve recover >> serve_console.txt 2>&1 &
for i in $(seq 1 30); do [[ "$(cat serve.pid 2>/dev/null)" == "$!" ]] && break; sleep 1; done
nohup python3 tools/supervise.py --attach >> serve_console.txt 2>&1 &
echo "이어서 시작했습니다: $(cat run.state)"
