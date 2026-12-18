"""现金流/付息日历（V2 原生实现）：持仓表 → 未来付息、兑付明细与年度汇总。"""

from __future__ import annotations

from collections import defaultdict
from datetime import date

from .common import ToolError, defaults_from_sections, field, fmt, opt_float, output_xlsx, parse_date_any, select_field
from .bondcalc import add_months, coupon_schedule

HOLDING_COLUMNS = [
    {"key": "code", "label": "代码", "type": "text", "aliases": ["债券代码", "代码"]},
    {"key": "name", "label": "名称", "type": "text", "aliases": ["债券简称", "简称", "名称"]},
    {"key": "face", "label": "面额(万元)", "type": "number", "aliases": ["面额", "面额（万元）", "持仓面额", "持仓(万元)", "面值(万元)"]},
    {"key": "coupon", "label": "票面(%)", "type": "number", "aliases": ["票面", "票面利率(%)", "票面利率"]},
    {"key": "frequency", "label": "频率", "type": "number", "aliases": ["付息频率"]},
    {"key": "maturity", "label": "到期日", "type": "date", "aliases": ["到期日"]},
    {"key": "next_coupon", "label": "下次付息日(可空)", "type": "date", "aliases": ["下次付息日", "下次付息日(可空)"]},
]

SPEC = {
    "id": "cashflow",
    "name": "现金流/付息日历",
    "en": "CASHFLOW",
    "desc": "从持仓表生成未来付息、兑付、应计利息和年度汇总",
    "group": "资金头寸",
    "priority": "medium",
    "icon": "calendar",
    "intro": "逐只债券推算付息与到期现金流，输出明细和年度汇总；持仓表可以直接从 Excel/CSV 导入。",
    "submitLabel": "生成现金流日历",
    "sections": [
        {"title": "统计区间", "fields": [
            field("start", "统计开始日", "date", default="2026-11-01", required=True),
            field("end", "统计结束日", "date", default="2035-12-31", required=True),
            select_field("basis", "计息基准", [(v, v) for v in ("ACT/ACT", "ACT/365", "ACT/360", "30/360")], "ACT/ACT"),
        ]},
        {"title": "持仓明细", "desc": "每只债券一行：面额单位万元，票面填百分数（2.36 表示 2.36%），频率 1/2/4。", "fields": [
            field("holdings", "持仓", "table", min_rows=1, **{"import": True}, columns=HOLDING_COLUMNS,
                  default_rows=[{"code": "2405253.IB", "name": "24浙江债07", "face": 5000, "coupon": 2.36,
                                 "frequency": 1, "maturity": "2034-06-05", "next_coupon": "2027-06-05"}]),
        ]},
    ],
    "notes": ["未填「下次付息日」时按到期日与付息频率倒推；填了则从该日期开始并滚动到统计开始日之后。", "零息债券（票面为 0）只输出到期本金。"],
}


def defaults() -> dict:
    return defaults_from_sections(SPEC["sections"])


def sample() -> dict:
    return {
        "start": "2026-11-01", "end": "2035-12-31", "basis": "ACT/ACT",
        "holdings": [
            {"code": "2405253.IB", "name": "24浙江债07", "face": 5000, "coupon": 2.36, "frequency": 1, "maturity": "2034-06-05", "next_coupon": "2027-06-05"},
            {"code": "102683905.IB", "name": "26上饶产投MTN001", "face": 3000, "coupon": 2.05, "frequency": 1, "maturity": "2029-10-29", "next_coupon": ""},
            {"code": "212480001.IB", "name": "26宁波银行债01", "face": 2000, "coupon": 1.95, "frequency": 1, "maturity": "2029-09-28", "next_coupon": ""},
        ],
    }


def _next_coupon(holding: dict, start: date) -> date | None:
    maturity: date = holding["maturity"]
    frequency: int = holding["frequency"]
    explicit = holding.get("next_coupon")
    if explicit:
        current: date = explicit
        if current <= start:
            step = 12 // frequency
            guard = 0
            while current <= start and guard < 2400:
                current = add_months(current, step)
                guard += 1
        return current
    if maturity <= start:
        return None
    _previous, future = coupon_schedule(maturity, frequency, start)
    return future[0] if future else None


