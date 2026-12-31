"""Where things live and what the app calls itself. Mac-first: the data folder is the standard macOS Application Support location.

The core is plain Python so it runs and is tested anywhere, but the app ships as a Mac-only .app. Anything that touches macOS itself
(the window, notifications, login item, the updater) lives in its own module and is guarded, so the rest can be tested on any machine.
"""
import os
import sys

APP_NAME = "Demented Toolbox"
BUNDLE_ID = "com.dementedtoolbox.app"
REPO = "tehbossman1337/DementedTB"
VERSION = "2.0.0"


def _build():
    # CI stamps the build number into build_info.py; fall back to 0 in development.
    try:
        from . import build_info
        return int(build_info.BUILD)
    except Exception:
        return int(os.environ.get("DT_BUILD") or 0)


BUILD = _build()
IS_MAC = sys.platform == "darwin"
FROZEN = getattr(sys, "frozen", False)

# Where our code and the web UI sit, whether running from source or from inside a PyInstaller .app.
if FROZEN:
    RES_DIR = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    # PyInstaller places added data differently across versions/.app layouts; find the web folder wherever it landed.
    _exe = os.path.dirname(sys.executable)
    _cands = [os.path.join(RES_DIR, "web"), os.path.join(_exe, "web"),
              os.path.join(_exe, "..", "Resources", "web"), os.path.join(_exe, "..", "Frameworks", "web")]
    WEB_DIR = next((os.path.abspath(p) for p in _cands if os.path.isdir(p)), os.path.join(RES_DIR, "web"))
else:
    RES_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the v2/ folder
    WEB_DIR = os.path.join(RES_DIR, "web")

# The user's data. DT_DATA overrides it (tests use a temp dir); otherwise the Mac location, with sane fallbacks off-Mac.
if os.environ.get("DT_DATA"):
    DATA_DIR = os.environ["DT_DATA"]
elif IS_MAC:
    DATA_DIR = os.path.join(os.path.expanduser("~"), "Library", "Application Support", "DementedToolbox")
else:
    DATA_DIR = os.path.join(os.path.expanduser("~"), ".demented-toolbox")

os.makedirs(DATA_DIR, exist_ok=True)
DB_PATH = os.path.join(DATA_DIR, "toolbox.db")
LOG_PATH = os.path.join(DATA_DIR, "app.log")
BACKUP_DIR = os.path.join(DATA_DIR, "backups")


def log(msg):
    line = f"{__import__('time').strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass
    if not FROZEN:
        print(line, flush=True)
