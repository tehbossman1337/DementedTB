#!/bin/bash
# Install/update end-to-end on a real Mac. Builds the .app, launches it, seeds data, then swaps in a staged copy and
# relaunches — proving the app comes back and data (which lives outside the bundle) survives. Run from v2/.
set -euo pipefail
export BUILD="${BUILD:-100}"
bash packaging/build_mac.sh

APPDIR=/tmp/dt-install; STAGED=/tmp/dt-staged
rm -rf "$APPDIR" "$STAGED"; mkdir -p "$APPDIR" "$STAGED"
cp -R "dist/Demented Toolbox.app" "$APPDIR/Demented Toolbox.app"
cp -R "dist/Demented Toolbox.app" "$STAGED/Demented Toolbox.app"
BIN="$APPDIR/Demented Toolbox.app/Contents/MacOS/Demented Toolbox"
export DT_DATA=/tmp/dt-data; rm -rf "$DT_DATA"; mkdir -p "$DT_DATA"

wait_health() { for i in $(seq 40); do curl -fsS http://127.0.0.1:8765/api/health >/dev/null 2>&1 && return 0; sleep 1; done; return 1; }
seeded_units() { curl -fsS http://127.0.0.1:8765/api/inventory | python3 -c "import json,sys;print(json.load(sys.stdin)['summary']['units'])"; }

echo "== launch installed app"
DT_HEADLESS=1 "$BIN" --server-only > /tmp/run1.log 2>&1 & APP1=$!
wait_health || { echo "app didn't serve:"; cat /tmp/run1.log; exit 1; }
BUILD_SEEN=$(curl -fsS http://127.0.0.1:8765/api/health | python3 -c "import json,sys;d=json.load(sys.stdin);print(d['build'], d['mac'])")
echo "   health: build=$BUILD_SEEN"
[ "$BUILD_SEEN" = "100 True" ] || { echo "wrong build/platform: $BUILD_SEEN"; exit 1; }
# bundled web + catalog served
curl -fsS http://127.0.0.1:8765/ | grep -q "Demented Toolbox" || { echo "UI not served from bundle"; exit 1; }
curl -fsS http://127.0.0.1:8765/api/catalog | python3 -c "import json,sys;assert len(json.load(sys.stdin)['sets'])>=60" || { echo "catalog not bundled"; exit 1; }
# seed data
curl -fsS -X POST -H 'Content-Type: application/json' -d '{"upc":"820650593215","name":"SV 151 ETB","qty":5,"cost":40}' http://127.0.0.1:8765/api/inventory/name >/dev/null
U=$(seeded_units); echo "   seeded units=$U"; [ "$U" = "5" ] || { echo "seed failed"; exit 1; }

echo "== swap in the staged build and relaunch (data must survive)"
# drive the real swap with source tbx; relaunch by exec'ing the new binary directly (headless-safe, no GUI 'open')
python3 - "$APP1" "$STAGED/Demented Toolbox.app" "$APPDIR/Demented Toolbox.app" <<'PY' &
import sys, time, subprocess, threading, os
sys.path.insert(0, os.getcwd())
from tbx import updater
pid, staged, target = int(sys.argv[1]), sys.argv[2], sys.argv[3]
threading.Timer(1.0, lambda: subprocess.run(["kill", str(pid)])).start()  # simulate the old app quitting
def relaunch(appdir):
    subprocess.Popen([os.path.join(appdir, "Contents/MacOS/Demented Toolbox"), "--server-only"],
                     env={**os.environ, "DT_HEADLESS": "1"})
updater.apply_update(pid, staged, target, relaunch=relaunch, wait_timeout=30)
PY
sleep 4
wait_health || { echo "app did not come back after update:"; cat /tmp/run1.log; exit 1; }
U2=$(seeded_units); echo "   units after update=$U2"
[ "$U2" = "5" ] || { echo "DATA LOST after update: $U2"; exit 1; }
[ -d "$APPDIR/Demented Toolbox.app" ] && [ ! -d "$APPDIR/Demented Toolbox.app.old" ] || { echo "bundle swap left junk"; exit 1; }
pkill -f "Demented Toolbox.app/Contents/MacOS" || true
echo "MAC E2E PASSED"
