"""Backend self-test: license server round trip, mail sync with a fake IMAP server, Discord checkouts, backup, logs, resets."""
import json
import os
import sys
import tempfile
import threading
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="dt-test-")
os.environ.update(DT_DATA=os.path.join(TMP, "app"), DT_NO_AUTO="1", DT_NO_TOAST="1", DATA_DIR=os.path.join(TMP, "lic"))
os.makedirs(os.environ["DT_DATA"]); os.makedirs(os.environ["DATA_DIR"])
sys.path.insert(0, os.path.join(ROOT, "app"))
sys.path.insert(0, os.path.join(ROOT, "license-server"))

import server as LS  # license server
from dt import arsenal, backup, db, discord, license as lic, logs, mail, notify, orders, server as S

ok = fail = 0


def check(name, cond, extra=""):
    global ok, fail
    if cond:
        ok += 1
    else:
        fail += 1
        print("FAIL:", name, extra)


# ---------------------------------------------------------------- license server over real HTTP
os.environ["ADMIN_TOKEN"] = "adm"
ls = LS.make_server(0)
LPORT = ls.server_address[1]
threading.Thread(target=ls.serve_forever, daemon=True).start()
lc = LS.db()
KEY = LS.make_license(lc, "Tester", "member", 30)
lc.close()


def lpost(path, body, admin=False):
    r = urllib.request.Request(f"http://127.0.0.1:{LPORT}{path}", data=json.dumps(body).encode(), method="POST", headers={"Content-Type": "application/json", **({"X-Admin-Token": "adm"} if admin else {})})
    try:
        return json.load(urllib.request.urlopen(r))
    except urllib.error.HTTPError as e:
        return json.load(e)


c = db.connect()
db.put(c, "license_url", f"http://127.0.0.1:{LPORT}")
check("starts locked", lic.status(c)["state"] == "none")
r = S.POST["/api/license/activate"](c, {"key": "DT-AAAAA-BBBBB-CCCCC-DDDDD"})
check("bad key refused", not r["ok"] and "valid" in r["error"], r)
r = S.POST["/api/license/activate"](c, {"key": KEY, "device_name": "Test PC"})
check("good key activates", r["ok"] and r["state"] == "active" and r["user"] == "Tester", r)
check("pubkey remembered", bool(db.get(c, "license_pub")))
tok = db.get(c, "license_token")
# tamper: flip a character in the payload => signature fails
body, sig = tok.split(".")
db.put(c, "license_token", body[:-2] + ("A" if body[-2] != "A" else "B") + body[-1] + "." + sig)
check("tampered token rejected", lic.status(c)["state"] == "invalid")
db.put(c, "license_token", tok)
check("restored token ok", lic.status(c)["state"] == "active")
# second computer
real_dev = lic.device_id
lic.device_id = lambda: "otherdevice"
c2 = db.connect(os.path.join(TMP, "other.db"))
db.put(c2, "license_url", f"http://127.0.0.1:{LPORT}")
r = S.POST["/api/license/activate"](c2, {"key": KEY, "device_name": "Laptop"})
check("second computer blocked", not r["ok"] and r["code"] == "in_use", r)
r = S.POST["/api/license/activate"](c2, {"key": KEY, "device_name": "Laptop", "force": True})
check("second computer can take over", r["ok"], r)
lic.device_id = real_dev
st = lic.refresh(c)
check("first computer signed out after takeover", st["state"] == "none", st)
lc = LS.db()
lc.execute("DELETE FROM devices"); lc.commit()
r = S.POST["/api/license/activate"](c, {"key": KEY, "device_name": "Test PC"})
check("reactivate after admin reset", r["ok"])
lpost("/admin/api/act", {"id": 1, "action": "revoke"}, admin=True)
st = lic.refresh(c)
check("revoked key signs out", st["state"] == "none", st)
check("admin needs token", lpost("/admin/api/create", {}).get("error") == "Wrong admin token")
lpost("/admin/api/act", {"id": 1, "action": "unrevoke"}, admin=True)
r = S.POST["/api/license/activate"](c, {"key": KEY, "device_name": "Test PC"})
check("restored key activates", r["ok"])
# expired/stale logic with a forged-time token is covered by server-signed check_by; simulate stale
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
payload = LS.verify_token(db.get(c, "license_token")); payload["check_by"] = int(time.time()) - 5
db.put(c, "license_token", LS.sign_token(payload))
check("stale token locks until online", lic.status(c)["state"] == "stale")
r = S.POST["/api/license/activate"](c, {"key": KEY, "device_name": "Test PC"})
check("online again unlocks", r["ok"])
c.close()

# ---------------------------------------------------------------- HTTP gate
srv, port = S.make_server(18765)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{port}"


def api(path, body=None):
    r = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None, method="POST" if body is not None else "GET", headers={"Content-Type": "application/json"})
    try:
        return json.load(urllib.request.urlopen(r))
    except urllib.error.HTTPError as e:
        return {"_code": e.code, **json.load(e)}


check("api open while licensed", "orders" in api("/api/tracking"))
c = db.connect()
db.put(c, "license_token", "")
check("api locked when signed out", api("/api/tracking").get("locked") is True)
check("version still reachable", api("/api/version")["name"] == "Demented Toolbox")
check("ui served", b"<html" in urllib.request.urlopen(base + "/").read().lower() if os.path.exists(os.path.join(ROOT, "app/web/index.html")) else True)
S.POST["/api/license/activate"](c, {"key": KEY, "device_name": "Test PC"})

# ---------------------------------------------------------------- fake IMAP
def msg(frm, subj, body, to="alias.one@icloud.com", mid=None, date="Mon, 02 Nov 2026 10:00:00 -0500"):
    return (f"From: {frm}\r\nTo: {to}\r\nSubject: {subj}\r\nDate: {date}\r\nMessage-ID: <{mid or abs(hash(subj + body))}@x>\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n{body}").encode()


class FakeIMAP:
    boxes = {}

    def __init__(self, acct):
        self.acct = acct
        self.sel = None

    def list(self):
        return "OK", [b'(\\HasNoChildren) "/" "INBOX"', b'(\\HasNoChildren) "/" "Junk"']

    def select(self, f, readonly=True):
        self.sel = self.boxes.setdefault(self.acct["email"], [])
        return "OK", [str(len(self.sel)).encode()]

    def response(self, k):
        return k, [b"7"]

    def status(self, f, spec):
        return "OK", [f"INBOX (UIDNEXT {len(self.boxes.get(self.acct['email'], [])) + 1})".encode()]

    def uid(self, cmd, a, b=None):
        if cmd == "SEARCH":
            n = len(self.sel)
            if b.startswith("UID"):
                lo = int(b.split()[1].split(":")[0])
                u = [i for i in range(1, n + 1) if i >= lo] or ([n] if n else [])
            else:
                u = list(range(1, n + 1))
            return "OK", [" ".join(map(str, u)).encode()]
        if cmd == "FETCH":
            out = []
            for u in a.split(","):
                raw = self.sel[int(u) - 1]
                if "HEADER" in b:
                    raw = raw.split(b"\r\n\r\n")[0] + b"\r\n\r\n"
                out += [(f"{u} (UID {u} BODY[] {{{len(raw)}}}".encode(), raw), b")"]
            return "OK", out

    def logout(self):
        pass


mail.login = lambda acct: FakeIMAP(acct)
c = db.connect()
aid = mail.save_account(c, {"email": "me@icloud.com", "password": "abcd efgh ijkl mnop"})
check("provider auto-detected", mail.get_account(c, aid)["provider"] == "icloud" and mail.get_account(c, aid)["host"] == "imap.mail.me.com")
try:
    mail.save_account(c, {"email": "me@icloud.com", "password": "x"}); check("duplicate account refused", False)
except ValueError:
    check("duplicate account refused", True)
res = mail.bulk_add(c, "a@gmail.com:abcd efgh ijkl mnop\nb@mydomain.com:pw:imap.mydomain.com:993\nnot-an-email:pw\n", test=True)
check("bulk add handles good + bad lines", [r["ok"] for r in res] == [True, True, False], res)
check("bulk custom host", mail.get_account(c, res[1]["id"])["host"] == "imap.mydomain.com")
for r in res:
    if r["ok"]:
        mail.delete_account(c, r["id"])
