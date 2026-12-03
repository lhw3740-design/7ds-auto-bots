#!/bin/bash
set -eu
cd "$(dirname "$0")"
loops=${1:-20}
floor=${2:-1}
if [[ $# -gt 2 || ! $loops =~ ^[1-9][0-9]*$ || ! $floor =~ ^[123]$ ]]; then
    echo "usage: $0 [count] [maxFloor 1-3]" >&2
    exit 1
fi
if ! pgrep -f 'mono .*SurtBot[.]exe serve' >/dev/null; then
    rm -f status.txt
    nohup ./dev_serve.sh </dev/null >/dev/null 2>&1 &
    server=$!
    for ((i=0; i<60; i++)); do
        [[ -f status.txt ]] && break
        kill -0 "$server" 2>/dev/null || { echo "see build_log.txt / serve_console.txt" >&2; exit 1; }
        sleep 1
    done
    [[ -f status.txt ]] || { echo "server startup timed out" >&2; exit 1; }
fi
printf 'run %s %s\nend\n' "$loops" "$floor" > "cmd.$$"
mv "cmd.$$" cmd.txt
echo "sent run $loops $floor (out.txt / log.txt)"
