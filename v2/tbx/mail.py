"""Reads your own purchase-confirmation emails over IMAP and files them as orders (via orders.ingest_raw).

Only your mailbox, read-only: it fetches messages and parses them; it never sends, deletes, or moves anything. The sync
logic is written against a tiny client interface (folders / fetch_new), so it's fully testable with a fake client — the real
imaplib wrapper is thin and used only at runtime on the Mac.
"""
import imaplib
import threading
import time

from . import config, db, orders
from .server import get, post

POLL_SECONDS = 60

# Common providers -> IMAP host, so the user usually only types their email + an app password.
HOSTS = {
    "icloud.com": "imap.mail.me.com", "me.com": "imap.mail.me.com", "mac.com": "imap.mail.me.com",
    "gmail.com": "imap.gmail.com", "googlemail.com": "imap.gmail.com",
    "outlook.com": "outlook.office365.com", "hotmail.com": "outlook.office365.com", "live.com": "outlook.office365.com",
    "yahoo.com": "imap.mail.yahoo.com",
}


def host_for(email):
    dom = email.split("@")[-1].lower().strip()
    return HOSTS.get(dom, "")


# ---- accounts ---------------------------------------------------------------
def add_account(c, email, password, host="", port=993):
    email = (email or "").strip()
    if "@" not in email:
        raise ValueError("Enter a full email address.")
    host = (host or host_for(email)).strip()
    if not host:
        raise ValueError("I don't know the mail server for that address — enter the IMAP host (e.g. imap.gmail.com).")
    c.execute("""INSERT INTO mail_accounts(email, host, port, enabled, created_at) VALUES(?,?,?,1,?)
                 ON CONFLICT(email) DO UPDATE SET host=excluded.host, port=excluded.port, enabled=1""",
              (email, host, int(port or 993), db.now()))
    aid = c.execute("SELECT id FROM mail_accounts WHERE email=?", (email,)).fetchone()[0]
    db.put(c, f"mailpw:{aid}", password or "")   # app-specific password, stored in the per-user data dir
    return aid


def list_accounts(c):
    out = db.rows(c, "SELECT id, email, host, port, enabled, last_sync, last_error FROM mail_accounts ORDER BY id")
    for a in out:
        a["has_password"] = bool(db.get(c, f"mailpw:{a['id']}", ""))
    return out


def remove_account(c, aid):
    c.execute("DELETE FROM mail_accounts WHERE id=?", (aid,))
    c.execute("DELETE FROM kv WHERE key=? OR key LIKE ?", (f"mailpw:{aid}", f"uid:{aid}:%"))
    return {"ok": True}


def set_enabled(c, aid, on):
    c.execute("UPDATE mail_accounts SET enabled=? WHERE id=?", (1 if on else 0, aid))
    return {"ok": True}


# ---- the IMAP wrapper (thin; used at runtime on the Mac) --------------------
class ImapClient:
    def __init__(self, host, port, email, password):
        self.host, self.port, self.email, self.password = host, port, email, password
        self.M = None

    def connect(self):
        from . import tls
        self.M = imaplib.IMAP4_SSL(self.host, self.port, ssl_context=tls.context())
        self.M.login(self.email, self.password)
        return self

    def folders(self):
        typ, data = self.M.list()
        names = []
        for raw in data or []:
            line = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
            # the mailbox name is the last quoted field, or the final token
            name = line.split(' "')[-1].strip().strip('"') if '"' in line else line.split()[-1]
            if name and "\\Noselect" not in line:
                names.append(name)
        return names or ["INBOX"]

    def fetch_new(self, folder, last_uid):
        """Return [(uid, raw_bytes)] for messages with UID greater than last_uid, oldest first."""
        try:
            self.M.select(f'"{folder}"', readonly=True)
        except Exception:
            return []
        typ, data = self.M.uid("search", None, f"UID {int(last_uid) + 1}:*")
        if typ != "OK" or not data or not data[0]:
            return []
        uids = [int(x) for x in data[0].split() if int(x) > last_uid]
        out = []
        for uid in sorted(uids):
            typ, msg = self.M.uid("fetch", str(uid), "(RFC822)")
            if typ == "OK" and msg and isinstance(msg[0], tuple):
                out.append((uid, msg[0][1]))
        return out

    def close(self):
        try:
            self.M.logout()
        except Exception:
            pass


def _default_opener(account, password):
    return ImapClient(account["host"], account["port"], account["email"], password).connect()


# ---- sync (pure, testable) --------------------------------------------------
def sync_account(c, account, opener=_default_opener, max_messages=400):
    """Fetch new mail for one account and file any orders. opener(account, password) -> a client with folders()/fetch_new()/close()."""
    password = db.get(c, f"mailpw:{account['id']}", "")
    if not password:
        raise ValueError("No app password saved for this account.")
    client = opener(account, password)
    stats = {"folders": 0, "fetched": 0, "orders": 0}
    try:
        for folder in client.folders():
            stats["folders"] += 1
            key = f"uid:{account['id']}:{folder}"
            last = int(db.get(c, key, "0") or 0)
            seen = last
            for uid, raw in client.fetch_new(folder, last)[:max_messages]:
                stats["fetched"] += 1
                try:
                    r = orders.ingest_raw(c, raw)
                    if r.get("order"):
                        stats["orders"] += 1
                except Exception as e:
                    config.log(f"mail ingest error ({folder} uid {uid}): {e}")
                seen = max(seen, uid)
            if seen > last:
                db.put(c, key, str(seen))
    finally:
        try:
            client.close()
        except Exception:
            pass
    c.execute("UPDATE mail_accounts SET last_sync=?, last_error='' WHERE id=?", (db.now(), account["id"]))
    return stats


def sync_all(c, opener=_default_opener):
    total = {"accounts": 0, "fetched": 0, "orders": 0}
    for a in list_accounts(c):
        if not a["enabled"]:
            continue
        total["accounts"] += 1
        try:
            s = sync_account(c, a, opener)
            total["fetched"] += s["fetched"]
            total["orders"] += s["orders"]
        except Exception as e:
            c.execute("UPDATE mail_accounts SET last_error=? WHERE id=?", (str(e)[:200], a["id"]))
            config.log(f"mail sync failed for {a['email']}: {e}")
    return total


_poller = {"on": False}


def start_poller(interval=POLL_SECONDS):
    if _poller["on"]:
        return
    _poller["on"] = True
    def loop():
        while _poller["on"]:
            try:
                sync_all(db.connect())
            except Exception as e:
                config.log(f"poller error: {e}")
            time.sleep(interval)
    threading.Thread(target=loop, daemon=True, name="mail-poller").start()


# ---- API --------------------------------------------------------------------
@get("/api/mail/accounts")
def _(c, q):
    return {"accounts": list_accounts(c)}


@post("/api/mail/add")
def _(c, b):
    aid = add_account(c, b.get("email", ""), b.get("password", ""), b.get("host", ""), int(b.get("port") or 993))
    return {"ok": True, "id": aid}


@post("/api/mail/remove")
def _(c, b):
    return remove_account(c, int(b["id"]))


@post("/api/mail/enable")
def _(c, b):
    return set_enabled(c, int(b["id"]), bool(b.get("on")))


@post("/api/mail/sync")
def _(c, b):
    return {"ok": True, **sync_all(c)}
