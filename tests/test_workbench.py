"""Unit / integration tests for 固收工作台 V2 (stdlib unittest only)."""

from __future__ import annotations

import hashlib
import http.client
import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import config as app_config  # noqa: E402
from app import envs, mcp_server, paths, storage, updater  # noqa: E402
from app.server import create_server  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _minimal_config(port: int) -> dict:
    return {
        "schema": 2,
        "workbench": {"name": "测试工作台", "title": "测试工作台", "port": 0},
        "update": {"enabled": False, "repo": "test/test", "assetGlob": "fiw2-v*.zip", "checkIntervalMinutes": 30},
        "envs": {"stdlib": {"probe": [], "legacy": []}},
        "tools": [{
            "id": "dummy", "name": "Dummy", "en": "Dummy", "desc": "测试工具",
            "group": "测试", "priority": "low", "root": str(FIXTURES), "kind": "python-entry",
            "entry": "dummy_tool.py", "args": ["--port", "{port}"], "environment": "stdlib",
            "port": port, "healthPath": "/health",
        }],
    }


class TempHomeCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="fiw2-test-")
        self._old_home = os.environ.get("FIW2_HOME")
        os.environ["FIW2_HOME"] = self.tmp.name

    def tearDown(self) -> None:
        if self._old_home is None:
            os.environ.pop("FIW2_HOME", None)
        else:
            os.environ["FIW2_HOME"] = self._old_home
        self.tmp.cleanup()


class ConfigTests(unittest.TestCase):
    def test_real_tools_json(self) -> None:
        cfg = app_config.load_tools_config()
        self.assertEqual(len(cfg["tools"]), 13)
        ids = {t["id"] for t in cfg["tools"]}
        self.assertEqual(len(ids), 13)
        for expected in ("bondtable", "bidbook", "quoteline", "settlementtext", "tradeextract",
                         "listing", "bondcalc", "repo", "cashflow", "portfoliorisk",
                         "futuresbasis", "bidstats", "wacc"):
            self.assertIn(expected, ids)
        for tool in cfg["tools"]:
            self.assertIn(tool["environment"], cfg["envs"])

    def test_validation_rejects_missing_field(self) -> None:
        with self.assertRaises(app_config.ConfigError):
            app_config.validate_config({"tools": [{"id": "x"}], "envs": {}})

    def test_validation_rejects_duplicate_ids(self) -> None:
        tool = {"id": "a", "name": "A", "root": ".", "kind": "python-entry", "entry": "a.py",
                "environment": "stdlib", "port": 9000, "healthPath": "/"}
        with self.assertRaises(app_config.ConfigError):
            app_config.validate_config({"tools": [tool, dict(tool)], "envs": {"stdlib": {}}})

    def test_tool_root_relative_resolution(self) -> None:
        cfg = app_config.load_tools_config()
        tool = next(t for t in cfg["tools"] if t["id"] == "bondtable")
        root = app_config.tool_root(tool)
        self.assertTrue(root.name.endswith("境内债制表工具"))


class EnvTests(TempHomeCase):
    def test_stdlib_falls_back_to_running_interpreter(self) -> None:
        tool = {"environment": "stdlib", "root": "."}
        exe = envs.resolve_python({"envs": {"stdlib": {}}}, tool)
        self.assertIsNotNone(exe)
        self.assertTrue(Path(exe).is_file())

    def test_env_override(self) -> None:
        old = os.environ.get("FIW2_PY_STDLIB")
        os.environ["FIW2_PY_STDLIB"] = sys.executable
        try:
            exe = envs.resolve_python({"envs": {"stdlib": {}}}, {"environment": "stdlib", "root": "."})
            self.assertEqual(str(exe), str(Path(sys.executable)))
        finally:
            if old is None:
                os.environ.pop("FIW2_PY_STDLIB", None)
            else:
                os.environ["FIW2_PY_STDLIB"] = old

    def test_missing_env_returns_none(self) -> None:
        exe = envs.resolve_python({"envs": {"weird": {}}}, {"environment": "weird", "root": "."})
        self.assertIsNone(exe)


