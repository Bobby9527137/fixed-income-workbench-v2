"""Tests for fully automatic update apply + local-service restart (no computer reboot)."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from unittest import mock

from app import config, paths, updater


def _cfg(**update) -> dict:
    base = {
        "schema": 2,
        "workbench": {"name": "测试工作台", "title": "测试工作台", "port": 0},
        "update": {"enabled": True, "repo": "test/test", "checkIntervalMinutes": 30,
                   "autoStage": True, "autoApply": True, **update},
        "envs": {"stdlib": {"probe": [], "legacy": []}},
        "tools": [{
            "id": "dummy", "name": "Dummy", "en": "Dummy", "desc": "测试工具",
            "group": "测试", "priority": "low", "root": ".", "kind": "python-entry",
            "entry": "dummy.py", "args": ["--port", "{port}"], "environment": "stdlib",
            "port": 1, "healthPath": "/health",
        }],
    }
    return base


class AutoUpdateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self._old_home = os.environ.get("FIW2_HOME")
        self._old_no_restart = os.environ.get("FIW2_NO_AUTO_RESTART")
        os.environ["FIW2_HOME"] = self.tmp.name
        os.environ.pop("FIW2_NO_AUTO_RESTART", None)
        paths.ensure_dirs()

    def tearDown(self) -> None:
        if self._old_home is None:
            os.environ.pop("FIW2_HOME", None)
        else:
            os.environ["FIW2_HOME"] = self._old_home
        if self._old_no_restart is None:
            os.environ.pop("FIW2_NO_AUTO_RESTART", None)
        else:
            os.environ["FIW2_NO_AUTO_RESTART"] = self._old_no_restart
        self.tmp.cleanup()

    def test_default_settings_enable_auto_apply(self) -> None:
        settings = config.default_settings(_cfg())
        self.assertTrue(settings["update"]["autoApply"])

    def test_check_update_stages_and_schedules_auto_restart(self) -> None:
        release = {
            "tag_name": "v99.0.0", "name": "v99", "body": "notes", "published_at": "2026-12-20T00:00:00Z",
            "html_url": "https://example.test/release",
            "assets": [{"name": "fiw2-v99.0.0.zip", "browser_download_url": "https://example.test/fiw2-v99.0.0.zip",
                        "digest": "sha256:" + "a" * 64, "size": 123}],
        }

        def fake_stage(version, url, sha, name):
            updater._write_json(updater._pending_file(), {"version": version, "stagedAt": updater._now()})
            return {"staged": True, "version": version}

        with mock.patch.object(updater, "_http_get_bytes", return_value=json.dumps(release).encode()), \
                mock.patch.object(updater, "stage_update", side_effect=fake_stage), \
                mock.patch.object(updater, "_schedule_auto_restart", return_value=True) as sched:
            state = updater.check_update(force=True, config=_cfg())
        self.assertEqual(state["latest"], "99.0.0")
        self.assertTrue(state["staged"])
        self.assertTrue(state["restarting"])
        self.assertTrue(state["autoApply"])
        self.assertEqual(state["stagedVersion"], "99.0.0")
        sched.assert_called_once()

    def test_auto_apply_off_keeps_staged_without_restart(self) -> None:
        release = {
            "tag_name": "v99.0.0", "name": "v99", "body": "", "published_at": "",
            "html_url": "", "assets": [{"name": "fiw2-v99.0.0.zip", "browser_download_url": "https://example.test/a.zip",
                                        "digest": "sha256:" + "b" * 64, "size": 1}],
        }

        def fake_stage(version, url, sha, name):
            updater._write_json(updater._pending_file(), {"version": version, "stagedAt": updater._now()})
            return {"staged": True, "version": version}

        with mock.patch.object(updater, "_http_get_bytes", return_value=json.dumps(release).encode()), \
                mock.patch.object(updater, "stage_update", side_effect=fake_stage), \
                mock.patch.object(updater, "_schedule_auto_restart", return_value=True) as sched:
            state = updater.check_update(force=True, config=_cfg(autoApply=False))
        self.assertTrue(state["staged"])
        self.assertFalse(state.get("restarting", False))
        self.assertFalse(state["autoApply"])
        sched.assert_not_called()

    def test_auto_restart_can_be_disabled_by_env(self) -> None:
        os.environ["FIW2_NO_AUTO_RESTART"] = "1"
        self.assertFalse(updater._schedule_auto_restart())
        log = paths.updates_dir() / "auto_restart.log"
        self.assertFalse(log.exists())

    def test_apply_pending_clears_restarting_flag(self) -> None:
        root = paths.home() / "fake-root"
        (root / "app").mkdir(parents=True)
        (root / "app" / "main.py").write_text("# old\n", encoding="utf-8")
        (root / "VERSION").write_text("0.0.1\n", encoding="utf-8")
        staged = paths.updates_dir() / "staged" / "99.0.0"
        (staged / "app").mkdir(parents=True)
        (staged / "app" / "main.py").write_text("# new\n", encoding="utf-8")
        (staged / "VERSION").write_text("99.0.0\n", encoding="utf-8")
        updater._write_json(updater._pending_file(), {"version": "99.0.0"})
        updater._write_json(updater._state_file(), {"staged": True, "stagedVersion": "99.0.0", "restarting": True})
        info = updater.apply_pending_update(root)
        self.assertEqual(info["applied"], "99.0.0")
        state = updater.get_state()
        self.assertFalse(state.get("restarting", False))
        self.assertEqual(state["applied"], "99.0.0")


if __name__ == "__main__":
    unittest.main()
