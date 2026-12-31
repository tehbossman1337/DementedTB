"""Online UPC lookup. When a barcode isn't known yet, try a public UPC database to pre-fill the product name, so you confirm
instead of typing from scratch. Misses are expected (free databases are patchy, especially for TCG) — then you name it by hand.

Results are cached (hits and misses) so re-scanning never hits the network twice, which also respects the free rate limit.
The network call is isolated in _http_fetch and injectable, so everything here is testable offline.
"""
import json
import urllib.parse
import urllib.request

from . import db

PREF = "upc_lookup"          # "1" = try online lookup on unknown barcodes (default on)
CACHE_PREFIX = "lk:"


def enabled(c):
    return db.get(c, PREF, "1") == "1"


def _http_fetch(upc):
    """Query UPCitemdb's free trial endpoint (no key). Returns {name, brand} or None. Network-only; injected in tests."""
    url = "https://api.upcitemdb.com/prod/trial/lookup?upc=" + urllib.parse.quote(upc)
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "DementedToolbox"})
    with urllib.request.urlopen(req, timeout=8) as r:
        data = json.loads(r.read())
    items = data.get("items") or []
    if not items:
        return None
    it = items[0]
    title = (it.get("title") or "").strip()
    if not title:
        return None
    return {"name": title[:200], "brand": (it.get("brand") or "").strip()[:80], "source": "upcitemdb"}


def lookup(c, upc, fetch=None):
    """Return {name, brand, source} for a barcode, or None. Cached both ways."""
    upc = "".join(ch for ch in str(upc or "") if ch.isdigit())
    if not upc:
        return None
    cached = db.get(c, CACHE_PREFIX + upc, None)
    if cached is not None:
        try:
            v = json.loads(cached)
            return v or None
        except ValueError:
            pass
    try:
        res = (fetch or _http_fetch)(upc)
    except Exception:
        res = None            # network error: treat as a miss, but don't cache so it can retry later
        db.put(c, CACHE_PREFIX + upc + ":err", db.now())
        return None
    db.put(c, CACHE_PREFIX + upc, json.dumps(res or {}))   # cache the hit, or the miss as {}
    return res
