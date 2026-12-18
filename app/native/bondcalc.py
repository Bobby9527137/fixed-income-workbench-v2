"""债券计算器（V2 原生实现）：净价/全价/应计、YTM、久期、凸性、DV01、持有期情景。"""

from __future__ import annotations

import calendar
import math
from datetime import date, timedelta

from .common import (
    ToolError, field, select_field, defaults_from_sections, fmt, numstr,
    output_xlsx, parse_date_any, opt_float, to_float,
)

SPEC = {
    "id": "bondcalc",
    "name": "债券计算器",
    "en": "BOND CALC",
    "desc": "净价/全价、YTM、久期、凸性、DV01、持有期情景",
    "group": "分析计算",
    "priority": "high",
    "icon": "calculator",
    "intro": "输入单券条款与收益率或净价，得到定价指标、风险指标、持有期情景与完整现金流。",
    "submitLabel": "开始计算",
    "sections": [
        {"title": "债券条款", "desc": "价格按每 100 元面值报价，利率填百分数（2.35 表示 2.35%）。", "fields": [
            field("face", "面值（每 100 元报价）", "number", default=100, step=0.01, required=True),
            field("coupon", "票面利率（%）", "number", default=2.50, step=0.01, required=True),
            select_field("frequency", "付息频率", [("1", "年付"), ("2", "半年付"), ("4", "季付")], "1"),
            field("maturity", "到期日", "date", default="2036-10-15", required=True),
            field("settle", "结算日", "date", default="2026-11-02", required=True),
            select_field("day_count", "计息基准", [(v, v) for v in ("ACT/ACT", "ACT/365", "ACT/360", "30/360")], "ACT/ACT"),
        ]},
        {"title": "计算方向", "fields": [
            select_field("mode", "计算方向", [("yield", "按收益率算价格"), ("price", "按净价算收益率")], "yield",
                         hint="「按收益率算价格」用到期收益率；「按净价算收益率」用净价，YTM 由迭代求解。"),
            field("ytm", "到期收益率（%）", "number", default=2.30, step=0.01),
            field("clean_price", "净价（按净价算收益率时使用）", "number", default=100.00, step=0.0001),
        ]},
        {"title": "持仓与持有期情景", "fields": [
            field("position", "持仓面额（万元，用于 DV01 / 盈亏）", "number", default=10000, step=1, required=True),
            field("horizon_days", "持有天数", "number", default=90, step=1, integer=True),
            field("funding_rate", "资金成本（%）", "number", default=1.80, step=0.01),
            field("yield_change_bp", "持有期收益率变动（bp）", "number", default=0, step=0.1),
        ]},
    ],
    "notes": [
        "DV01（持仓）单位为万元/bp；持有期情景 = 票息收入 − 资金成本 + 收益率变动带来的价格损益（一阶久期近似）。",
        "ACT/ACT 采用实际天数/365.25 的通用近似；30/360 用于应计利息。",
    ],
}

FREQUENCIES = (1, 2, 4)
BASES = ("ACT/ACT", "ACT/365", "ACT/360", "30/360")


def defaults() -> dict:
    return defaults_from_sections(SPEC["sections"])


def sample() -> dict:
    return {
        "face": 100, "coupon": 2.50, "frequency": "1", "maturity": "2036-10-15", "settle": "2026-11-02",
        "day_count": "ACT/ACT", "mode": "yield", "ytm": 2.30, "clean_price": 100.00, "position": 10000,
        "horizon_days": 90, "funding_rate": 1.80, "yield_change_bp": 0,
    }


# ---------------------------------------------------------------------------
# bond math (fresh implementation; same conventions as the workbook's toolkit)
# ---------------------------------------------------------------------------
def add_months(day: date, months: int) -> date:
    total = day.year * 12 + (day.month - 1) + months
    year, month = divmod(total, 12)
    month += 1
    last = calendar.monthrange(year, month)[1]
    return date(year, month, min(day.day, last))


