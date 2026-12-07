"""Stress test: a big mailbox, thousands of bot posts, many people clicking at once, backups and restores, bulk edits.
Runs the real app server against temporary data and a local mail server. Prints a report; exits 1 if anything failed.
Usage: python tests/stress/stress.py [--scale 1.0] [--report out.json]"""
import argparse, json, os, random, statistics, sys, tempfile, threading, time, urllib.request, urllib.error
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ap = argparse.ArgumentParser(); ap.add_argument("--scale", type=float, default=1.0); ap.add_argument("--report", default=""); A = ap.parse_args()
TMP = tempfile.mkdtemp(prefix="dt-stress-")
os.environ.update(DT_DATA=os.path.join(TMP, "app"), DT_NO_AUTO="1", DT_NO_TOAST="1", DATA_DIR=os.path.join(TMP, "lic"), ADMIN_TOKEN="adm")
os.makedirs(os.environ["DT_DATA"]); os.makedirs(os.environ["DATA_DIR"])
sys.path[:0] = [os.path.join(ROOT, "app"), os.path.join(ROOT, "license-server"), os.path.join(ROOT, "tests")]
import server as LS
from dt import arsenal, db, mail, orders, server as S, notify, raffles
import fake_imap as FI
notify.post_webhook = lambda *a, **k: "ok"  # never post to Discord from a test

FAILS, REPORT = [], {"platform": sys.platform, "scale": A.scale, "phases": {}}
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (f"  {extra}" if extra and not cond else ""), flush=True)
    if not cond:
        FAILS.append(f"{name} {extra}")
def phase(name):
    class P:
        def __enter__(s): s.t = time.time(); print(f"\n== {name}", flush=True); return s
        def __exit__(s, *e): REPORT["phases"][name] = round(time.time() - s.t, 2); print(f"   ({REPORT['phases'][name]}s)", flush=True)
    return P()
N = lambda n: max(1, int(n * A.scale))

print("data:", TMP, flush=True)
_fs, fport = FI.start(); FI.patch_login(mail, fport)
ls = LS.make_server(0); threading.Thread(target=ls.serve_forever, daemon=True).start()
lc = LS.db(); KEY = LS.make_license(lc, "Stress", "member", 365); lc.close()
c = db.connect(); db.put(c, "license_url", f"http://127.0.0.1:{ls.server_address[1]}")
srv, port = S.make_server(0); threading.Thread(target=srv.serve_forever, daemon=True).start()
port = srv.server_address[1]; BASE = f"http://127.0.0.1:{port}"
urllib.request.install_opener(urllib.request.build_opener(urllib.request.ProxyHandler({})))  # local only
def call(path, body=None, timeout=60):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None, method="POST" if body is not None else "GET",
                                 headers={"Content-Type": "application/json"})
    t = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(); return r.status, json.loads(raw or b"{}"), time.time() - t
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}"), time.time() - t
st, r, _ = call("/api/license/activate", {"key": KEY, "device_name": "stress"})
check("license activates", st == 200 and r.get("ok"), r)

# ------------------------------------------------------------------ 1. a big mailbox
STORES = [("Target <orders@oe1.target.com>", "Target", "Order #{n}", "9020039{n:08d}"), ("Walmart.com <help@walmart.com>", "Walmart", "Order number: {n}", "2000{n:09d}"),
          ("Best Buy <BestBuyInfo@emailinfo.bestbuy.com>", "Best Buy", "Order Number: BBY01-{n}", "8061{n:08d}"),
          ("Pokémon Center <noreply@pokemoncenter.com>", "Pokémon Center", "Order Number: P00{n}", "{n:08d}"), ("Amazon.com <auto-confirm@amazon.com>", "Amazon", "Order# 112-{a}-{b}", "")]
