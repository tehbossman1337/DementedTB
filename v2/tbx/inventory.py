"""Inventory: what you're holding to resell, and the barcode memory that makes scanning fast.

The scan flow (the whole point of the phone app):
  scan(upc) -> if we've seen this barcode before, bump its stock and return the item;
               if not, return unmatched so the phone can ask what it is, then name_upc(...) records it forever.
After the first time you name a barcode, every later scan of it resolves instantly and offline.

No accounts, no bots — just stock you own. Order tracking can feed deliveries in here, but that's wired separately.
"""
import re

from . import config, db
from .server import get, post

# The inventory + upc_map tables are created by migration 0003 in db.py (migrations are centralized there).


def norm_upc(upc):
    """Barcodes come off the scanner with stray spaces/hyphens; keep just the digits."""
    return re.sub(r"\D", "", str(upc or ""))


def _row(c, iid):
    r = c.execute("SELECT * FROM inventory WHERE id=?", (iid,)).fetchone()
    return dict(r) if r else None


def _find_by_upc(c, upc):
    r = c.execute("SELECT * FROM inventory WHERE upc=? ORDER BY id LIMIT 1", (upc,)).fetchone()
    return dict(r) if r else None


def remember(c, upc, name, set_name="", product_type="", source="manual"):
    upc = norm_upc(upc)
    if not upc:
        return
    c.execute("""INSERT INTO upc_map(upc,name,set_name,product_type,source,created_at) VALUES(?,?,?,?,?,?)
                 ON CONFLICT(upc) DO UPDATE SET name=excluded.name, set_name=excluded.set_name,
                 product_type=excluded.product_type, source=excluded.source""",
              (upc, name.strip(), set_name, product_type, source, db.now()))


def known_upc(c, upc):
    r = c.execute("SELECT * FROM upc_map WHERE upc=?", (norm_upc(upc),)).fetchone()
    return dict(r) if r else None


def add_qty(c, iid, delta):
    it = _row(c, iid)
    if not it:
        raise ValueError("That item no longer exists.")
    newq = max(0, it["qty"] + int(delta))
    c.execute("UPDATE inventory SET qty=?, updated_at=? WHERE id=?", (newq, db.now(), iid))
    return _row(c, iid)