class UpdaterUnitTests(TempHomeCase):
    def test_version_compare(self) -> None:
        self.assertTrue(updater.is_newer("0.2.0", "0.1.0"))
        self.assertTrue(updater.is_newer("v1.0.0", "0.9.9"))
        self.assertFalse(updater.is_newer("0.1.0", "0.1.0"))
        self.assertFalse(updater.is_newer("v0.1.0", "0.1.0"))
        self.assertLess(updater.parse_version("0.2.0-rc.1"), updater.parse_version("0.2.0"))
        with self.assertRaises(ValueError):
            updater.parse_version("not-a-version")

    def test_checksums_parse(self) -> None:
        text = "a" * 64 + "  fiw2-v0.2.0.zip\n" + "b" * 64 + " *fiw2-v0.1.1.zip\n"
        checks = updater._parse_checksums(text)
        self.assertEqual(checks["fiw2-v0.2.0.zip"], "a" * 64)
        self.assertEqual(checks["fiw2-v0.1.1.zip"], "b" * 64)

    def test_select_asset(self) -> None:
        assets = [
            {"name": "README.md", "browser_download_url": "u0"},
            {"name": "fiw2-v0.2.0.zip", "browser_download_url": "u1"},
            {"name": "SHA256SUMS.txt", "browser_download_url": "u2"},
        ]
        picked = updater._select_asset(assets, "fiw2-v*.zip")
        self.assertEqual(picked["name"], "fiw2-v0.2.0.zip")
        self.assertIsNone(updater._select_asset([{"name": "notes.txt"}], "fiw2-v*.zip"))

    def test_safe_extract_rejects_traversal(self) -> None:
        tmp = Path(self.tmp.name)
        bad = tmp / "bad.zip"
        with zipfile.ZipFile(bad, "w") as zf:
            zf.writestr("../evil.txt", "boom")
        with self.assertRaises(RuntimeError):
            updater._safe_extract_zip(bad, tmp / "out")

    def test_apply_pending_update_end_to_end(self) -> None:
        tmp = Path(self.tmp.name)
        root = tmp / "install"
        (root / "app").mkdir(parents=True)
        (root / "app" / "main.py").write_text("old", encoding="utf-8")
        (root / "VERSION").write_text("0.1.0\n", encoding="utf-8")
        staged = paths.updates_dir() / "staged" / "0.2.0"
        (staged / "app").mkdir(parents=True)
        (staged / "app" / "main.py").write_text("new", encoding="utf-8")
        (staged / "VERSION").write_text("0.2.0\n", encoding="utf-8")
        updater._write_json(paths.updates_dir() / "pending.json", {"version": "0.2.0"})
        info = updater.apply_pending_update(root)
        self.assertEqual(info["applied"], "0.2.0")
        self.assertEqual((root / "app" / "main.py").read_text(encoding="utf-8"), "new")
        self.assertEqual((root / "VERSION").read_text(encoding="utf-8").strip(), "0.2.0")
        self.assertTrue(Path(info["backup"]).is_dir())
        self.assertFalse((paths.updates_dir() / "pending.json").exists())
        # nothing left to apply
        self.assertIsNone(updater.apply_pending_update(root))

    def test_apply_pending_ignores_older_version(self) -> None:
        tmp = Path(self.tmp.name)
        root = tmp / "install"
        (root / "app").mkdir(parents=True)
        (root / "app" / "main.py").write_text("old", encoding="utf-8")
        (root / "VERSION").write_text("0.3.0\n", encoding="utf-8")
        staged = paths.updates_dir() / "staged" / "0.2.0"
        (staged / "app").mkdir(parents=True)
        (staged / "app" / "main.py").write_text("new", encoding="utf-8")
        updater._write_json(paths.updates_dir() / "pending.json", {"version": "0.2.0"})
        self.assertIsNone(updater.apply_pending_update(root))
        self.assertEqual((root / "app" / "main.py").read_text(encoding="utf-8"), "old")


