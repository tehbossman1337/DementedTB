"""Stress test for the rebuilt backend. Big inventory, a flood of order emails, many clients hammering the API at once,
rapid repeat-scans, and a database integrity check at the end. Exits non-zero if anything errors or latency blows out.

Usage: python tests/stress.py [--scale 1.0]
"""
import argparse
import json
import os
import statistics
import sys
import tempfile
import threading
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["DT_DATA"] = tempfile.mkdtemp(prefix="dt2-stress-")
os.environ["DT_NO_KEYCHAIN"] = "1"

from tbx import db, server, inventory as inv, orders as ords, phone  # noqa: E402,F401

A = argparse.ArgumentParser()
A.add_argument("--scale", type=float, default=1.0)
args = A.parse_args()
N = lambda n: max(1, int(n * args.scale))

fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (f"  {extra}" if extra and not cond else ""), flush=True)
    if not cond:
        fails.append(name)

def phase(label):
    class P:
        def __enter__(s): s.t = time.time(); print(f"\n== {label}", flush=True); return s
        def __exit__(s, *e): print(f"   {label}: {time.time()-s.t:.2f}s", flush=True)
    return P()

srv, port = server.make_server(0)
threading.Thread(target=srv.serve_forever, daemon=True).start()
B = f"http://127.0.0.1:{port}"
OP = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def call(path, body=None, timeout=60):
    r = urllib.request.Request(B + path, data=(json.dumps(body).encode() if body is not None else None),
                               headers={"Content-Type": "application/json"}, method=("POST" if body is not None else "GET"))
    t = time.time()
    try:
        resp = OP.open(r, timeout=timeout)
        return resp.status, json.loads(resp.read() or b"{}"), time.time() - t
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}"), time.time() - t

c = db.connect()
db.put(c, "upc_lookup", "0")  # stress must not hit the network

# 1. big inventory via the scan/name flow
with phase("inventory: name + stock many distinct barcodes"):
    items = N(4000)
    for i in range(items):
        inv.name_upc(c, f"8200000{i:06d}", f"Product {i % 500} set {i % 80}", qty=1 + (i % 3),
                     set_name=f"Set {i % 80}", product_type=["ETB", "Booster Box", "Tin"][i % 3], cost=10 + i % 90)
    check(f"all {items} barcodes stored", c.execute("SELECT COUNT(*) FROM upc_map").fetchone()[0] == items)

with phase("inventory: rapid repeat-scans (known barcodes just increment)"):
    t0 = time.time(); scans = N(4000)
    for i in range(scans):
        r = inv.scan(c, f"8200000{i % 1000:06d}")
        if not r["matched"]:
            check("repeat-scan matched", False); break
    rate = scans / (time.time() - t0)
    print(f"   {rate:.0f} scans/sec", flush=True)
    check("repeat-scan throughput is healthy (>200/s)", rate > 200, f"{rate:.0f}/s")

# 2. a flood of order emails
STORES = [("Target <orders@oe1.target.com>", "Order #{n}", "Thanks for your order!\nOrder #{n}\nBooster Bundle Qty 1 $19.99\nOrder total $21.49"),
          ("Amazon.com <auto-confirm@amazon.com>", "Order 112-{a}-{b}", "Thank you for your order. Order # 112-{a}-{b} Order total: $25.00"),
          ("Walmart <help@walmart.com>", "Order {n}", "Thanks for your order. Order number: {n} Total $30.00")]
with phase("orders: ingest a flood of confirmation emails"):
    made = N(3000)
    for i in range(made):
        frm, subj, body = STORES[i % 3]
        n = 9020030000000 + i
        a, b = f"{1000000+i:07d}", f"{2000000+i:07d}"
        ords.ingest(c, frm, subj.format(n=n, a=a, b=b), body.format(n=n, a=a, b=b))
    got = c.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    check(f"orders created ({got}/{made})", got >= made * 0.98, got)

with phase("orders: re-ingest (dedupe) + deliveries flow to stock"):
    before = c.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    units_before = inv.summary(c)["units"]
    delivered = N(500)
    for k in range(delivered):
        i = k * 3  # the Target orders (store index 0) use #n as the order number, so a Target delivered email matches them
        n = 9020030000000 + i
        ords.ingest(c, "Target <orders@oe1.target.com>", f"delivered #{n}", f"Your order #{n} was delivered.")
        ords.ingest(c, "Target <orders@oe1.target.com>", f"delivered #{n}", f"Your order #{n} was delivered.")  # twice
    check("re-ingest created no duplicate orders", c.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == before)
    deliv = c.execute("SELECT COUNT(*) FROM orders WHERE status='delivered'").fetchone()[0]
    check(f"deliveries registered ({deliv})", deliv >= delivered * 0.98, deliv)
    check("delivered items added to stock once", inv.summary(c)["units"] > units_before)

