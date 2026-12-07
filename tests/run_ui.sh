#!/bin/bash
# Runs each UI test against a fresh app with demo data. Usage: tests/run_ui.sh shotsDir test1 test2 ...   (PW_BROWSER=webkit for Safari's engine)
cd "$(dirname "$0")"; OUT="$1"; shift; mkdir -p "$OUT"; FAILED=0
to() { if command -v timeout >/dev/null; then timeout "$@"; else perl -e 'alarm shift; exec @ARGV' "$@"; fi; }  # macOS has no timeout
start() {
  [ -n "$DSPID" ] && { kill "$DSPID" 2>/dev/null; for i in $(seq 20); do kill -0 "$DSPID" 2>/dev/null || break; sleep 0.5; done; kill -9 "$DSPID" 2>/dev/null; }
  pkill -f "dev_stack.py" 2>/dev/null; sleep 1; rm -f /tmp/ds.out
  INBOX_LIVE=1 UPDATED=$1 python3 dev_stack.py > /tmp/ds.out 2>/tmp/ds.err & DSPID=$!
  for i in $(seq 150); do [ -s /tmp/ds.out ] && break; sleep 1; done
  [ -s /tmp/ds.out ] || { tail -30 /tmp/ds.err; return 1; }
  J=$(head -1 /tmp/ds.out); APP=$(echo "$J" | python3 -c "import json,sys;print(json.load(sys.stdin)['app'])"); KEY=$(echo "$J" | python3 -c "import json,sys;print(json.load(sys.stdin)['key'])")
}
for t in "$@"; do
  if [ "$t" = ui_polish_test ]; then U=1; else U=0; fi
  start $U || { echo "== $t: the test app didn't start"; FAILED=1; continue; }
  res=$(to 300 node "$t.js" "$APP" "$KEY" "$OUT" 2>&1); code=$?
  if [ $code -ne 0 ]; then  # one retry on a fresh app: a cold first page load on a busy runner can miss a 30s wait
    echo "-- $t failed once, retrying on a fresh app. First try said:"; echo "$res" | grep -v "^\s*at " | tail -25
    start $U && { res=$(to 300 node "$t.js" "$APP" "$KEY" "$OUT" 2>&1); code=$?; }
  fi
  [ $code -ne 0 ] && echo "$res" | grep -v "^\s*at " | tail -25
  echo "== $t: $(echo "$res" | tail -1)"
  [ $code -ne 0 ] && FAILED=1
done
[ -n "$DSPID" ] && kill "$DSPID" 2>/dev/null
exit $FAILED
