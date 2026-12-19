"""Tests for decision workflows (native, rules-based) and their HTTP API."""
from __future__ import annotations

import json
import socket
import threading
import urllib.error
import urllib.request
import unittest

from app import workflows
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


class WorkflowDefinitionTests(unittest.TestCase):
    def test_registry_has_three_workflows(self) -> None:
        items = workflows.list_workflows()
        self.assertEqual([w["id"] for w in items], ["bond_decision", "quote_settlement", "portfolio_review"])
        for item in items:
            for key in ("name", "tagline", "desc", "group", "outputsPreview", "ports", "research"):
                self.assertTrue(item.get(key), f"{item['id']} missing {key}")

    def test_each_spec_is_runnable(self) -> None:
        for wid in ("bond_decision", "quote_settlement", "portfolio_review"):
            spec = workflows.get_workflow(wid)
            self.assertTrue(spec["sections"])
            self.assertTrue(spec["defaults"])
            self.assertTrue(spec["sample"])
            self.assertTrue(spec["notes"])
            self.assertTrue(spec["research"].get("sources"))
            result = workflows.run_workflow(wid, spec["sample"])
            self.assertTrue(result.get("ok"), f"{wid}: {result.get('error')}")
            self.assertIn("verdict", result)
            self.assertTrue(result["metrics"])
            self.assertTrue(result["steps"])
            self.assertTrue(result["textBlocks"])

    def test_unknown_workflow_raises(self) -> None:
        with self.assertRaises(KeyError):
            workflows.get_workflow("nope")
        with self.assertRaises(KeyError):
            workflows.run_workflow("nope", {})


class BondDecisionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.sample = workflows.get_workflow("bond_decision")["sample"]

    def _run(self, **changes):
        return workflows.run_workflow("bond_decision", {**self.sample, **changes})

    def test_buy_sample_outputs_metrics_checks_and_scenarios(self) -> None:
        result = self._run()
        self.assertTrue(result["ok"])
        self.assertEqual(result["verdict"]["label"], "买入关注")
        labels = [m["label"] for m in result["metrics"]]
        for expected in ("到期收益率", "净价", "全价", "应计利息", "修正久期", "凸性",
                         "DV01（持仓）", "持有期票息", "资金成本", "持有期合计",
                         "盈亏平衡收益率变动", "相对门槛（bp）", "年化持有收益（%）"):
            self.assertIn(expected, labels)
        check_labels = [c["label"] for c in result["checks"]]
        for expected in ("收益率门槛", "持有期票息与资金成本", "基准利差", "修正久期匹配", "利率情景压力测试"):
            self.assertIn(expected, check_labels)
        self.assertEqual(len(result["tables"]), 1)
        rows = result["tables"][0]["rows"]
        self.assertEqual([r["scenario"] for r in rows], ["-50bp", "-25bp", "0bp", "+25bp", "+50bp"])
        self.assertEqual(result["steps"][0]["tool"], "bondcalc")
        self.assertIn("规则结论", result["textBlocks"][0]["text"])

    def test_price_mode_is_consistent_with_yield_mode(self) -> None:
        as_yield = self._run()
        clean = next(m["value"] for m in as_yield["metrics"] if m["label"] == "净价")
        result = self._run(mode="price", clean_price=float(str(clean).replace(",", "")))
        self.assertTrue(result["ok"])
        self.assertEqual(result["verdict"]["label"], "买入关注")
        ytm = next(m["value"] for m in result["metrics"] if m["label"] == "到期收益率")
        self.assertAlmostEqual(float(ytm), 2.30, places=3)

    def test_high_hurdle_changes_buy_and_sell_verdicts(self) -> None:
        buy = self._run(hurdle_yield=3.50)
        self.assertIn("暂缓", buy["verdict"]["label"])
        sell = self._run(hurdle_yield=3.50, side="sell")
        self.assertEqual(sell["verdict"]["label"], "减持 / 卖出复核")
        self.assertEqual(next(c for c in sell["checks"] if c["label"] == "收益率门槛")["status"], "bad")
        self.assertIn("收益率低于门槛", sell["verdict"]["summary"])

    def test_sell_with_attractive_terms_holds(self) -> None:
        result = self._run(side="sell", hurdle_yield=2.20, target_duration=8.5)
        self.assertEqual(result["verdict"]["label"], "继续持有观察")

    def test_optional_checks_skip_cleanly(self) -> None:
        result = self._run(benchmark_yield="", target_duration=0)
        spread = next(c for c in result["checks"] if c["label"] == "基准利差")
        duration = next(c for c in result["checks"] if c["label"] == "修正久期匹配")
        self.assertEqual(spread["status"], "neutral")
        self.assertEqual(duration["status"], "neutral")
        self.assertTrue(result["ok"])

    def test_invalid_inputs_return_error_result(self) -> None:
        for changes in ({"position": 0}, {"coupon": -1}, {"settle": "2040-01-01"}, {"hurdle_yield": ""}):
            result = self._run(**changes)
            self.assertFalse(result["ok"], changes)
            self.assertTrue(result["error"])


