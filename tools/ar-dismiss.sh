#!/bin/bash
# 블루스택 에어에서 그랜드크로스 전투 입장 때 뜨는 "AR 설치 안내" 창을 자동으로 닫는다.
# (블루스택 에어가 com.google.ar.core 설치를 막아서 창 자체는 없앨 수 없음)
# 사용: ./ar-dismiss.sh   (끄기: Ctrl+C)
ADB=${RB_ADB:-/Applications/BlueStacks.app/Contents/MacOS/hd-adb}
SERIAL=${RB_SERIAL:-127.0.0.1:5555}
"$ADB" connect "$SERIAL" > /dev/null
echo "AR 안내 창 자동 닫기 실행 중 ($SERIAL). Ctrl+C로 종료."
while true; do
  top=$("$ADB" -s "$SERIAL" shell dumpsys activity activities 2>/dev/null | grep -m1 -E "topResumedActivity|mResumedActivity")
  if echo "$top" | grep -q "com.google.ar.core.InstallActivity"; then
    "$ADB" -s "$SERIAL" shell input keyevent 4
    echo "$(date +%H:%M:%S) AR 안내 창 닫음"
    sleep 2
  fi
  sleep 1
done