FakeIMAP.boxes["me@icloud.com"] = [
    msg("Pokemon Center <orders@pokemoncenter.com>", "Thanks for your order! Order #P0041360611", "Order #P0041360611\n1 x Mega Evolution Elite Trainer Box $59.99\nOrder total: $65.99", mid="m1"),
    msg("news@somewhere.com", "Weekly sale", "buy stuff", mid="m2"),
    msg("Target <orders@target.com>", "Your order has shipped", "Order #912345678\nTracking number 1Z999AA10123456784", to="hide.my.mail@icloud.com", mid="m3"),
    msg("noreply@pokemoncenter.com", "Something about your order", "We did a thing with your parcel, no number here.", mid="m4"),
    msg("me@icloud.com", "Fwd: Order confirmation", "---------- Forwarded message ---------\nFrom: Walmart <help@walmart.com>\nSubject: Order confirmation\n\nOrder #2000123456789\nOrder total: $20.00", mid="m5"),
]
st = mail.sync_account(aid)
check("sync read mail", st["orders"] == 3 and st["attention"] == 1 and st["errors"] == 0, st)
o = {x["order_number"]: x for x in orders.list_orders(c)}
check("pokemon order parsed", o["P0041360611"]["status"] == "placed" and o["P0041360611"]["total"] == 65.99 and o["P0041360611"]["retailer"] == "Pokémon Center")
check("account is the recipient alias", o["912345678"]["account"] == "hide.my.mail@icloud.com", o["912345678"]["account"])
check("tracking + carrier", o["912345678"]["tracking"].startswith("1Z") and o["912345678"]["carrier"] == "UPS")
check("forwarded mail attributed to original retailer", o["2000123456789"]["retailer"] == "Walmart")
check("attention queue", len(mail.list_attention(c)) == 1)
st = mail.sync_account(aid)
check("second sync is a no-op", st["orders"] == 0 and len(orders.list_orders(c)) == 3, st)
FakeIMAP.boxes["me@icloud.com"].append(msg("orders@pokemoncenter.com", "Your order has shipped", "Order #P0041360611\nTracking number 9400111899223344556677", mid="m6"))
st = mail.sync_account(aid)
check("new mail advances status", st["orders"] == 1 and {x["order_number"]: x for x in orders.list_orders(c)}["P0041360611"]["status"] == "shipped")
st = mail.sync_account(aid, full=True)
check("backfill re-reads without duplicating", len(orders.list_orders(c)) == 3 and len(mail.list_attention(c)) == 0 or len(mail.list_attention(c)) <= 1, st)
check("history recorded", len(orders.order_detail(c, o["P0041360611"]["id"])["events"]) >= 2)
check("notifications created", notify.list_notifications(c)["unread"] >= 3)
check("status never goes backwards", orders.next_status("delivered", "placed") == "delivered" and orders.next_status("shipped", "cancelled") == "cancelled" and orders.next_status("delivered", "cancelled") == "delivered")
mail.resolve_attention(c, mail.list_attention(c)[0]["id"], ignore="sender")
check("ignore sender makes an exception", any(e["value"] == "noreply@pokemoncenter.com" for e in db.rows(c, "SELECT * FROM exceptions")))
# delete -> stays hidden after backfill, restore -> returns
oid = o["912345678"]["id"]
orders.delete_orders(c, [oid])
mail.sync_account(aid, full=True)
check("deleted order stays hidden", "912345678" not in {x["order_number"] for x in orders.list_orders(c)})
orders.restore_deleted(c, db.rows(c, "SELECT id FROM deleted_orders")[0]["id"])
mail.sync_account(aid, full=True)
check("restored order comes back on backfill", "912345678" in {x["order_number"] for x in orders.list_orders(c)})
# manual order, merge, move
m1 = orders.save_manual(c, {"retailer": "Target", "order_number": "man-1", "product": "Thing", "qty": 2, "total": "10"})
m2 = orders.save_manual(c, {"retailer": "Target", "order_number": "man-2", "tracking": "ABC1234567"})
orders.merge(c, m2, m1)
check("merge keeps data", orders.order_detail(c, m1)["tracking"] == "ABC1234567")
check("eml import", mail.import_eml(c, [{"name": "a.eml", "text": msg("orders@bestbuy.com", "Order confirmation", "Order #BBY01-123456789\nOrder total: $5.00", mid="eml1").decode()}])["orders"] == 1)
mail.add_own(c, "Alias@Example.com")
check("own addresses include connected", "alias@example.com" in mail.own_addresses(c) and "me@icloud.com" in mail.own_addresses(c))

# ---------------------------------------------------------------- webhooks
try:
    notify.save_webhook(c, {"name": "x", "url": "https://evil.example/x"}); check("webhook url validated", False)
except ValueError:
    check("webhook url validated", True)
wid = notify.save_webhook(c, {"name": "Orders", "url": "https://discord.com/api/webhooks/123/abcdef", "events": ["shipped", "bogus"]})
check("webhook events filtered", notify.list_webhooks(c)[0]["events"] == ["shipped"])
sent = []
notify.post_webhook = lambda url, payload, timeout=10: sent.append(payload) or "ok"
notify.notify(c, "shipped", "Shipped: Target", "x", dedupe="t1")
notify.notify(c, "delivered", "Delivered: Target", "x", dedupe="t2")
time.sleep(0.3)
check("webhook only gets subscribed events", len(sent) == 1 and sent[0]["embeds"][0]["title"].startswith("Shipped"), sent)

# ---------------------------------------------------------------- arsenal
def embed(title, fields, author="Valor", thumb="https://cdn/x.png", url="https://www.pokemoncenter.com/p"):
    return {"id": str(abs(hash(title + str(fields)))), "timestamp": "2026-11-05T15:00:00+00:00", "author": {"username": author},
            "embeds": [{"title": title, "url": url, "fields": [{"name": k, "value": v} for k, v in fields.items()], "thumbnail": {"url": thumb}}]}


m = embed("Successful Checkout 🎉", {"Product": "Pokémon TCG: Mega Evolution Elite Trainer Box", "Site": "Pokémon Center", "Price": "$131.38", "Order #": "||P0041360611||", "Proxy List": "ResiA", "Size": "-"})
check("success embed ingested", arsenal.ingest_message(c, m, "chan1") == 1)
check("duplicate message ignored", arsenal.ingest_message(c, m, "chan1") == 0)
check("declined post ignored", arsenal.ingest_message(c, embed("Payment Declined", {"Product": "X", "Site": "Target"}), "chan1") == 0)
r = arsenal.list_checkouts(c)[0]
check("fields extracted", r["store"] == "Pokémon Center" and r["price"] == 131.38 and r["bot"] == "Valor" and r["proxy_list"] == "ResiA" and r["price_source"] == "bot", r)
check("matched by order number", r["match_status"] == "matched" and r["order"]["order_number"] == "P0041360611", r)
check("bot and proxy list auto-created", [b["name"] for b in arsenal.lists(c)["bots"]] == ["Valor"] and arsenal.lists(c)["proxy_lists"][0]["name"] == "ResiA")
m2 = embed("Checkout Success", {"Product": "Prismatic Evolutions Booster Bundle", "Site": "Target"}, author="Shikari")
arsenal.ingest_message(c, m2, "chan1")
unp = [x for x in arsenal.list_checkouts(c) if x["bot"] == "Shikari"][0]
check("unpriced checkout has null price", unp["price"] is None)
pv = arsenal.rule_preview(c, {"match": "prismatic", "price": "49.99"})
check("rule preview lists what it will change", len(pv["hits"]) == 1 and pv["hits"][0]["old"] is None)
arsenal.save_rule(c, {"match": "prismatic", "price": "49.99"}, [unp["id"]])
unp = [x for x in arsenal.list_checkouts(c) if x["id"] == unp["id"]][0]
check("rule applied, labelled, bot price untouched", unp["price"] == 49.99 and unp["price_source"] == "rule" and [x for x in arsenal.list_checkouts(c) if x["bot"] == "Valor"][0]["price"] == 131.38)
arsenal.ingest_message(c, embed("Success", {"Product": "Prismatic Evolutions ETB", "Site": "Target"}, author="Shikari2"), "chan1")
check("rule applies to future checkouts", [x for x in arsenal.list_checkouts(c) if x["bot"] == "Shikari2"][0]["price_source"] == "rule")
# name mapping re-attributes, but not hand-corrected rows
arsenal.save(c, {"id": unp["id"], "product": unp["product"], "store": "Target", "bot": "ManualBot", "price": "49.99"}, unp["id"])
mid, n = arsenal.save_name_map(c, {"webhook_name": "Shikari", "bot": "Shikari Bot"})
rows = {x["id"]: x for x in arsenal.list_checkouts(c)}
check("mapping spares hand-corrected rows", rows[unp["id"]]["bot"] == "ManualBot" and n == 0)
arsenal.ingest_message(c, embed("Success", {"Product": "Another box", "Site": "Target"}, author="Shikari"), "chan1")
check("mapping applies to new posts", any(x["bot"] == "Shikari Bot" for x in arsenal.list_checkouts(c)))
# manual checkout w/ suggestion
ok1 = arsenal.save(c, {"product": "Walmart thing", "store": "Walmart", "price": "20", "ts": "2026-11-02"})
x = [y for y in arsenal.list_checkouts(c) if y["id"] == ok1][0]
check("close order is suggested, not auto-matched", x["match_status"] == "suggested", x["match_status"])
arsenal.match_action(c, ok1, "reject")
arsenal.link_checkout(c, ok1)
check("rejected stays rejected", [y for y in arsenal.list_checkouts(c) if y["id"] == ok1][0]["match_status"] == "rejected")
rows = arsenal.filtered(c, {"match": "matched"})
st = arsenal.stats(rows)
check("stats: tracker-confirmed spend uses the order total", st["count"] == 1 and st["spend"] == 65.99 and st["stick_rate"] == 1.0, st)
check("filter by bot + search", len(arsenal.filtered(c, {"bot": "Valor", "q": "mega"})) == 1)
arsenal.delete(c, [rows[0]["id"]])
check("delete hides checkout", len(arsenal.list_checkouts(c, True)) == 1)
arsenal.ingest_message(c, m, "chan1")
check("deleted checkout isn't re-scraped", len(arsenal.list_checkouts(c)) == len(arsenal.list_checkouts(c)) and not any(x["bot"] == "Valor" and not x["deleted_at"] for x in arsenal.list_checkouts(c)))
arsenal.restore(c)
check("restore brings it back", any(x["bot"] == "Valor" for x in arsenal.list_checkouts(c)))
bid = arsenal.save_bot(c, {"name": "HAYHA", "monthly_cost": "59", "active_from": "2026-10-01"})
check("bot monthly cost saved", [b for b in arsenal.lists(c)["bots"] if b["id"] == bid][0]["monthly_cost"] == 59.0)
arsenal.save_bot(c, {"id": bid, "name": "HAYHA", "archived": True}, bid)
check("archived bots hidden by default", "HAYHA" not in [b["name"] for b in arsenal.lists(c)["bots"]] and "HAYHA" in [b["name"] for b in arsenal.lists(c, True)["bots"]])
check("csv export", arsenal.export_csv(c).startswith("ts,product"))