class QuoteSettlementTests(unittest.TestCase):
    def setUp(self) -> None:
        self.sample = workflows.get_workflow("quote_settlement")["sample"]

    def test_settlement_amount_and_text(self) -> None:
        result = workflows.run_workflow("quote_settlement", self.sample)
        self.assertTrue(result["ok"])
        self.assertEqual(result["verdict"]["label"], "买入结算要素已生成")
        m = {x["label"]: x["value"] for x in result["metrics"]}
        dirty = float(m["全价"].replace(",", ""))
        expected = self.sample["notional"] * dirty / 100.0
        self.assertAlmostEqual(float(m["结算金额（万元）"].replace(",", "")), expected, places=2)
        text = result["textBlocks"][0]["text"]
        self.assertIn("示例代码", text)
        self.assertIn("结算金额", text)
        self.assertIn("2026-12-22", text)
        self.assertEqual(result["tables"][0]["title"], "未来现金流")

    def test_price_quote_and_sell_side(self) -> None:
        result = workflows.run_workflow("quote_settlement", {**self.sample, "mode": "price", "clean_price": 100.0, "side": "sell"})
        self.assertTrue(result["ok"])
        self.assertEqual(result["verdict"]["label"], "卖出结算要素已生成")
        self.assertIn("卖出", result["textBlocks"][0]["text"])
        self.assertIn("反推到期收益率", next(c["detail"] for c in result["checks"] if c["label"] == "报价口径"))

    def test_invalid_notional(self) -> None:
        result = workflows.run_workflow("quote_settlement", {**self.sample, "notional": 0})
        self.assertFalse(result["ok"])


class PortfolioReviewTests(unittest.TestCase):
    def setUp(self) -> None:
        self.sample = workflows.get_workflow("portfolio_review")["sample"]

    def test_sample_flags_duration_and_concentration(self) -> None:
        result = workflows.run_workflow("portfolio_review", self.sample)
        self.assertTrue(result["ok"])
        self.assertEqual(result["verdict"]["label"], "需要调仓复核")
        checks = {c["label"]: c for c in result["checks"]}
        self.assertEqual(checks["目标久期核对"]["status"], "bad")
        self.assertEqual(checks["单券集中度"]["status"], "bad")
        self.assertEqual(checks["非 AAA / 未评级占比"]["status"], "good")
        table = result["tables"][0]
        self.assertEqual(table["title"], "持仓与个券复核提示")
        self.assertEqual(len(table["rows"]), 5)
        top = table["rows"][0]
        self.assertEqual(top["name"], "24浙江债07")
        self.assertIn("超单券集中度上限", top["tips"])
        self.assertIn("单券集中度超上限", result["textBlocks"][0]["text"])
        self.assertIn("增配长久期", result["textBlocks"][0]["text"])

    def test_relaxed_limits_pass(self) -> None:
        result = workflows.run_workflow("portfolio_review", {
            **self.sample, "target_duration": 4.5, "duration_tolerance": 0.5,
            "max_position_pct": 50, "max_low_rating_pct": 50,
        })
        self.assertTrue(result["ok"])
        self.assertEqual(result["verdict"]["label"], "结构在设定限额内")
        self.assertFalse(any(c["status"] == "bad" for c in result["checks"]))

    def test_low_rating_limit_triggers(self) -> None:
        result = workflows.run_workflow("portfolio_review", {**self.sample, "max_low_rating_pct": 10})
        checks = {c["label"]: c for c in result["checks"]}
        self.assertEqual(checks["非 AAA / 未评级占比"]["status"], "bad")
        self.assertIn("低评级占比超限", " ".join(r["tips"] for r in result["tables"][0]["rows"]))

    def test_invalid_holdings_and_limits(self) -> None:
        self.assertFalse(workflows.run_workflow("portfolio_review", {**self.sample, "holdings": []})["ok"])
        self.assertFalse(workflows.run_workflow("portfolio_review", {**self.sample, "max_position_pct": 120})["ok"])


class WorkflowApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.server = create_server("127.0.0.1", 0, _minimal_config(_free_port()))
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.ctx.manager.stop_all()  # type: ignore[attr-defined]
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)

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

    def test_list_detail_and_run(self) -> None:
        status, data = self._request("GET", "/api/workflows")
        self.assertEqual(status, 200)
        self.assertEqual(len(data["workflows"]), 3)
        status, data = self._request("GET", "/api/workflows/bond_decision")
        self.assertEqual(status, 200)
        sample = data["workflow"]["sample"]
        status, result = self._request("POST", "/api/workflows/bond_decision/run", sample)
        self.assertEqual(status, 200)
        self.assertTrue(result["ok"])
        self.assertEqual(result["verdict"]["label"], "买入关注")

    def test_unknown_and_invalid(self) -> None:
        status, _ = self._request("GET", "/api/workflows/nope")
        self.assertEqual(status, 404)
        status, _ = self._request("POST", "/api/workflows/nope/run", {})
        self.assertEqual(status, 404)
        status, result = self._request("POST", "/api/workflows/quote_settlement/run", {"notional": 0})
        self.assertEqual(status, 200)
        self.assertFalse(result["ok"])


if __name__ == "__main__":
    unittest.main()
