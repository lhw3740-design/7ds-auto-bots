#!/bin/bash
# 라타토스크 서버 감시기 (dev_serve.sh가 launchd 작업으로 띄움 -> Claude/터미널 세션이 닫혀도 같이 죽지 않음).
# 서버(mono RatBot.exe serve)를 자식으로 돌리다가, 서버가 사라졌는데 run.state(진행 기록)가 남아 있으면
# "serve recover"로 다시 띄워 같은 회차·층·페이즈·연패 수로 이어간다. 최대 3번. 정상 종료(quit)·stop·완료·3연패면 기록이 지워져 있어 그냥 끝난다.
# 12-07 16:12, 22:24: 서버가 에러 없이 사라짐(외부에서 종료된 것으로 보임) -> 이 감시기 추가.
cd "$(dirname "$0")/.."
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
[[ -f /opt/homebrew/lib/libgdiplus.dylib ]] && export DYLD_FALLBACK_LIBRARY_PATH="/opt/homebrew/lib:${DYLD_FALLBACK_LIBRARY_PATH:-/usr/local/lib:/usr/lib}"
log() { echo "$(date '+%m-%d %H:%M:%S')  supervise: $*" >> log.txt; }
echo $$ > supervise.pid
mode="${1:-}"
for attempt in 0 1 2 3; do
  mono RatBot.exe serve $mode >> serve_console.txt 2>&1
  status=$?
  if [[ ! -f run.state ]]; then log "server exited ($status), no unfinished run -> supervisor done"; break; fi
  if [[ $attempt -eq 3 ]]; then log "server exited ($status), restart limit (3) reached -> stop (run.state kept: $(cat run.state))"; break; fi
  # 137 = SIGKILL, 143 = SIGTERM, 129 = SIGHUP: record who/what for the next diagnosis
  log "server exited ($status) mid-run, run.state=$(cat run.state) -> recover $((attempt+1))/3"
  ps -axo pid,ppid,lstart,command | grep -iE "pkill|kill |RatBot|dev_serve" | grep -v grep >> log.txt 2>/dev/null
  rm -f cmd.txt
  sleep 5
  mode="recover"
done
rm -f supervise.pid
