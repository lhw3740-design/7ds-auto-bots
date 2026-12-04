#!/bin/bash
set -eu
cd "$(dirname "$0")"
if ! mcs -langversion:5 -optimize+ -out:SurtBot.exe -r:System.Drawing ../common/*.cs *.cs > build_log.txt 2>&1; then
    cat build_log.txt >&2
    exit 1
fi
# Homebrew Mono needs the native System.Drawing backend when decoding PNGs.
if [[ -f /opt/homebrew/lib/libgdiplus.dylib ]]; then
    export DYLD_FALLBACK_LIBRARY_PATH="/opt/homebrew/lib:${DYLD_FALLBACK_LIBRARY_PATH:-/usr/local/lib:/usr/lib}"
fi
exec ./tools/supervise.sh --serve >> serve_console.txt 2>&1
