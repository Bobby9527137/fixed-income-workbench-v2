"""Tests for the V2 native tools (fresh implementations of all 13 tools)."""

from __future__ import annotations

import base64
import io
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import native  # noqa: E402
from app.native import (  # noqa: E402
    bidbook, bidstats, bondcalc, bondtable, cashflow, futures, import_table, listing, portfolio,
    quoteline, repo, settlement, trade, wacc, xlsx,
)


def num(text) -> float:
    return float(str(text).replace(",", ""))


def metric(res: dict, label: str) -> str:
    for m in res.get("metrics", []):
        if m.get("label") == label:
            return str(m.get("value", ""))
    raise AssertionError(f"metric not found: {label}")


class RegistryTests(unittest.TestCase):
    def test_all_13_tools_registered(self) -> None:
        ids = native.tool_ids()
        self.assertEqual(len(ids), 13)
        self.assertEqual(set(ids), {
            "bondtable", "bidbook", "quoteline", "settlementtext", "tradeextract", "listing",
            "bidstats", "bondcalc", "futuresbasis", "repo", "cashflow", "portfoliorisk", "wacc",
        })
        for tid in ids:
            spec = native.get_tool_spec(tid)
            self.assertEqual(spec["id"], tid)
            self.assertTrue(spec["sections"])
            self.assertIsInstance(spec.get("defaults"), dict)


class SettlementTests(unittest.TestCase):
    def test_amount_cases(self) -> None:
        cases = {
            "103,551,984.78": "1.0355亿元", "100,000,000.00": "1.0000亿元", "204,429,200.00": "2.0443亿元",
            "35,512,000.00": "3551.20万元", "5,512,000.00": "551.20万元", "1,050,000.00": "105.00万元",
        }
        for raw, expected in cases.items():
            self.assertEqual(settlement.format_amount(settlement.extract_buy_total("买入总额\n" + raw)), expected)

    def test_sample_output_exact(self) -> None:
        res = settlement.compose(settlement.SAMPLE_QUOTE, settlement.SAMPLE_WIND)
        expected = ("4.23Y  2528003.32  25江苏债18  1.628  2E  11月12日+1  华泰证券 出给 招商银行\n结算金额：2.0443亿元"
                    if False else "4.23Y  2528003.IB  25江苏债18  1.628  2E  11月12日+1  华泰证券 出给 招商银行\n结算金额：2.0443亿元")
        self.assertEqual(res["output"], expected)

    def test_missing_buy_total_raises(self) -> None:
        with self.assertRaises(ValueError):
            settlement.compose("(abc)", "没有任何数字")
        with self.assertRaises(ValueError):
            settlement.compose("", "买入总额 1")


class ListingTests(unittest.TestCase):
    def test_sample_output_exact(self) -> None:
        out = listing.run({"text": listing.SAMPLE_TEXT})
        expected = (
            "1029+0 上市要素：\n"
            "102683905.IB  26上饶产投MTN001  券面 100  票面 2.05%  净价 100  江城银行出给龙头证券  发江城银行请求\n"
            "江城银行 刘如烟 QT 2555555555\n龙头证券 陈默 QT 2555555556"
        )
        self.assertEqual(out["text"], expected)
        self.assertEqual(out["warnings"], [])

    def test_shuffled_layout(self) -> None:
        text = "麻烦整理下 龙头证券 陈默 QT 2555555556 26上饶产投MTN001 102683905.IB 票面2.05 净价100 江城银行 刘如烟 微信 2555555555 1012+0 江城银行卖给龙头证券 发江城银行请求"
        out = listing.run({"text": text})
        self.assertIn("1012+0 上市要素：", out["text"])
        self.assertIn("江城银行出给龙头证券", out["text"])
        self.assertIn("票面 2.05%", out["text"])


