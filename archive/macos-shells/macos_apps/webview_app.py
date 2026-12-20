#!/usr/bin/env python3
"""Native macOS WKWebView desktop shell for 固收工作台 V2 (via pywebview + PyObjC).

No App Store, no Developer ID certificate: build the wrapper .app with
scripts/make_webview_mac_app.sh and sign it ad-hoc for local use.

The shell checks the local HTTP workbench at FIW2_URL, starts the LaunchAgent if needed
(fallback: runs start.py directly), then opens a native WKWebView window.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
import urllib.request

PORT = int(os.environ.get("FIW2_PORT", "8790"))
BASE = os.environ.get("FIW2_URL", f"http://127.0.0.1:{PORT}/").rstrip("/")
HEALTH = f"http://127.0.0.1:{PORT}/api/health"
WORKDIR = os.environ.get("FIW2_DIR", "/Users/mac/fixed-income-workbench-v2")
TITLE = os.environ.get("FIW2_APP_TITLE", "固收工作台")


def healthy() -> bool:
    try:
        with urllib.request.urlopen(HEALTH, timeout=1.5) as resp:
            return resp.status == 200
    except Exception:
        return False


def ensure_server() -> bool:
    if healthy():
        return True
    uid = os.getuid()
    try:
        subprocess.run(
            ["launchctl", "kickstart", "-k", f"gui/{uid}/com.bobby.fixed-income-workbench"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10,
        )
    except Exception:
        pass
    for _ in range(16):
        time.sleep(0.5)
        if healthy():
            return True
    candidates = [os.environ.get("FIW2_PYTHON", ""), "/usr/local/bin/python3",
                  "/Library/Frameworks/Python.framework/Versions/3.11/bin/python3.11"]
    py = next((p for p in candidates if p and os.path.isfile(p)), sys.executable)
    if os.path.isdir(WORKDIR):
        try:
            subprocess.Popen(
                [py, "start.py", "--port", str(PORT), "--no-browser"], cwd=WORKDIR,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
            )
            for _ in range(20):
                time.sleep(0.5)
                if healthy():
                    return True
        except Exception:
            pass
    return False


def main() -> int:
    try:
        import webview  # type: ignore
    except Exception as exc:  # noqa: BLE001
        print(f"pywebview is not available: {exc}", file=sys.stderr)
        return 1
    ensure_server()
    storage = os.path.expanduser("~/Library/Application Support/FixedIncomeWorkbench/WebView")
    try:
        os.makedirs(storage, exist_ok=True)
    except Exception:
        storage = None
    webview.create_window(
        TITLE, BASE + "/", width=1440, height=920, min_size=(1100, 700),
        background_color="#f4f5f7", confirm_close=False,
    )
    kwargs = {"gui": "cocoa", "private_mode": False}
    if storage:
        kwargs["storage_path"] = storage
    try:
        webview.start(**kwargs)
    except TypeError:
        # Older pywebview releases may not accept storage_path/private_mode.
        webview.start(gui="cocoa")
    except Exception as exc:  # noqa: BLE001
        print(f"pywebview failed to start: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
