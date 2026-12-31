"""SQLite, with a plain forward-only migration list so the schema can grow without ever wiping a user's data on update
(post-update data loss was a real bug in the old app; here the schema version is tracked and migrations are idempotent)."""
import json
import os
import shutil
import sqlite3
import threading
import time

from . import config

_local = threading.local()

# Each migration is (name, sql). They run in order, once each, inside one transaction. Only ever append — never edit or reorder.
MIGRATIONS = [
    ("0001_meta", """
        CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
    """),
    ("0002_kv", """
        CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT NOT NULL DEFAULT '');
    """),
    ("0003_inventory", """
        CREATE TABLE IF NOT EXISTS inventory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            upc TEXT DEFAULT '', name TEXT NOT NULL, set_name TEXT DEFAULT '', product_type TEXT DEFAULT '',
            qty INTEGER NOT NULL DEFAULT 0, cost REAL, price REAL, retailer TEXT DEFAULT '', notes TEXT DEFAULT '',
            created_at TEXT, updated_at TEXT
        );
        CREATE INDEX IF NOT EXISTS ix_inventory_upc ON inventory(upc);
        CREATE TABLE IF NOT EXISTS upc_map (
            upc TEXT PRIMARY KEY, name TEXT NOT NULL, set_name TEXT DEFAULT '', product_type TEXT DEFAULT '',
            source TEXT DEFAULT 'manual', created_at TEXT
        );
    """),
    ("0004_orders", """
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            retailer TEXT DEFAULT '', order_number TEXT DEFAULT '', status TEXT DEFAULT 'placed',
            total REAL, tracking TEXT DEFAULT '', carrier TEXT DEFAULT '',
            to_inventory INTEGER NOT NULL DEFAULT 0,
            placed_at TEXT, created_at TEXT, updated_at TEXT
        );
        CREATE INDEX IF NOT EXISTS ix_orders_key ON orders(retailer, order_number);
        CREATE INDEX IF NOT EXISTS ix_orders_tracking ON orders(tracking);
        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER, name TEXT, qty INTEGER DEFAULT 1, price REAL
        );
        CREATE TABLE IF NOT EXISTS order_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER, ts TEXT, status TEXT, note TEXT DEFAULT ''
        );
    """),
    ("0005_mail", """
        CREATE TABLE IF NOT EXISTS mail_accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT UNIQUE NOT NULL, host TEXT DEFAULT '', port INTEGER DEFAULT 993,
            enabled INTEGER NOT NULL DEFAULT 1, last_sync TEXT DEFAULT '', last_error TEXT DEFAULT '', created_at TEXT
        );
    """),
]


def connect(path=None):
    """One connection per thread (SQLite objects aren't shareable across threads)."""
    path = path or config.DB_PATH
    cur = getattr(_local, "conn", None)
    if cur is not None and getattr(_local, "path", None) == path:
        return cur
    os.makedirs(os.path.dirname(path), exist_ok=True)
    c = sqlite3.connect(path, timeout=30, isolation_level=None)  # autocommit; we manage transactions explicitly
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA synchronous=NORMAL")
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("PRAGMA busy_timeout=30000")
    _local.conn = c
    _local.path = path
    migrate(c)
    return c


def migrate(c):
    c.execute("CREATE TABLE IF NOT EXISTS _schema (name TEXT PRIMARY KEY, applied_at TEXT)")
    done = {r[0] for r in c.execute("SELECT name FROM _schema")}
    for name, sql in MIGRATIONS:
        if name in done:
            continue
        # Every migration must be idempotent (IF NOT EXISTS, etc.): executescript auto-commits each statement, so a crash
        # mid-migration simply re-runs harmlessly next launch. Only ever append migrations; never edit or reorder them.
        c.executescript(sql)
        c.execute("INSERT INTO _schema(name, applied_at) VALUES(?,?)", (name, now()))
    return schema_version(c)


def schema_version(c):
    return c.execute("SELECT COUNT(*) FROM _schema").fetchone()[0]


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


# ---- small key/value helpers (settings, tokens, flags) ----------------------
def get(c, key, default=""):
    r = c.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
    return r[0] if r else default


def put(c, key, value):
    c.execute("INSERT INTO kv(key, value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))


def get_json(c, key, default=None):
    r = c.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
    if not r:
        return default
    try:
        return json.loads(r[0])
    except (ValueError, TypeError):
        return default


def put_json(c, key, value):
    put(c, key, json.dumps(value))


def rows(c, sql, args=()):
    return [dict(r) for r in c.execute(sql, args).fetchall()]


# ---- backups ----------------------------------------------------------------
def snapshot(tag="manual"):
    """A consistent copy of the database (uses SQLite's own backup API so it's safe while the app is running)."""
    os.makedirs(config.BACKUP_DIR, exist_ok=True)
    dest = os.path.join(config.BACKUP_DIR, f"toolbox-{tag}-{time.strftime('%Y%m%d-%H%M%S')}.db")
    src = connect()
    dst = sqlite3.connect(dest)
    try:
        src.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        src.backup(dst)
    finally:
        dst.close()
    return dest


def list_snapshots():
    if not os.path.isdir(config.BACKUP_DIR):
        return []
    out = []
    for n in sorted(os.listdir(config.BACKUP_DIR), reverse=True):
        if n.endswith(".db"):
            p = os.path.join(config.BACKUP_DIR, n)
            out.append({"path": p, "name": n, "time": int(os.path.getmtime(p)), "size": os.path.getsize(p)})
    return out


def restore(path):
    """Replace the live database with a snapshot. The current state is snapshotted first so a restore can be undone."""
    if not os.path.isfile(path):
        raise ValueError("That backup file is missing.")
    snapshot("pre-restore")
    c = connect()
    c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    # validate the candidate before trusting it
    test = sqlite3.connect(path)
    try:
        if test.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("That backup is damaged and wasn't restored.")
    finally:
        test.close()
    try:
        _local.conn.close()
    except Exception:
        pass
    _local.conn = None
    for ext in ("", "-wal", "-shm"):
        try:
            os.remove(config.DB_PATH + ext)
        except OSError:
            pass
    shutil.copyfile(path, config.DB_PATH)
    connect()
    return True


def counts():
    c = connect()
    out = {}
    for t in ("orders", "inventory"):
        try:
            out[t] = c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        except sqlite3.Error:
            out[t] = 0
    return out
