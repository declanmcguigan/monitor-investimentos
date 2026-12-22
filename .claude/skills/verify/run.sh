#!/bin/bash
# Runs the project on sample data in a temp copy and opens it in a browser.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../../.."
unset FINNHUB_KEY
here=$PWD/.claude/skills/verify
work=$(mktemp -d)
shots=$(mktemp -d)
trap 'kill "${server:-}" 2>/dev/null || true; rm -rf "$work"' EXIT

tar --exclude=./.git -cf - . | tar -xf - -C "$work"
(cd "$work" && python3 pipeline/run.py --fixtures fixtures/ && python3 pipeline/run_reits.py --fixtures fixtures/)

port=$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
python3 -m http.server "$port" --bind 127.0.0.1 --directory "$work/docs" >/dev/null 2>&1 &
server=$!
for _ in $(seq 50); do curl -fs -o /dev/null "http://127.0.0.1:$port/index.html" && break; sleep 0.1; done

node "$here/pages.js" "http://127.0.0.1:$port" "$shots"
echo "Screenshots: $shots"