def coupon_schedule(maturity: date, frequency: int, settle: date) -> tuple[date, list[date]]:
    if frequency not in FREQUENCIES:
        raise ToolError("付息频率只能是 1/2/4")
    if settle >= maturity:
        raise ToolError("结算日必须早于到期日")
    step = 12 // frequency
    future: list[date] = []
    current = maturity
    while current > settle:
        future.append(current)
        current = add_months(current, -step)
    future.reverse()
    return current, future


def days_between(start: date, end: date, basis: str = "ACT/ACT") -> float:
    if basis == "ACT/365":
        return (end - start).days / 365.0
    if basis == "ACT/360":
        return (end - start).days / 360.0
    if basis == "30/360":
        d1 = min(start.day, 30)
        d2 = min(end.day, 30)
        return (360 * (end.year - start.year) + 30 * (end.month - start.month) + (d2 - d1)) / 360.0
    return (end - start).days / 365.25


def coupon_amount(face: float, coupon_rate: float, frequency: int) -> float:
    return face * coupon_rate / 100.0 / frequency


def accrued_interest(face: float, coupon_rate: float, frequency: int, settle: date, maturity: date, basis: str = "ACT/ACT") -> float:
    if coupon_rate <= 0:
        return 0.0
    previous, future = coupon_schedule(maturity, frequency, settle)
    if not future:
        return 0.0
    if basis == "30/360":
        denom = days_between(previous, future[0], "30/360")
        fraction = days_between(previous, settle, "30/360") / denom if denom else 0.0
    else:
        total = (future[0] - previous).days
        fraction = (settle - previous).days / total if total > 0 else 0.0
    return coupon_amount(face, coupon_rate, frequency) * max(0.0, fraction)


def cashflows(face: float, coupon_rate: float, frequency: int, settle: date, maturity: date) -> list[tuple[date, float, str]]:
    _previous, future = coupon_schedule(maturity, frequency, settle)
    payment = coupon_amount(face, coupon_rate, frequency)
    rows: list[tuple[date, float, str]] = []
    for day in future:
        amount = payment
        kind = "付息"
        if day == maturity:
            amount += face
            kind = "兑付"
        rows.append((day, amount, kind))
    return rows


def _discount_exponents(frequency: int, settle: date, maturity: date, coupon_rate: float):
    previous, future = coupon_schedule(maturity, frequency, settle)
    if coupon_rate <= 0:
        return [maturity], [(maturity - settle).days / 365.0 * frequency]
    w = (future[0] - settle).days / (future[0] - previous).days if (future[0] - previous).days else 0.0
    w = min(1.0, max(0.0, w))
    exponents = [i - 1 + w for i in range(1, len(future) + 1)]
    return future, exponents


def dirty_price(face: float, coupon_rate: float, frequency: int, settle: date, maturity: date, ytm: float, basis: str = "ACT/ACT") -> float:
    if frequency not in FREQUENCIES:
        raise ToolError("付息频率只能是 1/2/4")
    if ytm <= -1:
        raise ToolError("到期收益率必须大于 -100%")
    dates, exponents = _discount_exponents(frequency, settle, maturity, coupon_rate)
    payment = coupon_amount(face, coupon_rate, frequency)
    total = 0.0
    for day, exponent in zip(dates, exponents):
        amount = payment + (face if day == maturity else 0.0)
        total += amount / ((1 + ytm / frequency) ** exponent)
    return total


def price_from_yield(face: float, coupon_rate: float, frequency: int, settle: date, maturity: date, ytm: float, basis: str = "ACT/ACT") -> dict:
    accrued = accrued_interest(face, coupon_rate, frequency, settle, maturity, basis)
    dirty = dirty_price(face, coupon_rate, frequency, settle, maturity, ytm, basis)
    return {"dirty": dirty, "clean": dirty - accrued, "accrued": accrued, "ytm": ytm}


