"""回购/资金计算器（V2 原生实现）：到期金额、实际年化成本、质押券、杠杆。"""

from __future__ import annotations

from .common import ToolError, defaults_from_sections, field, fmt, opt_float, output_xlsx, parse_date_any, select_field, to_float
from .bondcalc import days_between

SPEC = {
    "id": "repo",
    "name": "回购/资金计算器",
    "en": "REPO & FUNDING",
    "desc": "质押式回购到期金额、实际资金成本、质押券与杠杆",
    "group": "资金头寸",
    "priority": "high",
    "icon": "repeat",
    "intro": "计算质押式回购的到期金额、实际年化成本、需要质押券面值与杠杆。",
    "submitLabel": "计算回购",
    "sections": [
        {"title": "回购要素", "fields": [
            field("principal", "融资金额（万元）", "number", default=10000, step=1, required=True),
            field("rate", "回购利率（%）", "number", default=1.85, step=0.01, required=True),
            field("start", "起息日", "date", default="2026-11-02", required=True),
            field("end", "到期日", "date", default="2026-11-09", required=True),
            select_field("day_count", "计息基准", [(v, v) for v in ("ACT/365", "ACT/360", "30/360")], "ACT/365"),
            field("fee_bp", "费用（bp，按融资金额）", "number", default=0, step=0.1),
            field("pledge_ratio", "质押率（质押券面值 / 融资金额）", "number", default=1.00, step=0.01, required=True),
        ]},
    ],
    "notes": ["实际年化成本按 (到期金额 / 融资金额 − 1) × 365 / 实际天数折算。", "到期金额 = 本金 + 利息 − 费用。"],
}


def defaults() -> dict:
    return defaults_from_sections(SPEC["sections"])


def sample() -> dict:
    return {"principal": 10000, "rate": 1.85, "start": "2026-11-02", "end": "2026-11-09",
            "day_count": "ACT/365", "fee_bp": 0, "pledge_ratio": 1.00}


def run(payload: dict) -> dict:
    principal = to_float(payload.get("principal"), "融资金额")
    rate = to_float(payload.get("rate"), "回购利率")
    start = parse_date_any(payload.get("start"), "起息日")
    end = parse_date_any(payload.get("end"), "到期日")
    basis = str(payload.get("day_count") or "ACT/365")
    fee_bp = opt_float(payload.get("fee_bp")) or 0.0
    ratio = to_float(payload.get("pledge_ratio"), "质押率")
    if principal <= 0:
        raise ToolError("融资金额必须大于 0")
    if rate < 0:
        raise ToolError("回购利率不能为负")
    if end <= start:
        raise ToolError("到期日必须晚于起息日")
    if ratio <= 0:
        raise ToolError("质押率必须大于 0")
    if basis not in ("ACT/365", "ACT/360", "30/360"):
        raise ToolError("计息基准不在可选范围内")

    days = (end - start).days
    year_fraction = days_between(start, end, basis)
    interest = principal * rate / 100.0 * year_fraction
    fee = principal * fee_bp / 10000.0
    maturity = principal + interest - fee
    effective = (maturity / principal - 1) * 365.0 / days * 100.0
    collateral = principal / ratio
    leverage = 1.0 / ratio

    metrics = [
        {"label": "实际天数", "value": str(days), "unit": "天"},
        {"label": "回购利息", "value": fmt(interest), "unit": "万元"},
        {"label": "费用", "value": fmt(fee), "unit": "万元"},
        {"label": "到期金额", "value": fmt(maturity), "unit": "万元"},
        {"label": "实际年化成本", "value": fmt(effective, 4), "unit": "%"},
        {"label": "需要质押券面值", "value": fmt(collateral), "unit": "万元"},
        {"label": "杠杆", "value": fmt(leverage, 2), "unit": "倍"},
    ]
    rows = [
        {"date": start.isoformat(), "item": "融入资金", "amount": fmt(principal)},
        {"date": end.isoformat(), "item": "到期还款", "amount": fmt(-maturity)},
        {"date": end.isoformat(), "item": "其中：利息", "amount": fmt(interest)},
        {"date": end.isoformat(), "item": "其中：费用", "amount": fmt(fee)},
    ]
    tables = [{"title": "资金流水", "columns": [
        {"key": "date", "label": "日期"}, {"key": "item", "label": "项目"}, {"key": "amount", "label": "金额（万元）", "align": "right"},
    ], "rows": rows}]
    outputs = [output_xlsx("回购计算.xlsx", [{
        "name": "回购计算",
        "columns": [{"key": "item", "label": "项目", "width": 24}, {"key": "value", "label": "数值", "width": 18}],
        "rows": [{"item": m["label"], "value": f"{m['value']} {m.get('unit', '')}".strip()} for m in metrics],
    }])]
    return {"metrics": metrics, "tables": tables, "warnings": [], "outputs": outputs}