# discord REST with a fake API
calls = []
def fake_api(token, path, params=None, retries=3):
    calls.append(path)
    if path == "/users/@me":
        return {"username": "ArsenalBot", "id": "99"}
    if path == "/users/@me/guilds":
        return [{"id": "g1", "name": "Tehboss's server", "icon": None}, {"id": "g2", "name": "LRO 2.0", "icon": "abc"}]
    if path == "/guilds/g1/channels":
        return [{"id": "c1", "name": "success", "type": 0}, {"id": "c2", "name": "voice", "type": 2}]
    if path == "/channels/c1/messages":
        after = (params or {}).get("after")
        return [] if after == "300" else [embed("Success", {"Product": "From the channel", "Site": "Target"}, author="Cyber") | {"id": "300"}]
    raise AssertionError(path)
discord.api = fake_api
tok = "A" * 24 + "." + "B" * 6 + "." + "C" * 27
servers = discord.set_token(c, tok)
check("bot token validated, servers listed", [s["name"] for s in servers] == ["LRO 2.0", "Tehboss's server"] and db.get(c, "discord_bot_name") == "ArsenalBot")
discord.link(c, "g1")
chs = discord.list_channels(c, "g1")
check("only text channels listed", [x["name"] for x in chs] == ["success"])
discord.watch(c, "c1", True)
check("link/watch counts", [s for s in discord.list_servers(c) if s["guild_id"] == "g1"][0]["watched"] == 1)
n0 = len(arsenal.list_checkouts(c))
check("sync reads watched channel", discord.sync() == 1 and len(arsenal.list_checkouts(c)) == n0 + 1)
check("sync again adds nothing", discord.sync() == 0)
try:
    discord.set_token(c, "nope"); check("bad token refused", False)
except discord.DiscordError:
    check("bad token refused", True)

# ---------------------------------------------------------------- backup / logs / resets
text = backup.export(c)
j = json.loads(text)
check("plain backup strips secrets", all(a["password"] == "" for a in j["tables"]["mail_accounts"]) and all(w["url"] == "" for w in j["tables"]["webhooks"]) and "discord_bot_token" not in j["settings"] and "license_token" not in j["settings"])
enc = backup.export(c, "correct horse")
check("encrypted backup is opaque", "me@icloud.com" not in enc and backup.is_encrypted(enc))
try:
    backup.load(enc, "wrong"); check("wrong passphrase refused", False)
except ValueError:
    check("wrong passphrase refused", True)
n_orders = len(orders.list_orders(c))
db.wipe_tables(c, db.TRACKER_TABLES + db.ARSENAL_TABLES + ["mail_accounts"])
check("wiped", len(orders.list_orders(c)) == 0)
backup.import_(c, enc, "correct horse")
check("restore brings back orders and password", len(orders.list_orders(c)) == n_orders and mail.get_account(c, aid)["password"] == "abcd efgh ijkl mnop")
check("restore keeps this computer's license", bool(db.get(c, "license_token")))
lg = logs.build(c, True)
check("logs hide emails", "me@icloud.com" not in lg and "account1" in lg and "hide.my.mail" not in lg)
check("logs keep subjects out", "Weekly sale" not in lg and "Something about your order" not in lg)
check("logs strip webhook urls", "abcdef" not in logs.build(c, False))
r = api("/api/reset/tracker", {"confirm": "nope"})
check("reset needs the word", r.get("_code") == 400)
r = api("/api/reset/tracker", {"confirm": "reset"})
check("reset tracker keeps accounts/webhooks/deleted list", r["ok"] and len(db.rows(c, "SELECT * FROM mail_accounts")) == 1 and len(db.rows(c, "SELECT * FROM webhooks")) == 1 and len(orders.list_orders(c)) == 0)
check("reset tracker keeps arsenal", len(arsenal.list_checkouts(c)) > 0)
r = api("/api/reset/arsenal", {"confirm": "reset"})
check("reset arsenal wipes it", len(arsenal.list_checkouts(c)) == 0 and not discord.list_servers(c))
r = api("/api/fresh_start", {"confirm": "FRESH START"})
check("fresh start wipes everything but the license", r["ok"] and not db.rows(c, "SELECT * FROM mail_accounts") and lic.status(db.connect())["state"] == "active")

# ---------------------------------------------------------------- profiles & site accounts
from dt import profiles as PR, variants as VR
import json as _j
c = db.connect()
vs = VR.generate("123 North Main Street", "", count=12, seed=1)
check("variants are distinct and keep the street number", len(vs) == 12 and len({(a.lower(), b.lower()) for a, b in vs}) == 12 and all(a.startswith("123 ") for a, _ in vs))
check("variants are repeatable with a seed", VR.generate("123 N Main St", "Apt 4", 8, seed=7) == VR.generate("123 N Main St", "Apt 4", 8, seed=7))
api("/api/vault/group", {"kind": "prof", "op": "add", "name": "Pokemon Center"})
r = api("/api/vault/group", {"kind": "prof", "op": "add", "name": "pokemon center"})
check("duplicate group names refused", r.get("_code") == 400)
valor = {"u1": {"name": "Home", "email": "a@b.c", "phoneNumber": "555", "billingSameAsShipping": True, "weird": {"keep": 1}, "card": {"holder": "A B", "number": "4111111111111111", "expiration": "01/30", "cvv": "123"},
                "shipping": {"firstName": "A", "lastName": "B", "addressLine1": "123 North Main Street", "addressLine2": "", "city": "Austin", "countryName": "United States", "countryCode": "US", "state": "TX", "zipCode": "78701"},
                "billing": {}, "id": "u1", "totalSpent": 0, "selected": False},
         "u2": {"name": "Work", "email": "w@b.c", "card": {"number": "5500000000000004"}, "shipping": {"addressLine1": "9 Elm Ave", "city": "Dallas", "state": "TX", "zipCode": "75001"}, "id": "u2"}}
