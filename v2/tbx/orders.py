"""Orders, built from your own purchase-confirmation emails. parse() (parsers.py) turns an email into an event; apply_event()
files it against an order here. Status only ever moves forward (placed -> shipped -> out_for_delivery -> delivered); side
states (cancelled/refunded/returned/delayed) are recorded without rewinding progress.

When an order is delivered, its items can flow into inventory automatically (what you bought becomes stock you hold).
This is the only place orders touch inventory, and it's off nothing-bot: just your own purchases.
"""
from email import message_from_bytes
from email.header import decode_header, make_header

from . import db, inventory, parsers
from .server import get, post

AUTO_STOCK_KEY = "auto_stock_on_delivery"


def _auto_stock(c):
    return db.get(c, AUTO_STOCK_KEY, "1") == "1"


def _find(c, retailer, order_number, tracking=""):
    if order_number:
        r = c.execute("SELECT * FROM orders WHERE order_number=? AND retailer=?", (order_number, retailer)).fetchone()
        if r:
            return dict(r)
    if tracking:
        r = c.execute("SELECT * FROM orders WHERE tracking=? AND tracking!=''", (tracking,)).fetchone()
        if r:
            return dict(r)
    return None


def _order(c, oid):
    r = c.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
    if not r:
        return None
    o = dict(r)
    o["items"] = db.rows(c, "SELECT * FROM order_items WHERE order_id=? ORDER BY id", (oid,))
    o["events"] = db.rows(c, "SELECT * FROM order_events WHERE order_id=? ORDER BY ts, id", (oid,))
    return o


def _log(c, oid, status, note=""):
    c.execute("INSERT INTO order_events(order_id, ts, status, note) VALUES(?,?,?,?)", (oid, db.now(), status, note))


def apply_event(c, ev):
    """Create or advance an order from a parsed event. Returns (order_id, outcome)."""
    if ev["kind"] == "carrier":
        o = _find(c, "", "", ev.get("tracking", ""))
        if not o:
            return None, "carrier update for an unknown package"
        return _advance(c, o, ev)

    retailer, order_no = ev.get("retailer", ""), ev.get("order_number", "")
    if not order_no:
        return None, "no order number"
    o = _find(c, retailer, order_no, ev.get("tracking", ""))
    if o:
        return _advance(c, o, ev)

    c.execute("""INSERT INTO orders(retailer, order_number, status, total, tracking, carrier, placed_at, created_at, updated_at)
                 VALUES(?,?,?,?,?,?,?,?,?)""",
              (retailer, order_no, ev["status"], ev.get("total"), ev.get("tracking", ""), ev.get("carrier", ""),
               ev.get("when", ""), db.now(), db.now()))
    oid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
    for it in ev.get("items", []):
        c.execute("INSERT INTO order_items(order_id, name, qty, price) VALUES(?,?,?,?)",
                  (oid, it["name"], it.get("qty", 1), it.get("price")))
    _log(c, oid, ev["status"], "order added")
    if ev["status"] == "delivered":
        _maybe_stock(c, oid)
    return oid, "created"


def _advance(c, o, ev):
    oid = o["id"]
    changed = []
    new_status = ev["status"]
    # forward-only for the main line; side states are recorded but don't move the status backward
    if new_status in parsers.SIDE_STATES:
        if o["status"] != new_status:
            c.execute("UPDATE orders SET status=?, updated_at=? WHERE id=?", (new_status, db.now(), oid))
            _log(c, oid, new_status, "from email")
            changed.append(new_status)
    elif parsers.rank(new_status) > parsers.rank(o["status"]):
        c.execute("UPDATE orders SET status=?, updated_at=? WHERE id=?", (new_status, db.now(), oid))
        _log(c, oid, new_status, "from email")
        changed.append(new_status)
    # fill in details we didn't have yet
    for col in ("tracking", "carrier"):
        if ev.get(col) and not o.get(col):
            c.execute(f"UPDATE orders SET {col}=?, updated_at=? WHERE id=?", (ev[col], db.now(), oid))
    if ev.get("total") and not o.get("total"):
        c.execute("UPDATE orders SET total=?, updated_at=? WHERE id=?", (ev["total"], db.now(), oid))
    if new_status == "delivered" or "delivered" in changed:
        _maybe_stock(c, oid)
    return oid, ("advanced:" + ",".join(changed)) if changed else "no change"


