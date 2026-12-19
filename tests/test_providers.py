"""Tests for read-only provider adapters (fake transports / SDKs; no live network)."""

from __future__ import annotations

import sys
import unittest
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.providers import ProviderError, create_adapter, provider_summary, query_provider  # noqa: E402
from app.providers.adapters import (  # noqa: E402
    AkShareAdapter, ChoiceAdapter, IFindHTTPAdapter, TushareAdapter, WindAdapter,
)
from app.providers.protocols import BondInfo  # noqa: E402


class TushareAdapterTests(unittest.TestCase):
    def _adapter(self, response):
        calls = []

        def transport(url, payload):
            calls.append((url, payload))
            return response
        return TushareAdapter(token="tk-test", transport=transport), calls

    def test_bond_info_maps_fields(self) -> None:
        adapter, calls = self._adapter({
            "code": 0, "msg": "", "data": {
                "fields": ["ts_code", "bond_short_name", "bond_type", "issuer", "issue_date", "delist_date", "coupon_rate", "rating"],
                "items": [["019742.SH", "24特别国债01", "国债", "财政部", "20240614", "20240614", 2.57, "AAA"]],
            },
        })
        res = adapter.query("bond_info", {"code": "019742.SH"})
        self.assertTrue(res.ok)
        self.assertIsInstance(res.data, BondInfo)
        info = res.data
        self.assertEqual(info.code, "019742.SH")
        self.assertEqual(info.name, "24特别国债01")
        self.assertEqual(info.kind, "国债")
        self.assertEqual(info.issuer, "财政部")
        self.assertEqual(info.issue_date, "2024-06-14")
        self.assertEqual(info.coupon, 2.57)
        self.assertEqual(info.rating, "AAA")
        self.assertEqual(info.source, "tushare")
        self.assertEqual(calls[0][1]["api_name"], "bond_basic")
        self.assertEqual(calls[0][1]["token"], "tk-test")
        self.assertEqual(calls[0][1]["params"], {"ts_code": "019742.SH"})

    def test_error_code_raises(self) -> None:
        adapter, _ = self._adapter({"code": 40101, "msg": "invalid token", "data": None})
        with self.assertRaises(ProviderError) as cm:
            adapter.query("bond_info", {"code": "x"})
        self.assertIn("invalid token", str(cm.exception))

    def test_missing_token(self) -> None:
        adapter = TushareAdapter(token="", transport=lambda u, p: {})
        with self.assertRaises(ProviderError) as cm:
            adapter.query("bond_info", {"code": "x"})
        self.assertIn("TUSHARE_TOKEN", str(cm.exception))

    def test_raw_returns_rows(self) -> None:
        adapter, _ = self._adapter({"code": 0, "data": {"fields": ["a", "b"], "items": [[1, "x"], [2, "y"]]}})
        res = adapter.query("raw", {"api_name": "bond_daily", "params": {"ts_code": "019742.SH"}})
        self.assertEqual(res.data, [{"a": 1, "b": "x"}, {"a": 2, "b": "y"}])
        self.assertEqual(res.meta["api"], "bond_daily")

    def test_unknown_action(self) -> None:
        adapter, _ = self._adapter({})
        with self.assertRaises(ProviderError):
            adapter.query("history", {})


