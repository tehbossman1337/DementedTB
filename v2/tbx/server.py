"""The local HTTP server: the web UI at /, a JSON API at /api/*. Routes are registered with @get / @post decorators.

Binds to this computer only. (Phone sync will be added deliberately later, with its own pairing and token gate — not by accident here.)
"""
import gzip
import json
import mimetypes
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import config, db

GET = {}
POST = {}
UI = {"last_seen": 0}


def get(path):
    def deco(fn):
        GET[path] = fn
        return fn
    return deco


def post(path):
    def deco(fn):
        POST[path] = fn
        return fn
    return deco


class ApiError(Exception):
    """Raise for a clean 400 with a message the UI can show."""


# ---- core endpoints ---------------------------------------------------------
@get("/api/health")
def _(c, q):
    return {"ok": True, "app": config.APP_NAME, "version": config.VERSION, "build": config.BUILD,
            "schema": db.schema_version(c), "mac": config.IS_MAC, "time": db.now()}


@get("/api/version")
def _(c, q):
    return {"name": config.APP_NAME, "version": config.VERSION, "build": config.BUILD}


# ---- plumbing ---------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 60

    def log_message(self, *a):
        pass

    def _send_bytes(self, data, ctype, code=200, cache="no-cache"):
        gz = len(data) > 1400 and "gzip" in (self.headers.get("Accept-Encoding") or "")
        body = gzip.compress(data, 1) if gz else data
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if gz:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Cache-Control", cache)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send_bytes(json.dumps(obj).encode(), "application/json; charset=utf-8", code)

    def _dispatch(self, table, arg):
        path = urlparse(self.path).path
        fn = table.get(path)
        if not fn:
            return self._json({"error": "not found"}, 404)
        c = db.connect()
        try:
            r = fn(c, arg)
            if path in ("/api/health", "/api/version"):
                UI["last_seen"] = time.time()
            return self._json(r if r is not None else {"ok": True})
        except ApiError as e:
            self._json({"error": str(e)}, 400)
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as e:
            self._json({"error": str(e) if isinstance(e, ValueError) else f"{type(e).__name__}: {e}"}, 400)
        except Exception:
            import traceback
            tb = traceback.format_exc()
            config.log("ERROR " + self.path + "\n" + tb)
            self._json({"error": "Internal error: " + tb.strip().splitlines()[-1]}, 500)

    # ---- access from the network (the phone); local requests are always allowed ----
    def _is_local(self):
        if os.environ.get("DT_FORCE_REMOTE") == "1":
            return False  # test hook
        return (self.client_address[0] or "").split("%")[0] in ("127.0.0.1", "::1", "::ffff:127.0.0.1")

    def _cookie(self, name):
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, val = part.strip().partition("=")
            if k == name:
                return val
        return ""

    def _gate(self):
        """Returns True if the request was handled here (blocked/redirected) and the caller should stop."""
        if self._is_local():
            return False
        from . import phone
        u = urlparse(self.path)
        c = db.connect()
        if not phone.enabled(c):
            self._json({"error": "Phone access is off. Turn it on in Toolbox on your Mac (Settings)."}, 403)
            return True
        if u.path == "/api/phone/claim":
            return False
        tok = phone.token(c)
        access = parse_qs(u.query).get("access", [""])[0]
        if access and phone.token_ok(c, access):
            self.send_response(303)
            self.send_header("Set-Cookie", f"dt_access={tok}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Lax")
            self.send_header("Location", u.path or "/")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return True
        auth = self.headers.get("Authorization") or ""
        bearer = auth[7:] if auth.startswith("Bearer ") else ""
        if phone.token_ok(c, self._cookie("dt_access")) or phone.token_ok(c, bearer):
            return False
        self._json({"error": "This device isn't paired. Pair it with the code in Toolbox on your Mac.", "pair": True}, 401)
        return True

    def do_GET(self):
        try:
            if self._gate():
                return
            u = urlparse(self.path)
            if u.path.startswith("/api/"):
                return self._dispatch(GET, parse_qs(u.query))
            self._serve_static(u.path)
        except (BrokenPipeError, ConnectionResetError):
            pass

    do_HEAD = do_GET

    def do_POST(self):
        try:
            if self._gate():
                return
            if not urlparse(self.path).path.startswith("/api/"):
                return self._json({"error": "not found"}, 404)
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(n) if n else b"{}"
            try:
                body = json.loads(raw or b"{}")
            except json.JSONDecodeError:
                return self._json({"error": "Bad request body."}, 400)
            self._dispatch(POST, body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _serve_static(self, path):
        rel = "index.html" if path in ("/", "") else path.lstrip("/")
        full = os.path.normpath(os.path.join(config.WEB_DIR, rel))
        root = os.path.normpath(config.WEB_DIR)
        if not full.startswith(root + os.sep) and full != root or not os.path.isfile(full):
            return self._json({"error": "not found"}, 404)
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if full.endswith((".html", ".css", ".js", ".json", ".svg")):
            ctype += "; charset=utf-8"
        self._send_bytes(open(full, "rb").read(), ctype)


class _Server(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


SERVER = {"srv": None, "port": None}


def make_server(port=8765, host="127.0.0.1"):
    db.connect()  # ensure schema is migrated before serving
    deadline = time.time() + 8
    candidates = [port] + list(range(port + 1, port + 40))
    last = None
    for p in candidates:
        try:
            srv = _Server((host, p), Handler)
            bound = srv.server_address[1]
            SERVER.update(srv=srv, port=bound)
            return srv, bound
        except OSError as e:
            last = e
            if p == port and time.time() < deadline:
                time.sleep(0.4)
    raise RuntimeError(f"No free port near {port}: {last}")


def _bind_host():
    from . import phone
    c = db.connect()
    return "0.0.0.0" if phone.enabled(c) else "127.0.0.1"


def serve_in_thread(port=8765):
    srv, bound = make_server(port, _bind_host())
    threading.Thread(target=srv.serve_forever, daemon=True, name="http").start()
    return bound


def rebind():
    """Switch between this-Mac-only and whole-network after phone access is toggled, without a restart.
    True if applied; False if the app should be restarted to apply it."""
    want = _bind_host()
    old = SERVER.get("srv")
    port = SERVER.get("port")
    if not old or old.server_address[0] == want:
        return True
    try:
        threading.Thread(target=old.shutdown, daemon=True).start()
        time.sleep(0.3)
        old.server_close()
        srv, _ = make_server(port, want)
        threading.Thread(target=srv.serve_forever, daemon=True, name="http").start()
        return True
    except Exception:
        return False