def ytm_from_clean(face: float, coupon_rate: float, frequency: int, settle: date, maturity: date, clean_price: float, basis: str = "ACT/ACT") -> float:
    if clean_price <= 0:
        raise ToolError("净价必须大于 0")
    accrued = accrued_interest(face, coupon_rate, frequency, settle, maturity, basis)
    target = clean_price + accrued
    low, high = -0.99, 2.0
    for _ in range(200):
        mid = (low + high) / 2
        value = dirty_price(face, coupon_rate, frequency, settle, maturity, mid, basis)
        if value > target:
            low = mid
        else:
            high = mid
    return (low + high) / 2


def risk_metrics(face: float, coupon_rate: float, frequency: int, settle: date, maturity: date, ytm: float, basis: str = "ACT/ACT") -> dict:
    bump = 1e-4
    base = dirty_price(face, coupon_rate, frequency, settle, maturity, ytm, basis)
    up = dirty_price(face, coupon_rate, frequency, settle, maturity, ytm + bump, basis)
    down = dirty_price(face, coupon_rate, frequency, settle, maturity, ytm - bump, basis)
    modified = (down - up) / (2 * base * bump)
    convexity = (down + up - 2 * base) / (base * bump * bump)
    dv01_100 = (down - up) / 2.0
    return {
        "macaulay": modified * (1 + ytm / frequency),
        "modified": modified,
        "convexity": convexity,
        "dv01_per_100": dv01_100,
        "dv01_amount": dv01_100 * face / 100.0,
    }


def carry_roll(face: float, coupon_rate: float, frequency: int, settle: date, maturity: date, ytm: float,
               horizon_days: int, funding_rate: float, yield_change_bp: float, basis: str = "ACT/ACT") -> dict:
    if horizon_days < 0:
        raise ToolError("持有天数不能为负")
    price_info = price_from_yield(face, coupon_rate, frequency, settle, maturity, ytm, basis)
    dirty = price_info["dirty"]
    risk = risk_metrics(face, coupon_rate, frequency, settle, maturity, ytm, basis)
    coupon_income = face * coupon_rate / 100.0 * horizon_days / 365.0
    funding_cost = dirty * face / 100.0 * funding_rate * horizon_days / 365.0
    price_pnl = -risk["modified"] * (yield_change_bp / 10000.0) * dirty * face / 100.0
    total = coupon_income - funding_cost + price_pnl
    denom = risk["modified"] * dirty * face / 100.0
    breakeven_bp = (coupon_income - funding_cost) / denom * 10000.0 if denom else 0.0
    return {
        "coupon_income": coupon_income, "funding_cost": funding_cost, "price_pnl": price_pnl,
        "total_pnl": total, "breakeven_bp": breakeven_bp, "dirty": dirty,
    }


