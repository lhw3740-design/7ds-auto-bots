#!/bin/bash
# "reload" 명령용: dev_serve.sh를 새 세션(setsid)으로 띄운다. dev_serve.sh가 launchd 작업을 내리면서
# 지금 서버의 프로세스 그룹을 정리하므로, 같은 그룹에 있으면 dev_serve.sh 자신도 같이 죽는다.
cd "$(dirname "$0")/.."
nohup python3 -c 'import os,sys; os.setsid(); os.execvp("bash", ["bash", sys.argv[1]])' "$(pwd)/dev_serve.sh" </dev/null >/dev/null 2>&1 &
