#!/usr/bin/env python3
"""화면 캡처 감시기 (읽기 전용 — 탭/입력 없음).
화면이 이전 저장본과 충분히 달라졌을 때만 frames/w_NNNN_HHMMSS.png 로 저장한다.
사용: python3 -I tools/watch_frames.py [분=30] [간격초=1.5]
"""
import io, os, subprocess, sys, time
from PIL import Image, ImageChops, ImageStat

ADB = os.environ.get("RB_ADB", "/Applications/BlueStacks.app/Contents/MacOS/hd-adb")
SERIAL = os.environ.get("RB_SERIAL", "127.0.0.1:5555")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "frames")
minutes = float(sys.argv[1]) if len(sys.argv) > 1 else 30
interval = float(sys.argv[2]) if len(sys.argv) > 2 else 1.5
os.makedirs(OUT, exist_ok=True)
import glob
n = max([int(os.path.basename(f)[2:6]) for f in glob.glob(os.path.join(OUT, 'w_*.png'))] or [0])
last = None; end = time.time() + minutes * 60
while time.time() < end:
    try:
        raw = subprocess.run([ADB, "-s", SERIAL, "exec-out", "screencap", "-p"], capture_output=True, timeout=15).stdout
        im = Image.open(io.BytesIO(raw)).convert("RGB")
    except Exception as e:
        print("capture fail", e, flush=True); time.sleep(3); continue
    small = im.resize((108, 192)).convert("L")
    diff = 999 if last is None else ImageStat.Stat(ImageChops.difference(small, last)).mean[0]
    if diff > 6:
        n += 1
        name = "w_%04d_%s.png" % (n, time.strftime("%H%M%S"))
        im.save(os.path.join(OUT, name)); last = small
        print("saved", name, "diff=%.1f" % diff, flush=True)
    time.sleep(interval)
print("done, last index", n, flush=True)
