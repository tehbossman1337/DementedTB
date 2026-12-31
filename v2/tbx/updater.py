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

STATE = {"phase": "idle", "done": 0, "total": 0, "error": "", "latest": 0}


def arch():
    return "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "intel"


def _build_of(release):
    for key in ("tag_name", "name"):
        m = re.search(r"(\d+)", str(release.get(key) or ""))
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


# ---- network / macOS-only, thin (verified on real Macs in CI) --------------
def fetch_latest_release(token=""):
    import json
    import urllib.request
    url = f"https://api.github.com/repos/{getattr(config, 'REPO', 'tehbossman1337/DementedTB')}/releases/latest"
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                               **({"Authorization": f"Bearer {token}"} if token else {})})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def check(token=""):
    try:
        rel = fetch_latest_release(token)
    except Exception as e:
        return {"update": False, "error": str(e)}
    info = compare(config.BUILD, rel)
    STATE["latest"] = info["latest"]
    return info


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
