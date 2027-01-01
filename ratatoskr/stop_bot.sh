#!/bin/bash
# stop the current run (server keeps running). add "quit" to exit the server completely.
cd "$(dirname "$0")"
if [[ -f goddess.pid ]]; then touch stop; echo "여신 덱 정지 요청"; exit 0; fi
if [ "$1" = "quit" ]; then printf 'id %s\nquit\nend\n' "$RANDOM" > cmd.txt; else printf 'id %s\nstop\nend\n' "$RANDOM" > cmd.txt; fi
echo "sent"