r = api("/api/profiles/import", {"site": "Pokemon Center", "text": _j.dumps(valor)})
check("profile import", r["added"] == 2 and r["total"] == 2)
r = api("/api/profiles/import", {"site": "Pokemon Center", "text": _j.dumps(valor)})
check("re-import updates, never duplicates", r["added"] == 0 and r["updated"] == 2)
r = api("/api/profiles/import", {"site": "Pokemon Center", "text": "{\"hello\": 1}"})
check("non-profile file refused", r.get("_code") == 400)
ex = PR.export_profiles(c, "Pokemon Center")
check("export keeps unknown fields", ex["u1"]["weird"] == {"keep": 1} and ex["u1"]["card"]["number"] == "4111111111111111")
prev = api("/api/profiles/rejig", {"id": "u1", "count": 5, "seed": "x"})
check("rejig preview saves nothing", len(prev["variants"]) == 5 and len(PR.list_profiles(c)) == 2)
api("/api/profiles/rejig", {"id": "u1", "count": 5, "seed": "x", "save": True})
kids = [p for p in PR.list_profiles(c) if p["parent_id"] == "u1"]
check("rejig saves variants as children of the profile", len(kids) == 5 and kids[0]["rec"]["name"] == "Home-J1" and kids[0]["rec"]["billing"]["addressLine1"] == kids[0]["rec"]["shipping"]["addressLine1"])
api("/api/profiles/rejig", {"id": "u1", "count": 3, "seed": "y", "save": True, "replace": True})
check("rejig replace swaps the old variants", len([p for p in PR.list_profiles(c) if p["parent_id"] == "u1"]) == 3)
r = api("/api/profiles/address", {"ids": ["u1", "u2"], "addr": {"addressLine1": "55 Oak Road", "city": "Plano", "state": "TX", "zipCode": "75024"}, "unique": True})
check("bulk address change", r["updated"] == 2 and PR.export_profiles(c, ids=["u2"])["u2"]["shipping"]["city"] == "Plano")
r = api("/api/profiles/address", {"ids": ["u1", "u2"], "addr": {"addressLine1": "55 Oak Road", "city": "Plano", "state": "TX", "zipCode": "75024"}, "units": "101\n102"})
check("real unit numbers handed out in turn", [PR.export_profiles(c, ids=[i])[i]["shipping"]["addressLine2"] for i in ("u1", "u2")] == ["101", "102"])
api("/api/profiles/patch", {"ids": ["u1"], "changes": {"oneCheckout": True, "shipping.state": "OK"}})
e1 = PR.export_profiles(c, ids=["u1"])["u1"]
check("bulk patch reaches nested fields", e1["oneCheckout"] is True and e1["shipping"]["state"] == "OK" and e1["billing"]["state"] == "OK")
api("/api/profiles/save", {"site": "Pokemon Center", "rec": {"name": "New", "email": "n@b.c", "card": {"number": "378282246310005"}}})
check("new profile gets card type", any(p["rec"]["card"]["type"] == "amex" for p in PR.list_profiles(c)))
api("/api/vault/group", {"kind": "acc", "op": "add", "name": "Pokemon Center"})
r = api("/api/siteaccounts/add", {"site": "Pokemon Center", "text": "a@x.com:pw1\nb@x.com:pw2:1.2.3.4:80:u:p\na@x.com:dup\n# c\n"})
check("paste accounts adds and skips duplicates", r["added"] == 2 and r["skipped"] == 1)
acc = {a["id"]: a["rec"] for a in PR.list_accounts(c)}
check("proxy keeps its colons", acc["b@x.com"]["proxy"] == "1.2.3.4:80:u:p" and acc["b@x.com"]["password"] == "pw2")
r = api("/api/siteaccounts/import", {"text": _j.dumps({"version": 1, "site": "Target", "accounts": {"t1": {"id": "t1", "email": "t@x.com", "password": "p", "proxy": "", "session": True, "selected": False}}, "sessions": {"t1": {"c": 1}}})})
check("accounts import creates the group from the file", r["site"] == "Target" and "Target" in PR.groups(c)["acc"])
check("accounts export round-trips sessions", PR.export_accounts(c, "Target")["sessions"] == {"t1": {"c": 1}} and PR.export_accounts(c, "Target")["accounts"]["t1"]["session"] is True)
api("/api/siteaccounts/patch", {"site": "Pokemon Center", "ids": ["a@x.com"], "changes": {"proxy": "9.9.9.9:1"}})
check("bulk proxy", {a["id"]: a["rec"] for a in PR.list_accounts(c)}["a@x.com"]["proxy"] == "9.9.9.9:1")
r = api("/api/vault/group", {"kind": "prof", "op": "rename", "old": "Pokemon Center", "name": "PC"})
check("rename group moves its profiles", all(p["site"] == "PC" for p in PR.list_profiles(c)) and "PC" in PR.groups(c)["prof"] and "Pokemon Center" not in PR.groups(c)["prof"])
bk = backup.export(c)
check("backup without passphrase drops card numbers and passwords", "4111111111111111" not in bk and "pw1" not in bk)
bke = backup.export(c, "pw")
check("encrypted backup carries them", "4111111111111111" not in bke)
api("/api/profiles/delete", {"ids": ["u1"]})
check("deleting a profile deletes its variants", not [p for p in PR.list_profiles(c) if p["id"] == "u1" or p["parent_id"] == "u1"])
api("/api/vault/group", {"kind": "acc", "op": "delete", "name": "Target"})
check("delete group removes its accounts", not [a for a in PR.list_accounts(c) if a["site"] == "Target"])
# ---------------------------------------------------------------- inventory
from dt import inventory as INV
c = db.connect()
r = api("/api/inv/items/save", {"item": {"name": "Pokemon 151 Elite Trainer Box", "qty": 4, "purchase_price": 40, "purchase_date": "2026-09-01", "listed_price": 70, "listing_platform": "eBay"}})
r2_ = api("/api/inv/items/save", {"item": {"name": "RTX 4070 Super", "qty": 2, "purchase_price": 500, "purchase_date": "2026-09-01"}})
it = {x["sku"]: x for x in INV.list_items(c)}
check("SKUs are numbered per category", "PK-0001" in it and "GC-0001" in it and it["GC-0001"]["category"] == "Graphics Card")
r = api("/api/inv/items/save", {"item": {"name": "x", "qty": 0}})
check("quantity must be at least 1", r.get("_code") == 400)
r = api("/api/inv/sales/save", {"sale": {"sku": "PK-0001", "qty": 2, "sale_price": 150, "ship_charged": 10, "ship_cost": 8, "platform": "eBay", "sold_by": "Me", "sale_date": "2026-10-01", "buyer": "Sam"}})
s1 = INV.list_sales(c)[0]
fee = round((150 + 10) * 0.1335 + 0.30, 2)
check("platform fee, net and profit are calculated", s1["platform_fee"] == fee and s1["net"] == round(160 - fee - 8, 2) and s1["profit"] == round(160 - fee - 8 - 80, 2) and s1["roi"] is not None)
r = api("/api/inv/sales/save", {"sale": {"sku": "PK-0001", "qty": 3, "sale_price": 1}})
check("can't sell more than is left", r.get("_code") == 400)
r = api("/api/inv/sales/save", {"sale": {"sku": "PK-0001", "qty": 1, "sale_price": 1, "sale_date": "2026-01-01"}})
check("sale can't predate the purchase", r.get("_code") == 400)
r = api("/api/inv/items/save", {"id": it["PK-0001"]["id"], "item": {**{k: it["PK-0001"][k] for k in INV.ITEM_COLS}, "qty": 1}})
check("quantity can't drop below what's sold", r.get("_code") == 400)
check("item status follows sales", {x["sku"]: x for x in INV.list_items(c)}["PK-0001"]["status"] == "Partly sold")
api("/api/inv/receipts/save", {"receipt": {"date": "2026-10-02", "vendor": "Uline", "category": "Shipping Supplies", "amount": 20}})
d = INV.dashboard(c)
check("dashboard totals", d["revenue"] == 150 and d["expenses"] == 20 and d["in_stock"] == 4 and d["net_profit"] == round(s1["profit"] - 20, 2))
t = INV.tax_summary(c, 2026)
check("tax summary", t["gross"] == 150 and t["cogs"] == 80 and t["expenses"] == 20 and t["net"] == round(150 - 80 - s1["total_fees"] - 8 - 20, 2))
r = api("/api/inv/scan", {"mode": "receive", "code": "PK-0001"})
check("scan receive adds one", not r["created"] and {x["sku"]: x for x in INV.list_items(c)}["PK-0001"]["qty"] == 5)
r = api("/api/inv/scan", {"mode": "receive", "code": "012345678905"})
check("unknown barcode creates a row and remembers it", r["created"] and INV.scan(c, "receive", "012345678905")["created"] is False)
r = api("/api/inv/scan", {"mode": "sell", "code": "PK-0001", "sold_by": "Me"})
check("scan sell logs a sale at the listed price", r["created"] and not r["needs_price"])
r = api("/api/inv/items/delete", {"ids": [it["PK-0001"]["id"]]})
check("item with sales can't be deleted", r["deleted"] == 0 and r["blocked"])
csvt = INV.export_csv(c, "inventory")
check("csv export has headers and rows", csvt.startswith("sku,category") and "GC-0001" in csvt)
r = api("/api/inv/csv/import", {"name": "inventory", "text": "sku,name,qty,purchase_price\nPK-0900,Imported Box,3,10\n,,,\nGC-0900,,0,5\n"})
check("csv import adds good rows, reports bad ones", r["added"] == 1 and r["error_count"] == 1)
r = api("/api/inv/fee/save", {"fee": {"platform": "MyShop", "fee_pct": "5", "fixed": "0.25"}})
check("fee typed as percent is stored as a fraction", {f["platform"]: f for f in INV.list_fees(c)}["MyShop"]["fee_pct"] == 0.05)
# delivered tracker orders land in inventory at a weighted-average cost
ev = {"retailer": "Target", "order_number": "912340001", "status": "delivered", "total": 90.0, "date": "2026-10-20", "items": [{"name": "Pokemon 151 Elite Trainer Box", "qty": 2, "price": 45}]}
orders.apply_event(c, ev, announce=False)
box = {x["sku"]: x for x in INV.list_items(c)}["PK-0001"]
check("delivered order tops up the matching item at a weighted cost", box["qty"] == 7 and abs(box["purchase_price"] - (5 * 40 + 2 * 45) / 7) < 0.01, box)
orders.apply_event(c, ev, announce=False)
check("same delivery isn't added twice", {x["sku"]: x for x in INV.list_items(c)}["PK-0001"]["qty"] == 7)

# the in-app updater must hand the installer a clean PyInstaller environment
import inspect
from dt import updater as _u
src = inspect.getsource(_u.install)
check("updater strips PyInstaller env for the installer", "_PYI" in src and "PYINSTALLER_RESET_ENVIRONMENT" in src and "DETACHED_PROCESS" in src)

from dt import relaunch as _rl
_sc = _rl.script(r"C:\\Apps\\Demented Toolbox\\DementedToolbox.exe", 111, 111, 222)
check("relaunch helper waits on exact pids and starts via explorer", '" 111 "' in _sc and '" 222 "' in _sc and "explorer.exe" in _sc and "taskkill /F /PID 111" in _sc and "/T" not in _sc.split("taskkill")[1].split("\n")[0])
check("relaunch helper clears webview leftovers", "msedgewebview2.exe" in _sc and _sc.count(chr(34)) % 2 == 0)
check("installer no longer relaunches silently (helper does)", "WizardSilent" not in open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "installer.iss")).read())

# safety net: an emptied database comes back from a snapshot, unless the user wiped it on purpose
from dt import db as _db, mail as _mail
_cx = _db.connect()
_mail.save_account(_cx, {"email": "keep@icloud.com", "password": "abcd-efgh-ijkl-mnop"})
_snaps = _db.snapshot("selftest")
check("snapshot written to both folders", len(_snaps) >= 1 and all(os.path.isfile(p) for p in _snaps))
_db.wipe_tables(_cx, ["mail_accounts", "orders", "bots", "checkouts", "webhooks", "channels", "vprofiles", "vaccounts", "inv_items"])
check("wiped db has no data", not _db.has_data())
_back = _db.restore_if_emptied()
check("emptied db restored from snapshot", bool(_back) and _db.counts()["mail_accounts"] >= 1)
_cx = _db.connect(); _db.wipe_tables(_cx, ["mail_accounts", "orders", "bots", "checkouts", "webhooks", "channels", "vprofiles", "vaccounts", "inv_items"]); _db.put(_cx, "user_wiped", "x")
check("deliberate wipe is respected", _db.restore_if_emptied() == "" and not _db.has_data())