def _maybe_stock(c, oid):
    """On delivery, add the order's items to inventory once. Cost = what you paid (the line price)."""
    o = c.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
    if not o or o["to_inventory"]:
        return
    if not _auto_stock(c):
        return
    items = db.rows(c, "SELECT * FROM order_items WHERE order_id=?", (oid,))
    for it in items:
        existing = c.execute("SELECT id FROM inventory WHERE lower(name)=lower(?) LIMIT 1", (it["name"],)).fetchone()
        if existing:
            inventory.add_qty(c, existing[0], it["qty"] or 1)
        else:
            inventory.create(c, it["name"], qty=it["qty"] or 1, cost=it.get("price"), retailer=o["retailer"])
    c.execute("UPDATE orders SET to_inventory=1 WHERE id=?", (oid,))


# ---- ingest from email ------------------------------------------------------
def ingest(c, sender, subject, body, date=None):
    ev, reason = parsers.parse(sender, subject, body, date)
    if not ev:
        return {"order": None, "reason": reason}
    oid, outcome = apply_event(c, ev)
    return {"order": _order(c, oid) if oid else None, "outcome": outcome, "reason": reason, "event_status": ev["status"]}


def _hdr(msg, name):
    try:
        return str(make_header(decode_header(msg.get(name, ""))))
    except Exception:
        return msg.get(name, "") or ""


def _body(msg):
    html = text = ""
    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            if ctype not in ("text/plain", "text/html"):
                continue
            try:
                payload = part.get_payload(decode=True) or b""
                chunk = payload.decode(part.get_content_charset() or "utf-8", "replace")
            except Exception:
                continue
            if ctype == "text/html":
                html += chunk
            else:
                text += chunk
    else:
        try:
            text = (msg.get_payload(decode=True) or b"").decode(msg.get_content_charset() or "utf-8", "replace")
        except Exception:
            text = msg.get_payload() or ""
    return html or text


def ingest_raw(c, raw):
    """Feed a whole RFC822 email (what IMAP hands back). Returns the same shape as ingest()."""
    msg = message_from_bytes(raw if isinstance(raw, (bytes, bytearray)) else raw.encode("utf-8", "replace"))
    return ingest(c, _hdr(msg, "From"), _hdr(msg, "Subject"), _body(msg), msg.get("Date"))


def list_orders(c, query="", status=""):
    sql = "SELECT * FROM orders"
    where, args = [], []
    if query:
        where.append("(retailer LIKE ? OR order_number LIKE ? OR tracking LIKE ?)")
        args += [f"%{query}%"] * 3
    if status and status != "all":
        where.append("status=?")
        args.append(status)
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY updated_at DESC, id DESC"
    out = db.rows(c, sql, args)
    for o in out:
        o["item_count"] = c.execute("SELECT COALESCE(SUM(qty),0) FROM order_items WHERE order_id=?", (o["id"],)).fetchone()[0]
    return out


def summary(c):
    rows = db.rows(c, "SELECT status, COUNT(*) n FROM orders GROUP BY status")
    by = {r["status"]: r["n"] for r in rows}
    return {"total": sum(by.values()), "by_status": by,
            "open": sum(n for s, n in by.items() if s in ("placed", "shipped", "out_for_delivery", "delayed"))}


# ---- API --------------------------------------------------------------------
@get("/api/orders")
def _(c, q):
    return {"orders": list_orders(c, (q.get("q", [""])[0]).strip(), q.get("status", [""])[0]), "summary": summary(c)}


@get("/api/orders/get")
def _(c, q):
    return {"order": _order(c, int(q.get("id", ["0"])[0]))}


@post("/api/orders/ingest")
def _(c, b):
    if b.get("raw"):
        return ingest_raw(c, b["raw"])
    return ingest(c, b.get("sender", ""), b.get("subject", ""), b.get("body", ""), b.get("date"))


@post("/api/orders/settings")
def _(c, b):
    if "auto_stock" in b:
        db.put(c, AUTO_STOCK_KEY, "1" if b["auto_stock"] else "0")
    return {"ok": True, "auto_stock": _auto_stock(c)}
