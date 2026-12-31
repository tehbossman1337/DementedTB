# Demented Toolbox — v2 (Mac-first rebuild)

A ground-up rebuild, macOS only. The old Windows-first app lives in git history on `main`.

## Why a rebuild
The original was built for Windows and some features (order scraping, behaviour after updates) were unreliable when carried to Mac.
v2 is built for Mac from the start, with a test harness from day one so every feature is verified before it ships.

## Layout
- `tbx/` — the Python app (config, db + migrations, http server, feature modules)
- `web/` — the UI (served locally, rendered in a WKWebView window on Mac)
- `main.py` — entry point; starts the server, opens the window (`--server-only` for headless)
- `tests/selftest.py` — logic + server tests, run anywhere (no Mac needed)
- `tests/ui_smoke.js` — Playwright render check (WebKit in CI, the engine the Mac window uses)

## Run (dev)
```
python3 main.py --server-only      # headless server at http://127.0.0.1:8765
python3 tests/selftest.py          # all tests, must exit 0
```

## Principles
- Core is plain Python so it runs and is tested on any machine; macOS-specific pieces (window, notifications, login item, updater) are isolated and guarded.
- Database migrations are append-only and idempotent, so updates never wipe data.
- Nothing listens on the network by default.
