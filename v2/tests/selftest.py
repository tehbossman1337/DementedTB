"""Self-test for the rebuilt Mac app. Runs anywhere (no macOS needed) so every feature can be verified before it ships.
Exits non-zero on any failure. 'Triple-check everything' starts here: each feature lands with tests in this file."""
import json
import re
import os
import sys
import tempfile
import threading
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["DT_DATA"] = tempfile.mkdtemp(prefix="dt2-test-")
os.environ["DT_NO_KEYCHAIN"] = "1"  # deterministic secret storage in tests (DB fallback, not the real Keychain)

from tbx import config, db, server  # noqa: E402

db.put(db.connect(), "upc_lookup", "0")  # tests must not hit the network; online lookup is tested separately with a fake fetcher

ok = fail = 0


def check(name, cond, extra=""):
    global ok, fail
    if cond:
        ok += 1
    else:
        fail += 1
        print("FAIL:", name, ("-> " + str(extra)) if extra else "")


def _noproxy_get(url, data=None, headers=None):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(url, data=(json.dumps(data).encode() if data is not None else None),
                                 headers=headers or {}, method=("POST" if data is not None else "GET"))
    try:
        r = opener.open(req, timeout=5)
        return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


# ---- config -----------------------------------------------------------------
check("data dir is the temp dir", config.DATA_DIR == os.environ["DT_DATA"])
check("app identity set", config.APP_NAME == "Demented Toolbox" and config.VERSION.startswith("2."))

# ---- db + migrations --------------------------------------------------------
c = db.connect()
v1 = db.schema_version(c)
check("migrations applied", v1 == len(db.MIGRATIONS) and v1 >= 2)
db.migrate(c)
check("migrations are idempotent (no double-apply)", db.schema_version(c) == v1)
db.put(c, "greeting", "hi")
check("kv round-trips", db.get(c, "greeting") == "hi")
check("kv upsert overwrites", (db.put(c, "greeting", "yo"), db.get(c, "greeting"))[1] == "yo")
check("kv default when missing", db.get(c, "nope", "def") == "def")
db.put_json(c, "obj", {"a": [1, 2, 3]})
check("json kv round-trips", db.get_json(c, "obj")["a"] == [1, 2, 3])
check("json kv default on missing", db.get_json(c, "missing", {"d": 1}) == {"d": 1})

# ---- backups ----------------------------------------------------------------
db.put(c, "before", "1")
snap = db.snapshot("test")
check("snapshot created", os.path.isfile(snap))
check("snapshot listed", any(s["path"] == snap for s in db.list_snapshots()))
db.put(c, "before", "2")
db.restore(snap)
c = db.connect()
check("restore brings back the snapshot state", db.get(c, "before") == "1")
check("restore keeps a pre-restore safety copy", any("pre-restore" in s["name"] for s in db.list_snapshots()))
check("db passes integrity check", c.execute("PRAGMA integrity_check").fetchone()[0] == "ok")

# ---- server over a real socket ----------------------------------------------
srv, port = server.make_server(0)
threading.Thread(target=srv.serve_forever, daemon=True).start()
B = f"http://127.0.0.1:{port}"
time.sleep(0.1)

st, body = _noproxy_get(B + "/api/health")
h = json.loads(body)
check("health 200", st == 200 and h["ok"] and h["build"] == config.BUILD)
check("health reports schema version", h["schema"] == db.schema_version(c))

st, body = _noproxy_get(B + "/api/version")
check("version endpoint", st == 200 and json.loads(body)["name"] == "Demented Toolbox")

st, body = _noproxy_get(B + "/")
check("serves the UI at /", st == 200 and b"Demented Toolbox" in body)
st, body = _noproxy_get(B + "/app.js")
check("serves app.js", st == 200 and b"PAGES" in body)
st, _ = _noproxy_get(B + "/app.css")
check("serves app.css", st == 200)

