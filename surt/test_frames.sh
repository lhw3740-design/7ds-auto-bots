#!/bin/bash
# Offline only. Accept a capture directory from any worktree.
set -eu
frames=$(cd "${1:-$(dirname "$0")/frames}" && pwd)
cd "$(dirname "$0")"
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
export DYLD_FALLBACK_LIBRARY_PATH="/opt/homebrew/lib:${DYLD_FALLBACK_LIBRARY_PATH:-/usr/local/lib:/usr/lib}"
opts=(-langversion:5 -optimize+ -r:System.Drawing)
cp loop_panels.txt "$build/"
sources=(../common/*.cs *.cs)
mcs "${opts[@]}" -out:"$build/SurtBot.exe" "${sources[@]}"
for suite in RunTests VisionTests NavigationTests AllFrames; do
    mcs "${opts[@]}" -main:"RatBot.$suite" -out:"$build/$suite.exe" "${sources[@]}" "tests/$suite.cs"
done
status=0
python3 tests/test_supervisor.py || status=1
mono "$build/RunTests.exe" || status=1
mono "$build/VisionTests.exe" tests/vision_labels.txt "$frames" > "$build/labels" || status=1
cat "$build/labels"
if grep -q '^SKIP ' "$build/labels"; then status=1; fi
mono "$build/NavigationTests.exe" "$frames" || status=1
mono "$build/AllFrames.exe" "$frames" || status=1
exit "$status"