class ServerTests(TempHomeCase):
    def setUp(self) -> None:
        super().setUp()
        self.dummy_port = _free_port()
        self.cfg = _minimal_config(self.dummy_port)
        self.server = create_server("127.0.0.1", 0, self.cfg)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.ctx.manager.stop_all()  # type: ignore[attr-defined]
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)
        super().tearDown()

    def _request(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict, bytes]:
        url = f"http://127.0.0.1:{self.port}{path}"
        data = None
        headers = {"Accept": "application/json"}
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                raw = resp.read()
                ctype = resp.headers.get("Content-Type", "")
                parsed = json.loads(raw.decode("utf-8")) if "json" in ctype else {"_raw": raw.decode("utf-8", "replace")}
                return resp.status, parsed, raw
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            try:
                parsed = json.loads(raw.decode("utf-8"))
            except Exception:
                parsed = {"_raw": raw.decode("utf-8", "replace")}
            return exc.code, parsed, raw

    def test_health_and_state(self) -> None:
        status, data, _ = self._request("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        status, state, _ = self._request("GET", "/api/state")
        self.assertEqual(status, 200)
        self.assertEqual(state["name"], "测试工作台")
        self.assertEqual(len(state["tools"]), 1)
        self.assertEqual(state["tools"][0]["id"], "dummy")

    def test_static_index(self) -> None:
        status, data, raw = self._request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("固收工作台", raw.decode("utf-8"))

    def test_scenarios_and_providers(self) -> None:
        status, data, _ = self._request("GET", "/api/scenarios")
        self.assertEqual(status, 200)
        self.assertIsInstance(data["scenarios"], list)
        status, data, _ = self._request("GET", "/api/providers")
        self.assertEqual(status, 200)
        ids = {p["id"] for p in data["providers"]}
        self.assertIn("manual", ids)
        self.assertIn("wind_sdk", ids)
        self.assertIn("ifind_http", ids)

    def test_inbox_flow(self) -> None:
        status, data, _ = self._request("POST", "/api/inbox", {"text": "hello inbox", "title": "测试", "kind": "text"})
        self.assertEqual(status, 201)
        item_id = data["item"]["id"]
        status, data, _ = self._request("GET", "/api/inbox")
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["items"][0]["payload"], "hello inbox")
        status, _, _ = self._request("DELETE", f"/api/inbox/{item_id}")
        self.assertEqual(status, 200)
        status, data, _ = self._request("GET", "/api/inbox")
        self.assertEqual(data["items"], [])
        status, _, _ = self._request("POST", "/api/inbox", {"text": "   "})
        self.assertEqual(status, 400)

    def test_tool_start_stop_lifecycle(self) -> None:
        status, data, _ = self._request("POST", "/api/tools/dummy/start", {})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        deadline = time.time() + 20
        final = None
        while time.time() < deadline:
            _, state, _ = self._request("GET", "/api/state")
            tool = state["tools"][0]
            if tool["status"] == "running":
                final = tool
                break
            if tool["status"] == "failed":
                self.fail(f"tool failed to start: {tool.get('error')}")
            time.sleep(0.25)
        self.assertIsNotNone(final, "dummy tool did not become running in time")
        self.assertIn("127.0.0.1", final["url"])
        status, data, _ = self._request("POST", "/api/tools/dummy/stop", {})
        self.assertEqual(status, 200)
        deadline = time.time() + 10
        while time.time() < deadline:
            _, state, _ = self._request("GET", "/api/state")
            if state["tools"][0]["status"] == "stopped":
                break
            time.sleep(0.2)
        self.assertEqual(state["tools"][0]["status"], "stopped")

    def test_host_header_is_validated(self) -> None:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.putrequest("GET", "/api/health", skip_host=True, skip_accept_encoding=True)
        conn.putheader("Host", "evil.example")
        conn.endheaders()
        resp = conn.getresponse()
        resp.read()
        conn.close()
        self.assertEqual(resp.status, 403)

    def test_static_traversal_is_blocked(self) -> None:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("GET", "/assets/%2e%2e/%2e%2e/start.py")
        resp = conn.getresponse()
        body = resp.read()
        conn.close()
        self.assertEqual(resp.status, 403)
        self.assertNotIn(b"Stable launcher", body)

    def test_logs_endpoint(self) -> None:
        status, data, _ = self._request("GET", "/api/tools/dummy/logs?tail=10")
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], "dummy")


class McpTests(unittest.TestCase):
    def test_initialize_and_tools_list(self) -> None:
        resp = mcp_server.handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(resp["id"], 1)
        self.assertIn("protocolVersion", resp["result"])
        self.assertEqual(resp["result"]["serverInfo"]["name"], "fiw2-workbench")
        resp = mcp_server.handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = {t["name"] for t in resp["result"]["tools"]}
        self.assertTrue({"workbench_state", "list_tools", "start_tool", "stop_tool", "list_scenarios",
                         "list_providers", "inbox_add", "inbox_list", "update_check"}.issubset(names))
        # notifications get no response
        self.assertIsNone(mcp_server.handle_message({"jsonrpc": "2.0", "method": "notifications/initialized"}))
        # unknown method -> JSON-RPC error
        resp = mcp_server.handle_message({"jsonrpc": "2.0", "id": 3, "method": "nope"})
        self.assertIn("error", resp)


class BuildReleaseTests(unittest.TestCase):
    def test_build_release_script(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "build_release.py"), "--out", td],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            zips = list(Path(td).glob("fiw2-v*.zip"))
            self.assertEqual(len(zips), 1)
            sums = Path(td) / "SHA256SUMS.txt"
            self.assertTrue(sums.is_file())
            digest = hashlib.sha256(zips[0].read_bytes()).hexdigest()
            self.assertIn(digest, sums.read_text(encoding="utf-8"))
            with zipfile.ZipFile(zips[0]) as zf:
                names = set(zf.namelist())
            self.assertIn("app/main.py", names)
            self.assertIn("VERSION", names)
            self.assertIn("app/web/index.html", names)
            self.assertFalse(any("__pycache__" in n for n in names))


if __name__ == "__main__":
    unittest.main()
