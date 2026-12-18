"""投标/中标统计（V2 原生实现）：按债券汇总投标量、加权利率、中标量与中标率。"""

from __future__ import annotations

from collections import defaultdict

from .common import ToolError, defaults_from_sections, field, fmt, output_xlsx

COLUMNS = [
    {"key": "bond", "label": "债券", "type": "text", "aliases": ["债券简称", "债券名称"]},
    {"key": "bid_amount", "label": "投标量(万元)", "type": "number", "aliases": ["投标量", "投标量（万元）"]},
    {"key": "bid_rate", "label": "投标利率(%)", "type": "number", "aliases": ["投标利率", "利率(%)"]},
    {"key": "allocation", "label": "中标量(万元)", "type": "number", "aliases": ["中标量", "中标量（万元）"]},
]

SPEC = {
    "id": "bidstats",
    "name": "投标/中标统计",
    "en": "BID STATS",
    "desc": "按债券汇总投标量、加权利率、中标量与中标率",
    "group": "分析计算",
    "priority": "medium",
    "icon": "barChart",
    "intro": "粘贴或导入逐笔投标明细，按债券汇总投标量、加权投标利率、中标量与中标率。",
    "submitLabel": "汇总统计",
    "sections": [
        {"title": "投标明细", "desc": "同一债券可有多行；金额单位万元，利率填百分数。", "fields": [
            field("bids", "投标明细", "table", min_rows=1, **{"import": True}, columns=COLUMNS,
                  default_rows=[{"bond": "26上饶产投MTN001", "bid_amount": 3000, "bid_rate": 2.35, "allocation": 1000}]),
        ]},
    ],
    "notes": ["加权利率 = Σ(投标量 × 利率) / Σ 投标量；中标率 = Σ 中标量 / Σ 投标量。"],
}


def defaults() -> dict:
    return defaults_from_sections(SPEC["sections"])


def sample() -> dict:
    return {"bids": [
        {"bond": "26上饶产投MTN001", "bid_amount": 3000, "bid_rate": 2.35, "allocation": 1000},
        {"bond": "26上饶产投MTN001", "bid_amount": 2000, "bid_rate": 2.38, "allocation": 500},
        {"bond": "26上饶产投MTN001", "bid_amount": 1500, "bid_rate": 2.32, "allocation": 800},
        {"bond": "26宁波银行债01", "bid_amount": 2000, "bid_rate": 1.95, "allocation": 1000},
        {"bond": "26宁波银行债01", "bid_amount": 1000, "bid_rate": 1.98, "allocation": 200},
    ]}


def run(payload: dict) -> dict:
    raw_rows = payload.get("bids") if isinstance(payload.get("bids"), list) else []
    grouped: dict[str, dict[str, float]] = defaultdict(lambda: {"bid": 0.0, "rate_amount": 0.0, "allocation": 0.0})
    warnings: list[str] = []
    total_bid = total_allocation = total_rate_amount = 0.0

    for index, row in enumerate(raw_rows, start=1):
        if not isinstance(row, dict):
            continue
        if all(row.get(k) in (None, "") for k in ("bond", "bid_amount", "bid_rate", "allocation")):
            continue
        bond = str(row.get("bond") or "").strip()
        bid_raw = row.get("bid_amount")
        rate_raw = row.get("bid_rate")
        alloc_raw = row.get("allocation")
        if not bond:
            warnings.append(f"第 {index} 行没有债券名称，已跳过")
            continue
        if bid_raw in (None, "") or rate_raw in (None, ""):
            warnings.append(f"第 {index} 行投标量或利率为空，已跳过")
            continue
        try:
            bid = float(str(bid_raw).replace(",", ""))
            rate = float(str(rate_raw).replace(",", ""))
            allocation = float(str(alloc_raw).replace(",", "")) if alloc_raw not in (None, "") else 0.0
        except ValueError:
            warnings.append(f"第 {index} 行存在非数字，已跳过")
            continue
        if bid <= 0:
            warnings.append(f"第 {index} 行投标量必须大于 0，已跳过")
            continue
        if allocation < 0:
            warnings.append(f"第 {index} 行中标量不能为负，已跳过")
            continue
        if allocation > bid:
            warnings.append(f"第 {index} 行中标量大于投标量，请核对")
        item = grouped[bond]
        item["bid"] += bid
        item["rate_amount"] += bid * rate
        item["allocation"] += allocation
        total_bid += bid
        total_allocation += allocation
        total_rate_amount += bid * rate

    if not grouped:
        raise ToolError("没有有效投标明细")

    rows = []
    for bond, item in sorted(grouped.items(), key=lambda pair: -pair[1]["bid"]):
        weighted = item["rate_amount"] / item["bid"] if item["bid"] else 0.0
        hit = item["allocation"] / item["bid"] * 100.0 if item["bid"] else 0.0
        rows.append({"bond": bond, "bid": fmt(item["bid"]), "rate": fmt(weighted, 4),
                     "allocation": fmt(item["allocation"]), "hit": fmt(hit)})

    overall_rate = total_rate_amount / total_bid if total_bid else 0.0
    overall_hit = total_allocation / total_bid * 100.0 if total_bid else 0.0
    metrics = [
        {"label": "投标总量", "value": fmt(total_bid), "unit": "万元"},
        {"label": "中标总量", "value": fmt(total_allocation), "unit": "万元"},
        {"label": "整体中标率", "value": fmt(overall_hit), "unit": "%"},
        {"label": "加权投标利率", "value": fmt(overall_rate, 4), "unit": "%"},
        {"label": "债券只数", "value": str(len(grouped)), "unit": "只"},
    ]
    tables = [{"title": "按债券汇总", "columns": [
        {"key": "bond", "label": "债券"}, {"key": "bid", "label": "投标量(万元)", "align": "right"},
        {"key": "rate", "label": "加权利率(%)", "align": "right"}, {"key": "allocation", "label": "中标量(万元)", "align": "right"},
        {"key": "hit", "label": "中标率(%)", "align": "right"},
    ], "rows": rows}]
    outputs = [output_xlsx("投标统计.xlsx", [{
        "name": "投标统计",
        "columns": [
            {"key": "bond", "label": "债券", "width": 24}, {"key": "bid", "label": "投标量(万元)", "width": 14},
            {"key": "rate", "label": "加权利率(%)", "width": 14}, {"key": "allocation", "label": "中标量(万元)", "width": 14},
            {"key": "hit", "label": "中标率(%)", "width": 12},
        ],
        "rows": rows,
    }])]
    return {"metrics": metrics, "tables": tables, "warnings": warnings, "outputs": outputs}