def create(c, name, upc="", qty=1, cost=None, price=None, set_name="", product_type="", retailer="", notes=""):
    name = (name or "").strip()
    if not name:
        raise ValueError("A product name is required.")
    c.execute("""INSERT INTO inventory(upc,name,set_name,product_type,qty,cost,price,retailer,notes,created_at,updated_at)
                 VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
              (norm_upc(upc), name, set_name, product_type, max(0, int(qty)), cost, price, retailer, notes, db.now(), db.now()))
    return _row(c, c.execute("SELECT last_insert_rowid()").fetchone()[0])


def scan(c, upc, qty=1):
    """Phone scan. Returns {matched, item} when the barcode is known, or {matched:False, upc} to prompt for naming."""
    upc = norm_upc(upc)
    if not upc:
        raise ValueError("That didn't look like a barcode.")
    qty = max(1, int(qty))
    it = _find_by_upc(c, upc)
    if it:
        return {"matched": True, "new": False, "item": add_qty(c, it["id"], qty)}
    m = known_upc(c, upc)
    if m:  # known product, first unit into stock
        it = create(c, m["name"], upc=upc, qty=qty, set_name=m["set_name"], product_type=m["product_type"])
        return {"matched": True, "new": True, "item": it}
    # unknown: try an online lookup to suggest a name (you still confirm it)
    suggestion = None
    from . import lookup
    if lookup.enabled(c):
        try:
            suggestion = lookup.lookup(c, upc)
        except Exception:
            suggestion = None
    return {"matched": False, "upc": upc, "suggestion": suggestion}


def name_upc(c, upc, name, qty=1, cost=None, price=None, set_name="", product_type="", retailer="", source="manual"):
    """First time a barcode is seen: record what it is (remembered forever) and put it into stock."""
    upc = norm_upc(upc)
    if not upc:
        raise ValueError("That didn't look like a barcode.")
    remember(c, upc, name, set_name, product_type, source)
    it = _find_by_upc(c, upc)
    if it:
        it = add_qty(c, it["id"], max(1, int(qty)))
    else:
        it = create(c, name, upc=upc, qty=qty, cost=cost, price=price, set_name=set_name, product_type=product_type, retailer=retailer)
    return it


FIELDS = {"name": str, "set_name": str, "product_type": str, "retailer": str, "notes": str, "cost": "num", "price": "num", "upc": "upc"}


def update(c, iid, fields):
    sets, args = [], []
    for k, v in (fields or {}).items():
        if k not in FIELDS:
            continue
        if FIELDS[k] == "num":
            v = None if v in ("", None) else float(str(v).replace("$", "").replace(",", ""))
        elif FIELDS[k] == "upc":
            v = norm_upc(v)
        else:
            v = str(v).strip()
        sets.append(f"{k}=?")
        args.append(v)
    if not sets:
        raise ValueError("Nothing to change.")
    if not _row(c, iid):
        raise ValueError("That item no longer exists.")
    c.execute(f"UPDATE inventory SET {', '.join(sets)}, updated_at=? WHERE id=?", (*args, db.now(), iid))
    return _row(c, iid)


def set_qty(c, iid, qty):
    if not _row(c, iid):
        raise ValueError("That item no longer exists.")
    c.execute("UPDATE inventory SET qty=?, updated_at=? WHERE id=?", (max(0, int(qty)), db.now(), iid))
    return _row(c, iid)


def remove(c, iid):
    c.execute("DELETE FROM inventory WHERE id=?", (iid,))
    return {"ok": True}


def list_items(c, query="", in_stock_only=False):
    sql = "SELECT * FROM inventory"
    where, args = [], []
    if query:
        where.append("(name LIKE ? OR set_name LIKE ? OR upc LIKE ? OR product_type LIKE ?)")
        args += [f"%{query}%"] * 4
    if in_stock_only:
        where.append("qty > 0")
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY updated_at DESC, id DESC"
    return db.rows(c, sql, args)


def summary(c):
    r = c.execute("""SELECT COUNT(*) items, COALESCE(SUM(qty),0) units,
                            COALESCE(SUM(qty*COALESCE(cost,0)),0) cost_value,
                            COALESCE(SUM(qty*COALESCE(price,0)),0) retail_value
                     FROM inventory""").fetchone()
    return {"items": r["items"], "units": r["units"],
            "cost_value": round(r["cost_value"], 2), "retail_value": round(r["retail_value"], 2)}


# ---- API --------------------------------------------------------------------
@get("/api/inventory")
def _(c, q):
    return {"items": list_items(c, (q.get("q", [""])[0]).strip(), q.get("in_stock", [""])[0] == "1"),
            "summary": summary(c)}


@post("/api/inventory/scan")
def _(c, b):
    return scan(c, b.get("upc"), int(b.get("qty") or 1))


@post("/api/inventory/name")
def _(c, b):
    return {"ok": True, "item": name_upc(c, b.get("upc"), b.get("name"), int(b.get("qty") or 1),
                                         cost=b.get("cost"), price=b.get("price"),
                                         set_name=b.get("set_name", ""), product_type=b.get("product_type", ""),
                                         retailer=b.get("retailer", ""), source=b.get("source", "manual"))}


@post("/api/inventory/adjust")
def _(c, b):
    return {"ok": True, "item": add_qty(c, int(b["id"]), int(b.get("delta") or 0))}


@post("/api/inventory/set")
def _(c, b):
    if "qty" in b and len(b) <= 2:
        return {"ok": True, "item": set_qty(c, int(b["id"]), int(b["qty"]))}
    return {"ok": True, "item": update(c, int(b["id"]), {k: v for k, v in b.items() if k != "id"})}


@post("/api/inventory/create")
def _(c, b):
    return {"ok": True, "item": create(c, b.get("name"), upc=b.get("upc", ""), qty=int(b.get("qty") or 1),
                                       cost=b.get("cost"), price=b.get("price"), set_name=b.get("set_name", ""),
                                       product_type=b.get("product_type", ""), retailer=b.get("retailer", ""))}


@post("/api/inventory/remove")
def _(c, b):
    return remove(c, int(b["id"]))


# ---- offline Pokémon set catalog (bundled; used by the phone's pick-list) ---
_CATALOG = {}


def catalog():
    global _CATALOG
    if not _CATALOG:
        import json
        import os
        p = os.path.join(config.WEB_DIR, "catalog.json")
        try:
            _CATALOG = json.load(open(p, encoding="utf-8"))
        except Exception:
            _CATALOG = {"sets": [], "product_types": []}
    return _CATALOG


@get("/api/catalog")
def _(c, q):
    return catalog()


# ---- online UPC lookup settings + manual lookup ----
@get("/api/lookup")
def _(c, q):
    from . import lookup
    return {"result": lookup.lookup(c, (q.get("upc", [""])[0]))}


@post("/api/lookup/settings")
def _(c, b):
    from . import lookup
    if "on" in b:
        db.put(c, lookup.PREF, "1" if b["on"] else "0")
    return {"ok": True, "enabled": lookup.enabled(c)}
