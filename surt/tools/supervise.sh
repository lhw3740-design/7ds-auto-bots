#!/bin/bash
# Legacy invocation accepts the original count. The saved run owns the remaining count.
set -eu
cd "$(dirname "$0")/.."
exec python3 tools/supervise.py "${1:---attach}"
