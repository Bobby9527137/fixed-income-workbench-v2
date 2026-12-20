"""Tests for v0.5.4: update mirror/digest, manual apply restart, built-in remote assistance."""
from __future__ import annotations

import http.client
import json
import os
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from app import config, paths, remote_assist, updater


class _Upstream(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # noqa: A003
        return

    def _reply(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length).decode("utf-8") if length else ""
        data = json.dumps({"ok": True, "host": self.headers.get("Host"), "origin": self.headers.get("Origin"), "body": body}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):  # noqa: N802
        self._reply()

    def do_POST(self):  # noqa: N802
        self._reply()


class UpdateV054Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_home = os.environ.get("FIW2_HOME")
        os.environ["FIW2_HOME"] = self.tmp.name
        paths.ensure_dirs()

    def tearDown(self):
        if self.old_home is None:
            os.environ.pop("FIW2_HOME", None)
        else:
            os.environ["FIW2_HOME"] = self.old_home
        self.tmp.cleanup()

    def test_mirror_url_forms(self):
        self.assertEqual(updater._mirror_download_url("https://m.example/fiw2/", "fiw2-v0.5.4.zip"),
                         "https://m.example/fiw2/fiw2-v0.5.4.zip")
        self.assertEqual(updater._mirror_download_url("https://m.example/{asset}", "fiw2-v0.5.4.zip"),
                         "https://m.example/fiw2-v0.5.4.zip")
        self.assertEqual(updater._mirror_download_url("https://proxy.example/https://github.com/o/r/releases/download/v{version}/{asset}", "fiw2-v0.5.4.zip", "0.5.4"),
                         "https://proxy.example/https://github.com/o/r/releases/download/v0.5.4/fiw2-v0.5.4.zip")
        self.assertEqual(updater._mirror_download_url("https://m.example/fiw2-v0.5.4.zip", "x.zip"),
                         "https://m.example/fiw2-v0.5.4.zip")
        with self.assertRaises(ValueError):
            updater._mirror_download_url("ftp://bad/x", "x.zip")

    def test_asset_digest_avoids_extra_checksum_request(self):
        digest = "a" * 64
        with mock.patch.object(updater, "_http_get_bytes", side_effect=AssertionError("must not fetch SHA256SUMS when digest exists")):
            got = updater._resolve_expected_sha256(
                {"name": "fiw2-v0.5.4.zip", "digest": "sha256:" + digest},
                [{"name": "SHA256SUMS.txt", "browser_download_url": "https://example.test/SHA256SUMS.txt"}],
            )
        self.assertEqual(got, digest)

    def test_apply_staged_and_restart_marks_restarting(self):
        updater._write_json(updater._pending_file(), {"version": "99.0.0"})
        updater._write_json(updater._state_file(), {"staged": True, "stagedVersion": "99.0.0"})
        with mock.patch.object(updater, "_schedule_auto_restart", return_value=True) as sched:
            state = updater.apply_staged_and_restart()
        self.assertTrue(state["restarting"])
        self.assertTrue(state["staged"])
        sched.assert_called_once()

    def test_apply_pending_accepts_string_root_and_recomputes_has_update(self):
        root = paths.home() / "fake-root"
        (root / "app").mkdir(parents=True)
        (root / "app" / "main.py").write_text("# old\n", encoding="utf-8")
        (root / "VERSION").write_text("0.0.1\n", encoding="utf-8")
        staged = paths.updates_dir() / "staged" / "0.0.2"
        (staged / "app").mkdir(parents=True)
        (staged / "app" / "main.py").write_text("# new\n", encoding="utf-8")
        (staged / "VERSION").write_text("0.0.2\n", encoding="utf-8")
        updater._write_json(updater._pending_file(), {"version": "0.0.2"})
        updater._write_json(updater._state_file(), {"latest": "0.0.2", "hasUpdate": True, "restarting": True})
        info = updater.apply_pending_update(str(root))
        self.assertEqual(info["applied"], "0.0.2")
        state = updater.get_state()
        self.assertFalse(state["hasUpdate"])
        self.assertFalse(state["staged"])
        self.assertFalse(state.get("restarting", False))

    def test_default_settings_include_mirror(self):
        self.assertEqual(config.default_settings({"update": {}})["update"]["mirror"], "")
        self.assertTrue(config.default_settings({"update": {}})["update"]["autoApply"])


class RemoteAssistTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_home = os.environ.get("FIW2_HOME")
        self.old_env = os.environ.get("FIW2_REMOTE_MASTER")
        self.old_port = os.environ.get("FIW2_REMOTE_PORT")
        os.environ["FIW2_HOME"] = self.tmp.name
        os.environ.pop("FIW2_REMOTE_MASTER", None)
        paths.ensure_dirs()
        self.upstream = ThreadingHTTPServer(("127.0.0.1", 0), _Upstream)
        self.upstream_thread = threading.Thread(target=self.upstream.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.upstream_thread.start()

    def tearDown(self):
        try:
            self.upstream.shutdown()
            self.upstream.server_close()
        finally:
            for key, old in (("FIW2_HOME", self.old_home), ("FIW2_REMOTE_MASTER", self.old_env), ("FIW2_REMOTE_PORT", self.old_port)):
                if old is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = old
            self.tmp.cleanup()

    def test_session_pairing_proxy_cookie_and_origin_rewrite(self):
        manager = remote_assist.RemoteAssistManager(self.upstream.server_address[1])
        try:
            st = manager.start(0)
            self.assertTrue(st["running"], st)
            self.assertTrue(st["code"])
            port = st["port"]
            code = st["code"]
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("GET", "/")
            r = conn.getresponse(); r.read()
            self.assertEqual(r.status, 200)
            conn.request("GET", "/?code=WRONGCODE")
            r = conn.getresponse(); r.read()
            self.assertEqual(r.status, 403)
            conn.request("GET", "/?code=" + code)
            r = conn.getresponse(); r.read()
            self.assertEqual(r.status, 302)
            self.assertEqual(r.getheader("Location"), "/")
            cookie = (r.getheader("Set-Cookie") or "").split(";", 1)[0]
            self.assertTrue(cookie.startswith("fiw2_remote_code="))
            conn.request("GET", "/", headers={"Cookie": cookie})
            r = conn.getresponse(); data = json.loads(r.read().decode("utf-8"))
            self.assertEqual(r.status, 200)
            self.assertEqual(data["host"], f"127.0.0.1:{self.upstream.server_address[1]}")
            # POST Origin must be rewritten to loopback so the workbench write guard accepts it.
            body = json.dumps({"x": 1})
            conn.request("POST", "/api/demo", body=body, headers={
                "Cookie": cookie, "Origin": f"http://192.168.1.9:{port}", "Content-Type": "application/json",
            })
            r = conn.getresponse(); data = json.loads(r.read().decode("utf-8"))
            self.assertEqual(r.status, 200)
            self.assertEqual(data["origin"], f"http://127.0.0.1:{self.upstream.server_address[1]}")
            self.assertEqual(data["body"], body)
            conn.close()
            manager.stop()
            self.assertFalse(manager.status()["running"])
        finally:
            manager.stop()

    def test_heartbeat_expiry(self):
        manager = remote_assist.RemoteAssistManager(self.upstream.server_address[1])
        try:
            st = manager.start(0)
            self.assertTrue(st["running"])
            manager._last_heartbeat = time.time() - remote_assist.HEARTBEAT_TTL - 1  # noqa: SLF001
            self.assertFalse(manager._ensure_alive())  # noqa: SLF001
            self.assertFalse(manager.status()["running"])
        finally:
            manager.stop()

    def test_master_role_requires_local_enable(self):
        self.assertFalse(remote_assist.master_enabled())
        (paths.home() / "remote.json").write_text('{"master": true}', encoding="utf-8")
        self.assertTrue(remote_assist.master_enabled())
        os.environ["FIW2_REMOTE_MASTER"] = "0"
        self.assertFalse(remote_assist.master_enabled())


if __name__ == "__main__":
    unittest.main()