FOLDERS = ["INBOX", "Target", "Walmart", "Best Buy", "Pokemon", "Amazon", "Receipts/2026"]
with phase("mailbox: build"):
    orders_n, t0 = N(1200), time.time() - 20 * 86400
    expect = set()
    for i in range(orders_n):
        frm, ret, fmt, _ = STORES[i % len(STORES)]
        a, b = 1000000 + i, 2000000 + i
        no_line = fmt.format(n=10_000_000 + i, a=f"{a:07d}", b=f"{b:07d}")
        price = round(19.99 + (i % 40) * 3.25, 2)
        body = f"Thanks for your order!\n{no_line}\nPokemon TCG Booster Bundle #{i % 50}\nQty: 1\n${price}\nSubtotal ${price}\nTotal ${price}"
        FI.add(FI.make(frm, f"Thanks for your order! {no_line.split(':')[-1].strip()}", body, when=t0 + i * 300), FOLDERS[i % len(FOLDERS)])
        if i % 3 == 0:
            FI.add(FI.make(frm, "Your order has shipped", f"Good news! Your order has shipped.\n{no_line}\nTracking number 1Z999AA1{i:010d}", when=t0 + i * 300 + 86400), FOLDERS[(i + 1) % len(FOLDERS)])
        if i % 7 == 0:
            FI.add(FI.make(frm, "Your package was delivered", f"Your package was delivered.\n{no_line}", when=t0 + i * 300 + 3 * 86400), FOLDERS[i % len(FOLDERS)])
        if i % 29 == 0:
            FI.add(FI.make(frm, "Your order has been cancelled", f"We're sorry, your order was cancelled.\n{no_line}", when=t0 + i * 300 + 7200), "INBOX")
    for i in range(N(800)):  # noise: newsletters and receipts that are not orders
        FI.add(FI.make(f"News {i % 20} <news{i % 20}@promo.example.com>", f"This week's deals #{i}", "Big savings on everything. Unsubscribe here."), "INBOX")
    total_msgs = sum(len(b["msgs"]) for b in FI.BOXES.values())
    print(f"   {total_msgs} emails in {len(FI.BOXES)} folders", flush=True)
    REPORT["emails"] = total_msgs
mail.save_account(c, {"email": "stress@icloud.com", "password": "abcd-efgh-ijkl-mnop"})
with phase("mailbox: first full sync"):
    stats = mail.sync_all(full=True, announce=False)
    got = c.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    check(f"every order found ({got}/{orders_n})", got >= orders_n * 0.98, stats)
    check("shipped / delivered / cancelled applied", c.execute("SELECT COUNT(*) FROM orders WHERE status='delivered'").fetchone()[0] >= orders_n // 7 * 0.9
          and c.execute("SELECT COUNT(*) FROM orders WHERE status IN ('cancelled')").fetchone()[0] >= 1)
    check("no errors while syncing", not stats.get("errors"), stats)
with phase("mailbox: sync again (nothing new)"):
    before = c.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    mail.sync_all(full=False, announce=False)
    check("no duplicate orders after a second sync", c.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == before)
with phase("mailbox: new mail while syncing"):
    for i in range(N(100)):
        FI.add(FI.make("Target <orders@oe1.target.com>", f"Thanks for your order! #99{i:010d}", f"Order #99{i:010d}\nItem X\nTotal $10.00"), "Target")
    mail.sync_all(full=False, announce=False)
    check("new mail picked up incrementally", c.execute("SELECT COUNT(*) FROM orders WHERE order_number LIKE '99%'").fetchone()[0] >= N(100) * 0.98)

# ------------------------------------------------------------------ 2. thousands of bot posts
KINDS = [("Successful Checkout", "success"), ("Payment Declined", "failed"), ("Order held for review", "review"), ("Added to Cart", "cart"), ("Polar Newsletter", "ignore"), ("Task finished", None)]
with phase("arsenal: ingest posts"):
    posts = N(3000)
    for i in range(posts):
        title, _ = KINDS[i % len(KINDS)]
        bot = ["Valor", "Refract", "Polar", "Stellar", "Nebula"][i % 5]
        f = [{"name": "Product", "value": f"Booster Bundle &amp; Friends #{i % 60}"}, {"name": "Site", "value": ["Target", "Walmart", "Pokémon Center"][i % 3]}]
        if i % 2:
            f.append({"name": "Price", "value": f"${20 + i % 30}.99"})
        if title == "Task finished":
            f = []
        arsenal.ingest_message(c, {"id": f"s{i}", "timestamp": f"2026-11-{1 + i % 28:02d}T1{i % 10}:00:00+00:00", "author": {"username": bot},
                                   "embeds": [{"title": title, "description": "proxy 1.2.3.4:8080 me@x.com" if title == "Task finished" else "", "fields": f}]}, f"ch{i % 4}")
    n_ok = c.execute("SELECT COUNT(*) FROM checkouts WHERE status IN ('success','review')").fetchone()[0]
    n_fail = c.execute("SELECT COUNT(*) FROM checkout_fails").fetchone()[0]
    check("success + review posts stored", abs(n_ok - posts / 3) <= posts * 0.02 + 2, n_ok)
    check("declines counted, carts and newsletters skipped", abs(n_fail - posts / 6) <= posts * 0.02 + 2 and c.execute("SELECT COUNT(*) FROM checkouts WHERE product LIKE '%Cart%'").fetchone()[0] == 0, n_fail)
    check("no '&amp;' left in product names", c.execute("SELECT COUNT(*) FROM checkouts WHERE product LIKE '%&amp;%'").fetchone()[0] == 0)
    check("private details scrubbed from logs", c.execute("SELECT COUNT(*) FROM arsenal_logs WHERE body LIKE '%1.2.3.4%' OR body LIKE '%me@x.com%'").fetchone()[0] == 0)
