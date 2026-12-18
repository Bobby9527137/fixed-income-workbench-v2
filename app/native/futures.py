"""国债期货基差（V2 原生实现）：发票价格、基差、持有收益、净基差、IRR、DV01 对冲手数。"""

from __future__ import annotations

from .common import ToolError, defaults_from_sections, field, fmt, opt_float, output_xlsx, to_float

SPEC = {
    "id": "futuresbasis",
    "name": "国债期货基差",
    "en": "FUTURES BASIS",
    "desc": "CTD 基差、净基差、IRR、DV01 对冲手数",
    "group": "分析计算",
    "priority": "medium",
    "icon": "trending",
    "intro": "输入 CTD 净价、应计、转换因子、期货价格与资金利率，计算基差与净基差以及套保手数。",
    "submitLabel": "计算基差",
    "sections": [
        {"title": "CTD 与期货", "fields": [
            field("ctd_code", "CTD 代码", "text", default="250010.IB"),
            field("ctd_clean", "CTD 净价", "number", default=101.2345, step=0.0001, required=True),
            field("ctd_accrued", "CTD 应计利息", "number", default=0.8500, step=0.0001, required=True),
            field("conversion_factor", "转换因子 CF", "number", default=0.9123, step=0.0001, required=True),
            field("futures_price", "期货价格", "number", default=111.2000, step=0.0001, required=True),
            field("ctd_dv01", "CTD DV01（每 100 元）", "number", default=0.0750, step=0.0001, required=True),
        ]},
        {"title": "资金与对冲", "fields": [
            field("repo_rate", "资金利率（%）", "number", default=1.80, step=0.01, required=True),
            field("days", "距交割天数", "number", default=30, step=1, required=True),
            field("coupon_income", "持有期票息（每 100 元）", "number", default=0.0, step=0.0001),
            field("portfolio_dv01", "组合 DV01（元/bp，可选）", "number", default=50000, step=1),
        ]},
    ],
    "notes": [
        "假设 CTD 面值 100 元、合约面值 100 万元，期货 DV01 = CTD DV01 / CF × 10000（元/bp/手）。",
        "IRR 口径：[(发票价格 + 持有期票息 − 券款) / 券款] × 365 / 天数。",
    ],
}


def defaults() -> dict:
    return defaults_from_sections(SPEC["sections"])


def sample() -> dict:
    return {
        "ctd_code": "250010.IB", "ctd_clean": 101.2345, "ctd_accrued": 0.85, "conversion_factor": 0.9123,
        "futures_price": 111.20, "ctd_dv01": 0.075, "repo_rate": 1.80, "days": 30,
        "coupon_income": 0.0, "portfolio_dv01": 50000,
    }


def run(payload: dict) -> dict:
    clean = to_float(payload.get("ctd_clean"), "CTD 净价")
    accrued = to_float(payload.get("ctd_accrued"), "CTD 应计利息")
    cf = to_float(payload.get("conversion_factor"), "转换因子")
    futures = to_float(payload.get("futures_price"), "期货价格")
    ctd_dv01 = to_float(payload.get("ctd_dv01"), "CTD DV01")
    repo = to_float(payload.get("repo_rate"), "资金利率")
    days = to_float(payload.get("days"), "距交割天数")
    coupon_income = opt_float(payload.get("coupon_income")) or 0.0
    portfolio_dv01 = opt_float(payload.get("portfolio_dv01")) or 0.0

    if cf <= 0:
        raise ToolError("转换因子必须大于 0")
    if days <= 0:
        raise ToolError("距交割天数必须大于 0")
    if clean <= 0 or futures <= 0:
        raise ToolError("价格必须大于 0")
    if ctd_dv01 < 0:
        raise ToolError("CTD DV01 不能为负")

    invoice = futures * cf + accrued
    basis = clean - futures * cf
    funding = (clean + accrued) * repo / 100.0 * days / 365.0
    carry = coupon_income - funding
    net_basis = basis - carry
    cash = clean + accrued
    irr = (invoice + coupon_income - cash) / cash * 365.0 / days * 100.0
    futures_dv01 = ctd_dv01 / cf * 10000.0
    lots = portfolio_dv01 / futures_dv01 if portfolio_dv01 and futures_dv01 else 0.0

    metrics = [
        {"label": "发票价格", "value": fmt(invoice, 4), "unit": "元"},
        {"label": "基差", "value": fmt(basis, 4), "unit": "元"},
        {"label": "持有收益", "value": fmt(carry, 4), "unit": "元"},
        {"label": "净基差", "value": fmt(net_basis, 4), "unit": "元"},
        {"label": "IRR", "value": fmt(irr, 4), "unit": "%"},
        {"label": "期货 DV01", "value": fmt(futures_dv01, 2), "unit": "元/bp/手"},
        {"label": "对冲手数", "value": fmt(lots, 2), "unit": "手"},
    ]
    rows = [
        {"item": "CTD 净价", "value": fmt(clean, 4)},
        {"item": "CTD 应计", "value": fmt(accrued, 4)},
        {"item": "期货价格 × CF", "value": fmt(futures * cf, 4)},
        {"item": "基差", "value": fmt(basis, 4)},
        {"item": "资金成本", "value": fmt(funding, 4)},
        {"item": "票息收入", "value": fmt(coupon_income, 4)},
        {"item": "持有收益", "value": fmt(carry, 4)},
        {"item": "净基差", "value": fmt(net_basis, 4)},
        {"item": "IRR(%)", "value": fmt(irr, 4)},
    ]
    tables = [{
        "title": "基差拆解",
        "columns": [{"key": "item", "label": "项目"}, {"key": "value", "label": "数值", "align": "right"}],
        "rows": rows,
    }]
    warnings = [] if portfolio_dv01 else ["未填组合 DV01，未计算对冲手数。"]
    outputs = [output_xlsx("国债期货基差.xlsx", [{
        "name": "基差",
        "columns": [{"key": "item", "label": "项目", "width": 24}, {"key": "value", "label": "数值", "width": 18}],
        "rows": rows,
    }])]
    return {"metrics": metrics, "tables": tables, "warnings": warnings, "outputs": outputs}