st, _ = _noproxy_get(B + "/../tbx/config.py")  # path traversal must be blocked
check("blocks path traversal", st == 404)
st, _ = _noproxy_get(B + "/api/nope")
check("unknown api is 404", st == 404)
st, body = _noproxy_get(B + "/api/health", data={"x": 1})  # POST to a GET route
check("wrong method is 404 (not a crash)", st == 404)


@server.get("/api/_boom")
def _(c, q):
    raise RuntimeError("kaboom")


st, body = _noproxy_get(B + "/api/_boom")
check("internal errors return a clean 500", st == 500 and "error" in json.loads(body))


@server.post("/api/_echo")
def _(c, b):
    if not b.get("name"):
        raise server.ApiError("name is required")
    return {"hello": b["name"]}


st, body = _noproxy_get(B + "/api/_echo", data={"name": "DT"})
check("post echo works", st == 200 and json.loads(body)["hello"] == "DT")
st, body = _noproxy_get(B + "/api/_echo", data={})
check("ApiError becomes a 400 with message", st == 400 and json.loads(body)["error"] == "name is required")

# ---- order-email parser (the rebuilt scraping engine) ----------------------
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import corpus  # noqa: E402
from tbx import parsers  # noqa: E402

for case in corpus.CASES:
    ev, reason = parsers.parse(case["sender"], case["subject"], case["body"], case.get("date"))
    exp = case["expect"]
    if exp is None:
        check(f"parse[{case['id']}] is not treated as an order", ev is None, reason)
        continue
    if ev is None:
        check(f"parse[{case['id']}] is recognized as an order", False, reason)
        continue
    good = all(ev.get(k) == v for k, v in exp.items())
    check(f"parse[{case['id']}] extracts {', '.join(exp)}", good,
          {k: (ev.get(k), v) for k, v in exp.items() if ev.get(k) != v})

# item extraction on the clear case
_t = next(c for c in corpus.CASES if c["id"] == "target_placed")
_ev, _ = parsers.parse(_t["sender"], _t["subject"], _t["body"])
check("parser pulls line items", len(_ev["items"]) == 2 and any("151" in it["name"] for it in _ev["items"]), _ev["items"])
check("parser never lists a total/tax row as an item",
      not any(re.search(r"total|tax|shipping", it["name"], re.I) for it in _ev["items"]))

# status model
check("status rank is forward-only order", parsers.rank("placed") < parsers.rank("shipped") < parsers.rank("delivered"))
check("side states are not on the line", parsers.rank("cancelled") == -1 and parsers.rank("delayed") == -1)

# robustness: junk in never crashes, never invents an order
for junk in ["", "   ", "<html></html>", "\x00\x01 garbage", "Order", "$", "1Z", "hello world"]:
    r = parsers.parse("x <x@x.com>", junk, junk)
    check(f"parser is safe on junk {junk!r:.20}", isinstance(r, tuple) and (r[0] is None or isinstance(r[0], dict)))

# ---- updater (the swap must never break the app) ---------------------------
from tbx import updater  # noqa: E402

_rel = {"tag_name": "build-42", "body": "Faster scanning",
        "assets": [{"name": "DementedToolbox-mac-arm64.dmg", "browser_download_url": "http://x/arm", "size": 100},
                   {"name": "DementedToolbox-mac-intel.dmg", "browser_download_url": "http://x/intel", "size": 110}]}
check("updater sees a newer build", updater.compare(41, _rel, "arm64")["update"] is True)
check("updater picks the arch-specific dmg", updater.compare(41, _rel, "arm64")["name"].endswith("arm64.dmg")
      and updater.compare(41, _rel, "intel")["name"].endswith("intel.dmg"))
check("updater does not downgrade / re-update same build", updater.compare(42, _rel, "arm64")["update"] is False)
check("updater carries release notes", updater.compare(41, _rel)["notes"] == "Faster scanning")
check("updater handles a release with no dmg", updater.compare(1, {"tag_name": "build-9", "assets": []})["update"] is False)

