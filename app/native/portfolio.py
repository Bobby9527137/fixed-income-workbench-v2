"""组合风险快照（V2 原生实现）：加权久期、总 DV01、评级/行业集中度、±利率情景。"""

from __future__ import annotations

from collections import defaultdict

from .common import ToolError, defaults_from_sections, field, fmt, output_xlsx, to_float

COLUMNS = [
    {"key": "code", "label": "代码", "type": "text", "aliases": ["债券代码"]},
    {"key": "name", "label": "名称", "type": "text", "aliases": ["债券简称", "简称"]},
    {"key": "market_value", "label": "市值(万元)", "type": "number", "aliases": ["市值", "市值（万元）"]},
    {"key": "modified_duration", "label": "修正久期", "type": "number", "aliases": ["久期", "修正久期(年)"]},
    {"key": "rating", "label": "评级", "type": "text", "aliases": ["主体评级", "债项评级"]},
    {"key": "industry", "label": "行业", "type": "text", "aliases": ["行业分类"]},
]

SPEC = {
    "id": "portfoliorisk",
    "name": "组合风险快照",
    "en": "PORTFOLIO RISK",
    "desc": "加权久期、总 DV01、评级/行业集中度、±利率情景",
    "group": "分析计算",
    "priority": "medium",
    "icon": "shield",
    "intro": "录入或导入持仓市值、修正久期、评级与行业，一键得到组合风险指标、集中度分布和利率情景损益。",
    "submitLabel": "生成风险快照",
    "sections": [
        {"title": "利率情景", "fields": [
            field("shock_bp", "利率情景（bp）", "number", default=25, step=1, required=True),
        ]},
        {"title": "持仓明细", "desc": "市值单位万元，久期为修正久期（年）。支持从 Excel/CSV 导入。", "fields": [
            field("holdings", "持仓", "table", min_rows=1, **{"import": True}, columns=COLUMNS,
                  default_rows=[{"code": "2405253.IB", "name": "24浙江债07", "market_value": 5000, "modified_duration": 7.2, "rating": "AAA", "industry": "地方政府债"}]),
        ]},
    ],
    "notes": ["DV01 = Σ 市值 × 修正久期 × 0.0001（万元/bp）；情景损益按一阶久期近似。"],
}


def defaults() -> dict:
    return defaults_from_sections(SPEC["sections"])


def sample() -> dict:
    return {
        "shock_bp": 25,
        "holdings": [
            {"code": "2405253.IB", "name": "24浙江债07", "market_value": 5000, "modified_duration": 7.20, "rating": "AAA", "industry": "地方政府债"},
            {"code": "102683905.IB", "name": "26上饶产投MTN001", "market_value": 3000, "modified_duration": 3.10, "rating": "AA+", "industry": "城投"},
            {"code": "212480001.IB", "name": "26宁波银行债01", "market_value": 2000, "modified_duration": 2.80, "rating": "AAA", "industry": "金融"},
            {"code": "012480090.IB", "name": "26中石化SCP004", "market_value": 1500, "modified_duration": 0.80, "rating": "AAA", "industry": "产业"},
            {"code": "102280012.IB", "name": "26杭城投MTN002", "market_value": 1000, "modified_duration": 4.60, "rating": "AA+", "industry": "城投"},
        ],
    }


def _distribution(holdings: list[dict], total: float, key: str) -> list[dict]:
    grouped: dict[str, float] = defaultdict(float)
    for item in holdings:
        grouped[str(item.get(key) or "未分类")] += item["market_value"]
    rows = []
    for name, value in sorted(grouped.items(), key=lambda pair: -pair[1]):
        rows.append({"name": name, "value": fmt(value), "pct": fmt(value / total * 100 if total else 0)})
    return rows