def run(payload: dict) -> dict:
    face = to_float(payload.get("face", 100), "面值")
    coupon = to_float(payload.get("coupon", 0), "票面利率")
    frequency = int(opt_float(payload.get("frequency", 1)) or 1)
    if frequency not in FREQUENCIES:
        raise ToolError("付息频率只能是 1/2/4")
    basis = str(payload.get("day_count") or "ACT/ACT")
    if basis not in BASES:
        raise ToolError("计息基准不在可选范围内")
    settle = parse_date_any(payload.get("settle"), "结算日")
    maturity = parse_date_any(payload.get("maturity"), "到期日")
    position = to_float(payload.get("position", 10000), "持仓面额")
    if face <= 0:
        raise ToolError("面值必须大于 0")
    if coupon < 0:
        raise ToolError("票面利率不能为负")
    if settle >= maturity:
        raise ToolError("结算日必须早于到期日")
    if position < 0:
        raise ToolError("持仓面额不能为负")

    mode = str(payload.get("mode") or "yield")
    if mode == "price":
        clean_input = to_float(payload.get("clean_price"), "净价")
        ytm = ytm_from_clean(face, coupon, frequency, settle, maturity, clean_input, basis)
        price = price_from_yield(face, coupon, frequency, settle, maturity, ytm, basis)
    else:
        ytm = to_float(payload.get("ytm"), "到期收益率") / 100.0
        price = price_from_yield(face, coupon, frequency, settle, maturity, ytm, basis)
    risk = risk_metrics(face, coupon, frequency, settle, maturity, ytm, basis)
    carrier = carry_roll(face, coupon, frequency, settle, maturity, ytm,
                         int(opt_float(payload.get("horizon_days", 0)) or 0),
                         to_float(payload.get("funding_rate", 0), "资金成本") / 100.0,
                         float(opt_float(payload.get("yield_change_bp", 0)) or 0), basis)
    face_factor = position * 10000.0 / 100.0

    warnings: list[str] = []
    if settle == coupon_schedule(maturity, frequency, settle)[0]:
        warnings.append("结算日恰好是付息日，应计利息按 0 处理。")
    if coupon == 0:
        warnings.append("零息债券：YTM 口径按年化复利折现。")

    metrics = [
        {"label": "净价", "value": fmt(price["clean"], 4), "unit": "元"},
        {"label": "全价", "value": fmt(price["dirty"], 4), "unit": "元"},
        {"label": "应计利息", "value": fmt(price["accrued"], 4), "unit": "元"},
        {"label": "到期收益率", "value": fmt(ytm * 100, 4), "unit": "%"},
        {"label": "麦考利久期", "value": fmt(risk["macaulay"], 4), "unit": "年"},
        {"label": "修正久期", "value": fmt(risk["modified"], 4), "unit": "年"},
        {"label": "凸性", "value": fmt(risk["convexity"], 4), "unit": ""},
        {"label": "DV01（每 100 元）", "value": fmt(risk["dv01_per_100"], 4), "unit": "元"},
        {"label": "DV01（持仓）", "value": fmt(risk["dv01_amount"] * face_factor / 10000.0, 2), "unit": "万元/bp"},
        {"label": "持有期票息", "value": fmt(carrier["coupon_income"] * face_factor / 10000.0, 2), "unit": "万元"},
        {"label": "资金成本", "value": fmt(carrier["funding_cost"] * face_factor / 10000.0, 2), "unit": "万元"},
        {"label": "价格损益（情景）", "value": fmt(carrier["price_pnl"] * face_factor / 10000.0, 2), "unit": "万元"},
        {"label": "持有期合计", "value": fmt(carrier["total_pnl"] * face_factor / 10000.0, 2), "unit": "万元"},
        {"label": "盈亏平衡收益率变动", "value": fmt(carrier["breakeven_bp"], 2), "unit": "bp"},
    ]
    flow_rows = []
    for day, amount, kind in cashflows(face, coupon, frequency, settle, maturity):
        flow_rows.append({
            "date": day.isoformat(), "kind": kind, "amount": fmt(amount, 4),
            "position_amount": fmt(amount * face_factor / 10000.0, 2),
        })
    tables = [{
        "title": "未来现金流",
        "columns": [
            {"key": "date", "label": "日期"}, {"key": "kind", "label": "类型"},
            {"key": "amount", "label": "每 100 元", "align": "right"},
            {"key": "position_amount", "label": "持仓（万元）", "align": "right"},
        ],
        "rows": flow_rows,
        "note": f"结算日 {settle.isoformat()}，到期日 {maturity.isoformat()}；面值 {face:g}。",
    }]
    sheet_metrics = [{"label": m["label"], "value": f"{m['value']} {m['unit']}".strip()} for m in metrics]
    outputs = [output_xlsx("债券计算.xlsx", [
        {"name": "指标", "columns": [{"key": "label", "label": "指标", "width": 26}, {"key": "value", "label": "数值", "width": 18}], "rows": sheet_metrics},
        {"name": "现金流", "columns": [
            {"key": "date", "label": "日期", "width": 14}, {"key": "kind", "label": "类型", "width": 10},
            {"key": "amount", "label": "每100元", "width": 14}, {"key": "position_amount", "label": "持仓(万元)", "width": 16},
        ], "rows": flow_rows},
    ])]
    return {"metrics": metrics, "tables": tables, "warnings": warnings, "outputs": outputs}


def _unused() -> None:  # pragma: no cover - keeps math/timedelta import documented
    _ = (math, timedelta, numstr)