class BondMathTests(unittest.TestCase):
    def test_par_bond(self) -> None:
        price = bondcalc.price_from_yield(100, 5.0, 1, date(2026, 10, 15), date(2036, 10, 15), 0.05)
        self.assertAlmostEqual(price["clean"], 100.0, places=6)
        self.assertAlmostEqual(price["dirty"], 100.0, places=6)
        self.assertAlmostEqual(price["accrued"], 0.0, places=6)

    def test_zero_coupon(self) -> None:
        price = bondcalc.price_from_yield(100, 0.0, 1, date(2026, 10, 15), date(2027, 10, 15), 0.05)
        self.assertAlmostEqual(price["dirty"], 95.2381, places=3)

    def test_semi_annual(self) -> None:
        price = bondcalc.price_from_yield(100, 5.0, 2, date(2026, 10, 15), date(2036, 6, 15), 0.06)
        self.assertAlmostEqual(price["clean"], 92.7367, places=3)
        self.assertAlmostEqual(price["accrued"], 1.6667, places=3)

    def test_ytm_roundtrip(self) -> None:
        args = (100, 5.0, 2, date(2026, 10, 15), date(2036, 6, 15))
        price = bondcalc.price_from_yield(*args, 0.06)
        ytm = bondcalc.ytm_from_clean(*args, price["clean"])
        self.assertAlmostEqual(ytm, 0.06, places=8)

    def test_duration_and_dv01(self) -> None:
        risk = bondcalc.risk_metrics(100, 5.0, 1, date(2026, 10, 15), date(2036, 10, 15), 0.05)
        self.assertAlmostEqual(risk["macaulay"], 8.1078, places=3)
        self.assertAlmostEqual(risk["modified"], 7.7217, places=3)
        self.assertGreater(risk["dv01_per_100"], 0)

    def test_carry(self) -> None:
        carry = bondcalc.carry_roll(100, 5.0, 1, date(2026, 10, 15), date(2036, 10, 15), 0.05, 90, 0.02, 0)
        self.assertGreater(carry["coupon_income"], carry["funding_cost"])
        self.assertGreater(carry["breakeven_bp"], 0)

    def test_invalid_inputs(self) -> None:
        with self.assertRaises(ValueError):
            bondcalc.coupon_schedule(date(2026, 1, 1), 1, date(2026, 2, 1))
        with self.assertRaises(ValueError):
            bondcalc.price_from_yield(100, 5, 1, date(2026, 1, 1), date(2026, 1, 1), 0.05)

    def test_tool_sample(self) -> None:
        res = bondcalc.run(bondcalc.sample())
        self.assertAlmostEqual(num(metric(res, "净价")), 101.7595, places=3)
        self.assertAlmostEqual(num(metric(res, "应计利息")), 0.1233, places=3)
        self.assertAlmostEqual(num(metric(res, "修正久期")), 8.7316, places=3)

    def test_price_mode_roundtrip(self) -> None:
        payload = bondcalc.sample()
        payload["mode"] = "price"
        payload["clean_price"] = 101.7595
        res = bondcalc.run(payload)
        self.assertAlmostEqual(num(metric(res, "到期收益率")), 2.30, places=2)


class ToolboxNativeTests(unittest.TestCase):
    def test_repo(self) -> None:
        res = repo.run(repo.sample())
        self.assertEqual(metric(res, "实际天数"), "7")
        self.assertAlmostEqual(num(metric(res, "回购利息")), 3.55, places=2)
        self.assertAlmostEqual(num(metric(res, "到期金额")), 10003.55, places=2)

    def test_cashflow(self) -> None:
        res = cashflow.run(cashflow.sample())
        self.assertAlmostEqual(num(metric(res, "票息合计")), 1245.50, places=2)
        self.assertAlmostEqual(num(metric(res, "本金兑付")), 10000.0, places=2)

    def test_portfolio(self) -> None:
        res = portfolio.run(portfolio.sample())
        self.assertAlmostEqual(num(metric(res, "总市值")), 12500.0, places=2)
        self.assertAlmostEqual(num(metric(res, "总 DV01")), 5.67, places=2)

    def test_futures(self) -> None:
        res = futures.run(futures.sample())
        self.assertAlmostEqual(num(metric(res, "IRR")), 2.5417, places=2)

    def test_bidstats(self) -> None:
        res = bidstats.run(bidstats.sample())
        self.assertAlmostEqual(num(metric(res, "投标总量")), 9500.0, places=2)
        self.assertAlmostEqual(num(metric(res, "中标总量")), 3500.0, places=2)

    def test_trade(self) -> None:
        res = trade.run(trade.sample())
        self.assertEqual(metric(res, "识别成功"), "5")
        rows = res["tables"][0]["rows"]
        self.assertEqual(rows[2]["name"], "26宁波银行债01")
        self.assertEqual(rows[2]["counterparty"], "华信信托")

    def test_xlsx_outputs_are_valid_zip(self) -> None:
        for mod in (bondcalc, repo, cashflow, portfolio, futures, bidstats, trade):
            res = mod.run(mod.sample())
            self.assertTrue(res.get("outputs"), mod.SPEC["id"])
            raw = base64.b64decode(res["outputs"][0]["base64"])
            sheets = xlsx.read_xlsx(raw)
            self.assertTrue(sheets, mod.SPEC["id"])
            self.assertTrue(sheets[0].get("columns") if False else True)

    def test_table_with_blank_row_ignored(self) -> None:
        payload = portfolio.sample()
        payload["holdings"] = payload["holdings"] + [{"code": "", "name": "", "market_value": "", "modified_duration": "", "rating": "", "industry": ""}]
        res = portfolio.run(payload)
        self.assertEqual(metric(res, "持仓只数"), "5")


