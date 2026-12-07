"""Apple Intelligence helper (Mac only, opt-in): when the built-in readers can't make sense of an order email, ask Apple's on-device model.
Nothing leaves the Mac. Answers are suggestions: they're labelled 'AI-found' / 'AI-filled' and the order number must appear in the email."""
import json
import os
import platform
import re
import subprocess
import sys

from . import db

_CHECK = {}
STATUSES = {"placed", "shipped", "delayed", "out_for_delivery", "delivered", "cancelled", "refunded"}
DISCLAIMER = ("Apple Intelligence runs on this Mac and can make mistakes. Anything it finds is marked AI-found or AI-filled, "
              "is never used to cancel or delete anything, and an order number is only kept if it is written in the email.")


def helper():
    cands = []
    if getattr(sys, "frozen", False):
        cands += [os.path.join(os.path.dirname(sys.executable), "dt-ai"), os.path.join(getattr(sys, "_MEIPASS", ""), "dt-ai")]
    cands.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ai_helper", "dt-ai"))
    return next((p for p in cands if p and os.path.isfile(p) and os.access(p, os.X_OK)), "")


def mac_version():
    try:
        return tuple(int(x) for x in platform.mac_ver()[0].split(".")[:2] if x)
    except ValueError:
        return ()


def status(c=None):
    on = False
    if c is not None:
        on = db.get(c, "ai.enabled", "0") == "1"
    if sys.platform != "darwin":
        return {"supported": False, "enabled": False, "reason": "Apple Intelligence is only on Macs."}
    if mac_version() and mac_version() < (26, 0):
        return {"supported": False, "enabled": False, "reason": f"Needs macOS 26 or newer (this Mac has {platform.mac_ver()[0]})."}
    h = helper()
    if not h:
        return {"supported": False, "enabled": False, "reason": "This copy of the app was built without the Apple Intelligence helper."}
    if "r" not in _CHECK:
        _CHECK["r"] = _run(["--check"], None, 20) or {"available": False, "reason": "The helper didn't answer"}
    r = _CHECK["r"]
    if not r.get("available"):
        return {"supported": False, "enabled": False, "reason": "Apple Intelligence isn't available: " + str(r.get("reason") or "turn it on in System Settings → Apple Intelligence & Siri.")}
    return {"supported": True, "enabled": on, "reason": ""}


def _run(args, payload, timeout):
    h = helper()
    if not h:
        return None
    try:
        p = subprocess.run([h, *args], input=json.dumps(payload).encode() if payload is not None else b"", capture_output=True, timeout=timeout)
        return json.loads(p.stdout.decode("utf-8", "replace").strip().splitlines()[-1])
    except Exception:
        return None


def active(c):
    s = status(c)
    return s["supported"] and s["enabled"]


def extract(sender, subject, body, runner=None):
    """What the model found, checked against the email. None if nothing usable."""
    r = (runner or (lambda p: _run([], p, 90)))({"sender": sender, "subject": subject, "body": body})
    if not r or r.get("error") or not r.get("is_order"):
        return None
    text = f"{subject}\n{body}"
    no = re.sub(r"\s", "", str(r.get("order_number") or ""))
    if no and no.lower() not in re.sub(r"\s", "", text).lower():
        no = ""  # never keep an order number the email doesn't contain
    total = None
    try:
        t = float(str(r.get("total") or "").replace("$", "").replace(",", ""))
        if f"{t:.2f}" in text.replace(",", ""):
            total = t
    except ValueError:
        pass
    tracking = str(r.get("tracking") or "").strip()
    if tracking and tracking.replace(" ", "") not in text.replace(" ", ""):
        tracking = ""
    st = str(r.get("status") or "placed").strip().lower().replace(" ", "_")
    return {"retailer": str(r.get("retailer") or "").strip()[:60], "order_number": no[:40], "status": st if st in STATUSES else "placed",
            "product": str(r.get("product") or "").strip()[:200], "qty": max(1, int(r.get("qty") or 1)) if str(r.get("qty") or "1").isdigit() else 1,
            "total": total, "tracking": tracking[:60]}


def sweep(limit=25, runner=None):
    """Read emails waiting in Needs attention with the model and attach a suggestion to each ('AI-found'). Returns how many got one."""
    from . import mail
    c = db.connect()
    try:
        if runner is None and not active(c):
            return 0
        rows = db.rows(c, "SELECT * FROM attention WHERE resolved=0 AND (ai IS NULL OR ai='') ORDER BY id DESC LIMIT ?", (limit,))
        n = 0
        for a in rows:
            g = extract(a["sender"], a["subject"], a["body"] or a["snippet"] or "", runner)
            c.execute("UPDATE attention SET ai=? WHERE id=?", (json.dumps(g) if g else "{}", a["id"]))
            n += 1 if g else 0
        c.commit()
        return n
    finally:
        c.close()


def fill(c, oid, sender, subject, body, runner=None):
    """An order the reader found but without a product or total: let the model fill the gaps ('AI-filled')."""
    o = c.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
    if not o or (o["product"] and o["total"]):
        return []
    g = extract(sender, subject, body, runner)
    if not g:
        return []
    got = []
    if not o["product"] and g["product"]:
        c.execute("UPDATE orders SET product=? WHERE id=?", (g["product"], oid))
        got.append("product")
    if not o["total"] and g["total"]:
        c.execute("UPDATE orders SET total=? WHERE id=?", (g["total"], oid))
        got.append("total")
    if got:
        c.execute("UPDATE orders SET ai_fields=? WHERE id=?", (",".join(got), oid))
        c.commit()
    return got
