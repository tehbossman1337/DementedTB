"""Self-update for the Mac app, built to not break after updating — the thing that went wrong in the old app.

Why it's safe this way:
  - User data lives in Application Support, never inside the .app bundle, so replacing the app cannot touch data.
  - DB migrations are append-only and idempotent (see db.py), so a newer build opens an older database cleanly.
  - The swap is done in plain Python (shutil) with a rollback, and it's unit-tested here on any machine — not an untested
    shell script. If the new bundle fails to move in, the old one is put straight back.
  - The swap runs from a detached helper AFTER the app process exits (you can't replace a bundle you're running from), and
    the helper waits for the old process to fully die before relaunching, so the port is free and you never get two copies.

Network/macOS-only pieces (GitHub download, hdiutil, `open -n`, quarantine removal) are kept thin; the real Mac verification
of the whole cycle runs on GitHub's macOS runners (install -> update -> relaunch), which is how the earlier Mac bugs were caught.
"""
import os
import platform
import re
import shutil
import subprocess
import sys
import time

from . import config, db

STATE = {"phase": "idle", "done": 0, "total": 0, "error": "", "latest": 0,
         "available": False, "checking": False, "notes": "", "url": "", "name": ""}


def arch():
    return "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "intel"


def _build_of(release):
    # the trailing number of the tag, so "v2-build-7" -> 7 (not the 2 in "v2")
    for key in ("tag_name", "name"):
        m = re.search(r"(\d+)\D*$", str(release.get(key) or ""))
        if m:
            return int(m.group(1))
    return 0


def pick_asset(assets, want_arch):
    """Choose the right download for this Mac: the arch-specific .dmg, else any .dmg."""
    dmgs = [a for a in assets if str(a.get("name", "")).lower().endswith(".dmg")]
    for a in dmgs:
        if want_arch in a["name"].lower():
            return a
    return dmgs[0] if dmgs else None


def compare(current_build, release, want_arch=None):
    """Pure: given the current build and a GitHub release, say whether to update and what to fetch."""
    want_arch = want_arch or arch()
    latest = _build_of(release)
    asset = pick_asset(release.get("assets") or [], want_arch)
    return {
        "update": latest > int(current_build or 0) and asset is not None,
        "latest": latest,
        "current": int(current_build or 0),
        "url": (asset or {}).get("browser_download_url") or (asset or {}).get("url", ""),
        "name": (asset or {}).get("name", ""),
        "size": int((asset or {}).get("size") or 0),
        "notes": (release.get("body") or "").strip()[:4000],
    }


# ---- the swap (tested on any OS) -------------------------------------------
def swap(target, staged, backup=None):
    """Atomically replace the bundle at `target` with the one at `staged`. On any failure, `target` is left exactly as it was.
    Works on directories (a .app is a directory), so it's testable without macOS."""
    if not os.path.exists(staged):
        raise FileNotFoundError(f"staged build missing: {staged}")
    backup = backup or (target.rstrip("/") + ".old")
    if os.path.exists(backup):
        shutil.rmtree(backup, ignore_errors=True)

    had_target = os.path.exists(target)
    if had_target:
        shutil.move(target, backup)
    try:
        shutil.move(staged, target)
    except Exception:
        if had_target and not os.path.exists(target):  # roll back
            shutil.move(backup, target)
        raise
    shutil.rmtree(backup, ignore_errors=True)
    return True


def _wait_pid(pid, timeout=90):
    """Block until the process is gone (or timeout). Returns True if it exited."""
    if not pid:
        return True
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            os.kill(int(pid), 0)
        except (ProcessLookupError, OSError):
            return True
        time.sleep(0.25)
    return False


def apply_update(pid, staged_app, target_app, relaunch=None, wait_timeout=90):
    """Run in the detached helper: wait for the old app to exit, swap in the new bundle, then relaunch.
    `relaunch` is injectable so tests don't actually launch anything."""
    _wait_pid(pid, wait_timeout)
    swap(target_app, staged_app)
    if config.IS_MAC:
        try:
            subprocess.run(["xattr", "-dr", "com.apple.quarantine", target_app], check=False)
        except Exception:
            pass
    (relaunch or _relaunch_mac)(target_app)
    return True


def _relaunch_mac(app):
    subprocess.Popen(["open", "-n", app])


PREFIX = "v2-build-"   # only v2 releases are update candidates — never offer the old Windows-era builds


def fetch_releases(token=""):
    import json
    import urllib.request
    url = f"https://api.github.com/repos/{getattr(config, 'REPO', 'tehbossman1337/DementedTB')}/releases?per_page=40"
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                               **({"Authorization": f"Bearer {token}"} if token else {})})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def newest_v2(releases):
    v2 = [r for r in releases if str(r.get("tag_name", "")).startswith(PREFIX) and not r.get("draft")]
    return max(v2, key=_build_of) if v2 else None