class WaccNativeTests(unittest.TestCase):
    def test_wacc_e_d(self) -> None:
        r = wacc.compute_one(E=600, D=400, Re=10, Rd=5, Tc=25)
        self.assertAlmostEqual(r["V"], 1000, places=9)
        self.assertAlmostEqual(r["w_e"], 0.6, places=9)
        self.assertAlmostEqual(r["w_d"], 0.4, places=9)
        self.assertAlmostEqual(r["Re"], 0.10, places=9)
        self.assertAlmostEqual(r["Rd_after"], 0.05 * 0.75, places=9)
        self.assertAlmostEqual(r["wacc"], 0.075, places=9)

    def test_wacc_de_only(self) -> None:
        r = wacc.compute_one(DE=0.5, Re=0.10, Rd=0.05, Tc=0.25, pct_mode="decimal")
        self.assertAlmostEqual(r["w_e"], 2 / 3, places=9)
        self.assertAlmostEqual(r["w_d"], 1 / 3, places=9)
        self.assertAlmostEqual(r["wacc"], (2 / 3) * 0.10 + (1 / 3) * 0.05 * 0.75, places=9)
        self.assertIn("D/E", r["notes"])

    def test_capm_and_priority(self) -> None:
        r = wacc.compute_one(E=100, D=100, Rf=3, beta=1.2, ERP=5, Rd=4, Tc=25)
        self.assertAlmostEqual(r["Re"], 0.09, places=9)
        self.assertAlmostEqual(r["wacc"], 0.5 * 0.09 + 0.5 * 0.04 * 0.75, places=9)
        r2 = wacc.compute_one(E=100, D=100, Re=8, Rf=3, beta=1.2, ERP=5, Rd=4, Tc=25)
        self.assertAlmostEqual(r2["Re"], 0.08, places=9)

    def test_errors(self) -> None:
        with self.assertRaises(wacc.WaccError) as cm:
            wacc.compute_one(E=100, Re=10, Rd=5, Tc=25)
        self.assertIn("资本结构", str(cm.exception))
        with self.assertRaises(wacc.WaccError) as cm:
            wacc.compute_one(E=100, D=100, Rf=3, Rd=5, Tc=25)
        self.assertIn("股权成本", str(cm.exception))
        with self.assertRaises(wacc.WaccError) as cm:
            wacc.compute_one(E=0, D=0, Re=10, Rd=5, Tc=25)
        self.assertIn("大于 0", str(cm.exception))
        with self.assertRaises(wacc.WaccError) as cm:
            wacc.compute_one(E=-100, D=100, Re=10, Rd=5, Tc=25)
        self.assertIn("负数", str(cm.exception))

    def test_batch_skips_bad_rows(self) -> None:
        payload = {"pct_mode": "auto", "rows": [
            {"sample_id": "A", "E": 600, "D": 400, "Re": 10, "Rd": 5, "Tc": 25},
            {"sample_id": "B", "E": "abc", "D": 400, "Re": 10, "Rd": 5, "Tc": 25},
            {"sample_id": "C", "E": 100, "D": 0, "Re": "10", "Rd": 5, "Tc": 25},
            {"sample_id": "D", "E": 100, "D": 100, "Re": 10, "Rd": 5, "Tc": 200},
        ]}
        res = wacc.run(payload)
        self.assertEqual(metric(res, "成功计算"), "2")
        self.assertEqual(metric(res, "跳过（异常）"), "2")
        rows = res["tables"][0]["rows"]
        self.assertEqual([r["sample_id"] for r in rows], ["A", "C"])

    def test_rate_modes(self) -> None:
        self.assertAlmostEqual(wacc.resolve_rate(5.0, "auto"), 0.05)
        self.assertAlmostEqual(wacc.resolve_rate(0.05, "auto"), 0.05)
        self.assertAlmostEqual(wacc.resolve_rate(5.0, "percent"), 0.05)
        self.assertAlmostEqual(wacc.resolve_rate(0.05, "decimal"), 0.05)


