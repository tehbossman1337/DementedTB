"""Entry point for the Mac app: start the local server, then open the window pointed at it.

Headless (CI, tests, or no display) just runs the server. The window uses pywebview (WKWebView on macOS)."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tbx import config, server, inventory, orders, phone, mail, updater  # noqa: F401 (imports register their API routes)


def main():
    if "--apply-update" in sys.argv:
        # Detached helper: wait for the old app to quit, swap in the new bundle, relaunch. Then this process exits.
        from tbx import updater
        i = sys.argv.index("--apply-update")
        pid, staged, target = sys.argv[i + 1], sys.argv[i + 2], sys.argv[i + 3]
        try:
            updater.apply_update(int(pid), staged, target)
        except Exception as e:
            config.log("update helper failed: " + str(e))
        return

    port = server.serve_in_thread(8765)
    url = f"http://127.0.0.1:{port}"
    config.log(f"server up on {url} (build {config.BUILD})")
    mail.start_poller()  # auto-pull confirmation emails in the background
    updater.autocheck()  # check for a newer build on launch and every few hours

    if "--server-only" in sys.argv or os.environ.get("DT_HEADLESS") == "1":
        while True:
            time.sleep(3600)

    try:
        import webview
    except Exception:
        # No native-window library bundled: run as a real app anyway by opening the UI in the default browser.
        config.log("native window unavailable; opening in your browser: " + url)
        try:
            import webbrowser
            webbrowser.open(url)
        except Exception:
            pass
        while True:
            time.sleep(3600)

    win = webview.create_window(config.APP_NAME, url, width=1280, height=820, min_size=(900, 600))
    webview.start()
    _ = win


if __name__ == "__main__":
    main()