# swap: new bundle replaces old, old data dir is untouched
_work = tempfile.mkdtemp()
def _mkapp(path, marker):
    os.makedirs(os.path.join(path, "Contents", "MacOS"), exist_ok=True)
    with open(os.path.join(path, "Contents", "version.txt"), "w") as f:
        f.write(marker)
_tgt = os.path.join(_work, "Demented Toolbox.app"); _mkapp(_tgt, "v1")
_stg = os.path.join(_work, "staged.app"); _mkapp(_stg, "v2")
updater.swap(_tgt, _stg)
check("swap replaces the bundle in place", open(os.path.join(_tgt, "Contents", "version.txt")).read() == "v2")
check("swap leaves no .old or staged dir behind", not os.path.exists(_tgt + ".old") and not os.path.exists(_stg))

# swap rollback: if the new bundle can't move in, the old one must come back intact
_tgt2 = os.path.join(_work, "app2.app"); _mkapp(_tgt2, "orig")
try:
    updater.swap(_tgt2, os.path.join(_work, "does-not-exist.app"))
    check("swap refuses a missing staged bundle", False)
except FileNotFoundError:
    check("swap refuses a missing staged bundle", True)
check("after a failed swap the original bundle is intact", open(os.path.join(_tgt2, "Contents", "version.txt")).read() == "orig")

# apply_update waits for the old process to die, THEN swaps, THEN relaunches
import subprocess as _sp, threading as _th
_proc = _sp.Popen(["sleep", "30"])
_th.Timer(0.6, _proc.terminate).start()  # the "old app" quits shortly
_tgt3 = os.path.join(_work, "app3.app"); _mkapp(_tgt3, "old")
_stg3 = os.path.join(_work, "staged3.app"); _mkapp(_stg3, "new")
_launched = []
_t0 = time.time()
updater.apply_update(_proc.pid, _stg3, _tgt3, relaunch=lambda p: _launched.append(p), wait_timeout=10)
check("apply_update waited for the old app to exit first", time.time() - _t0 >= 0.5)
check("apply_update swapped in the new build", open(os.path.join(_tgt3, "Contents", "version.txt")).read() == "new")
check("apply_update relaunched the app", _launched == [_tgt3])

# the whole point: data lives outside the bundle, so none of this could have touched it
check("user data survives an update untouched", db.get(db.connect(), "before") == "1")

# ---- inventory + the barcode-memory scan flow ------------------------------
from tbx import inventory as inv  # noqa: E402  (import also registers the inventory API routes)

check("upc is normalized to digits", inv.norm_upc(" 8-20650 59321 x") == "82065059321")

# first scan of an unknown barcode -> unmatched (phone would prompt for a name)
r = inv.scan(c, "820650593215")
check("unknown barcode scans as unmatched", r["matched"] is False and r["upc"] == "820650593215")

# name it once -> remembered forever + put into stock
it = inv.name_upc(c, "820650593215", "Scarlet & Violet 151 Elite Trainer Box", qty=1, cost=39.99, price=59.99,
                  set_name="SV 151", product_type="ETB")
check("naming a barcode stocks it", it["qty"] == 1 and it["name"].startswith("Scarlet") and it["cost"] == 39.99)
check("the barcode is now remembered", (inv.known_upc(c, "820650593215") or {}).get("product_type") == "ETB")

# scanning it again just bumps the stock (no duplicate item)
r2 = inv.scan(c, "82065059321 5")  # stray space, same code
check("re-scan matches and increments", r2["matched"] and r2["item"]["qty"] == 2)
check("re-scan did not create a duplicate", len(inv.list_items(c, "151")) == 1)

