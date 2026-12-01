#!/bin/bash
# stop the current run (server keeps running). add "quit" to exit the server completely.
cd "$(dirname "$0")"
if [ "$1" = "quit" ]; then printf 'id %s\nquit\nend\n' "$RANDOM" > cmd.txt; else printf 'id %s\nstop\nend\n' "$RANDOM" > cmd.txt; fi
echo "sent"
