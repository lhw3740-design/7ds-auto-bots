#!/bin/bash
# macOS/Linux version of dev_serve.bat: build with Mono (mcs) and run the command server.
# needs: brew install mono  (mcs + mono + System.Drawing/libgdiplus),  brew install android-platform-tools (adb)
# 12-07: the server is started as a launchd job (tools/supervise.sh) so closing the terminal / Claude session
# cannot kill it, and the supervisor resumes an unfinished run (run.state) if the server still vanishes.
#   ./dev_serve.sh           build + fresh server (an old unfinished run.state is discarded)
#   ./dev_serve.sh recover   build + server that resumes run.state (use after editing code mid-run)
cd "$(dirname "$0")"
LABEL=com.7ds.ratatoskr
sleep 2
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null   # stops supervisor + server (no recover: we're replacing it)
pkill -f "ratatoskr/tools/supervise.sh" 2>/dev/null
pkill -f "mono .*RatBot.exe" 2>/dev/null
sleep 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if ! mcs -langversion:5 -optimize+ -out:RatBot.exe -r:System.Drawing ../common/*.cs *.cs > build_log.txt 2>&1; then
  cat build_log.txt; echo "BUILD FAILED"; exit 1
fi
if [[ "$1" == "recover" ]]; then
  [[ -f run.state ]] && echo "resume: $(cat run.state)  (loops-left floor phase fails)" || echo "no run.state -> plain server"
  MODE=recover
else
  rm -f run.state; MODE=""
fi
rm -f cmd.txt
DIR="$(pwd)"
if [[ "$(uname)" == "Darwin" ]]; then
  PL="$DIR/tools/$LABEL.plist"
  cat > "$PL" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array><string>/bin/bash</string><string>$DIR/tools/supervise.sh</string><string>$MODE</string></array>
  <key>WorkingDirectory</key><string>$DIR</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><false/>
  <key>ProcessType</key><string>Interactive</string>
  <key>StandardOutPath</key><string>$DIR/serve_console.txt</string>
  <key>StandardErrorPath</key><string>$DIR/serve_console.txt</string>
</dict></plist>
PLIST
  launchctl bootstrap "gui/$(id -u)" "$PL" && echo "server started (launchd $LABEL)"
else
  exec bash tools/supervise.sh $MODE
fi