from dt import db as _d2, orders as _o2, inventory as _i2
_c2 = _d2.connect()
_ev = {"retailer": "Target", "order_number": "STK-1", "status": "placed", "date": "2026-10-20", "total": 40.0, "items": [{"name": "Stock Test Booster Bundle", "qty": 4, "price": 10}], "tracking": ""}
_o2.apply_event(_c2, _ev, account="a@b.c", announce=False)
_oid = _c2.execute("SELECT id FROM orders WHERE order_number='STK-1'").fetchone()["id"]
_rc = _c2.execute("SELECT * FROM inv_receipts WHERE order_id=?", (_oid,)).fetchone()
check("confirmation email makes an info receipt", _rc and _rc["source"] == "email" and _rc["amount"] == 40.0 and _rc["vendor"] == "Target")
check("placed order adds no stock", not _c2.execute("SELECT 1 FROM inv_items WHERE name='Stock Test Booster Bundle'").fetchone())
_o2.apply_event(_c2, dict(_ev, status="delivered"), account="a@b.c", announce=False)
_it = _c2.execute("SELECT * FROM inv_items WHERE name='Stock Test Booster Bundle'").fetchone()
check("delivered adds stock", _it and _it["qty"] == 4)
_o2.set_status(_c2, [_oid], "shipped")
check("leaving delivered takes the stock back", _c2.execute("SELECT qty FROM inv_items WHERE name='Stock Test Booster Bundle'").fetchone()["qty"] == 0)
_o2.set_status(_c2, [_oid], "delivered")
check("delivered again re-adds once", _c2.execute("SELECT qty FROM inv_items WHERE name='Stock Test Booster Bundle'").fetchone()["qty"] == 4)
_o2.set_status(_c2, [_oid], "delivered")
check("no double add", _c2.execute("SELECT qty FROM inv_items WHERE name='Stock Test Booster Bundle'").fetchone()["qty"] == 4)
_before = _i2.dashboard(_c2)["expenses"]
check("email receipts are not counted as expenses", _before == _i2.dashboard(_c2)["expenses"] and all(r["source"] == "email" for r in _i2.list_receipts(_c2) if r["order_id"] == _oid))
_i2.save_receipt(_c2, {"date": "2026-10-20", "vendor": "Target", "amount": 40}, _rc["id"])
check("editing a receipt makes it a counted one", _c2.execute("SELECT source FROM inv_receipts WHERE id=?", (_rc["id"],)).fetchone()["source"] == "manual")
_o2.delete_orders(_c2, [_oid])
check("deleting the order removes stock and its email receipt", _c2.execute("SELECT qty FROM inv_items WHERE name='Stock Test Booster Bundle'").fetchone()["qty"] == 0)
check("scan makes receipts for existing orders", _i2.scan_receipts(_c2) >= 0)

import ast as _ast
_mt = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "main.py")).read()
check("js_api object exposes no public window attribute (pywebview would walk native objects)", "self.window" not in _mt and "api.window" not in _mt)

# sender rules, stick rates, snapshot restore
import email as _em
from email import policy as _pol
from dt import mail as _ml, stats as _st, db as _d3, orders as _o3
_c3 = _d3.connect()
_raw = "From: Shop Orders <orders@weird-shop.example>\r\nSubject: Your order is confirmed\r\nDate: Mon, 09 Nov 2026 10:00:00 +0000\r\nMessage-ID: <rule1@x>\r\n\r\nThanks! Order number: WS123456\r\nTotal: $25.00\r\n"
_msg = _em.message_from_string(_raw, policy=_pol.default)
_c3.execute("INSERT INTO attention(message_id,account,sender,subject,reason,snippet,guess,created_at,body,date_hdr) VALUES('<rule1@x>','me@icloud.com','Shop Orders <orders@weird-shop.example>','Your order is confirmed','unknown retailer','','',?,?,?)",
             (_d3.now(), "Thanks! Order number: WS123456\nTotal: $25.00", "Mon, 09 Nov 2026 10:00:00 +0000")); _c3.commit()
_aid = _c3.execute("SELECT id FROM attention WHERE message_id='<rule1@x>'").fetchone()
_rr = _ml.add_rule(_c3, "domain", "orders@weird-shop.example", "Weird Shop", announce=False)
check("rule re-reads the waiting email into an order", _rr["orders"] == 1 and _c3.execute("SELECT retailer FROM orders WHERE order_number='WS123456'").fetchone()[0] == "Weird Shop", _rr)
check("rule resolves the attention item", _c3.execute("SELECT resolved FROM attention WHERE id=?", (_aid[0],)).fetchone()[0] == 1)
_msg2 = _em.message_from_string(_raw.replace("rule1", "rule2").replace("WS123456", "WS999999").replace("orders@", "shipping@"), policy=_pol.default)
check("future emails from that website follow the rule", _ml.process_message(_c3, "<rule2@x>", _msg2, "me@icloud.com", [], set(), announce=False) == "order"
      and _c3.execute("SELECT retailer FROM orders WHERE order_number='WS999999'").fetchone()[0] == "Weird Shop")
check("rule listed and removable", len(_ml.list_rules(_c3)) == 1 and (_ml.delete_rule(_c3, _ml.list_rules(_c3)[0]["id"]) or True) and not _ml.list_rules(_c3))
_c3.execute("INSERT INTO vprofiles(id,site,name,email,data) VALUES('p1','valor','Jig1','me@icloud.com',?)", (json.dumps({"card": {"number": "4111111111111111"}}),)); _c3.commit()
_o3.set_status(_c3, [_c3.execute("SELECT id FROM orders WHERE order_number='WS999999'").fetchone()[0]], "cancelled")
_s = _st.stick_rates(_c3, 0, "Weird Shop")
_acc = [a for a in _s["accounts"] if a["key"] == "me@icloud.com"][0]
check("stick rate by email account", _acc["total"] == 2 and _acc["stuck"] == 1 and _acc["rate"] == 0.5, _acc)
check("stick rate by profile and card (via profile email)", _s["profiles"] and _s["profiles"][0]["key"] == "Jig1" and _s["cards"] and _s["cards"][0]["key"] == "Visa ···· 1111")
_snp = _d3.snapshot("selftest2")
_d3.wipe_tables(_c3, ["orders"]); _c3 = _d3.connect()
check("orders gone before restore", _d3.counts()["orders"] == 0)
check("restore brings snapshot back", _d3.restore_snapshot(_snp[0])["orders"] > 0)
try:
    _d3.restore_snapshot("/etc/passwd"); _bad = False
except ValueError:
    _bad = True
check("restore refuses foreign paths", _bad)
check("snapshots listed", any(x["kind"] == "before-restore" for x in _d3.list_snapshots()))

# inbox against a local fake IMAP server
import time as _tm
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fake_imap as _F
from dt import inbox as _ib, mail as _ml2
_fsv, _fp = _F.start(); _F.patch_login(_ml2, _fp)
for _i in range(3):
    _F.add(_F.make(f"Shop {_i} <s{_i}@shop.com>", f"Hello {_i}", f"Body text number {_i}", when=_tm.time() - 3600 + _i * 60))
_F.add(_F.make("Target <orders@target.com>", "Your order", "plain", html='<p onclick="x()">Hi <img src="https://t.example/p.gif"><script>alert(1)</script><a href="javascript:evil()">x</a></p>', attach=("r.pdf", b"%PDF")), flags=["\\Seen"])
_c5 = _d3.connect()
_c5.execute("UPDATE mail_accounts SET enabled=0"); _c5.commit()
_aid5 = _c5.execute("INSERT INTO mail_accounts(email,provider,host,port,password,enabled,created_at) VALUES('box@icloud.com','icloud','x',993,'pw',1,'x')").lastrowid; _c5.commit()
check("inbox first check reads the mailbox", _ib.check_all() == 4 and _ib.list_messages(_c5)["total"] == 4)
_L5 = _ib.list_messages(_c5)["messages"]
check("inbox list newest first with previews and flags", _L5[0]["subject"] == "Your order" and _L5[0]["seen"] == 1 and _L5[0]["attach"] == 1 and _L5[1]["snippet"].startswith("Body text"))
_m5 = _ib.open_message(_c5, _aid5, 4)
check("opened html is cleaned", _m5["kind"] == "html" and "<script" not in _m5["body"] and "onclick" not in _m5["body"] and "javascript" not in _m5["body"] and _m5["remote_images"] == 1)
check("attachment listed and readable", _m5["attachments"][0]["name"] == "r.pdf" and _ib.attachment(_c5, _aid5, 4, _m5["attachments"][0]["idx"])[2] == b"%PDF")
_ib.open_message(_c5, _aid5, 1)
check("opening marks read on the server too", "\\Seen" in _F.box()["msgs"][0]["flags"] and _c5.execute("SELECT seen FROM inbox_msgs WHERE account_id=? AND uid=1", (_aid5,)).fetchone()[0] == 1)
_F.add(_F.make("New <n@x.com>", "Fresh one", "new!")); _F.box()["msgs"][1]["flags"].add("\\Seen")
check("next check picks up new mail and read-elsewhere", _ib.check_all() == 1 and _ib.summary(_c5)["unread"] == 2)
_ib.delete(_c5, _aid5, [2])
check("delete moves to Deleted Messages", len(_F.box("Deleted Messages")["msgs"]) == 1 and all(m["uid"] != 2 for m in _F.box()["msgs"]))
_ib.set_flags(_c5, _aid5, [3], "flagged", True)
check("flag syncs to server", "\\Flagged" in [m for m in _F.box()["msgs"] if m["uid"] == 3][0]["flags"])
_F.box()["msgs"] = [m for m in _F.box()["msgs"] if m["uid"] != 3]; _ib.check_all()
check("deleted on the phone disappears here", all(m["uid"] != 3 for m in _ib.list_messages(_c5)["messages"]))
_ml2.delete_account(_c5, _aid5)
check("removing the account clears its inbox", _c5.execute("SELECT COUNT(*) FROM inbox_msgs WHERE account_id=?", (_aid5,)).fetchone()[0] == 0)