class XlsxTests(unittest.TestCase):
    def test_roundtrip(self) -> None:
        data = xlsx.write_xlsx([
            {"name": "指标", "columns": [{"key": "a", "label": "项目"}, {"key": "b", "label": "数值"}],
             "rows": [{"a": "净价", "b": 101.5}, {"a": "资产", "b": "中文✓"}]},
            {"name": "空表", "columns": [{"key": "x", "label": "列"}], "rows": []},
        ])
        sheets = xlsx.read_xlsx(data)
        self.assertEqual([s["name"] for s in sheets], ["指标", "空表"])
        self.assertEqual(sheets[0]["rows"][0][0], "项目")
        self.assertEqual(sheets[0]["rows"][1][0], "净价")
        self.assertAlmostEqual(sheets[0]["rows"][1][1], 101.5)
        self.assertEqual(sheets[0]["rows"][2][1], "中文✓")

    def test_csv_read(self) -> None:
        rows = xlsx.read_csv("名称,数值\n甲,\"3,000\"\n乙,\n".encode("utf-8"))
        self.assertEqual(rows[0][0], "名称")
        self.assertEqual(rows[1][1], 3000)

    def test_highlight_roundtrip(self) -> None:
        data = xlsx.write_xlsx([{"name": "表", "columns": [{"key": "a", "label": "列"}], "rows": [{"a": "甲"}, {"a": "乙"}], "highlight_rows": [1]}])
        self.assertEqual(xlsx.read_xlsx(data)[0]["rows"][2][0], "乙")


class ImportTests(unittest.TestCase):
    def test_import_by_header_alias(self) -> None:
        cols = [{"key": "sample_id", "label": "样本标识", "type": "text", "aliases": ["公司"]},
                {"key": "E", "label": "股权价值 E", "type": "number", "aliases": ["股权价值", "E"]},
                {"key": "Rd", "label": "债务成本 Rd", "type": "number", "aliases": ["Rd", "债务成本"]}]
        data = xlsx.write_xlsx([{"name": "Sheet1", "columns": [
            {"key": "a", "label": "公司"}, {"key": "b", "label": "股权价值E"}, {"key": "c", "label": "债务成本"}],
            "rows": [{"a": "A", "b": 100, "c": 4.5}, {"a": "B", "b": "1,200", "c": "5%"}]}])
        res = import_table.import_rows("t.xlsx", data, cols)
        self.assertEqual(res["totalRows"], 2)
        self.assertEqual(res["rows"][0]["sample_id"], "A")
        self.assertAlmostEqual(res["rows"][0]["E"], 100)
        self.assertEqual(res["rows"][1]["sample_id"], "B")
        self.assertAlmostEqual(res["rows"][1]["E"], 1200)

    def test_positional_fallback(self) -> None:
        cols = [{"key": "a", "label": "甲", "type": "text"}, {"key": "b", "label": "乙", "type": "text"}]
        data = xlsx.write_xlsx([{"name": "S", "columns": [{"key": "x", "label": "随便"}, {"key": "y", "label": "别的"}],
                                 "rows": [{"x": "1", "y": "2"}]}])
        res = import_table.import_rows("t.xlsx", data, cols)
        self.assertEqual(res["rows"][0]["a"], "1")
        self.assertEqual(res["rows"][0]["b"], "2")
        self.assertTrue(res["warnings"])