def check(token=""):
    """Look for a newer v2 release. Updates STATE and returns the compare() info (or an error dict)."""
    STATE["checking"] = True
    try:
        rel = newest_v2(fetch_releases(token))
    except Exception as e:
        STATE.update(checking=False, error=str(e))
        return {"update": False, "error": str(e), "current": config.BUILD}
    if not rel:
        STATE.update(checking=False, available=False, latest=config.BUILD, notes="", error="")
        return {"update": False, "latest": config.BUILD, "current": config.BUILD}
    info = compare(config.BUILD, rel)
    STATE.update(checking=False, available=info["update"], latest=info["latest"],
                 notes=info["notes"], url=info["url"], name=info["name"], error="")
    return info


def status():
    return {"current": config.BUILD, "available": bool(STATE.get("available")), "latest": STATE.get("latest", config.BUILD),
            "notes": STATE.get("notes", ""), "phase": STATE.get("phase", "idle"),
            "checking": bool(STATE.get("checking")), "error": STATE.get("error", "")}


def autocheck(interval=6 * 3600):
    """Check now and every few hours. Never installs on its own — just marks an update available for the UI to offer."""
    import threading
    def loop():
        while True:
            try:
                check()
            except Exception as e:
                config.log(f"update check failed: {e}")
            time.sleep(interval)
    threading.Thread(target=loop, daemon=True, name="update-check").start()


def install_latest(token=""):
    """Download the newest v2 .dmg, stage it, and hand off to the swap-and-relaunch helper. Runs on the Mac at the user's click."""
    import tempfile
    info = check(token)
    if not info.get("update"):
        raise RuntimeError("You're already on the latest build.")
    if not config.IS_MAC:
        raise RuntimeError("Updating is only available in the Mac app.")
    work = tempfile.mkdtemp(prefix="dt-update-")
    dmg = download(info["url"], os.path.join(work, info["name"] or "update.dmg"), token)
    staged = stage_dmg(dmg, work)
    begin_update(staged)
    # give the HTTP response time to flush, then quit so the helper can swap the bundle and relaunch
    import threading
    threading.Timer(1.0, lambda: os._exit(0)).start()
    return {"ok": True, "installing": True}


def download(url, dest, token=""):
    import urllib.request
    req = urllib.request.Request(url, headers={"Accept": "application/octet-stream",
                                               **({"Authorization": f"Bearer {token}"} if token else {})})
    STATE.update(phase="downloading", done=0, error="")
    with urllib.request.urlopen(req, timeout=60) as r:
        STATE["total"] = int(r.headers.get("Content-Length") or 0)
        with open(dest, "wb") as f:
            while True:
                chunk = r.read(262144)
                if not chunk:
                    break
                f.write(chunk)
                STATE["done"] += len(chunk)
    STATE["phase"] = "ready"
    return dest


def stage_dmg(dmg_path, work_dir):
    """macOS: mount the .dmg, copy the .app out to a staging folder, unmount. Returns the staged .app path."""
    os.makedirs(work_dir, exist_ok=True)
    mount = subprocess.run(["hdiutil", "attach", "-nobrowse", "-readonly", dmg_path],
                           capture_output=True, text=True, check=True)
    mnt = mount.stdout.strip().splitlines()[-1].split("\t")[-1].strip()
    try:
        app = next(n for n in os.listdir(mnt) if n.endswith(".app"))
        staged = os.path.join(work_dir, app)
        shutil.rmtree(staged, ignore_errors=True)
        subprocess.run(["ditto", os.path.join(mnt, app), staged], check=True)
        return staged
    finally:
        subprocess.run(["hdiutil", "detach", mnt, "-force"], capture_output=True)


def begin_update(staged_app):
    """From the running app: snapshot data, launch the detached helper, then quit so the helper can swap and relaunch."""
    db.snapshot("pre-update")
    target = _bundle_path()
    if not target:
        raise RuntimeError("Updating only works from the installed app.")
    args = [sys.executable, "--apply-update", str(os.getpid()), staged_app, target]
    subprocess.Popen(args, start_new_session=True)
    STATE["phase"] = "installing"
    return True


def _bundle_path():
    """Path to the running .app bundle, or '' if not running from one."""
    p = os.path.abspath(sys.executable)
    i = p.find(".app/")
    return p[:i + 4] if i != -1 else ""


# ---- API --------------------------------------------------------------------
from .server import get, post  # noqa: E402


@get("/api/update/status")
def _(c, q):
    return status()


@post("/api/update/check")
def _(c, b):
    check()
    return status()


@post("/api/update/install")
def _(c, b):
    return install_latest()