def run(payload: dict) -> dict:
    start = parse_date_any(payload.get("start"), "统计开始日")
    end = parse_date_any(payload.get("end"), "统计结束日")
    if end <= start:
        raise ToolError("统计结束日必须晚于开始日")
    holdings = payload.get("holdings") if isinstance(payload.get("holdings"), list) else []

    rows: list[dict] = []
    warnings: list[str] = []
    annual: dict[int, dict[str, float]] = defaultdict(lambda: {"coupon": 0.0, "principal": 0.0})
    total_coupon = 0.0
    total_principal = 0.0

    for index, raw in enumerate(holdings, start=1):
        if not isinstance(raw, dict):
            continue
        if all(raw.get(k) in (None, "") for k in ("code", "name", "face", "coupon", "frequency", "maturity", "next_coupon")):
            continue
        code = str(raw.get("code") or f"第{index}行").strip()
        name = str(raw.get("name") or "").strip()
        face = opt_float(raw.get("face"))
        coupon = opt_float(raw.get("coupon"))
        frequency = opt_float(raw.get("frequency"))
        maturity_raw = raw.get("maturity")
        if face is None or maturity_raw in (None, "") or coupon is None or frequency is None:
            warnings.append(f"{code}：面额/票面/频率/到期日不完整，已跳过")
            continue
        try:
            maturity = parse_date_any(maturity_raw, "到期日")
            next_explicit = parse_date_any(raw.get("next_coupon"), "下次付息日") if raw.get("next_coupon") not in (None, "") else None
        except ToolError as exc:
            warnings.append(f"{code}：{exc}，已跳过")
            continue
        if face <= 0:
            warnings.append(f"{code}：面额必须大于 0，已跳过")
            continue
        frequency = int(round(frequency))
        if frequency not in (1, 2, 4):
            warnings.append(f"{code}：付息频率只能是 1/2/4，已跳过")
            continue
        if maturity <= start:
            warnings.append(f"{code}：到期日早于统计开始日，已跳过")
            continue
        if coupon <= 0:
            if start <= maturity <= end:
                annual[maturity.year]["principal"] += face
                total_principal += face
                rows.append({"date": maturity.isoformat(), "code": code, "name": name, "kind": "兑付", "amount": fmt(face), "note": "零息"})
            continue
        holding = {"code": code, "name": name, "face": face, "coupon": coupon, "frequency": frequency,
                   "maturity": maturity, "next_coupon": next_explicit}
        current = _next_coupon(holding, start)
        if current is None:
            warnings.append(f"{code}：无法推算下次付息日，已跳过")
            continue
        step = 12 // frequency
        payment = face * coupon / 100.0 / frequency
        guard = 0
        while current <= end and current <= maturity and guard < 5000:
            guard += 1
            amount = payment
            kind = "付息"
            if current == maturity:
                amount += face
                kind = "付息+兑付"
            annual[current.year]["coupon"] += payment
            if current == maturity:
                annual[current.year]["principal"] += face
            total_coupon += payment
            if current == maturity:
                total_principal += face
            rows.append({"date": current.isoformat(), "code": code, "name": name, "kind": kind, "amount": fmt(amount), "note": ""})
            current = add_months(current, step)

    rows.sort(key=lambda item: (item["date"], item["code"]))
    annual_rows = []
    for year in sorted(annual):
        item = annual[year]
        total = item["coupon"] + item["principal"]
        annual_rows.append({"year": str(year), "coupon": fmt(item["coupon"]), "principal": fmt(item["principal"]), "total": fmt(total)})

    metrics = [
        {"label": "现金流笔数", "value": str(len(rows)), "unit": "笔"},
        {"label": "票息合计", "value": fmt(total_coupon), "unit": "万元"},
        {"label": "本金兑付", "value": fmt(total_principal), "unit": "万元"},
        {"label": "合计", "value": fmt(total_coupon + total_principal), "unit": "万元"},
    ]
    tables = [
        {"title": "未来现金流", "columns": [
            {"key": "date", "label": "日期"}, {"key": "code", "label": "代码"}, {"key": "name", "label": "名称"},
            {"key": "kind", "label": "类型"}, {"key": "amount", "label": "金额（万元）", "align": "right"}, {"key": "note", "label": "备注"},
        ], "rows": rows},
        {"title": "年度汇总", "columns": [
            {"key": "year", "label": "年份"}, {"key": "coupon", "label": "票息（万元）", "align": "right"},
            {"key": "principal", "label": "本金（万元）", "align": "right"}, {"key": "total", "label": "合计（万元）", "align": "right"},
        ], "rows": annual_rows},
    ]
    outputs = [output_xlsx("现金流日历.xlsx", [
        {"name": "现金流", "columns": [
            {"key": "date", "label": "日期", "width": 14}, {"key": "code", "label": "代码", "width": 16},
            {"key": "name", "label": "名称", "width": 24}, {"key": "kind", "label": "类型", "width": 12},
            {"key": "amount", "label": "金额(万元)", "width": 14}, {"key": "note", "label": "备注", "width": 16},
        ], "rows": rows},
        {"name": "年度汇总", "columns": [
            {"key": "year", "label": "年份", "width": 10}, {"key": "coupon", "label": "票息(万元)", "width": 14},
            {"key": "principal", "label": "本金(万元)", "width": 14}, {"key": "total", "label": "合计(万元)", "width": 14},
        ], "rows": annual_rows},
    ])]
    return {"metrics": metrics, "tables": tables, "warnings": warnings, "outputs": outputs}