with phase("arsenal: re-ingest (duplicates)"):
    before = c.execute("SELECT COUNT(*) FROM checkouts").fetchone()[0]
    for i in range(0, posts, 6):  # the success posts, read again (a rescan)
        arsenal.ingest_message(c, {"id": f"s{i}", "timestamp": "2026-11-01T10:00:00+00:00", "author": {"username": "Valor"}, "embeds": [{"title": "Successful Checkout", "fields": [{"name": "Product", "value": "x"}]}]}, f"ch{i % 4}")
    check("the same post is never stored twice", c.execute("SELECT COUNT(*) FROM checkouts").fetchone()[0] == before)

# ------------------------------------------------------------------ 3. many clicks at once, while mail and bot posts keep arriving
GETS = ["/api/shell", "/api/tracking", "/api/stats/stick", "/api/raffles", "/api/attention", "/api/mail/accounts", "/api/webhooks", "/api/notifications",
        "/api/arsenal/checkouts", "/api/arsenal/attention", "/api/arsenal/lists", "/api/arsenal/logs", "/api/settings", "/api/prefs", "/api/inv/dashboard",
        "/api/inv/items", "/api/inv/sales", "/api/inv/receipts", "/api/inv/tax", "/api/snapshots", "/api/ai/status", "/api/diag", "/api/inbox/state"]
def load(label, people, clicks, sync_every, post_every, p95_max):
    lat, errs, stop = {}, [], threading.Event()
    def writer():
        i = 0
        while not stop.is_set():
            cc = db.connect()
            try:
                arsenal.ingest_message(cc, {"id": f"w{label}{i}", "timestamp": "2026-12-01T10:00:00+00:00", "author": {"username": "Valor"}, "embeds": [{"title": "Successful Checkout", "fields": [{"name": "Product", "value": f"Live {i}"}, {"name": "Price", "value": "$9.99"}]}]}, "live")
                FI.add(FI.make("Walmart.com <help@walmart.com>", f"Order number: 7{len(label)}{i:09d}", f"Order number: 7{len(label)}{i:09d}\nThing\nTotal $5.00"), "Walmart")
            finally:
                cc.close()
            i += 1; stop.wait(post_every)
    def syncer():
        while not stop.is_set():
            mail.sync_all(full=False, announce=False); stop.wait(sync_every)
    def clicker(seed):
        rnd = random.Random(seed)
        for _ in range(clicks):
            p = rnd.choice(GETS)
            try:
                st, body, dt = call(p, timeout=120)
                lat.setdefault(p, []).append(dt)
                if st != 200 or (isinstance(body, dict) and body.get("error")):
                    errs.append(f"{p}: {st} {str(body)[:120]}")
            except Exception as e:
                errs.append(f"{p}: {e}")
            if rnd.random() < 0.15:  # some writes too
                cc = db.connect(); ids = [r[0] for r in cc.execute("SELECT id FROM orders ORDER BY random() LIMIT 3")]; cc.close()
                st, body, _ = call("/api/orders/bulk", {"ids": ids, "fields": {"carrier": rnd.choice(["UPS", "FedEx", "USPS"])}})
                if st != 200:
                    errs.append(f"bulk: {st} {body}")
    with phase(label):
        bg = [threading.Thread(target=writer, daemon=True), threading.Thread(target=syncer, daemon=True)]
        [t.start() for t in bg]
        ths = [threading.Thread(target=clicker, args=(s,)) for s in range(people)]
        [t.start() for t in ths]; [t.join() for t in ths]
        stop.set(); [t.join(timeout=120) for t in bg]
        allt = sorted(x for v in lat.values() for x in v)
        p95 = allt[int(len(allt) * 0.95)] if allt else 0
        res = {"requests": len(allt), "p50": round(statistics.median(allt), 3) if allt else 0, "p95": round(p95, 3),
               "slowest": sorted(((p, round(max(v), 2)) for p, v in lat.items()), key=lambda x: -x[1])[:5]}
        REPORT[label] = res
        print(f"   {res['requests']} requests · median {res['p50']}s · p95 {res['p95']}s · slowest {res['slowest'][:3]}", flush=True)
        check(f"{label}: no errors", not errs, errs[:5])
        check(f"{label}: 95% of requests within {p95_max}s", p95 < p95_max, res["slowest"])