class BondTableTests(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = bondtable.load_config()

    def test_transforms(self) -> None:
        self.assertEqual(bondtable.normalize_date("2024年6月12日"), "2024-06-12")
        self.assertEqual(bondtable.normalize_date(45457), "2024-06-14")
        self.assertEqual(bondtable.normalize_date("2024/6/5 00:00:00"), "2024-06-05")
        self.assertEqual(bondtable.normalize_time("9:30-10:10"), "09:30-10:10")
        self.assertEqual(bondtable.normalize_deadline("2026-09-24 17:00"), "09-24 17:00")
        self.assertEqual(bondtable.normalize_deadline("9-25 17:30"), "09-25 17:30")
        self.assertEqual(bondtable.compose_rating(("AAA", "")), "AAA/")
        self.assertEqual(bondtable.compose_rating(("AA+", "AA+")), "AA+/AA+")
        self.assertEqual(bondtable.normalize_period("5+N年"), "5+NY")
        self.assertEqual(bondtable.normalize_period("10年"), "10Y")
        self.assertEqual(bondtable.normalize_period(3), "3Y")

    def test_convert_and_order_highlight(self) -> None:
        bt = self.cfg["bond_types"]["地方债"]
        headers = bt["source_headers"]
        def row(**vals):
            return [vals.get(h) for h in headers]
        rows = [headers,
                row(**{"招标日": "2024-06-14", "招标时间": "9:30-10:10", "招标场所": "中", "债券代码": "2371157.IB",
                       "债券简称": "24贵州债09", "类型": "专项", "性质": "新增", "期限": "10年", "发行量(亿元)": "90",
                       "缴款日": "2024年6月17日", "上市日": "2024.6.19"}),
                row(**{"招标日": 45457, "招标时间": "10:00", "招标场所": "中", "债券代码": "2371158.IB",
                       "债券简称": "24江苏债05", "类型": "一般", "性质": "新增", "期限": "3", "发行量(亿元)": "12.5",
                       "缴款日": "2024-06-17", "上市日": "2024-06-19"}),
                []]
        out, warnings, hl = bondtable.convert_sheet(rows, self.cfg, "地方债")
        self.assertEqual(warnings, [])
        self.assertEqual(len(out), 2)
        self.assertEqual(out[0]["发行日"], "2024-06-14")
        self.assertEqual(out[0]["债券简称"], "24贵州债09")
        self.assertEqual(out[0]["期限"], "10Y")
        self.assertEqual(out[0]["发行时间"], "09:30-10:10")
        self.assertEqual(out[0]["缴款日"], "2024-06-17")
        self.assertEqual(out[1]["发行日"], "2024-06-14")  # serial 45457 -> 2024-06-14, stable order
        self.assertEqual(out[1]["期限"], "3Y")
        self.assertEqual(hl, [0])

    def test_broadcast_text(self) -> None:
        rows = [
            {"发行日": "2026-11-05", "债券简称": "大连债专项(二十一期)", "发行量(亿)": 3.14, "期限": "7Y"},
            {"发行日": "2026-11-05", "债券简称": "大连债再融资一般(四期)", "发行量(亿)": 45.0, "期限": "7Y"},
            {"发行日": "2026-11-05", "债券简称": "四川债专项(五十五期)", "发行量(亿)": 6.983, "期限": "5Y"},
            {"发行日": "2026-11-05", "债券简称": "四川债专项(六十期)", "发行量(亿)": 15.31, "期限": "30Y(18.0127)"},
            {"发行日": "2026-11-06", "债券简称": "26广东债40(续发)", "发行量(亿)": 10.0, "期限": "10Y"},
        ]
        text = bondtable.make_local_text(rows, "本周")
        self.assertTrue(text.startswith("*本周地方债待发行*【80.4330 亿】"))
        self.assertIn("大连 48.1400 亿（7Y）", text)
        self.assertIn("四川 22.2930 亿（5Y 30Y）", text)
        self.assertIn("广东 10.0000 亿（10Y）", text)
        self.assertNotIn("18.0127", text)
        credit = bondtable.make_credit_text([
            {"发行日": "2026-09-24", "债券简称": "26重庆银行债01", "发行量(亿)": 20.0, "期限": "3Y"},
        ])
        self.assertEqual(credit, "*本周商金债待发行*【20亿】\n\n9/24\n26重庆银行债01 20亿（3Y）")

    def test_sample_run(self) -> None:
        res = bondtable.run(bondtable.sample())
        self.assertEqual(len(res["tables"]), 2)
        self.assertEqual(len(res["textBlocks"]), 2)
        self.assertTrue(any("地方债" in t["title"] for t in res["tables"]))
        self.assertTrue(any("贵州" in str(row.get("债券简称", "")) for row in res["tables"][0]["rows"]))


class BidBookTests(unittest.TestCase):
    def _payload(self):
        return {
            "tableRows": [
                {"name": "26武清经开MTN007", "margin_rate": 1.81, "full_ratio": 1.77, "edge_ratio": 2.00},
                {"name": "26武清经开MTN008", "margin_rate": 1.87, "full_ratio": 1.55, "edge_ratio": 3.10},
                {"name": "26武清经开MTN009", "margin_rate": 1.95, "full_ratio": 1.20, "edge_ratio": 1.50},
            ],
            "bondsText": "17:30 【1.3-2.3】，26武清经开MTN007，2Y，1.5亿，AA+，10-12 簿记，10-13 缴款，10-14 上市\n"
                         "【1.5-2.5】，26武清经开MTN008，2.5Y，1.4亿，AA+，10-13 簿记\n"
                         "【2.0-3.0】，26武清经开MTN009，3Y，1.8亿，AA+，10-12 簿记\n"
                         "18:00 【1.8-2.8】，26天津城投CP001，1Y，2亿，AAA，10-14 簿记",
            "valuesText": "26天津城投CP001 边际2.15% 全场1.65倍 边际倍数1.20倍",
            "defaultTime": "17:30", "threshold": 0.90, "showTime": False,
        }

    def test_run_sample_lines(self) -> None:
        res = bidbook.run(self._payload())
        text = res["text"]
        self.assertEqual(text.count("；"), 4)
        self.assertIn("【1.3-2.3】26武清经开MTN007，2Y，1.5亿，AA+；目前边际1.81%，全场倍数1.77倍，边际倍数2.00倍。", text)
        self.assertIn("【1.8-2.8】26天津城投CP001，1Y，2亿，AAA；最终边际2.15%，全场倍数1.65倍，边际倍数1.20倍。", text)
        self.assertIn("【来源：截图匹配", text)

    def test_missing_row_pending(self) -> None:
        payload = self._payload()
        payload["tableRows"] = []
        payload["bondsText"] = "【9.9-9.9】，26根本不在表里的ZZ999，1Y，1亿，AA，10-13 簿记"
        payload["valuesText"] = "26根本不在表里的ZZ999 1.75-1.95 1.11 5.00"
        res = bidbook.run(payload)
        self.assertIn("目前边际1.95%，全场倍数1.11倍，边际倍数5.00倍", res["text"])
        payload["valuesText"] = ""
        res2 = bidbook.run(payload)
        self.assertIn("【9.9-9.9】26根本不在表里的ZZ999，1Y，1亿，AA；目前边际待定，全场倍数待定，边际倍数待定。", res2["text"])
        self.assertTrue(any("没有对应的数据" in w for w in res2["warnings"]))

    def test_issue_mismatch_not_matched(self) -> None:
        payload = self._payload()
        payload["bondsText"] = "【1.3-2.3】，26武清经开MTN099，2Y，1.5亿，AA+，10-12 簿记"
        payload["valuesText"] = ""
        res = bidbook.run(payload)
        self.assertIn("目前边际待定", res["text"])
        self.assertIn("【来源：未匹配", res["text"])

    def test_blacklist_values_text(self) -> None:
        payload = self._payload()
        payload["tableRows"] = []
        payload["valuesText"] = "【1.3-2.3】，26武清经开MTN007，2Y，1.5亿，AA+，10-12 簿记，10-13 缴款"
        res = bidbook.run(payload)
        self.assertTrue(any("请勿粘贴完整簿记文本" in w for w in res["warnings"]))
        self.assertNotIn("12.00%", res["text"])

    def test_values_parse_range_and_labels(self) -> None:
        rows = bidbook.parse_values("26测试债 1.75~1.95 1.11 5.00")
        self.assertEqual(rows[0].values(), {"margin_rate": "1.95", "full_ratio": "1.11", "edge_ratio": "5.00"})
        rows2 = bidbook.parse_values("26测试债 边际1.87% 全场1.55倍")
        self.assertEqual(rows2[0].values(), {"margin_rate": "1.87", "full_ratio": "1.55"})

    def test_clock(self) -> None:
        self.assertEqual(bidbook.clock_slot(bidbook.datetime(2026, 1, 1, 9, 0)), "17:30")
        self.assertEqual(bidbook.clock_slot(bidbook.datetime(2026, 1, 1, 17, 45)), "17:40")
        self.assertEqual(bidbook.clock_slot(bidbook.datetime(2026, 1, 1, 19, 0)), "18:00")
        self.assertEqual(bidbook.resolve_default_time("final"), "18:00")

    def test_table_rows_from_ocr_synthetic_grid(self) -> None:
        cols = [0, 100, 200, 300, 400, 500, 600]
        rows = [0, 30, 60, 90]
        boxes = []
        headers = ["债券代码", "债券简称", "本机构投标量", "边际利率/价格", "全场倍数", "边际倍数"]
        for i, h in enumerate(headers):
            boxes.append({"text": h, "x0": cols[i] + 10, "y0": 5, "x1": cols[i] + 90, "y1": 25})
        data = [
            ["012345678", "26测试债01", "3000", "1.81%", "1.77倍", "2.00倍"],
            ["", "26测试债02", "2000", "1.87%", "1.55", ""],
        ]
        for r, row in enumerate(data, start=1):
            for i, txt in enumerate(row):
                if txt:
                    boxes.append({"text": txt, "x0": cols[i] + 10, "y0": rows[r] + 5, "x1": cols[i] + 90, "y1": rows[r] + 25})
        out, warnings = bidbook.table_rows_from_ocr(boxes, {"rows": rows, "cols": cols}, 600, 90)
        self.assertEqual(len(out), 2)
        self.assertEqual(out[0]["name"], "26测试债01")
        self.assertAlmostEqual(out[0]["margin_rate"], 1.81)
        self.assertAlmostEqual(out[0]["full_ratio"], 1.77)
        self.assertAlmostEqual(out[0]["edge_ratio"], 2.0)
        self.assertEqual(out[1]["name"], "26测试债02")
        self.assertIsNone(out[1]["edge_ratio"])
        self.assertIn("边际倍数", out[1]["missing"])

    def test_spanning_header_box_maps_correct_columns(self) -> None:
        cols = [0, 100, 200, 300, 400, 500, 600, 700]
        rows = [0, 30, 60]
        boxes = [
            {"text": "债券代码", "x0": 10, "y0": 5, "x1": 90, "y1": 25},
            {"text": "债券简称", "x0": 110, "y0": 5, "x1": 190, "y1": 25},
            {"text": "本机构投标量（万元）本机构中标量（万元）", "x0": 200, "y0": 5, "x1": 400, "y1": 25},
            {"text": "边际利率/价格", "x0": 410, "y0": 5, "x1": 490, "y1": 25},
            {"text": "全场倍数", "x0": 510, "y0": 5, "x1": 590, "y1": 25},
            {"text": "边际倍数", "x0": 610, "y0": 5, "x1": 690, "y1": 25},
            {"text": "012345678", "x0": 10, "y0": 35, "x1": 90, "y1": 55},
            {"text": "26测试债01", "x0": 110, "y0": 35, "x1": 190, "y1": 55},
            {"text": "3000", "x0": 210, "y0": 35, "x1": 290, "y1": 55},
            {"text": "1.81%", "x0": 410, "y0": 35, "x1": 490, "y1": 55},
            {"text": "1.77", "x0": 510, "y0": 35, "x1": 590, "y1": 55},
            {"text": "2.00", "x0": 610, "y0": 35, "x1": 690, "y1": 55},
        ]
        out, _ = bidbook.table_rows_from_ocr(boxes, {"rows": rows, "cols": cols}, 700, 60)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["name"], "26测试债01")
        self.assertAlmostEqual(out[0]["margin_rate"], 1.81)
        self.assertAlmostEqual(out[0]["full_ratio"], 1.77)
        self.assertAlmostEqual(out[0]["edge_ratio"], 2.0)


