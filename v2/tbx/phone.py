"""Lets the iPhone companion reach Toolbox on this Mac, safely.

Off by default. When on, the server also listens on the local network, and any request that is NOT from this Mac must carry a
token the phone got by pairing. Pairing: this Mac shows a 6-digit code for a few minutes; the phone trades it (once) for the
token, then stores it. Nothing is exposed to the public internet — for use away from home, put both devices on Tailscale.

This is just a transport so your phone can scan into your own inventory. No accounts, no bots.
"""
import hmac
import secrets
import socket
import time

from . import db
from .server import get, post

CODE_TTL = 600
CODE_TRIES = 6
_pair = {"code": "", "exp": 0, "tries": 0}


def enabled(c):
    return db.get(c, "phone_enabled", "0") == "1"


def token(c):
    return db.get(c, "phone_token", "")


def set_enabled(c, on):
    on = bool(on)
    db.put(c, "phone_enabled", "1" if on else "0")
    if on and not token(c):
        db.put(c, "phone_token", secrets.token_urlsafe(24))
    if on:
        new_code(c)
    else:
        _pair.update(code="", exp=0, tries=0)
    return on


def rotate(c):
    db.put(c, "phone_token", secrets.token_urlsafe(24))
    new_code(c)
    return token(c)


def new_code(c):
    _pair.update(code=f"{secrets.randbelow(1000000):06d}", exp=time.time() + CODE_TTL, tries=0)
    return _pair["code"]


def pair_code(c):
    return _pair["code"] if (_pair["code"] and time.time() < _pair["exp"]) else ""


def code_seconds_left():
    return max(0, int(_pair["exp"] - time.time())) if _pair["code"] else 0


def claim(code):
    code = "".join(ch for ch in str(code or "") if ch.isdigit())
    if not _pair["code"] or time.time() >= _pair["exp"]:
        raise ValueError("The pairing code expired. On the Mac, open Settings and show a new code.")
    if _pair["tries"] >= CODE_TRIES:
        _pair.update(code="", exp=0)
        raise ValueError("Too many tries. On the Mac, show a new code.")
    _pair["tries"] += 1
    if not hmac.compare_digest(code, _pair["code"]):
        raise ValueError("That code didn't match. Check the six digits on the Mac.")
    _pair.update(code="", exp=0, tries=0)
    c = db.connect()
    try:
        return token(c)
    finally:
        c.close()


def token_ok(c, presented):
    t = token(c)
    return bool(t) and bool(presented) and hmac.compare_digest(str(presented), t)


def lan_addresses(port):
    out = []
    host = socket.gethostname().split(".")[0]
    if host:
        out.append(f"{host}.local:{port}")
    seen = set()
    try:
        for res in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = res[4][0]
            if ip not in seen and not ip.startswith("127."):
                seen.add(ip)
                out.append(f"{ip}:{port}")
    except OSError:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        if ip not in seen and not ip.startswith("127."):
            out.append(f"{ip}:{port}")
    except OSError:
        pass
    return out


def status(c, port):
    on = enabled(c)
    return {"enabled": on, "port": port, "addresses": lan_addresses(port) if on else [],
            "code": pair_code(c) if on else "", "code_seconds": code_seconds_left() if on else ""}


# ---- API (reached from this Mac; the phone only calls /claim before it's paired) ----
@get("/api/phone/status")
def _(c, q):
    from .server import SERVER
    return status(c, SERVER.get("port") or 8765)


@post("/api/phone/enable")
def _(c, b):
    from .server import rebind, SERVER
    set_enabled(c, bool(b.get("on")))
    applied = rebind()
    return {**status(c, SERVER.get("port") or 8765), "restart_needed": not applied}


@post("/api/phone/code")
def _(c, b):
    from .server import SERVER
    new_code(c)
    return status(c, SERVER.get("port") or 8765)


@post("/api/phone/rotate")
def _(c, b):
    from .server import SERVER
    rotate(c)
    return status(c, SERVER.get("port") or 8765)


@post("/api/phone/claim")
def _(c, b):
    return {"ok": True, "token": claim(b.get("code"))}
