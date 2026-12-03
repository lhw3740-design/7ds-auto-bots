#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
build_dir=$(mktemp -d)
trap 'rm -rf "$build_dir"' EXIT
if [[ -f /opt/homebrew/lib/libgdiplus.dylib ]]; then
    export DYLD_FALLBACK_LIBRARY_PATH="/opt/homebrew/lib:${DYLD_FALLBACK_LIBRARY_PATH:-/usr/local/lib:/usr/lib}"
fi
options=(-langversion:5 -optimize+ -r:System.Drawing)
cp loop_panels.txt "$build_dir/"
sources=(../common/*.cs *.cs)
mcs "${options[@]}" -out:"$build_dir/SurtBot.exe" "${sources[@]}"
echo "SurtBot build passed"
status=0
for suite in RunTests VisionTests; do
    mcs "${options[@]}" -main:"RatBot.$suite" -out:"$build_dir/$suite.exe" "${sources[@]}" "tests/$suite.cs"
    mono "$build_dir/$suite.exe" || status=1
done
exit "$status"