class IFindAdapterTests(unittest.TestCase):
    def _make(self, *, quote_code=0, token="tok"):
        calls = []

        def transport(url, payload, headers=None):
            calls.append((url, payload, headers or {}))
            if url.endswith("/api/v1/get_access_token"):
                return {"code": token_code, "data": {"access_token": token}, "errmsg": ""}
            if url.endswith("/api/v1/real_time_quotation"):
                if quote_code != 0:
                    return {"errorcode": quote_code, "errmsg": "param error"}
                return {"errorcode": 0, "tables": [{"thscode": payload.get("codes"), "indicators": payload.get("indicators")}]}
            return {"errorcode": 0, "data": {"fn": url.rsplit("/", 1)[-1], "body": payload}}

        token_code = 0

        class Ctx:
            adapter = None
        Ctx.adapter = IFindHTTPAdapter(refresh_token="rt-test", transport=transport, base="https://ifind.test")
        return Ctx.adapter, calls

    def test_snapshot_gets_token_and_calls_quote(self) -> None:
        adapter, calls = self._make()
        res = adapter.query("snapshot", {"codes": ["019742.SH", "102683905.IB"], "indicators": "latest,volume"})
        self.assertTrue(res.ok)
        self.assertEqual(calls[0][0], "https://ifind.test/api/v1/get_access_token")
        self.assertEqual(calls[0][1], {"refresh_token": "rt-test"})
        self.assertEqual(calls[1][0], "https://ifind.test/api/v1/real_time_quotation")
        self.assertEqual(calls[1][2].get("access_token"), "tok")
        self.assertEqual(calls[1][1], {"codes": "019742.SH,102683905.IB", "indicators": "latest,volume"})
        self.assertTrue(res.data and res.data[0]["thscode"] == "019742.SH,102683905.IB")

    def test_raw_function(self) -> None:
        adapter, calls = self._make()
        res = adapter.query("raw", {"function": "edb", "body": {"codes": "EMM00000001", "indicators": "close"}})
        self.assertTrue(res.ok)
        self.assertEqual(calls[-1][0], "https://ifind.test/api/v1/edb")
        self.assertEqual(calls[-1][1]["codes"], "EMM00000001")
        self.assertTrue(res.data and res.data["fn"] == "edb")

    def test_upstream_error_code(self) -> None:
        adapter, calls = self._make()
        adapter._token = "tok"
        res = adapter.query("raw", {"function": "edb", "body": {}})
        self.assertTrue(res.ok)
        adapter2 = IFindHTTPAdapter(refresh_token="rt", transport=lambda u, p, h=None: {"errorcode": -4210, "errmsg": "输入参数错误"}, base="https://x")
        with self.assertRaises(ProviderError) as cm:
            adapter2.query("raw", {"function": "history_data", "body": {}})
        self.assertIn("-4210", str(cm.exception))
        self.assertIn("输入参数错误", str(cm.exception))

    def test_missing_refresh_token(self) -> None:
        adapter = IFindHTTPAdapter(refresh_token="", transport=lambda u, p, h=None: {})
        with self.assertRaises(ProviderError) as cm:
            adapter.query("snapshot", {"codes": "019742.SH"})
        self.assertIn("ifind_api_refresh_token", str(cm.exception))

    def test_unknown_action(self) -> None:
        adapter, _ = self._make()
        with self.assertRaises(ProviderError):
            adapter.query("bond_info", {"code": "x"})


class WindAdapterTests(unittest.TestCase):
    class FakeW:
        def __init__(self):
            self.calls = []

        def wss(self, code, fields):
            self.calls.append(("wss", code, fields))
            if "close" in fields:
                data = [["债A", "债B"], [101.5, 99.8], [2.3, 2.5]]
            else:
                data = [["26测试债"], ["发行人"], [date(2026, 1, 2)], [date(2031, 1, 2)], [2.5], ["AAA"], ["中期票据"]]
            return type("R", (), {"ErrorCode": 0, "Data": data})()

        def wsd(self, code, field, start, end, opt):
            self.calls.append(("wsd", code, field, start, end))
            return type("R", (), {"ErrorCode": 0, "Times": [datetime(2026, 1, 2), datetime(2026, 1, 3)], "Data": [[100.1, 100.2]]})()

    def test_bond_info(self) -> None:
        w = self.FakeW()
        res = WindAdapter(sdk=w).query("bond_info", {"code": "019742.IB"})
        info = res.data
        self.assertIsInstance(info, BondInfo)
        self.assertEqual(info.name, "26测试债")
        self.assertEqual(info.issuer, "发行人")
        self.assertEqual(info.issue_date, "2026-01-02")
        self.assertEqual(info.maturity_date, "2031-01-02")
        self.assertEqual(info.coupon, 2.5)
        self.assertEqual(info.rating, "AAA")
        self.assertEqual(info.kind, "中期票据")

    def test_snapshot(self) -> None:
        res = WindAdapter(sdk=self.FakeW()).query("snapshot", {"codes": ["A", "B"]})
        self.assertEqual(len(res.data), 2)
        self.assertEqual(res.data[0]["code"], "A")
        self.assertEqual(res.data[0]["price"], 101.5)
        self.assertEqual(res.data[1]["yield_pct"], 2.5)

    def test_history(self) -> None:
        res = WindAdapter(sdk=self.FakeW()).query("history", {"code": "A", "start": "2026-01-01", "end": "2026-01-05"})
        self.assertEqual(res.data[0], {"date": "2026-01-02", "close": 100.1})
        self.assertEqual(len(res.data), 2)

    def test_error_code(self) -> None:
        class Bad:
            def wss(self, code, fields):
                return type("R", (), {"ErrorCode": -40520007, "Data": []})()
        with self.assertRaises(ProviderError) as cm:
            WindAdapter(sdk=Bad()).query("bond_info", {"code": "x"})
        self.assertIn("-40520007", str(cm.exception))