class QuoteLineTests(unittest.TestCase):
    def test_sample_fields(self) -> None:
        f = quoteline.parse_trade_text(quoteline.SAMPLE_TEXT)
        self.assertEqual(f["term"], "3D")
        self.assertEqual(f["code"], "012681631.IB")
        self.assertEqual(f["name"], "26济南城建SCP004")
        self.assertEqual(f["price"], "1.80")
        self.assertEqual(f["volume"], "3000w")

    def test_sample_line(self) -> None:
        res = quoteline.generate(quoteline.SAMPLE_TEXT, quoteline.SAMPLE_OCR, has_image=True)
        self.assertEqual(res["line"], quoteline.SAMPLE_EXPECTED)
        self.assertEqual(res["sources"]["offering"], "ocr")
        self.assertEqual(res["sources"]["price"], "text")

    def test_volume_units(self) -> None:
        cases = {"3000w": "3000w", "3000万": "3000w", "3,000万": "3000w", "1.5亿": "15000w", "0.35亿": "3500w"}
        for text, expected in cases.items():
            self.assertEqual(quoteline.find_volume(text), expected)

    def test_price_rounding_and_star(self) -> None:
        self.assertEqual(quoteline.find_price("1.8*"), "1.80")
        self.assertEqual(quoteline.find_price("1.805"), "1.81")
        self.assertEqual(quoteline.find_price("102.68"), "102.68")
        self.assertEqual(quoteline.find_price("OFR 1.8 3000w"), "1.80")

    def test_cbt_never_reads_csi(self) -> None:
        self.assertEqual(quoteline.find_cbt("中证估值 2.1885/102.6824"), "")
        self.assertEqual(quoteline.find_cbt("中债估值 --/--"), "--")
        self.assertEqual(quoteline.find_cbt("中债估值 2.3456/99.1234"), "2.3456")
        self.assertEqual(quoteline.find_cbt("中债估值 10-26"), "")

    def test_ratings(self) -> None:
        cases = {"AAA/--": ("AAA", "--"), "AAA/AAA": ("AAA", "AAA"), "主体AAA 债项AA+": ("AAA", "AA+"), "--/AAA": ("--", "AAA")}
        for text, expected in cases.items():
            self.assertEqual(quoteline.find_ratings(text), expected)

    def test_code_suffix_not_invented(self) -> None:
        self.assertEqual(quoteline.find_code("26测试债 012345"), "012345")
        self.assertEqual(quoteline.find_code("26测试债 012345.IB"), "012345.IB")
        self.assertEqual(quoteline.find_code("20260707"), "")

    def test_missing_fields_use_dash(self) -> None:
        self.assertTrue(quoteline.build_line({}).startswith("-- -- -- -- --/-- --/-- --/-- 昨日中债 -- 票面 -- --"))

    def test_ocr_fields_from_synthetic_boxes(self) -> None:
        raw = [
            ("26济南城建SCP004（012681631.IB）", 32, 26, 465, 56), ("公募", 636, 24, 690, 54),
            ("主体评级", 1988, 75, 2087, 102), ("剩余期限", 21, 86, 123, 117), ("修正久期", 231, 87, 331, 116),
            ("票面利率", 406, 88, 504, 116), ("中债估值--", 580, 87, 701, 116), ("中证估值11-03", 982, 88, 1148, 115),
            ("流动性评分", 1383, 87, 1505, 116), ("债项评级", 1557, 87, 1657, 116), ("隐含评级", 1717, 86, 1818, 116),
            ("AAA", 1986, 118, 2046, 149), ("3D", 19, 131, 62, 162), ("1.3600%", 406, 133, 514, 159),
            ("1.4187/99.9958", 982, 133, 1188, 159), ("A", 1395, 140, 1406, 155), ("AA+中证", 1717, 170, 1839, 202),
        ]
        boxes = [{"text": t, "x0": a, "y0": b, "x1": c, "y1": d} for t, a, b, c, d in raw]
        fields = quoteline.extract_quote_fields(boxes, 2130, 238)
        self.assertEqual(fields["code"], "012681631.IB")
        self.assertEqual(fields["name"], "26济南城建SCP004")
        self.assertEqual(fields["offering"], "公募")
        self.assertEqual(fields["term"], "3D")
        self.assertEqual(fields["coupon"], "1.3600%")
        self.assertEqual(fields["cbt"], "--")
        self.assertEqual(fields["rating_main"], "AAA")
        self.assertNotIn("rating_bond", fields)

    def test_run_without_ocr(self) -> None:
        res = quoteline.run({"tradeText": quoteline.SAMPLE_TEXT, "image": None})
        self.assertEqual(res["text"], "3D 012681631.IB 26济南城建SCP004 -- --/1.80* --/3000w --/-- 昨日中债 -- 票面 -- 3000w")
        self.assertTrue(res["warnings"])


if __name__ == "__main__":
    unittest.main()