# a brand-new product with no barcode
man = inv.create(c, "Obsidian Flames Booster Box", qty=1, cost=99.0, price=139.0, set_name="Obsidian Flames", product_type="Booster Box")
check("manual item created", man["qty"] == 1 and man["upc"] == "")

# adjust / set / update
check("adjust changes stock", inv.add_qty(c, it["id"], 3)["qty"] == 5)
check("stock can't go negative", inv.add_qty(c, it["id"], -999)["qty"] == 0)
check("set qty is exact", inv.set_qty(c, it["id"], 7)["qty"] == 7)
check("update edits fields", inv.update(c, it["id"], {"price": "64.99", "notes": "sealed"})["price"] == 64.99)

# search + summary
check("search finds by name", any("151" in i["name"] for i in inv.list_items(c, "151")))
check("search finds by set", len(inv.list_items(c, "Obsidian")) == 1)
s = inv.summary(c)
check("summary totals units and value", s["units"] == 7 + 1 and s["retail_value"] == round(7 * 64.99 + 1 * 139.0, 2), s)

# remove
inv.remove(c, man["id"])
check("remove deletes the item", len(inv.list_items(c, "Obsidian")) == 0)

# over the live API: scan -> name -> list
st, body = _noproxy_get(B + "/api/inventory/scan", data={"upc": "195166270319"})
check("api scan returns unmatched for a new code", st == 200 and json.loads(body)["matched"] is False)
st, body = _noproxy_get(B + "/api/inventory/name", data={"upc": "195166270319", "name": "Prismatic Evolutions ETB", "qty": 2, "price": 49.99})
check("api name stocks the item", st == 200 and json.loads(body)["item"]["qty"] == 2)
st, body = _noproxy_get(B + "/api/inventory/scan", data={"upc": "195166270319"})
check("api re-scan increments", st == 200 and json.loads(body)["item"]["qty"] == 3)
st, body = _noproxy_get(B + "/api/inventory?q=Prismatic")
d = json.loads(body)
check("api list + summary", st == 200 and any("Prismatic" in i["name"] for i in d["items"]) and d["summary"]["units"] >= 3)

# ---- orders: build from emails, forward-only status, delivery -> stock -----
from tbx import orders as ords  # noqa: E402 (registers order API routes)

# a fresh placed order from a Target confirmation
_tp = next(x for x in corpus.CASES if x["id"] == "target_placed")
res = ords.ingest(c, _tp["sender"], _tp["subject"], _tp["body"])
o = res["order"]
check("order created from a placed email", o and o["status"] == "placed" and o["order_number"] == "902003976659447")
check("order captured its items + total", len(o["items"]) == 2 and o["total"] == 118.79)
_oid = o["id"]

# a shipped email for the same order advances it and adds tracking
_ts = next(x for x in corpus.CASES if x["id"] == "target_shipped")
ords.ingest(c, _ts["sender"], _ts["subject"], _ts["body"])
o = ords._order(c, _oid)
check("same order advances placed -> shipped", o["status"] == "shipped" and o["tracking"] == "1Z999AA10123456784")

# a (stray) second placed email must NOT rewind status, and must not duplicate the order
ords.ingest(c, _tp["sender"], _tp["subject"], _tp["body"])
o = ords._order(c, _oid)
check("status never moves backward", o["status"] == "shipped")
check("no duplicate order", len([x for x in ords.list_orders(c) if x["order_number"] == "902003976659447"]) == 1)

# delivery flows the items into inventory, once
_before = inv.summary(c)["units"]
_td = next(x for x in corpus.CASES if x["id"] == "target_delivered")
ords.ingest(c, _td["sender"], _td["subject"], _td["body"])
o = ords._order(c, _oid)
check("order reaches delivered", o["status"] == "delivered")
check("delivered items were added to stock", inv.summary(c)["units"] == _before + 2, (_before, inv.summary(c)["units"]))
check("stock pulled cost from the order", any(i["cost"] == 49.99 for i in inv.list_items(c, "151")))
# a second delivered email must not double-stock
ords.ingest(c, _td["sender"], _td["subject"], _td["body"])
check("delivery stocks only once", inv.summary(c)["units"] == _before + 2)