class ChoiceAdapterTests(unittest.TestCase):
    class FakeC:
        def __init__(self, err=0):
            self.calls = []
            self.err = err

        def css(self, codes, indicators, option):
            self.calls.append((codes, indicators))
            code = str(codes).split(",")[0]
            if "SECURITYNAME,CLOSE" in indicators:
                data = {code: [{"SECURITYNAME": "债A", "CLOSE": 101.0, "YTM": 2.2}]}
            else:
                data = {code: [{"SECURITYNAME": "26测试债", "ISSUER": "发行人", "ISSUEDATE": "2026-01-02",
                                "MATURITYDATE": "2031-01-02", "COUPONRATE": 2.5, "LATESTRATING": "AAA", "BONDTYPE": "中期票据"}]}
            return type("R", (), {"ErrorCode": self.err, "ErrorMsg": "bad", "Data": data})()

    def test_bond_info(self) -> None:
        c = self.FakeC()
        res = ChoiceAdapter(sdk=c).query("bond_info", {"code": "019742.IB"})
        info = res.data
        self.assertEqual(info.name, "26测试债")
        self.assertEqual(info.coupon, 2.5)
        self.assertEqual(info.rating, "AAA")
        self.assertEqual(info.issue_date, "2026-01-02")

    def test_snapshot(self) -> None:
        res = ChoiceAdapter(sdk=self.FakeC()).query("snapshot", {"codes": ["A", "B"]})
        self.assertEqual(res.data[0]["CLOSE"], 101.0)

    def test_error(self) -> None:
        with self.assertRaises(ProviderError) as cm:
            ChoiceAdapter(sdk=self.FakeC(err=-1)).query("bond_info", {"code": "x"})
        self.assertIn("-1", str(cm.exception))


class AkShareAdapterTests(unittest.TestCase):
    class DF:
        def __init__(self, rows):
            self.rows = rows

        def to_dict(self, orient):
            assert orient == "records"
            return self.rows

    class FakeAk:
        @staticmethod
        def bond_china_yield(start_date, end_date):
            return AkShareAdapterTests.DF([{"日期": "2024-01-02", "曲线名称": "中债国债收益率曲线", "3月": 2.1, "10年": 2.6}])

        @staticmethod
        def stock_zh_index_daily(symbol):
            return AkShareAdapterTests.DF([{"date": "2026-01-02", "symbol": symbol}])

    def test_yield_curve(self) -> None:
        adapter = AkShareAdapter(sdk=self.FakeAk)
        res = adapter.query("yield_curve", {"start": "20240101", "end": "20240105"})
        self.assertTrue(res.ok)
        self.assertEqual(res.data[0]["曲线名称"], "中债国债收益率曲线")
        self.assertEqual(len(res.data), 1)

    def test_raw(self) -> None:
        res = AkShareAdapter(sdk=self.FakeAk).query("raw", {"function": "stock_zh_index_daily", "params": {"symbol": "sh000001"}})
        self.assertEqual(res.data[0]["symbol"], "sh000001")

    def test_unknown_function(self) -> None:
        with self.assertRaises(ProviderError):
            AkShareAdapter(sdk=self.FakeAk).query("raw", {"function": "nope"})


class RegistryTests(unittest.TestCase):
    def test_create_adapters(self) -> None:
        self.assertIsInstance(create_adapter("tushare"), TushareAdapter)
        self.assertIsInstance(create_adapter("ifind_http"), IFindHTTPAdapter)
        self.assertIsInstance(create_adapter("wind_sdk"), WindAdapter)
        self.assertIsInstance(create_adapter("choice_api"), ChoiceAdapter)
        self.assertIsInstance(create_adapter("akshare"), AkShareAdapter)

    def test_unsupported_provider_returns_failed_result(self) -> None:
        res = query_provider("manual", "bond_info", {"code": "x"})
        self.assertFalse(res.ok)
        self.assertTrue(res.error)

    def test_summary_lists_queryable_adapters(self) -> None:
        summary = provider_summary()
        by_id = {p["id"]: p for p in summary["providers"]}
        self.assertTrue(by_id["tushare"]["queryable"])
        self.assertEqual(set(by_id["tushare"]["actions"]), {"bond_info", "raw"})
        self.assertFalse(by_id["manual"].get("queryable", False))

    def test_query_provider_handles_errors(self) -> None:
        res = query_provider("tushare", "bond_info", {"code": "x"}) if False else query_provider("manual", "x", {})
        self.assertFalse(res.ok)


if __name__ == "__main__":
    unittest.main()
