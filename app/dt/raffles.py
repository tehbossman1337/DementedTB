"""Raffle / drawing wins: Target and Pokémon Center email you that you can buy something before a deadline. Listed on the Raffles page with an
alert, then linked to the order when its confirmation arrives in the same email account."""
from datetime import datetime, timedelta

from . import db, notify


def add(c, rf, mid, account, subject, announce=True):
    if c.execute("SELECT 1 FROM raffles WHERE message_id=?", (mid,)).fetchone():
        return None
    rid = c.execute("INSERT INTO raffles(retailer,account,product,deadline,message_id,subject,won_at,created_at) VALUES(?,?,?,?,?,?,?,?)",
                    (rf["retailer"], account or "", rf.get("product") or "", rf.get("deadline") or "", mid, subject[:200], rf.get("sent") or db.now(), db.now())).lastrowid
    c.commit()
    link_open(c)  # already ordered? (the confirmation may have been read first)
    r = c.execute("SELECT * FROM raffles WHERE id=?", (rid,)).fetchone()
    if announce and not r["order_id"] and not (r["deadline"] and r["deadline"] < datetime.now().strftime("%Y-%m-%d %H:%M")):
        notify.notify(c, "raffle", f"Raffle won: {rf['retailer']}", (rf.get("product") or subject)[:200], link="raffles", dedupe=f"raffle:{rid}",
                      fields={"Buy by": _nice(rf.get("deadline")), "Account": account})
    return rid


def _nice(d):
    try:
        return datetime.strptime(d, "%Y-%m-%d %H:%M").strftime("%b %d, %I:%M %p").replace(" 0", " ")
    except (TypeError, ValueError):
        return d or ""


def link(c, rid, oid):
    r = c.execute("SELECT * FROM raffles WHERE id=?", (rid,)).fetchone()
    o = c.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
    if not r or not o:
        raise ValueError("Not found")
    c.execute("UPDATE raffles SET order_id=? WHERE id=?", (oid, rid))
    if not c.execute("SELECT 1 FROM order_events WHERE order_id=? AND status='raffle'", (oid,)).fetchone():
        ts = r["won_at"] or r["created_at"]
        first = c.execute("SELECT MIN(ts) FROM order_events WHERE order_id=?", (oid,)).fetchone()[0]
        if first and first <= ts:  # the win always comes first, even when the email was read after the order
            try:
                ts = (datetime.fromisoformat(first[:19]) - timedelta(seconds=1)).isoformat(timespec="seconds")
            except ValueError:
                ts = first
        c.execute("INSERT INTO order_events(order_id,ts,status,note) VALUES(?,?,?,?)", (oid, ts, "raffle", f"Raffle won ({r['retailer']})"))
    c.commit()


def link_open(c):
    """Tie open wins to the first order from the same store and account placed after the win (within 7 days)."""
    n = 0
    for r in db.rows(c, "SELECT * FROM raffles WHERE order_id IS NULL AND dismissed=0"):
        won = r["won_at"] or r["created_at"] or ""
        taken = {x[0] for x in c.execute("SELECT order_id FROM raffles WHERE order_id IS NOT NULL")}
        q = ("SELECT * FROM orders WHERE retailer=? AND substr(COALESCE(NULLIF(order_date,''),created_at),1,10) BETWEEN ? AND ?"
             + (" AND lower(account)=lower(?)" if r["account"] else "") + " ORDER BY COALESCE(NULLIF(order_date,''),created_at)")
        try:
            end = (datetime.strptime(won[:19].replace("T", " "), "%Y-%m-%d %H:%M:%S") + timedelta(days=7)).isoformat(timespec="seconds")
        except ValueError:
            continue
        args = [r["retailer"], won[:10], end[:10]] + ([r["account"]] if r["account"] else [])
        cands = [o for o in db.rows(c, q, args) if o["id"] not in taken]
        want = _words(r["product"])
        if want:  # the order with the raffle's product wins over an unrelated one placed the same week
            best = max(cands, key=lambda o: len(want & _words(o["product"] + " " + " ".join(i[0] for i in c.execute("SELECT name FROM order_items WHERE order_id=?", (o["id"],))))), default=None)
            ok = best and len(want & _words(best["product"] + " " + " ".join(i[0] for i in c.execute("SELECT name FROM order_items WHERE order_id=?", (best["id"],))))) >= min(2, len(want))
            cands = [best] if ok else []  # the email named a product: only an order for it counts
        o = cands[0] if cands else None
        if o:
            link(c, r["id"], o["id"])
            n += 1
    return n


def _words(s):
    import re
    return set(re.findall(r"[a-z0-9]{4,}", (s or "").lower())) - {"pokemon", "pokémon", "collection", "with", "from"}


def list_all(c):
    rows = db.rows(c, "SELECT * FROM raffles WHERE dismissed=0 ORDER BY (order_id IS NOT NULL), COALESCE(NULLIF(deadline,''),'9999'), id DESC")
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    for r in rows:
        r["expired"] = bool(r["deadline"]) and r["deadline"] < now and not r["order_id"]
        r["deadline_nice"] = _nice(r["deadline"])
        if r["order_id"]:
            o = c.execute("SELECT order_number, status FROM orders WHERE id=?", (r["order_id"],)).fetchone()
            r["order"] = dict(o) if o else None
    return rows


def dismiss(c, rid):
    c.execute("UPDATE raffles SET dismissed=1 WHERE id=?", (rid,))
    c.commit()
