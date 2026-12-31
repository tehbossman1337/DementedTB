"""Secret storage for things like email app-passwords. On macOS these go into the login Keychain via the `security` tool;
off-Mac (and in tests, via DT_NO_KEYCHAIN=1) they fall back to the per-user data DB. Reads also check the DB so anything
saved before this change still works.
"""
import os
import shutil
import subprocess

from . import config, db

SERVICE = "DementedToolbox"


def _use_keychain():
    return config.IS_MAC and not os.environ.get("DT_NO_KEYCHAIN") and shutil.which("security")


def set_secret(c, account, value):
    account = str(account)
    if _use_keychain():
        subprocess.run(["security", "add-generic-password", "-U", "-s", SERVICE, "-a", account, "-w", value or ""],
                       capture_output=True)
        c.execute("DELETE FROM kv WHERE key=?", (f"mailpw:{account}",))  # don't leave a copy in the DB
    else:
        db.put(c, f"mailpw:{account}", value or "")


def get_secret(c, account):
    account = str(account)
    if _use_keychain():
        r = subprocess.run(["security", "find-generic-password", "-s", SERVICE, "-a", account, "-w"],
                           capture_output=True, text=True)
        if r.returncode == 0:
            return r.stdout.rstrip("\n")
    return db.get(c, f"mailpw:{account}", "")  # fallback / pre-Keychain values


def delete_secret(c, account):
    account = str(account)
    if _use_keychain():
        subprocess.run(["security", "delete-generic-password", "-s", SERVICE, "-a", account], capture_output=True)
    c.execute("DELETE FROM kv WHERE key=?", (f"mailpw:{account}",))