# 3. concurrent clients while orders keep arriving. Two phases:
#    - realistic (a phone + a desktop + mail coming in): latency must stay snappy
#    - extreme overload (12 clients + nonstop writes, far beyond real single-user use): must never error, latency may degrade
GETS = ["/api/health", "/api/inventory", "/api/orders", "/api/catalog", "/api/inventory?q=Product", "/api/orders?status=delivered"]

def run_load(label, clients, per_client, ingest_ms, p95_max):
    import random
    lat, errs, stop = [], [], threading.Event()
    def ingester():
        i = 0
        while not stop.is_set():
            ords.ingest(db.connect(), "Target <orders@oe1.target.com>", "x", f"Thanks for your order! Order #77{label[0]}{i:08d} Total $5.00")
            i += 1
            stop.wait(ingest_ms / 1000)
    def client(seed):
        rnd = random.Random(seed)
        for _ in range(per_client):
            st, body, dt = call(rnd.choice(GETS))
            lat.append(dt)
            if st != 200 or (isinstance(body, dict) and body.get("error")):
                errs.append(f"GET {st} {str(body)[:60]}")
            if rnd.random() < 0.3:
                st, _, dt = call("/api/inventory/scan", {"upc": f"8200000{rnd.randint(0,999):06d}"})
                lat.append(dt)
                if st != 200:
                    errs.append(f"scan {st}")
    with phase(label):
        bg = threading.Thread(target=ingester, daemon=True); bg.start()
        ths = [threading.Thread(target=client, args=(s,)) for s in range(clients)]
        [t.start() for t in ths]; [t.join() for t in ths]
        stop.set(); bg.join(timeout=10)
        allt = sorted(lat); p95 = allt[int(len(allt) * 0.95)]
        print(f"   {len(allt)} requests · median {statistics.median(allt):.3f}s · p95 {p95:.3f}s", flush=True)
        check(f"{label}: no errors", not errs, errs[:5])
        check(f"{label}: p95 < {p95_max}s", p95 < p95_max, f"{p95:.2f}s")

run_load("realistic load (3 clients, mail every 400ms)", 3, N(80), 400, 2.5)
run_load("extreme overload (12 clients, nonstop writes)", 12, N(80), 50, 25)

# 4. remote pairing gate holds up
with phase("phone: gate holds under remote requests"):
    os.environ["DT_FORCE_REMOTE"] = "1"
    rs, rp = server.make_server(0); threading.Thread(target=rs.serve_forever, daemon=True).start()
    rb = f"http://127.0.0.1:{rp}"
    def rget(path, body=None, headers=None):
        r = urllib.request.Request(rb + path, data=(json.dumps(body).encode() if body is not None else None),
                                   headers={"Content-Type": "application/json", **(headers or {})}, method=("POST" if body is not None else "GET"))
        try:
            x = OP.open(r, timeout=10); return x.status
        except urllib.error.HTTPError as e:
            return e.code
    blocked = sum(1 for _ in range(200) if rget("/api/inventory") == 403)
    check("every unauthorized remote request is refused", blocked == 200, blocked)
    phone.set_enabled(db.connect(), True); tok = phone.token(db.connect())
    okc = sum(1 for _ in range(100) if rget("/api/health", headers={"Authorization": "Bearer " + tok}) == 200)
    check("paired remote requests all succeed", okc == 100, okc)
    os.environ["DT_FORCE_REMOTE"] = "0"

# 5. integrity + size
with phase("database integrity after the pounding"):
    check("integrity_check ok", db.connect().execute("PRAGMA integrity_check").fetchone()[0] == "ok")
    dbsize = os.path.getsize(db.config.DB_PATH) / 1048576 if os.path.exists(db.config.DB_PATH) else 0
    print(f"   inventory={inv.summary(c)['items']} items, orders={c.execute('SELECT COUNT(*) FROM orders').fetchone()[0]}, db={dbsize:.1f}MB", flush=True)

print(f"\n{'STRESS PASSED' if not fails else 'STRESS FAILED: ' + ', '.join(fails)}", flush=True)
sys.exit(1 if fails else 0)
