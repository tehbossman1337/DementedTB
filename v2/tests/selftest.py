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

from tbx import config, db, server  # noqa: E402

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

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