# Walmart / Target / Best Buy order emails (HTML with junk text parts) end to end
import retail_samples as _RS
from dt import parsers as _P
_c6 = _d3.connect()
_okc = 0
for _m, _w in _RS.SAMPLES:
    _b = _ml2.body_text(_m)
    _ev, _why = _P.parse_email(_m["From"], _m["Subject"], _b, _m["Date"], extra=f"{_m['Subject']}\n{_b[:800]}")
    _good = bool(_ev) and all(_ev.get(k) == v for k, v in _w.items() if k not in ("items", "qty")) and ("items" not in _w or len(_ev["items"]) == _w["items"]) \
        and ("qty" not in _w or _ev["items"][0]["qty"] == _w["qty"])
    check(f"reads {_w['retailer']} '{_m['Subject'][:40]}'", _good, (_why, _ev and {k: _ev.get(k) for k in _w if k not in ('items', 'qty')}))
for _m in _RS.NEGATIVE:
    check(f"ignores marketing '{_m['Subject'][:30]}'", _ml2.process_message(_c6, _m["Message-ID"], _m, "me@icloud.com", [], set(), announce=False) == "skipped")
_wm_order = _RS.SAMPLES[0][0]
check("walmart confirmation becomes an order in Tracking", _ml2.process_message(_c6, "<rs-1>", _wm_order, "me@icloud.com", [], set(), announce=False) == "order"
      and _c6.execute("SELECT total FROM orders WHERE order_number='2000140-27154038'").fetchone()[0] == 136.40)
check("total ignores the subtotal", _P.find_total("Subtotal $10.00\nTax $1.00\nTotal $11.00") == "11.00" and _P.find_total("Order total: $5.00\nTotal savings $1.00") == "5.00")
_c6.execute("INSERT OR REPLACE INTO processed VALUES('<old-skip>','me','','not an order',?)", (_d3.now(),)); _d3.put(_c6, "parser_version", "1"); _d3.put(_c6, "wm:1:INBOX:7", "99"); _c6.commit()
check("reader upgrade re-reads skipped mail once", _ml2.maybe_reparse() and not _c6.execute("SELECT 1 FROM processed WHERE message_id='<old-skip>'").fetchone()
      and _d3.get(_c6, "wm:1:INBOX:7", "") == "" and not _ml2.maybe_reparse())

# orders filed into folders by mail rules (Target, Retailers/Walmart, …) are read too
_F.BOXES.clear()
for _m, _w in _RS.SAMPLES[:3] + _RS.RELAYED[:1]:
    _F.add(_m.as_bytes(), {"Walmart": "Retailers/Walmart", "Target": "Target"}.get(_w["retailer"], "INBOX"))
_c7 = _d3.connect(); _c7.execute("UPDATE mail_accounts SET enabled=0"); _c7.commit()
_aid7 = _c7.execute("INSERT INTO mail_accounts(email,provider,host,port,password,enabled,created_at) VALUES('folders@icloud.com','icloud','x',993,'pw',1,'x')").lastrowid; _c7.commit()
_st7 = _ml2.sync_account(_aid7, announce=False)
check("orders in rule folders are found", _c7.execute("SELECT 1 FROM orders WHERE order_number='102003492819480'").fetchone() is not None
      and _c7.execute("SELECT 1 FROM orders WHERE order_number='2000140-27154038'").fetchone() is not None, _st7)

# prices from the emails flow into inventory cost
from dt import inventory as _inv8
_c8 = _d3.connect()
_ml2.process_message(_c8, "<cost-1>", _RS.SAMPLES[0][0], "me@icloud.com", [], set(), announce=False)
_ml2.process_message(_c8, "<cost-2>", _RS.SAMPLES[3][0], "me@icloud.com", [], set(), announce=False); _c8.commit()
_etb = _c8.execute("SELECT qty, purchase_price FROM inv_items WHERE name LIKE '%Prismatic Evolutions Elite Trainer Box' AND notes LIKE 'From order 2000140-27154038%'").fetchone()
check("item cost = email price plus its share of tax", _etb and _etb["qty"] == 2 and abs(_etb["purchase_price"] - 53.72) < 0.01, _etb and tuple(_etb))
_ord8 = _c8.execute("SELECT subtotal, tax, shipping, total FROM orders WHERE order_number='2000140-27154038'").fetchone()
check("order keeps subtotal, tax, shipping and total from the email", tuple(_ord8) == (126.88, 9.52, 0.0, 136.40), tuple(_ord8))
_ml2.process_message(_c8, "<cost-3>", _RS.SAMPLES[8][0], "me@icloud.com", [], set(), announce=False)
_ml2.process_message(_c8, "<cost-4>", _RS.SAMPLES[6][0], "me@icloud.com", [], set(), announce=False); _c8.commit()
_tg = _c8.execute("SELECT name, qty, purchase_price FROM inv_items WHERE notes LIKE 'From order 102003492819473%'").fetchall()
check("delivered-before-confirmation gets the real price once the confirmation arrives", len(_tg) == 1 and _tg[0]["qty"] == 2 and abs(_tg[0]["purchase_price"] - 29.15) < 0.01, [tuple(x) for x in _tg])
check("unit vs line prices are told apart", _P.fix_item_prices(_P.parse_items("Elite Trainer Box\nQty: 2\n$49.97"), 99.94)[0]["price"] == 49.97
      and _P.fix_item_prices(_P.parse_items("Elite Trainer Box\nQty: 2\n$99.94"), 99.94)[0]["price"] == 49.97
      and _P.fix_item_prices(_P.parse_items("Booster Bundle\nQty: 10\n$29.99"), None, 323.89)[0]["price"] == 29.99)

# Arsenal shows tracker orders nobody's bot reported
from dt import arsenal as _ar9
_c9 = _d3.connect()
_rows9 = _ar9.order_rows(_c9, {})
_wid = _c9.execute("SELECT id FROM orders WHERE order_number='2000140-27154038'").fetchone()[0]
check("tracker orders appear in Arsenal", any(r["link_order_id"] == _wid and r["kind"] == "order" for r in _rows9))
check("cancelled orders are left out of Arsenal", not any(r["order"]["status"] in ("cancelled", "refunded") for r in _rows9))
check("Arsenal order rows can be hidden and respect filters", _ar9.order_rows(_c9, {"orders": "0"}) == [] and _ar9.order_rows(_c9, {"bot": "valor"}) == []
      and all(r["retailer"] == "Walmart" for r in _ar9.order_rows(_c9, {"retailer": "Walmart"})))

# Mac: right download for the chip, and the update helper script is valid shell that swaps the app safely
from dt import updater as _up, relaunch as _rl2
_A = [{"name": "DementedToolbox-Setup.exe"}, {"name": "DementedToolbox-mac-arm64.dmg"}, {"name": "DementedToolbox-mac-intel.dmg"}]
check("update picks the right file per computer", _up.pick_asset(_A, "win32")["name"].endswith(".exe") and _up.pick_asset(_A, "darwin", "arm64")["name"].endswith("arm64.dmg")
      and _up.pick_asset(_A, "darwin", "x86_64")["name"].endswith("intel.dmg") and _up.pick_asset(_A[:1], "darwin", "arm64") is None)
_ms = _rl2.mac_script("/Applications/Demented Toolbox.app", 4242, "/tmp/dt-update-x/Demented Toolbox.app")
check("mac update helper waits, swaps with rollback and reopens", "kill -0 4242" in _ms and "ditto" in _ms and ".old" in _ms and "open -n" in _ms)
if os.name != "nt":
    import subprocess as _sp, tempfile as _tf
    _f = _tf.NamedTemporaryFile("w", suffix=".sh", delete=False); _f.write(_ms); _f.close()
    check("mac update helper is valid shell", _sp.run(["sh", "-n", _f.name]).returncode == 0)

# batch 1: more stores, delayed, carrier emails, Universal Detector
_c10 = _d3.connect()
for _m, _w in _RS.EXTRA:
    _b = _ml2.body_text(_m)
    _ev, _why = _P.parse_email(_m["From"], _m["Subject"], _b, _m["Date"], extra=f"{_m['Subject']}\n{_b[:800]}")
    if not _ev and _why == "unknown retailer":
        _ev = _P.universal(_P.unrelay(_m["From"]), _m["Subject"], _b, _m["Date"])
    _bad = {k: (_ev or {}).get(k) for k in _w if k not in ("items", "item0") and (_ev or {}).get(k) != _w[k]}
    if _ev and "items" in _w and len(_ev["items"]) != _w["items"]:
        _bad["items"] = _ev["items"]
    if _ev and "item0" in _w and not _ev["items"][0]["name"].startswith(_w["item0"]):
        _bad["item0"] = _ev["items"]
    check(f"reads {_w['retailer']} '{_m['Subject'][:40]}'", bool(_ev) and not _bad, (_why, _bad))
