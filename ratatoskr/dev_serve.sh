#!/bin/bash
# macOS/Linux version of dev_serve.bat: build with Mono (mcs) and run the command server.
# needs: brew install mono  (mcs + mono + System.Drawing/libgdiplus),  brew install android-platform-tools (adb)
cd "$(dirname "$0")"
sleep 2
pkill -f "mono .*RatBot.exe" 2>/dev/null
if ! mcs -langversion:5 -optimize+ -out:RatBot.exe -r:System.Drawing ../common/*.cs *.cs > build_log.txt 2>&1; then
  cat build_log.txt; echo "BUILD FAILED"; exit 1
fi
# Homebrew Mono needs the native System.Drawing backend when decoding PNGs.
if [[ -f /opt/homebrew/lib/libgdiplus.dylib ]]; then
    export DYLD_FALLBACK_LIBRARY_PATH="/opt/homebrew/lib:${DYLD_FALLBACK_LIBRARY_PATH:-/usr/local/lib:/usr/lib}"
fi
exec mono RatBot.exe serve >> serve_console.txt 2>&1
