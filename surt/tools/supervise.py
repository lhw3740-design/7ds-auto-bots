"""Supervise only the server in this worktree. The C# run owns all game state."""
import fcntl
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def log(message):
    with open("log.txt", "a") as stream:
        print(time.strftime("%m-%d %H:%M:%S"), " supervise:", message, file=stream)


def recorded_pid():
    try:
        return int(Path("serve.pid").read_text().strip())
    except (FileNotFoundError, ValueError):
        return 0


def supervise(mode):
    os.chdir(ROOT)
    with open("supervise.lock", "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("server already supervised")
            return 0 if mode != "--serve" else 1
        command = ["mono", "SurtBot.exe", "serve"]
        # claude 2026-12-04: macOS SIP가 /bin/bash를 거치며 DYLD_* 환경변수를 지워 mono가 libgdiplus를 못 찾음
        # (18:41 프레임 저장 중 GDIPlus DllNotFound로 run stopped). 여기서 직접 다시 넣는다.
        if os.path.exists("/opt/homebrew/lib/libgdiplus.dylib"):
            os.environ["DYLD_FALLBACK_LIBRARY_PATH"] = "/opt/homebrew/lib:" + os.environ.get("DYLD_FALLBACK_LIBRARY_PATH", "/usr/local/lib:/usr/lib")
        if mode == "--serve":
            status = subprocess.call(command)
        else:
            # Attach only to the PID recorded by this checkout's server. A new
            # PID means another server has taken ownership.
            pid = recorded_pid()
            if pid <= 1:
                print("No running server recorded in this worktree")
                return 1
            while recorded_pid() == pid:
                try:
                    os.kill(pid, 0)
                except ProcessLookupError:
                    break
                time.sleep(2)
            if recorded_pid() not in (0, pid):
                return 0
            status = 0
        for attempt in range(4):
            if status == 76 or not Path("run.state").is_file():
                return status
            if attempt == 3:
                log("restart limit reached, checkpoint retained")
                return 1
            log(f"server exited ({status}), restoring checkpoint ({attempt + 1}/3)")
            time.sleep(3)
            status = subprocess.call(command + ["recover"])


if __name__ == "__main__":
    sys.exit(supervise(sys.argv[1]))
