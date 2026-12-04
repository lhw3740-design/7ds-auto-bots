"""Run the supervisor against a local stand-in for Mono. No game or device access."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

SOURCE = Path(__file__).resolve().parents[1] / "tools"
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    shutil.copytree(SOURCE, root / "tools")
    standin = root / "mono"
    standin.write_text("""#!/bin/sh
echo "$*" >> calls
case "$SCENARIO:$3" in
    stop:*) exit 0 ;;
    resume:recover) rm run.state; exit 0 ;;
    *) echo checkpoint > run.state; exit 12 ;;
esac
""")
    standin.chmod(0o755)
    for scenario, count, code in [("stop", 1, 0), ("resume", 2, 0), ("exhaust", 4, 1)]:
        env = dict(os.environ, PATH=str(root) + os.pathsep + os.environ["PATH"], SCENARIO=scenario)
        result = subprocess.run([str(root / "tools/supervise.sh"), "--serve"], env=env, timeout=25)
        calls = (root / "calls").read_text().splitlines()
        assert result.returncode == code and len(calls) == count, (scenario, calls, result)
        assert calls == ["SurtBot.exe serve"] + ["SurtBot.exe serve recover"] * (count - 1), calls
        (root / "calls").unlink()
print("Offline server restart checks passed")
