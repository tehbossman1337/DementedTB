#!/bin/bash
# Real Mac test: install the .dmg into /Applications, seed data, open the app, check its window talks to the local server, then update it
# in-app with the same .dmg and check the new copy comes back with the data. Screenshots + app.log land in e2e_out_mac.
set -u
DMG="$1"; OUT="${2:-e2e_out_mac}"; mkdir -p "$OUT"
APP="/Applications/Demented Toolbox.app"
DATA="$HOME/Library/Application Support/DementedToolbox"
diag() { curl -s -m 3 http://127.0.0.1:8765/api/diag; }
field() { python3 -c "import json,sys; d=json.loads(sys.stdin.read() or '{}'); print(d.get('$1', ''))" 2>/dev/null; }
dump() { cp "$DATA/app.log" "$OUT/" 2>/dev/null; echo "---- app.log"; tail -60 "$DATA/app.log" 2>/dev/null; cat "$DATA/crash.log" 2>/dev/null | tail -30; ps aux | grep -i "[D]ementedToolbox" ; }
wait_ui() {  # $1 label, $2 pid to ignore, $3 seconds
  for i in $(seq 1 $(( $3 / 2 ))); do
    d=$(diag); pid=$(echo "$d" | field pid); ok=$(echo "$d" | field ui_ok)
    if [ -n "$pid" ] && [ "$pid" != "$2" ] && [ -n "$ok" ] && [ "$ok" != "0" ] && [ "$ok" != "0.0" ]; then echo "$1 ok after $((i*2))s: pid $pid data $(echo "$d" | field data)"; PID=$pid; return 0; fi
    sleep 2
  done
  return 1
}
echo "== install from the .dmg"
MNT=$(mktemp -d); hdiutil attach -nobrowse -readonly -mountpoint "$MNT" "$DMG" >/dev/null || { echo "dmg won't open"; exit 1; }
ls "$MNT"; rm -rf "$APP"; ditto "$MNT/Demented Toolbox.app" "$APP"; hdiutil detach "$MNT" -force >/dev/null
[ -x "$APP/Contents/MacOS/DementedToolbox" ] || { echo "app missing after install"; exit 1; }
echo "== seed data"
python3 -c "import sys; sys.path.insert(0,'app'); from dt import db; c=db.connect(); c.execute(\"INSERT INTO mail_accounts(email,password,host,port,enabled,created_at) VALUES('keep@icloud.com','x','imap.mail.me.com',993,0,'2026-01-01')\"); c.execute(\"INSERT INTO orders(retailer,order_number,status,order_date,total,created_at,updated_at) VALUES('Target','E2E1','placed','2026-11-01',10,'x','x')\"); c.commit(); print(db.counts())"
echo "== first launch"
DT_E2E=1 "$APP/Contents/MacOS/DementedToolbox" >/dev/null 2>&1 &
if ! wait_ui "first launch" 0 120; then screencapture -x "$OUT/1-first.png"; dump; echo "the window never reached its server"; exit 1; fi
FIRST=$PID; sleep 3; screencapture -x "$OUT/1-first.png"
echo "== second launch brings the open copy forward"
"$APP/Contents/MacOS/DementedToolbox" >/dev/null 2>&1 & sleep 8
n=$(pgrep -f "Demented Toolbox.app/Contents/MacOS/DementedToolbox" | wc -l | tr -d ' '); echo "copies running: $n"
[ "$n" = "1" ] || { dump; echo "a second copy stayed open"; exit 1; }
UPDATES="${UPDATES:-1}"; RESTARTS="${RESTARTS:-0}"
[ "$UPDATES" -gt 1 ] && touch "$DATA/e2e-allow"
for n in $(seq 1 "$UPDATES"); do
  echo "== in-app update $n of $UPDATES"
  PREV=$PID
  curl -s -m 20 -X POST -H "Content-Type: application/json" -d "{\"path\": \"$(cd "$(dirname "$DMG")"; pwd)/$(basename "$DMG")\"}" http://127.0.0.1:8765/api/update/e2e_install; echo
  for i in 1 2 3; do sleep 5; screencapture -x "$OUT/2-during-$n-$i.png"; done
  if ! wait_ui "relaunch after update $n" "$PREV" 150; then screencapture -x "$OUT/3-after-$n.png"; dump; echo "after update $n the app did not come back"; exit 1; fi
  sleep 15; d=$(diag); screencapture -x "$OUT/3-after-$n.png"
  [ "$(echo "$d" | field pid)" = "$PID" ] || { dump; echo "the relaunched app did not stay up: $d"; exit 1; }
  echo "$d" | python3 -c "import json,sys; d=json.load(sys.stdin)['data']; sys.exit(0 if d.get('mail_accounts',0)>=1 and d.get('orders',0)>=1 else 1)" || { echo "data lost after update $n: $d"; exit 1; }
  [ -d "$APP.old" ] && { echo "old bundle left behind after update $n"; exit 1; }
  n2=$(pgrep -f "Demented Toolbox.app/Contents/MacOS/DementedToolbox" | wc -l | tr -d ' '); [ "$n2" = "1" ] || { dump; echo "$n2 copies running after update $n"; exit 1; }
done
for n in $(seq 1 "$RESTARTS"); do
  echo "== quit and reopen $n of $RESTARTS"
  PREV=$PID; osascript -e 'quit app "Demented Toolbox"' 2>/dev/null || kill "$PID"; sleep 4; kill -0 "$PREV" 2>/dev/null && kill "$PREV"; sleep 2
  open -n "$APP"
  if ! wait_ui "reopen $n" "$PREV" 120; then dump; echo "reopen $n failed"; exit 1; fi
  d=$(diag); echo "$d" | python3 -c "import json,sys; d=json.load(sys.stdin)['data']; sys.exit(0 if d.get('mail_accounts',0)>=1 and d.get('orders',0)>=1 else 1)" || { echo "data lost after reopen $n: $d"; exit 1; }
done
rm -f "$DATA/e2e-allow"; dump >/dev/null
echo "MAC TEST PASSED"
