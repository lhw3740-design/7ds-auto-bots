#!/bin/bash
# 봇 서버 감시기: 서버 프로세스가 기록 없이 사라지면(2026-12-04 16:12, 17:03 두 번 발생, 원인 미상)
# 남은 횟수로 다시 띄워 이어서 진행한다. 정상 종료(run stopped / complete / 3연패)면 다시 띄우지 않는다.
# 사용: tools/supervise.sh <총 횟수>   (surt/ 에서, 백그라운드로)
cd "$(dirname "$0")/.."
total=${1:-8}
mark="---- supervise $(date +%T) total=$total ----"
echo "$mark" >> log.txt
start=$(grep -n -F "$mark" log.txt | tail -1 | cut -d: -f1)
done_runs() { sed -n "${start},\$p" log.txt | grep -c "reset complete"; }
while true; do
    sleep 20
    if sed -n "${start},\$p" log.txt | tail -3 | grep -qE "run stopped|same floor lost"; then
        echo "$(date '+%m-%d %T')  supervise: loop ended normally, not restarting" >> log.txt; exit 0
    fi
    left=$(( total - $(done_runs) ))
    [ "$left" -le 0 ] && { echo "$(date '+%m-%d %T')  supervise: all runs done" >> log.txt; exit 0; }
    if ! pgrep -f "mono SurtBot.exe serve" >/dev/null; then
        echo "$(date '+%m-%d %T')  supervise: server process gone without a log line -> restart, resume $left run(s)" >> log.txt
        rm -f cmd.txt status.txt
        nohup ./dev_serve.sh </dev/null >/dev/null 2>&1 &
        for i in $(seq 1 60); do [ -f status.txt ] && break; sleep 1; done
        # 층 목록이면 처음부터, 그 밖(전투·결과 화면)이면 이어 하기
        "${RB_ADB:-/Applications/BlueStacks.app/Contents/MacOS/hd-adb}" -s "${RB_SERIAL:-127.0.0.1:5555}" exec-out screencap -p > frames/supervise_now.png
        scr=$(DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib mono SurtBot.exe test frames/supervise_now.png 2>/dev/null | grep -o ": [A-Za-z]* " | head -1)
        if echo "$scr" | grep -q FloorList; then mode=""; else mode=" resume"; fi
        echo "$(date '+%m-%d %T')  supervise: screen$scr -> run $left 1$mode" >> log.txt
        printf 'run %s 1%s\nend\n' "$left" "$mode" > cmd.tmp && mv cmd.tmp cmd.txt
    fi
done
