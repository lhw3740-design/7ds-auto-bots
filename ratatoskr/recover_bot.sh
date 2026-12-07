#!/bin/bash
# 꺼진 봇을 run.state(남은 회차·층·페이즈·연패)에서 이어서 다시 띄운다. 감시기가 3번 복구한 뒤에도 꺼졌을 때 등.
# 사용: ratatoskr/ 에서 ./recover_bot.sh   (전투 중이면 그 페이즈부터, 층 목록이면 그 층 입장부터)
cd "$(dirname "$0")"
if pgrep -f "mono .*RatBot.exe" >/dev/null; then echo "봇이 이미 실행 중입니다"; exit 0; fi
[[ -f run.state ]] || { echo "이어 할 기록(run.state)이 없습니다. 새로 시작: ./start_bot.sh 3 0 1"; exit 1; }
echo "---- recover $(date +%T) by recover_bot.sh ----" >> log.txt
bash ./dev_serve.sh recover
