"""Cross-platform smoke test: start the workbench server, call the native API, shut down.

Used by CI (macOS/Windows/Linux). Uses a temporary FIW2_HOME and disables update checks.
Exit code 0 on success.
"""

from __future__ import annotations

import sys as _sys
for _stream in (_sys.stdout, _sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _req(url: str, method: str = "GET", body: dict | None = None, timeout: float = 20.0):
    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    return json.loads(raw.decode("utf-8"))


def main() -> int:
    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="fiw2-smoke-") as tmp:
        env = dict(os.environ)
        env["FIW2_HOME"] = tmp
        env["FIW2_NO_UPDATE_CHECK"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        log_path = Path(tmp) / "server.log"
        log = open(log_path, "wb")
        proc = subprocess.Popen(
            [sys.executable, "start.py", "--port", str(port), "--no-browser"],
            cwd=str(ROOT), env=env, stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.time() + 40
            health = None
            while time.time() < deadline:
                if proc.poll() is not None:
                    break
                try:
                    health = _req(base + "/api/health")
                    break
                except Exception:
                    time.sleep(0.3)
            if not health or not health.get("ok"):
                log.flush()
                print("server did not start; log tail:")
                print(log_path.read_text(encoding="utf-8", errors="replace")[-2000:])
                return 1
            print("health:", health.get("version"), health.get("platform"))

            tools = _req(base + "/api/native/tools")["tools"]
            assert len(tools) == 13, f"expected 13 native tools, got {len(tools)}"
            print("native tools:", len(tools))

            # run native tools via HTTP API
            sys.path.insert(0, str(ROOT))
            from app import native  # noqa: WPS433

            for tid in ("bondcalc", "settlementtext", "listing", "bondtable", "bidbook", "wacc"):
                mod = native.get_module(tid)
                res = _req(base + f"/api/native/tool/{tid}/run", "POST", mod.sample())
                assert res.get("ok"), f"{tid} failed: {res.get('error')}"
                print(f"run {tid}: ok metrics={len(res.get('metrics') or [])} tables={len(res.get('tables') or [])}")
            print("SMOKE OK")
            return 0
        finally:
            try:
                subprocess.run([sys.executable, "-c", "pass"], timeout=5)
            except Exception:
                pass
            try:
                proc.terminate()
                proc.wait(timeout=10)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            log.close()


if __name__ == "__main__":
    sys.exit(main())