def run(payload: dict) -> dict:
    shock = to_float(payload.get("shock_bp"), "利率情景")
    rows_in = payload.get("holdings") if isinstance(payload.get("holdings"), list) else []
    holdings: list[dict] = []
    warnings: list[str] = []
    for index, raw in enumerate(rows_in, start=1):
        if not isinstance(raw, dict):
            continue
        if all(raw.get(k) in (None, "") for k in ("code", "name", "market_value", "modified_duration", "rating", "industry")):
            continue
        mv_raw = raw.get("market_value")
        dur_raw = raw.get("modified_duration")
        if mv_raw in (None, "") or dur_raw in (None, ""):
            warnings.append(f"第 {index} 行市值或久期为空，已跳过")
            continue
        try:
            mv = float(str(mv_raw).replace(",", ""))
            duration = float(str(dur_raw).replace(",", ""))
        except ValueError:
            warnings.append(f"第 {index} 行市值或久期不是数字，已跳过")
            continue
        if mv <= 0:
            warnings.append(f"第 {index} 行市值必须大于 0，已跳过")
            continue
        if duration < 0:
            warnings.append(f"第 {index} 行久期不能为负，已跳过")
            continue
        holdings.append({**raw, "market_value": mv, "modified_duration": duration})
    if not holdings:
        raise ToolError("没有有效持仓，请至少填一行市值和久期")

    total = sum(item["market_value"] for item in holdings)
    weighted_duration = sum(item["market_value"] * item["modified_duration"] for item in holdings) / total
    dv01 = sum(item["market_value"] * item["modified_duration"] * 0.0001 for item in holdings)
    up_pnl = -dv01 * shock
    down_pnl = dv01 * shock
    top = sorted(holdings, key=lambda item: -item["market_value"])[:5]

    metrics = [
        {"label": "持仓只数", "value": str(len(holdings)), "unit": "只"},
        {"label": "总市值", "value": fmt(total), "unit": "万元"},
        {"label": "加权修正久期", "value": fmt(weighted_duration, 4), "unit": "年"},
        {"label": "总 DV01", "value": fmt(dv01, 2), "unit": "万元/bp"},
        {"label": f"利率 +{shock:g}bp", "value": fmt(up_pnl), "unit": "万元"},
        {"label": f"利率 -{shock:g}bp", "value": fmt(down_pnl), "unit": "万元"},
    ]
    holding_rows = []
    for item in sorted(holdings, key=lambda row: -row["market_value"]):
        holding_rows.append({
            "code": item.get("code") or "", "name": item.get("name") or "", "mv": fmt(item["market_value"]),
            "duration": fmt(item["modified_duration"], 4), "dv01": fmt(item["market_value"] * item["modified_duration"] * 0.0001),
            "weight": fmt(item["market_value"] / total * 100), "rating": item.get("rating") or "", "industry": item.get("industry") or "",
        })
    tables = [
        {"title": "持仓明细", "columns": [
            {"key": "code", "label": "代码"}, {"key": "name", "label": "名称"},
            {"key": "mv", "label": "市值(万元)", "align": "right"}, {"key": "duration", "label": "修正久期", "align": "right"},
            {"key": "dv01", "label": "DV01(万元/bp)", "align": "right"}, {"key": "weight", "label": "占比(%)", "align": "right"},
            {"key": "rating", "label": "评级"}, {"key": "industry", "label": "行业"},
        ], "rows": holding_rows},
        {"title": "评级分布", "columns": [
            {"key": "name", "label": "评级"}, {"key": "value", "label": "市值(万元)", "align": "right"}, {"key": "pct", "label": "占比(%)", "align": "right"},
        ], "rows": _distribution(holdings, total, "rating")},
        {"title": "行业分布", "columns": [
            {"key": "name", "label": "行业"}, {"key": "value", "label": "市值(万元)", "align": "right"}, {"key": "pct", "label": "占比(%)", "align": "right"},
        ], "rows": _distribution(holdings, total, "industry")},
        {"title": "前五大持仓", "columns": [
            {"key": "name", "label": "名称"}, {"key": "mv", "label": "市值(万元)", "align": "right"}, {"key": "weight", "label": "占比(%)", "align": "right"},
        ], "rows": [{"name": item.get("name") or item.get("code") or "", "mv": fmt(item["market_value"]), "weight": fmt(item["market_value"] / total * 100)} for item in top]},
    ]
    outputs = [output_xlsx("组合风险快照.xlsx", [
        {"name": "持仓", "columns": [
            {"key": "code", "label": "代码", "width": 16}, {"key": "name", "label": "名称", "width": 24},
            {"key": "mv", "label": "市值(万元)", "width": 14}, {"key": "duration", "label": "修正久期", "width": 10},
            {"key": "dv01", "label": "DV01", "width": 12}, {"key": "weight", "label": "占比%", "width": 10},
            {"key": "rating", "label": "评级", "width": 8}, {"key": "industry", "label": "行业", "width": 14},
        ], "rows": holding_rows},
        {"name": "评级分布", "columns": [{"key": "name", "label": "评级"}, {"key": "value", "label": "市值(万元)"}, {"key": "pct", "label": "占比%"}], "rows": _distribution(holdings, total, "rating")},
        {"name": "行业分布", "columns": [{"key": "name", "label": "行业"}, {"key": "value", "label": "市值(万元)"}, {"key": "pct", "label": "占比%"}], "rows": _distribution(holdings, total, "industry")},
    ])]
    return {"metrics": metrics, "tables": tables, "warnings": warnings, "outputs": outputs}