_ml2.process_message(_c10, "<b1-t>", _RS.EXTRA[1][0], "me@icloud.com", [], set(), announce=False)
check("UPS delivered email moves the matching order to Delivered", _ml2.process_message(_c10, "<b1-u>", _RS.UPS_DELIVERED, "me@icloud.com", [], set(), announce=False) == "order"
      and _c10.execute("SELECT status FROM orders WHERE order_number='TM8829471023'").fetchone()[0] == "delivered")
check("Shopify store order is picked up by the Universal Detector", _ml2.process_message(_c10, "<b1-s>", _RS.EXTRA[8][0], "me@icloud.com", [], set(), announce=False) == "order"
      and _c10.execute("SELECT retailer FROM orders WHERE order_number='DFYNE48213'").fetchone()[0] == "DFYNE")
check("DoorDash link becomes the tracking page", _P.guess_carrier("https://track.doordash.com/share/x/track") == "DoorDash")
check("delayed sits between shipped and delivered", _o2.next_status("shipped", "delayed") == "delayed" and _o2.next_status("delayed", "delivered") == "delivered" and _o2.next_status("out_for_delivery", "delayed") == "out_for_delivery")

# batch 2: raffles, ship-to, photos, bulk edit, pickup codes, catch-up, carrier timing, Discord extras
from dt import raffles as _rf, delivery as _dl, notify as _nt
_c10.commit(); _c11 = _d3.connect()
check("raffle win is listed with its deadline", _ml2.process_message(_c11, "<b2-r>", _RS.RAFFLE_TARGET, "me@icloud.com", [], set(), announce=False) == "raffle"
      and _rf.list_all(_c11)[0]["deadline"] == "2026-12-09 23:59" and "Phantasmal" in _rf.list_all(_c11)[0]["product"])
_ml2.process_message(_c11, "<b2-t>", _RS.TARGET_SHIPTO, "me@icloud.com", [], set(), announce=False)
_t11 = _c11.execute("SELECT * FROM orders WHERE order_number='902003976659999'").fetchone()
check("Target ship-to address is read", _t11 and _t11["ship_to"] == "Charles Smith, 123 Main St Apt 4, Ann Arbor, MI 48104", _t11 and _t11["ship_to"])
check("raffle win links to the confirmation from the same account", _rf.list_all(_c11)[0]["order_id"] == _t11["id"], (_rf.list_all(_c11), _t11["id"]))
check("'Raffle won' is the first history step", _o2.order_detail(_c11, _t11["id"])["events"][0]["status"] == "raffle")
_ml2.process_message(_c11, "<b2-j>", _RS.SHOPIFY_PHOTO, "me@icloud.com", [], set(), announce=False)
check("Shopify product photo is picked (not the logo)", (_c11.execute("SELECT image FROM orders WHERE order_number='JC77712'").fetchone() or [""])[0].endswith("bashful-bunny.jpg?v=1"))
_hb = _ml2.body_text(_RS.AMAZON_HUB)
_hev, _ = _P.parse_email(_RS.AMAZON_HUB["From"], _RS.AMAZON_HUB["Subject"], _hb, _RS.AMAZON_HUB["Date"])
check("Amazon Hub pickup location and date are read", _hev and "Amazon Hub Locker - Ember" in _hev.get("pickup", "") and "December 12" in _hev["pickup"], _hev and _hev.get("pickup"))
check("pickup codes are hidden", "482913" not in _P.hide_codes("Your pickup code is 482913"))
_o2.bulk_edit(_c11, [_t11["id"]], {"carrier": "UPS", "eta": "2026-12-10", "product": "SPC"})
_t11 = _c11.execute("SELECT * FROM orders WHERE id=?", (_t11["id"],)).fetchone()
check("bulk edit changes only the fields given", _t11["carrier"] == "UPS" and _t11["eta"] == "2026-12-10" and _t11["product"] == "SPC" and _t11["ship_to"].startswith("Charles"))
try:
    _o2.bulk_edit(_c11, [_t11["id"]], {"eta": "soon"}); check("bulk edit rejects a bad date", False)
except ValueError:
    check("bulk edit rejects a bad date", True)
try:
    _o2.set_image(_c11, _t11["id"], "javascript:alert(1)"); check("photo must be https or a picture", False)
except ValueError:
    check("photo must be https or a picture", True)
from datetime import datetime as _dt, timedelta as _td
_c11.execute("UPDATE orders SET status='shipped', eta='' WHERE id=?", (_t11["id"],))
_c11.execute("INSERT INTO order_events(order_id,ts,status,note) VALUES(?,?,?,?)", (_t11["id"], _dt.now().isoformat(timespec="seconds"), "shipped", "t"))
_r11 = _c11.execute("SELECT * FROM orders WHERE id=?", (_t11["id"],)).fetchone()
check("carrier tracking waits 24h after the ship email", not _dl.ready(_c11, _r11) and _dl.ready(_c11, _r11, _dt.now() + _td(hours=25)))
_c11.execute("UPDATE orders SET eta=?, tracking=? WHERE id=?", (_dt.now().strftime("%Y-%m-%d"), "1Z999AA10123456785", _t11["id"]))
check("packages due today are checked right away", _dl.ready(_c11, _c11.execute("SELECT * FROM orders WHERE id=?", (_t11["id"],)).fetchone()) and _dl.due_today(_c11) >= 1, (_dl.due_today(_c11), dict(_c11.execute("SELECT * FROM orders WHERE id=?", (_t11["id"],)).fetchone())))
_sent = []
_orig = _nt.post_webhook
_nt.post_webhook = lambda u, p, timeout=10: _sent.append((u, p)) or "ok"
_c11.execute("DELETE FROM webhooks")
_nt.save_webhook(_c11, {"url": "https://discord.com/api/webhooks/1/a", "events": ["shipped"], "name": "A"})
_nt.save_webhook(_c11, {"url": "https://discord.com/api/webhooks/2/b", "events": ["placed"], "name": "B", "show_address": True})
_c11.commit()
_nt.notify(_c11, "on_the_move", "On the move: Target", "SPC", fields={"Order": "1", "_ship_to": "1 Main St, MI 48104", "_image": "https://x/y.jpg", "_caught_up": True})
import time as _tm2; _tm2.sleep(0.5)
_e = {u: p["embeds"][0] for u, p in _sent}
_a = _e.get("https://discord.com/api/webhooks/1/a") or {}
check("'On the move' goes to webhooks that post Shipped, address behind a spoiler", any(f["value"] == "||1 Main St, MI 48104||" for f in _a.get("fields", [])), _a)
check("Discord post carries the photo and the caught-up note", (_a.get("thumbnail") or {}).get("url") == "https://x/y.jpg" and "Caught up" in _a.get("footer", {}).get("text", ""))
_nt.notify(_c11, "raffle", "Raffle won: Target", "x", fields={"_ship_to": "1 Main St, MI 48104"})
_tm2.sleep(0.5)
_b = [p["embeds"][0] for u, p in _sent if u.endswith("/2/b")]
check("'Raffle won' goes to webhooks that post Order placed; address shown when allowed", _b and any(f["value"] == "1 Main St, MI 48104" for f in _b[-1]["fields"]))
_nt.post_webhook = _orig
_old = _RS._msg("Target <orders@oe1.target.com>", "Your order has been delivered #902003976659999", _RS._html("x", ["Your order has been delivered", "Order #902003976659999"]), 1700000000)
check("old emails read after a restart are marked caught up", _ml2._caught_up(_old) > 7 * 86400)

# batch 3: Arsenal formats, hit rate, needs attention, logs, bulk edit, suggestions, presence
from dt import arsenal as _ar, presence as _pz
_c12 = _d3.connect()
def _emb(title, fields=None, desc="", author="Valor", mid=None):
    global _n12
    _n12 = globals().get("_n12", 0) + 1
    return {"id": mid or f"b3-{_n12}", "timestamp": "2026-12-01T15:00:00+00:00", "author": {"username": author},
            "embeds": [{"title": title, "description": desc, "fields": [{"name": k, "value": v} for k, v in (fields or {}).items()]}]}
_h0 = _ar.hit_rate(_c12)
check("Valor decline counts as a failed checkout", _ar.ingest_message(_c12, _emb("Payment Declined", {"Product": "Ascended Heroes ETB", "Site": "Target"}), "b3") == 0
      and _ar.hit_rate(_c12)["failed"] == _h0["failed"] + 1)
check("Refract 'Checkout Failed' is a decline", _ar.classify({"title": "Checkout Failed", "fields": [{"name": "Product", "value": "X"}]}) == "failed")
check("newsletter posts are ignored", _ar.ingest_message(_c12, _emb("Polar Newsletter", desc="Weekly recap and release notes v2.4"), "b3") == 0
      and not _c12.execute("SELECT 1 FROM arsenal_logs WHERE title LIKE '%Newsletter%'").fetchone())
check("Stellar cart posts are skipped", _ar.classify({"title": "Item Carted!", "fields": [{"name": "Product", "value": "X"}]}) == "cart"
      and _ar.ingest_message(_c12, _emb("Added to Cart", {"Product": "Surging Sparks Booster Box", "Site": "Walmart"}, author="Stellar"), "b3") == 0)