# a heavy day: you plus a couple of open pages, mail checked every few seconds, bot posts every 0.2s
load("load: you using the app while mail and bot posts pour in", 3, N(80), 3, 0.2, 2)
# far past real use: 12 clients hammering while mail sync never stops. Must not break; slower is expected.
load("extreme: 12 clients while mail sync never stops", 12, N(60), 0.2, 0.05, 15)

# ------------------------------------------------------------------ 4. raffles, bulk edits, deletes at volume
with phase("bulk: raffles, edits, deletes"):
    ids = [r[0] for r in c.execute("SELECT id FROM orders LIMIT 1000")]
    st, r, dt = call("/api/orders/bulk", {"ids": ids, "fields": {"ship_to": "1 Test St, Ann Arbor, MI 48104"}})
    check(f"bulk edit 1000 orders ({dt:.1f}s)", st == 200 and r.get("changed") == len(ids) and dt < 30, r)
    t1 = time.time()
    for i in range(N(50)):
        raffles.add(c, {"retailer": "Target", "product": f"Raffle Item {i} Special", "deadline": "2026-12-31 23:59", "sent": "2026-11-01T10:00:00"}, f"<raf{i}>", "stress@icloud.com", "You won", announce=False)
    check(f"raffles listed ({time.time() - t1:.1f}s)", len(raffles.list_all(c)) >= N(50) and time.time() - t1 < 20)
    st, r, dt = call("/api/orders/delete", {"ids": ids[:200]}); print(f"   delete {dt:.1f}s", flush=True)
    check("delete 200 orders", st == 200 and c.execute("SELECT COUNT(*) FROM orders WHERE id IN (%s)" % ",".join(map(str, ids[:200]))).fetchone()[0] == 0)
    t1 = time.time()
    if os.environ.get("PROFILE"):
        import cProfile, pstats; pr = cProfile.Profile(); pr.enable(); mail.sync_account(1, full=True, announce=False); pr.disable(); pstats.Stats(pr).sort_stats("cumulative").print_stats(25)
    else:
        mail.sync_all(full=True, announce=False)
    print(f"   full resync {time.time() - t1:.1f}s", flush=True)
    check("deleted orders stay deleted after a full resync", c.execute("SELECT COUNT(*) FROM orders WHERE id IN (%s)" % ",".join(map(str, ids[:200]))).fetchone()[0] == 0
          and c.execute("SELECT COUNT(*) FROM deleted_orders").fetchone()[0] >= 200)

# ------------------------------------------------------------------ 5. backups
with phase("backups: snapshot, restore, integrity"):
    counts = db.counts()
    st, r, _ = call("/api/snapshots/make", {})
    check("snapshot made", st == 200 and r.get("ok"), r)
    c.execute("DELETE FROM checkouts"); c.commit()
    snaps = call("/api/snapshots")[1]["items"]
    st, r, dt = call("/api/snapshots/restore", {"path": snaps[0]["path"]})
    check(f"restore brings everything back ({dt:.1f}s)", st == 200 and db.counts()["checkouts"] == counts["checkouts"] and db.counts()["orders"] == counts["orders"], (counts, db.counts()))
    cc = db.connect()
    check("database passes SQLite's integrity check", cc.execute("PRAGMA integrity_check").fetchone()[0] == "ok")
    REPORT["db_mb"] = round(os.path.getsize(os.path.join(os.environ["DT_DATA"], "toolbox.db")) / 1048576, 1) if os.path.exists(os.path.join(os.environ["DT_DATA"], "toolbox.db")) else None
    REPORT["counts"] = db.counts()

REPORT["failures"] = FAILS
print(f"\n{'PASSED' if not FAILS else 'FAILED'}: {len(FAILS)} failure(s) · " + " · ".join(f"{k} {v}s" for k, v in REPORT["phases"].items()), flush=True)
if A.report:
    json.dump(REPORT, open(A.report, "w"), indent=1)
os._exit(1 if FAILS else 0)
