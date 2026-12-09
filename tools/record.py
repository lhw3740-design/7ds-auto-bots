#!/usr/bin/env python3
"""사람이 직접 플레이하는 동안 화면이 바뀔 때마다 캡처하고, 탭/스와이프 위치를 기록한다.

봇 만들기 전 흐름 학습용. 출력: <out>/NNNN.png (화면이 멈춘 뒤 한 장), <out>/NNNN_tap.jpg
(탭 직전 화면에 탭 위치 빨간 원), <out>/events.log (시간·프레임·탭 좌표, 1080x1920 기준).
사용: python3 tools/record.py [출력폴더]   — Ctrl+C로 종료.
"""
import os, sys, time, struct, subprocess, threading, queue, re
from PIL import Image, ImageChops, ImageStat, ImageDraw

ADB = os.environ.get("RB_ADB", "/Applications/BlueStacks.app/Contents/MacOS/hd-adb")
SERIAL = os.environ.get("RB_SERIAL", "127.0.0.1:5555")
W, H = 1080, 1920
CHANGE = 4.0     # 작은 화면(108x192 흑백) 평균 차이: 이 이상이면 '바뀜'
STABLE = 1.5     # 연속 두 장 차이가 이 이하면 '멈춤' → 저장
FORCE = 2.5      # 바뀐 뒤 이 초가 지나도 계속 움직이면(애니메이션) 그냥 저장

out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "daily", "rec", time.strftime("%m%d_%H%M%S"))
os.makedirs(out, exist_ok=True)
logf = open(os.path.join(out, "events.log"), "a", buffering=1)
saveq = queue.Queue()
lock = threading.Lock()
state = {"idx": 0, "last_full": None}


def log(msg):
    line = time.strftime("%H:%M:%S") + "  " + msg
    logf.write(line + "\n"); print(line, flush=True)


def grab():
    raw = subprocess.run([ADB, "-s", SERIAL, "exec-out", "screencap"], capture_output=True).stdout
    if len(raw) < 16: return None
    w, h, fmt = struct.unpack("<III", raw[:12])
    hdr = len(raw) - w * h * 4
    if hdr not in (12, 16): return None
    return Image.frombuffer("RGBA", (w, h), raw[hdr:], "raw", "RGBA", 0, 1).convert("RGB")


def small(img):
    return img.resize((108, 192), Image.BILINEAR).convert("L")


def diff(a, b):
    return ImageStat.Stat(ImageChops.difference(a, b)).mean[0]


def saver():
    while True:
        path, img = saveq.get()
        if path.endswith(".png"): img.save(path, compress_level=1)
        else: img.save(path, quality=80)


def touch_reader():
    p = subprocess.Popen([ADB, "-s", SERIAL, "shell", "getevent", "-l", "/dev/input/event2"],
                         stdout=subprocess.PIPE, text=True)
    x = y = None; down = None; path = []
    for line in p.stdout:
        m = re.search(r"(ABS_MT_POSITION_X|ABS_MT_POSITION_Y|ABS_MT_TRACKING_ID|BTN_TOUCH)\s+(\S+)", line)
        if not m: continue
        k, v = m.group(1), m.group(2)
        if k == "ABS_MT_POSITION_X": x = int(v, 16) * W // 32768
        elif k == "ABS_MT_POSITION_Y": y = int(v, 16) * H // 32768
        if k == "BTN_TOUCH" and v == "DOWN" or k == "ABS_MT_TRACKING_ID" and v != "ffffffff" and down is None:
            down = time.time(); path = []
        if down is not None and x is not None and y is not None:
            path.append((x, y))
        if (k == "BTN_TOUCH" and v == "UP") or (k == "ABS_MT_TRACKING_ID" and v == "ffffffff"):
            if down is None or not path: down = None; continue
            dur = int((time.time() - down) * 1000)
            (x0, y0), (x1, y1) = path[0], path[-1]
            with lock:
                idx, full = state["idx"], state["last_full"]
            if abs(x1 - x0) + abs(y1 - y0) < 30:
                kind = "LONG" if dur > 600 else "TAP"
                log("%s %d %d  (%dms)  on frame %04d" % (kind, x0, y0, dur, idx))
            else:
                kind = "SWIPE"
                log("SWIPE %d %d -> %d %d  (%dms)  on frame %04d" % (x0, y0, x1, y1, dur, idx))
            if full is not None:
                im = full.copy(); d = ImageDraw.Draw(im)
                d.ellipse([x0 - 40, y0 - 40, x0 + 40, y0 + 40], outline=(255, 0, 0), width=8)
                if kind == "SWIPE": d.line([x0, y0, x1, y1], fill=(255, 0, 0), width=8)
                saveq.put((os.path.join(out, "%04d_tap_%d.jpg" % (idx, int(time.time() * 10) % 100000)), im))
            down = None


def main():
    threading.Thread(target=saver, daemon=True).start()
    threading.Thread(target=touch_reader, daemon=True).start()
    log("record start -> " + os.path.abspath(out))
    saved_small = None; prev = None; changed_at = None
    while True:
        img = grab()
        if img is None: time.sleep(0.5); continue
        s = small(img)
        if saved_small is None or diff(s, saved_small) > CHANGE:
            if changed_at is None: changed_at = time.time()
            if (prev is not None and diff(s, prev) < STABLE) or saved_small is None or time.time() - changed_at > FORCE:
                with lock:
                    state["idx"] += 1; state["last_full"] = img; idx = state["idx"]
                saveq.put((os.path.join(out, "%04d.png" % idx), img))
                log("frame %04d%s" % (idx, "" if time.time() - changed_at <= FORCE else " (moving)"))
                saved_small = s; changed_at = None
        else:
            changed_at = None
        prev = s
        time.sleep(0.15)


try:
    main()
except KeyboardInterrupt:
    time.sleep(0.5); log("record stop")