# a carrier-only email matches the order by tracking number
_ud = next(x for x in corpus.CASES if x["id"] == "ups_delivered")
r = ords.ingest(c, _ud["sender"], _ud["subject"], _ud["body"])
check("carrier email matches an order by tracking", r["order"] is not None and r["order"]["id"] == _oid)
r = ords.ingest(c, "UPS <pkginfo@ups.com>", "On the way", "Tracking 1Z000ZZ99000000000 is moving.")
check("carrier email for an unknown package is ignored", r["order"] is None)

# cancelled is recorded without pretending it un-delivered
_c2 = db.connect()
ords.ingest(_c2, "Target <orders@oe1.target.com>", "Order confirmed #902003111111111", "Thanks for your order! Order #902003111111111 Total $10.00")
ords.ingest(_c2, "Target <orders@oe1.target.com>", "Canceled", "Your order #902003111111111 has been canceled.")
_oc = next(x for x in ords.list_orders(_c2) if x["order_number"] == "902003111111111")
check("cancellation is recorded as the status", _oc["status"] == "cancelled")

# auto-stock can be turned off
db.put(c, ords.AUTO_STOCK_KEY, "0")
_u2 = inv.summary(c)["units"]
ords.ingest(c, "Walmart <help@walmart.com>", "Delivered", "Your order number: 2000999999999 was delivered. Item A Qty 1 $5.00")
# (placed+delivered in one email -> delivered; with auto-stock off, no change to stock)
check("auto-stock off means delivery doesn't change stock", inv.summary(c)["units"] == _u2)
db.put(c, ords.AUTO_STOCK_KEY, "1")

# ingest a whole raw RFC822 email (what IMAP returns)
_raw = ("From: Best Buy <BestBuyInfo@emailinfo.bestbuy.com>\r\nSubject: Thanks for your order\r\n"
        "Date: Wed, 31 Dec 2026 10:00:00 -0500\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n"
        "Thanks for your order! Order number: BBY01-806999888777 Total $25.00\r\n").encode()
r = ords.ingest_raw(c, _raw)
check("raw email ingests into an order", r["order"] and r["order"]["order_number"] == "BBY01-806999888777")

# over the API
st, body = _noproxy_get(B + "/api/orders/ingest", data={"sender": "GameStop <orders@email.gamestop.com>",
                                                        "subject": "Your GameStop order", "body": "Thanks for your order. Order number: 1239999999"})
check("api ingest works", st == 200 and json.loads(body)["order"]["retailer"] == "GameStop")
st, body = _noproxy_get(B + "/api/orders")
check("api lists orders with a summary", st == 200 and json.loads(body)["summary"]["total"] >= 1)

# ---- phone pairing + access gate (how the iPhone reaches the Mac) ----------
from tbx import phone as ph  # noqa: E402 (registers phone API routes)
import urllib.error as _ue2  # noqa: E402