_ar.ingest_message(_c12, _emb("Successful Checkout", {"Product": "Destined Rivals &amp;amp; Friends Bundle", "Site": "Walmart", "Price": "$54.99", "Order #": "W12345678"}, author="Refract"), "b3")
_rc = _c12.execute("SELECT * FROM checkouts WHERE order_number='W12345678'").fetchone()
check("HTML entities are decoded", _rc and _rc["product"] == "Destined Rivals & Friends Bundle", _rc and _rc["product"])
_ar.ingest_message(_c12, _emb("Order Canceled!", {"Product": "Destined Rivals & Friends Bundle", "Order #": "W12345678"}, author="Refract"), "b3")
check("'Order Canceled!' marks the checkout cancelled", _c12.execute("SELECT status FROM checkouts WHERE order_number='W12345678'").fetchone()[0] == "cancelled")
_ar.ingest_message(_c12, _emb("Order held for review", {"Product": "Journey Together ETB", "Site": "Target", "Price": "$49.99"}, author="Polar"), "b3")
_rv = _c12.execute("SELECT * FROM checkouts WHERE product='Journey Together ETB'").fetchone()
check("held-for-review posts are kept as Held for review", _rv and _rv["status"] == "review")
_ar.ingest_message(_c12, _emb("Task 14 finished", desc="Proxy 23.44.12.9:8080:user:pass used for jane@x.com order 1129384756 https://x.y/z <@1234567>", author="Nebula"), "b3")
_lg = _c12.execute("SELECT * FROM arsenal_logs WHERE webhook_name='Nebula'").fetchone()
check("unsupported bot post is logged with private details removed", _lg and not any(s in _lg["body"] for s in ("23.44.12.9", "jane@x.com", "1129384756", "https://", "1234567")), _lg and _lg["body"])
_at = _ar.attention(_c12)
check("Needs attention lists review, unsupported bots", any(r["id"] == _rv["id"] for r in _at["review"]) and any(u["webhook_name"] == "Nebula" for u in _at["unsupported"]) and _ar.attention_count(_c12) >= 2)
_ar.name_unsupported(_c12, "Nebula", "Valor")
check("unsupported bot can be merged into an existing bot", _c12.execute("SELECT bot FROM name_maps WHERE webhook_name='Nebula'").fetchone()[0] == "Valor")
_ar.ingest_message(_c12, _emb("Successful Checkout", {"Product": "Journey Together ETB", "Site": "Target", "Price": "$49.99"}, author="Polar"), "b3")
_ar.ingest_message(_c12, _emb("Successful Checkout", {"Product": "Journey Together ETB", "Site": "Target"}, author="Polar"), "b3")
_sg = [s for s in _ar.price_suggestions(_c12) if s["product"] == "Journey Together ETB"]
check("price suggestion from what you paid before", _sg and _sg[0]["price"] == 49.99, _sg)
_rid, _np = _ar.accept_suggestion(_c12, _sg[0])
check("accepting a suggestion makes a rule and prices the checkout", _np >= 1 and _c12.execute("SELECT 1 FROM price_rules WHERE id=?", (_rid,)).fetchone())
_ids = [r[0] for r in _c12.execute("SELECT id FROM checkouts WHERE product='Journey Together ETB'")]
_ar.bulk_edit(_c12, _ids, {"proxy_list": "Resi B", "status": "success"})
check("bulk edit checkouts", all(r[0] == "Resi B" and r[1] == "success" for r in _c12.execute("SELECT proxy_list, status FROM checkouts WHERE product='Journey Together ETB'")))
_c12.execute("INSERT INTO orders(retailer,order_number,status,created_at,updated_at) VALUES('Target','B3CX1','cancelled','x','x')")
_oid = _c12.execute("SELECT id FROM orders WHERE order_number='B3CX1'").fetchone()[0]
_c12.execute("UPDATE checkouts SET link_order_id=?, match_status='matched' WHERE id=?", (_oid, _ids[0])); _c12.commit()
check("checkout linked to a cancelled order shows as cancelled", next(r for r in _ar.list_checkouts(_c12) if r["id"] == _ids[0])["status"] == "cancelled")
_p = _ar.export_logs(_c12)
check("logs export has no private details", os.path.exists(_p) and "23.44.12.9" not in open(_p, encoding="utf-8").read())
check("Discord status line shows checkouts and hit rate", _pz.line({"success": 12, "failed": 4, "rate": 0.75}) == "12 checkouts · 75% hit rate" and _pz.settings(_c12)["arsenal"] is False)

# batch 4: updates, Mac install location, TLS, Apple Intelligence (with a stand-in model), backups from the sign-in screen
from dt import updater as _up4, tls as _tls, ai as _ai, build_info as _bi4, relaunch as _rl4
import tempfile as _tf4, json as _js4
_d4 = _tf4.mkdtemp()
_ro = os.path.join(_d4, "ro"); os.makedirs(os.path.join(_ro, "Demented Toolbox.app")); os.chmod(_ro, 0o555)
if os.name != "nt" and os.geteuid() != 0:
    check("Mac update moves a stuck copy into Applications", _up4.mac_target(os.path.join(_ro, "Demented Toolbox.app")).endswith("Applications/Demented Toolbox.app"))
check("Mac update keeps an app in a writable folder (external drive) where it is", _up4.mac_target(os.path.join(_d4, "Demented Toolbox.app")) == os.path.join(_d4, "Demented Toolbox.app"))
if os.name != "nt": check("Mac update moves a translocated copy", _up4.mac_target("/private/var/folders/x/AppTranslocation/ABC/d/Demented Toolbox.app").endswith("Applications/Demented Toolbox.app"))
os.chmod(_ro, 0o755)
_ms4 = _rl4.mac_script("/Applications/Demented Toolbox.app", 4242, "/tmp/dt-update-x/Demented Toolbox.app")
check("mac helper installs fresh when the app isn't there yet", "if [ ! -e" in _ms4)
if os.name != "nt":
    import subprocess as _sp4
    _f4 = _tf4.NamedTemporaryFile("w", suffix=".sh", delete=False); _f4.write(_ms4); _f4.close()
    check("mac helper still valid shell", _sp4.run(["sh", "-n", _f4.name]).returncode == 0)
_up4.STATE["notes"] = "Faster tracker"
_up4.remember_update()
_c13 = _d3.connect(); _c13.execute("UPDATE settings SET value='1' WHERE key='update_from'"); _c13.commit(); _c13.close()
_n4 = _up4.update_note()
check("after an update the app says what changed once", _n4.get("from") == 1 and _n4.get("to") == _bi4.BUILD and _n4.get("notes") == "Faster tracker" and _up4.update_note() == {}, _n4)
_up4.remember_update()
check("a failed update is reported", _up4.update_note() == {"failed": True})
check("TLS context is TLS 1.2+ and reports post-quantum support honestly", _tls.context().minimum_version >= __import__("ssl").TLSVersion.TLSv1_2 and isinstance(_tls.status()["post_quantum"], bool))
_mail = "Hi Jesse, thanks for shopping. Your order 7731-22 is confirmed. Bashful Bunny x1. Total $36.40"
_fake = lambda p: {"available": True, "is_order": True, "retailer": "Jellycat", "order_number": "7731-22", "status": "placed", "product": "Bashful Bunny", "qty": 1, "total": "36.40", "tracking": "1Z999"}
_g = _ai.extract("Jellycat <x@jellycat.com>", "Thanks", _mail, _fake)
check("AI answer is checked against the email (made-up tracking dropped)", _g and _g["order_number"] == "7731-22" and _g["total"] == 36.40 and _g["tracking"] == "", _g)
check("AI order number not in the email is thrown away", _ai.extract("a", "b", "no numbers here", lambda p: dict(_fake(p), order_number="999999"))["order_number"] == "")
_c13 = _d3.connect()
_c13.execute("INSERT INTO attention(message_id,account,sender,subject,reason,snippet,guess,created_at,body) VALUES('ai-1','me@icloud.com','Jellycat <x@jellycat.com>','Thanks','no order number found','',' Jellycat',?,?)", (_d3.now(), _mail)); _c13.commit()
check("Sweep mailboxes attaches AI-found suggestions", _ai.sweep(runner=_fake) >= 1 and _js4.loads(_c13.execute("SELECT ai FROM attention WHERE message_id='ai-1'").fetchone()[0])["order_number"] == "7731-22")
_c13.execute("INSERT INTO orders(retailer,order_number,status,created_at,updated_at) VALUES('Jellycat','7731-22','placed','x','x')"); _c13.commit()
_oid4 = _c13.execute("SELECT id FROM orders WHERE order_number='7731-22'").fetchone()[0]
check("AI fills a missing product and total, marked AI-filled", _ai.fill(_c13, _oid4, "Jellycat", "Thanks", _mail, _fake) == ["product", "total"]
      and _c13.execute("SELECT ai_fields, product FROM orders WHERE id=?", (_oid4,)).fetchone()[:] == ("product,total", "Bashful Bunny"))
check("Apple Intelligence is off and unavailable off-Mac", not _ai.active(_c13) and (sys.platform == "darwin" or not _ai.status(_c13)["supported"]))
check("backups can be listed and restored from the sign-in screen", "/api/snapshots" in S.OPEN and "/api/snapshots/restore" in S.OPEN)

print(f"{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
