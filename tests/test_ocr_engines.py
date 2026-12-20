"""Tests for selectable OCR engines (Apple Vision / RapidOCR) and OCR settings."""
from __future__ import annotations

import json
import os
import socket
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

from app import config
from app import workflows  # noqa: F401 - ensures package import parity
from app.native import bidbook, ocr
from app.server import create_server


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
            "group": "测试", "priority": "low", "root": ".", "kind": "python-entry",
            "entry": "dummy.py", "args": ["--port", "{port}"], "environment": "stdlib",
            "port": port, "healthPath": "/health",
        }],
    }


class OcrEngineRegistryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self._old_home = os.environ.get("FIW2_HOME")
        self._old_engine = os.environ.get("FIW2_OCR_ENGINE")
        os.environ["FIW2_HOME"] = self.tmp.name
        os.environ.pop("FIW2_OCR_ENGINE", None)
        ocr.reset_cache()

    def tearDown(self) -> None:
        self.tmp.cleanup()
        if self._old_home is None:
            os.environ.pop("FIW2_HOME", None)
        else:
            os.environ["FIW2_HOME"] = self._old_home
        if self._old_engine is None:
            os.environ.pop("FIW2_OCR_ENGINE", None)
        else:
            os.environ["FIW2_OCR_ENGINE"] = self._old_engine
        ocr.reset_cache()

    def test_default_settings_has_ocr_engine_auto(self) -> None:
        st = config.default_settings(_minimal_config(1))
        self.assertEqual(st["ocr"], {"engine": "auto"})

    def test_registry_lists_both_engines_and_options(self) -> None:
        st = ocr.status()
        self.assertIn("engines", st)
        self.assertIn("options", st)
        ids = [e["id"] for e in st["engines"]]
        self.assertEqual(ids, ["vision", "rapidocr"])
        self.assertEqual(st["configured"], "auto")
        self.assertEqual({o["value"] for o in st["options"]}, {"auto", "vision", "rapidocr"})
        for e in st["engines"]:
            self.assertIn("name", e)
            self.assertIn("available", e)
            self.assertIn("description", e)

    def test_explicit_engine_selection_and_env_override(self) -> None:
        config.save_settings({"ocr": {"engine": "rapidocr"}})
        ocr.reset_cache()
        self.assertEqual(ocr.configured_engine(), "rapidocr")
        self.assertEqual(ocr.status()["configured"], "rapidocr")
        with mock.patch.dict(os.environ, {"FIW2_OCR_ENGINE": "vision"}, clear=False):
            self.assertEqual(ocr.configured_engine(), "vision")
            self.assertEqual(ocr.status()["configured"], "vision")
        with mock.patch.dict(os.environ, {"FIW2_OCR_ENGINE": "bogus"}, clear=False):
            self.assertEqual(ocr.configured_engine(), "rapidocr")

    def test_vision_on_non_macos_reports_clear_error(self) -> None:
        import sys

        st = ocr.status("vision")
        if sys.platform != "darwin":
            self.assertFalse(st["available"])
            self.assertIn("macOS", st["error"])
        self.assertEqual(st["configured"], "vision")

    def test_unknown_engine_rejected(self) -> None:
        with self.assertRaises(ValueError):
            ocr.status("bogus")
        with self.assertRaises(ValueError):
            ocr.run_image("", engine="bogus")

    def test_engine_label(self) -> None:
        self.assertEqual(ocr.engine_label("vision"), "Apple Vision")
        self.assertEqual(ocr.engine_label("rapidocr"), "RapidOCR")
        self.assertEqual(ocr.engine_label(None), "未就绪")

    def test_vision_helper_source_is_packaged(self) -> None:
        self.assertTrue(ocr.VISION_HELPER.is_file())
        text = ocr.VISION_HELPER.read_text(encoding="utf-8")
        self.assertIn("VNRecognizeTextRequest", text)
        self.assertIn("CoreImage", text)

    def test_table_reconstruction_accepts_vision_style_boxes_without_grid(self) -> None:
        # Boxes normalised by the Apple Vision helper (pixel coords, top-left origin) and no grid.
        headers = ["债券名称", "边际利率", "全场倍数", "边际倍数"]
        values = [["26TESTMTN001", "2.35%", "1.77", "2.00"], ["26TESTMTN002", "2.38%", "1.55", "3.10"]]
        boxes = []
        for row_i, row in enumerate([headers] + values):
            for col_i, text in enumerate(row):
                x0 = 50 + col_i * 240
                y0 = 80 + row_i * 90
                boxes.append({"text": text, "x0": x0, "y0": y0, "x1": x0 + 150, "y1": y0 + 30, "score": 0.9})
        rows, warnings = bidbook.table_rows_from_ocr(boxes, None, 1200, 360)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["name"], "26TESTMTN001")
        self.assertAlmostEqual(rows[0]["margin_rate"], 2.35)
        self.assertAlmostEqual(rows[0]["full_ratio"], 1.77)
        self.assertAlmostEqual(rows[0]["edge_ratio"], 2.0)
        self.assertEqual(rows[1]["name"], "26TESTMTN002")
        self.assertTrue(any("按文字坐标重建" in w for w in warnings))


class OcrSettingsApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self._old_home = os.environ.get("FIW2_HOME")
        self._old_engine = os.environ.get("FIW2_OCR_ENGINE")
        os.environ["FIW2_HOME"] = self.tmp.name
        os.environ.pop("FIW2_OCR_ENGINE", None)
        ocr.reset_cache()
        self.server = create_server("127.0.0.1", 0, _minimal_config(_free_port()))
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.ctx.manager.stop_all()  # type: ignore[attr-defined]
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)
        self.tmp.cleanup()
        if self._old_home is None:
            os.environ.pop("FIW2_HOME", None)
        else:
            os.environ["FIW2_HOME"] = self._old_home
        if self._old_engine is None:
            os.environ.pop("FIW2_OCR_ENGINE", None)
        else:
            os.environ["FIW2_OCR_ENGINE"] = self._old_engine
        ocr.reset_cache()

    def _request(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Accept": "application/json"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_settings_exposes_engines_and_persists_choice(self) -> None:
        status, data = self._request("GET", "/api/settings")
        self.assertEqual(status, 200)
        info = data["native"]["ocr"]
        self.assertEqual(info["configured"], "auto")
        self.assertEqual([e["id"] for e in info["engines"]], ["vision", "rapidocr"])
        self.assertTrue(info["options"])

        status, saved = self._request("POST", "/api/settings", {"ocr": {"engine": "rapidocr"}})
        self.assertEqual(status, 200)
        self.assertTrue(saved["ok"])
        self.assertEqual(saved["settings"]["ocr"]["engine"], "rapidocr")
        self.assertEqual(saved["ocr"]["configured"], "rapidocr")

        status, data = self._request("GET", "/api/settings")
        self.assertEqual(data["settings"]["ocr"]["engine"], "rapidocr")
        self.assertEqual(data["native"]["ocr"]["configured"], "rapidocr")

    def test_invalid_engine_rejected_and_tool_spec_has_ocr_info(self) -> None:
        status, _ = self._request("POST", "/api/settings", {"ocr": {"engine": "bogus"}})
        self.assertEqual(status, 400)
        status, data = self._request("GET", "/api/native/tool/quoteline")
        self.assertEqual(status, 200)
        ocr_info = data["ocr"]
        self.assertEqual([e["id"] for e in ocr_info["engines"]], ["vision", "rapidocr"])
        self.assertIn("configured", ocr_info)


if __name__ == "__main__":
    unittest.main()
