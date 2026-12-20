"""Tests for v0.5.5: GitCode fallback update source and checksum handling."""
from __future__ import annotations

import hashlib
import io
import json
import os
import tempfile
import unittest
import urllib.error
import zipfile
from pathlib import Path
from unittest import mock

from app import config, paths, updater


def _cfg(**update) -> dict:
    return {
        "schema": 2,
        "workbench": {"name": "t", "title": "t", "port": 0},
        "update": {"enabled": True, "repo": "test/test", "gitcodeRepo": "mirror/test",
                   "checkIntervalMinutes": 30, "autoStage": True, "autoApply": False, **update},
        "envs": {"stdlib": {"probe": [], "legacy": []}},
        "tools": [{"id": "dummy", "name": "D", "root": ".", "kind": "python-entry", "entry": "d.py",
                   "environment": "stdlib", "port": 1, "healthPath": "/"}],
    }


def _x64(ch: str) -> str:
    return (ch * 64)


class GitCodeFallbackTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self._old_home = os.environ.get("FIW2_HOME")
        os.environ["FIW2_HOME"] = self.tmp.name
        paths.ensure_dirs()
        updater._write_json(updater._state_file(), {})
        updater._pending_file().unlink(missing_ok=True)
        for name in ("staged", "downloads", "backups"):
            import shutil
            shutil.rmtree(paths.updates_dir() / name, ignore_errors=True)

    def tearDown(self) -> None:
        if self._old_home is None:
            os.environ.pop("FIW2_HOME", None)
        else:
            os.environ["FIW2_HOME"] = self._old_home
        self.tmp.cleanup()

    def _gitcode_release(self, version="0.5.5", sha="b", with_marker=True):
        body = f"notes\nSHA256SUMS: {_x64(sha)}  fiw2-v{version}.zip\n" if with_marker else "notes without checksum"
        return {
            "tag_name": f"v{version}", "name": f"v{version}", "body": body,
            "created_at": "2026-12-21T00:00:00Z",
            "assets": [{"name": f"v{version}.zip", "type": "source",
                        "browser_download_url": f"https://raw.gitcode.com/mirror/test/archive/refs/heads/v{version}.zip"}],
        }

    def test_default_settings_include_gitcode_repo(self):
        self.assertEqual(config.default_settings(_cfg(gitcodeRepo=""))["update"]["gitcodeRepo"], "")
        self.assertEqual(config.default_settings({})["update"]["gitcodeRepo"], "Keen-neeK/fixed-income-workbench-v2")

    def test_gitcode_sha_marker_parser(self):
        text = "release notes\nSHA256SUMS: " + _x64("a") + "  fiw2-v0.5.5.zip\n"
        self.assertEqual(updater._gitcode_expected_sha256(text, "0.5.5"), _x64("a"))
        self.assertIsNone(updater._gitcode_expected_sha256("no checksum here", "0.5.5"))

    def test_gitcode_release_info_reads_marker_and_archive_url(self):
        release = self._gitcode_release(version="0.5.5", sha="c")
        with mock.patch.object(updater, "_http_get_bytes", return_value=json.dumps(release).encode()) as get:
            info = updater._gitcode_release_info("mirror/test", "0.5.5")
        self.assertEqual(info["version"], "0.5.5")
        self.assertEqual(info["sha256"], _x64("c"))
        self.assertTrue(info["assetUrl"].startswith("https://raw.gitcode.com/"))
        called_url = get.call_args[0][0]
        self.assertIn("api.gitcode.com", called_url)
        self.assertIn("/releases/tags/v0.5.5", called_url)
        self.assertEqual(get.call_args.kwargs.get("headers", {}).get("Accept"), "application/json")

    def test_gitcode_release_without_marker_is_rejected(self):
        release = self._gitcode_release(version="0.5.5", with_marker=False)
        with mock.patch.object(updater, "_http_get_bytes", return_value=json.dumps(release).encode()):
            with self.assertRaises(RuntimeError):
                updater._gitcode_release_info("mirror/test", "0.5.5")

    def test_check_update_falls_back_to_gitcode_when_github_api_fails(self):
        release = self._gitcode_release(version="0.5.5", sha="d")

        def fake_get(url, *args, **kwargs):
            if "api.github.com" in url:
                raise urllib.error.URLError("github blocked")
            if "api.gitcode.com" in url:
                return json.dumps(release).encode()
            raise AssertionError("unexpected URL " + url)

        def fake_stage(version, url, sha, name):
            updater._write_json(updater._pending_file(), {"version": version, "stagedAt": updater._now()})
            return {"staged": True, "version": version, "source": "gitcode"}

        with mock.patch.object(updater, "_http_get_bytes", side_effect=fake_get), \
                mock.patch.object(updater, "stage_update", side_effect=fake_stage), \
                mock.patch.object(updater.paths, "read_version", return_value="0.5.4"), \
                mock.patch.object(updater, "_schedule_auto_restart", return_value=True) as sched:
            state = updater.check_update(force=True, config=_cfg())
        self.assertEqual(state["source"], "gitcode")
        self.assertEqual(state["latest"], "0.5.5")
        self.assertTrue(state["hasUpdate"])
        self.assertTrue(state["staged"])
        self.assertEqual(state["stagedVersion"], "0.5.5")
        self.assertEqual(state["sha256"], _x64("d"))
        self.assertIn("GitHub", state.get("fallbackReason", ""))
        sched.assert_not_called()

    def test_gitcode_fallback_metadata_without_marker_reports_error(self):
        bad = self._gitcode_release(version="0.5.5", with_marker=False)

        def fake_get(url, *args, **kwargs):
            if "api.github.com" in url:
                raise RuntimeError("github blocked")
            return json.dumps(bad).encode()

        with mock.patch.object(updater, "_http_get_bytes", side_effect=fake_get), \
                mock.patch.object(updater.paths, "read_version", return_value="0.5.4"):
            state = updater.check_update(force=True, config=_cfg())
        self.assertFalse(state["hasUpdate"])
        self.assertIn("GitHub", state["error"])
        self.assertIn("GitCode", state["error"])
        self.assertIn("SHA-256", state["error"])

    def test_stage_update_falls_back_to_gitcode_asset_and_extracts(self):
        version = "0.5.5"
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("app/main.py", "# new\n")
            zf.writestr("VERSION", version + "\n")
        zip_bytes = buf.getvalue()
        gc_sha = hashlib.sha256(zip_bytes).hexdigest()

        def fake_download(url, dest, expected, source):
            if source == "github":
                raise RuntimeError("github asset blocked")
            self.assertEqual(source, "gitcode")
            self.assertEqual(expected, gc_sha)
            Path(dest).write_bytes(zip_bytes)
            return gc_sha

        gc_info = {"version": version, "assetUrl": "https://raw.gitcode.com/mirror/test/archive/refs/heads/v0.5.5.zip",
                   "sha256": gc_sha}
        with mock.patch.object(updater, "_update_settings", return_value={"mirror": "", "gitcodeRepo": "mirror/test"}), \
                mock.patch.object(updater, "_gitcode_release_info", return_value=gc_info), \
                mock.patch.object(updater, "_download_verify", side_effect=fake_download):
            result = updater.stage_update(version, "https://github.com/test/test/releases/download/v0.5.5/fiw2-v0.5.5.zip",
                                          "a" * 64, "fiw2-v0.5.5.zip")
        self.assertEqual(result["source"], "gitcode")
        self.assertTrue(result["staged"])
        pending = updater._read_json(updater._pending_file())
        self.assertEqual(pending["source"], "gitcode")
        self.assertTrue((paths.updates_dir() / "staged" / version / "app" / "main.py").is_file())

    def test_github_token_is_not_sent_to_mirror_or_gitcode(self):
        old = os.environ.get("FIW2_GITHUB_TOKEN")
        os.environ["FIW2_GITHUB_TOKEN"] = "gh-secret"
        try:
            self.assertEqual(updater._download_headers("github").get("Authorization"), "Bearer gh-secret")
            self.assertNotIn("Authorization", updater._download_headers("mirror"))
            self.assertNotIn("Authorization", updater._download_headers("gitcode"))
        finally:
            if old is None:
                os.environ.pop("FIW2_GITHUB_TOKEN", None)
            else:
                os.environ["FIW2_GITHUB_TOKEN"] = old


if __name__ == "__main__":
    unittest.main()