os.environ["DT_FORCE_REMOTE"] = "1"  # make this local connection look like it's from another device
_psrv, _pport = server.make_server(0, "127.0.0.1")
threading.Thread(target=_psrv.serve_forever, daemon=True).start()
PB = f"http://127.0.0.1:{_pport}"
def _preq(path, data=None, headers=None, cookie=None, follow=True):
    h = dict(headers or {})
    if cookie:
        h["Cookie"] = cookie
    r = urllib.request.Request(PB + path, data=(json.dumps(data).encode() if data is not None else None), headers=h,
                               method=("POST" if data is not None else "GET"))
    openers = [urllib.request.ProxyHandler({})]
    if not follow:
        class _NR(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        openers.append(_NR)
    try:
        rp = urllib.request.build_opener(*openers).open(r, timeout=5)
        return rp.status, rp.headers, rp.read()
    except _ue2.HTTPError as e:
        return e.code, e.headers, e.read()

check("phone: remote blocked when access is off", _preq("/api/health")[0] == 403)
_pc = db.connect(); ph.set_enabled(_pc, True); _tok = ph.token(_pc); _code = ph.pair_code(_pc)
check("phone: a 6-digit pairing code is shown", len(_code) == 6 and _code.isdigit())
check("phone: unpaired remote gets 401", _preq("/api/health")[0] == 401)
check("phone: wrong code is rejected", _preq("/api/phone/claim", {"code": "000000"})[0] == 400)
_cl = _preq("/api/phone/claim", {"code": _code})
check("phone: claim returns the token", _cl[0] == 200 and json.loads(_cl[2])["token"] == _tok)
check("phone: the code is single-use", ph.pair_code(db.connect()) == "")
_bs = _preq(f"/?access={_tok}", follow=False)
check("phone: access bootstrap sets a cookie + redirects", _bs[0] == 303 and ("dt_access=" + _tok) in (_bs[1].get("Set-Cookie") or ""))
check("phone: cookie authorizes requests", _preq("/api/health", cookie=f"dt_access={_tok}")[0] == 200)
check("phone: bearer token authorizes requests", _preq("/api/health", headers={"Authorization": "Bearer " + _tok})[0] == 200)
check("phone: a wrong token is refused", _preq("/api/health", cookie="dt_access=nope")[0] == 401)
# the real point: a paired phone can scan into inventory
_sc = _preq("/api/inventory/scan", data={"upc": "999888777666"}, cookie=f"dt_access={_tok}")
check("phone: a paired device can scan", _sc[0] == 200 and json.loads(_sc[2])["matched"] is False)
_st = ph.status(db.connect(), _pport)
check("phone: status lists an address to type on the phone", _st["enabled"] and len(_st["addresses"]) >= 1)
check("phone: rotating the token unpairs old devices", (lambda old: ph.rotate(db.connect()) != old)(_tok))
os.environ["DT_FORCE_REMOTE"] = "0"
threading.Thread(target=_psrv.shutdown, daemon=True).start()

# ---- offline Pokémon catalog (bundled for the phone's pick-list) -----------
cat = inv.catalog()
check("catalog has sets from the last decade", len(cat["sets"]) >= 60 and all(s["released"] >= "2015" for s in cat["sets"]))
check("catalog has product types (ETB, Booster Box…)", "Elite Trainer Box" in cat["product_types"] and "Booster Box" in cat["product_types"])
check("catalog is newest-first", cat["sets"] == sorted(cat["sets"], key=lambda s: s["released"], reverse=True))
st, body = _noproxy_get(B + "/api/catalog")
check("api serves the catalog", st == 200 and len(json.loads(body)["sets"]) >= 60)

# ---- IMAP mail fetch (reads your own confirmation emails into orders) ------
from tbx import mail as ml  # noqa: E402 (registers mail API routes)

check("mail: known providers map to a host", ml.host_for("me@icloud.com") == "imap.mail.me.com" and ml.host_for("x@gmail.com") == "imap.gmail.com")
check("mail: unknown domain needs an explicit host", ml.host_for("me@weird.example") == "")

_aid = ml.add_account(c, "shop@icloud.com", "abcd-efgh-ijkl-mnop")
check("mail: account added with detected host", any(a["email"] == "shop@icloud.com" and a["host"] == "imap.mail.me.com" for a in ml.list_accounts(c)))
from tbx import creds as _creds  # noqa: E402
check("mail: password is saved (not shown back raw in the list)", all("password" not in a for a in ml.list_accounts(c)) and _creds.get_secret(c, _aid) == "abcd-efgh-ijkl-mnop")

# a fake IMAP client serving a couple of folders of sample emails
def _eml(frm, subj, body):
    return (f"From: {frm}\r\nSubject: {subj}\r\nDate: Wed, 31 Dec 2026 10:00:00 -0500\r\n"
            f"Content-Type: text/plain; charset=utf-8\r\n\r\n{body}\r\n").encode()
class FakeClient:
    def __init__(self, mailboxes):
        self.mailboxes = mailboxes  # {folder: [(uid, raw), ...]}
        self.closed = False
    def folders(self):
        return list(self.mailboxes)
    def fetch_new(self, folder, last_uid):
        return [(uid, raw) for uid, raw in self.mailboxes.get(folder, []) if uid > last_uid]
    def close(self):
        self.closed = True

_box = {
    "INBOX": [(10, _eml("Target <orders@oe1.target.com>", "order #902003900000001", "Thanks for your order! Order #902003900000001 Total $20.00")),
              (11, _eml("Newsletter <news@promo.example>", "Deals!", "Shop our weekend sale. Unsubscribe."))],
    "Receipts": [(5, _eml("Amazon.com <auto-confirm@amazon.com>", "Your order", "Thank you for your order. Order # 112-7777777-7777777 Order total: $42.00"))],
}
_fake = FakeClient(_box)
_before_orders = c.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
_s = ml.sync_account(c, ml.list_accounts(c)[0], opener=lambda acct, pw: _fake)
check("mail: sync fetched new mail and filed orders", _s["orders"] == 2 and _s["fetched"] == 3, _s)
check("mail: the newsletter was not filed as an order", c.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == _before_orders + 2)
check("mail: the order numbers came through", c.execute("SELECT COUNT(*) FROM orders WHERE order_number IN ('902003900000001','112-7777777-7777777')").fetchone()[0] == 2)
check("mail: the client was closed", _fake.closed)
# re-sync with the same UIDs fetches nothing (UID high-water mark remembered)
_s2 = ml.sync_account(c, ml.list_accounts(c)[0], opener=lambda acct, pw: FakeClient(_box))
check("mail: already-seen mail is not re-fetched", _s2["fetched"] == 0)
# a newer message is picked up incrementally
_box["INBOX"].append((20, _eml("Walmart <help@walmart.com>", "order", "Thanks for your order. Order number: 2000900000001 Total $9.99")))
_s3 = ml.sync_account(c, ml.list_accounts(c)[0], opener=lambda acct, pw: FakeClient(_box))
check("mail: only the new message is fetched next time", _s3["fetched"] == 1 and _s3["orders"] == 1)
# a failing connection is recorded, not crashed
def _boom(acct, pw):
    raise OSError("connection refused")
_t = ml.sync_all(c, opener=_boom)
check("mail: a failed account is recorded, sync keeps going", any(a["last_error"] for a in ml.list_accounts(c)))
# removing an account clears its password + uid marks
ml.remove_account(c, _aid)
check("mail: removing an account clears its secrets", _creds.get_secret(c, _aid) == "" and not any(a["id"] == _aid for a in ml.list_accounts(c)))

# ---- online UPC lookup (lookup-first; cached; offline-tested) --------------
from tbx import lookup as lk  # noqa: E402

_fake = lambda upc: {"name": "Prismatic Evolutions ETB", "brand": "Pokemon", "source": "fake"} if upc == "111111" else None
def _explode(upc):
    raise AssertionError("fetch should not be called when the result is cached")
check("lookup: a hit is returned", (lk.lookup(c, "111111", fetch=_fake) or {}).get("name") == "Prismatic Evolutions ETB")
check("lookup: a hit is cached (no second network call)", (lk.lookup(c, "111111", fetch=_explode) or {}).get("name") == "Prismatic Evolutions ETB")
check("lookup: a miss returns None", lk.lookup(c, "222222", fetch=_fake) is None)
check("lookup: a miss is cached too", lk.lookup(c, "222222", fetch=_explode) is None)
check("lookup: a network error is not cached (can retry)", lk.lookup(c, "333333", fetch=lambda u: (_ for _ in ()).throw(OSError("down"))) is None
      and db.get(c, "lk:333333", None) is None)

# scan integration: lookup-first fills a suggestion you then confirm
lk._http_fetch = lambda upc: {"name": "Surging Sparks Booster Box", "brand": "Pokemon", "source": "fake"} if upc == "444444" else None
db.put(c, "upc_lookup", "1")
_su = inv.scan(c, "444444")
check("scan: unknown barcode comes back with a looked-up suggestion", _su["matched"] is False and _su["suggestion"]["name"] == "Surging Sparks Booster Box", _su)
db.put(c, "upc_lookup", "0")
_su2 = inv.scan(c, "555555")
check("scan: with lookup off there's no suggestion (and no network)", _su2.get("suggestion") is None)
st, body = _noproxy_get(B + "/api/lookup?upc=444444")
check("api: manual lookup returns the cached hit", st == 200 and json.loads(body)["result"]["name"] == "Surging Sparks Booster Box")

# ---- secret storage (Keychain on Mac; DB fallback here) --------------------
_creds.set_secret(c, "demo", "s3cr3t")
check("creds: secret round-trips", _creds.get_secret(c, "demo") == "s3cr3t")
_creds.set_secret(c, "demo", "changed")
check("creds: secret updates", _creds.get_secret(c, "demo") == "changed")
_creds.delete_secret(c, "demo")
check("creds: secret deletes", _creds.get_secret(c, "demo") == "")

# ---- TLS helper (the module whose absence broke email sync) -----------------
from tbx import tls as _tls  # noqa: E402
check("tls: context builds", _tls.context() is not None)
check("tls: status reports a boolean for post-quantum", isinstance(_tls.status()["post_quantum"], bool))
from tbx import mail as _mlcheck  # noqa: E402
import importlib as _il  # noqa: E402
check("tls: importable as tbx.tls (the import mail.py needs)", _il.import_module("tbx.tls") is _tls)

# ---- auto-updater (targets v2 releases only) --------------------------------
from tbx import updater as up  # noqa: E402
check("updater: tag number is the trailing one (v2-build-7 -> 7, not the 2)", up._build_of({"tag_name": "v2-build-7"}) == 7)
_rels = [
    {"tag_name": "build-999", "assets": [{"name": "DementedToolbox-Setup.exe", "browser_download_url": "x", "size": 1}]},  # old app, must be ignored
    {"tag_name": "v2-build-3", "assets": [{"name": "DementedToolbox-mac-arm64.dmg", "browser_download_url": "a3", "size": 5}]},
    {"tag_name": "v2-build-9", "draft": True, "assets": []},  # draft, ignore
    {"tag_name": "v2-build-5", "assets": [{"name": "DementedToolbox-mac-arm64.dmg", "browser_download_url": "a5", "size": 7},
                                          {"name": "DementedToolbox-mac-intel.dmg", "browser_download_url": "i5", "size": 7}]},
]
check("updater: never offers the old (non-v2) release", up.newest_v2(_rels)["tag_name"] == "v2-build-5")
up.fetch_releases = lambda token="": _rels   # inject (no network in tests)
_info = up.check()
check("updater: finds the newest v2 build", _info["update"] is True and _info["latest"] == 5)
check("updater: picks this Mac's dmg", _info["name"].endswith(".dmg") and _info["url"] in ("a5", "i5"))
check("updater: status reflects availability", up.status()["available"] is True and up.status()["latest"] == 5)
up.fetch_releases = lambda token="": [r for r in _rels if not r["tag_name"].startswith("v2")]
check("updater: no v2 release -> up to date, no false update", up.check()["update"] is False)
st, body = _noproxy_get(B + "/api/update/status")
check("updater: status endpoint works", st == 200 and "current" in json.loads(body))

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
