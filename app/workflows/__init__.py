"""Decision workflows for the V2 workbench (native, rules-based, stdlib only).

A workflow is more than a chain of tool links:
  input ports -> native calculations -> preset metrics for a bond/portfolio
  -> explicit pass/fail checks -> a review verdict -> copyable summary and next actions.

Three shipped workflows:
  bond_decision     单券交易决策：买/卖评估，自动算收益、久期、DV01、持有收益与情景区
  quote_settlement  单券报价与结算：报价方向 -> 净价/全价/YTM -> 结算金额与可复制要素
  portfolio_review  持仓风险与调仓复核：组合久期、DV01、集中度、评级与个券调仓提示

The rules are transparent and use only the supplied inputs; they are a pre-trade
checklist, not real-time market data, not credit research, and not order execution.
"""

from __future__ import annotations

import copy
import datetime as _dt
from typing import Any

from .. import native
from ..native.common import (
    ToolError, defaults_from_sections, field, fmt, opt_float, select_field, to_float,
)

# ---------------------------------------------------------------------------
# shared helpers
# ---------------------------------------------------------------------------


def _call_tool(tool_id: str, payload: dict) -> dict:
    result = native.run_tool(tool_id, payload)
    if not isinstance(result, dict) or not result.get("ok"):
        err = result.get("error") if isinstance(result, dict) else "工具返回格式异常"
        raise ToolError(str(err or "工具计算失败"))
    return result


def _metrics_map(result: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for item in result.get("metrics") or []:
        if isinstance(item, dict) and item.get("label"):
            out[str(item["label"])] = item
    return out


def _num_metric(mm: dict[str, dict], label: str | None = None, *, contains: str | None = None) -> float | None:
    if label is None and contains is not None:
        for key, item in mm.items():
            if contains in key:
                label = key
                break
    if label is None or label not in mm:
        return None
    raw = str(mm[label].get("value", "")).replace(",", "").replace("%", "").strip()
    if raw in ("", "—", "-", "--"):
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def _text_metric(mm: dict[str, dict], label: str) -> str:
    item = mm.get(label) or {}
    return str(item.get("value", ""))


def _check(key: str, label: str, status: str, detail: str, rule: str = "") -> dict:
    return {"key": key, "label": label, "status": status, "detail": detail, "rule": rule}


def _step(title: str, tool: str, detail: str) -> dict:
    return {"title": title, "tool": tool, "detail": detail}


def _action(label: str, tool: str) -> dict:
    return {"label": label, "tool": tool}


def _envelope(
    wf: dict,
    *,
    verdict: dict,
    metrics: list,
    checks: list,
    tables: list | None = None,
    text_blocks: list | None = None,
    steps: list | None = None,
    next_actions: list | None = None,
    warnings: list | None = None,
    notes: list | None = None,
) -> dict:
    return {
        "ok": True,
        "workflowId": wf["id"],
        "name": wf["name"],
        "generatedAt": _dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "verdict": verdict,
        "metrics": metrics or [],
        "checks": checks or [],
        "tables": tables or [],
        "textBlocks": text_blocks or [],
        "steps": steps or [],
        "nextActions": next_actions or [],
        "warnings": warnings or [],
        "notes": notes or [],
    }


def _bond_terms_fields(*, with_identity: bool = True) -> list[dict]:
    fields: list[dict] = []
    if with_identity:
        fields += [
            field("bond_code", "债券代码", "text", default="示例代码", hint="可留空，仅用于结果标识"),
            field("bond_name", "债券简称", "text", default="示例债券", hint="可留空，仅用于结果标识"),
        ]
    fields += [
        field("face", "面值（每 100 元报价）", "number", default=100, step=0.01, required=True),
        field("coupon", "票面利率（%）", "number", default=2.50, step=0.01, required=True),
        select_field("frequency", "付息频率", [("1", "年付"), ("2", "半年付"), ("4", "季付")], "1"),
        field("maturity", "到期日", "date", default="2036-10-15", required=True),
        field("settle", "结算日", "date", default="2026-12-22", required=True),
        select_field("day_count", "计息基准", [(v, v) for v in ("ACT/ACT", "ACT/365", "ACT/360", "30/360")], "ACT/ACT"),
    ]
    return fields


def _spec(
    *,
    wid: str,
    name: str,
    en: str,
    tagline: str,
    desc: str,
    group: str,
    priority: str,
    icon: str,
    submit_label: str,
    sections: list[dict],
    outputs_preview: list[str],
    ports: dict,
    research: dict,
    notes: list[str],
) -> dict:
    defaults = defaults_from_sections(sections)
    return {
        "id": wid,
        "name": name,
        "en": en,
        "tagline": tagline,
        "desc": desc,
        "group": group,
        "priority": priority,
        "icon": icon,
        "submitLabel": submit_label,
        "sections": sections,
        "defaults": defaults,
        "sample": copy.deepcopy(defaults),
        "outputsPreview": outputs_preview,
        "ports": ports,
        "research": research,
        "notes": notes,
    }


# ---------------------------------------------------------------------------
# 1) 单券交易决策
# ---------------------------------------------------------------------------

_BOND_DECISION_SECTIONS = [
    {"title": "标的与债券条款", "desc": "先录入债券条款与结算日；代码/简称仅用于显示。", "fields": _bond_terms_fields()},
    {"title": "交易与评估参数", "desc": "选择评估方向与报价输入方式，工作流会自动计算固定的一组指标与利率情景区。", "fields": [
        select_field("side", "评估方向", [("buy", "评估买入 / 建仓"), ("sell", "评估卖出 / 减持")], "buy"),
        select_field("mode", "报价输入方式", [("yield", "按到期收益率输入"), ("price", "按净价输入")], "yield"),
        field("ytm", "到期收益率（%）", "number", default=2.30, step=0.01, hint="按收益率输入时使用"),
        field("clean_price", "净价（按净价输入时使用）", "number", default=100.00, step=0.0001),
        field("position", "持仓/拟交易面额（万元）", "number", default=10000, step=1, required=True),
        field("hurdle_yield", "目标/要求收益率（%）", "number", default=2.25, step=0.01, required=True, hint="买入门槛；卖出评估时作为吸引力门槛"),
        field("benchmark_yield", "同期限基准收益率（%，可选）", "number", default=1.85, step=0.01),
        field("min_spread_bp", "最低基准利差（bp，可选）", "number", default=20, step=0.5),
        field("target_duration", "目标修正久期（年，可选；0=跳过）", "number", default=8.5, step=0.1),
        field("duration_tolerance", "久期容忍区间（±年）", "number", default=0.5, step=0.05),
        field("funding_rate", "资金成本（%）", "number", default=1.80, step=0.01, required=True),
        field("horizon_days", "持有期（天）", "number", default=90, step=1, required=True),
        field("yield_change_bp", "基准情景收益率变动（bp）", "number", default=0, step=0.5),
    ]},
]

_BOND_DECISION_NOTES = [
    "工作流自动调用原生「债券计算器」，一次算出净价/全价、应计利息、YTM、修正久期、凸性、DV01、持有期票息与资金成本，并追加 ±25/±50bp 利率情景区。",
    "判定只看输入参数与明示阈值：收益率门槛、持有期票息是否覆盖资金成本、久期匹配、基准利差。实时行情、信用事件、流动性、税费、授权限额均需另行复核。",
    "结果中的“买入关注 / 减持 / 卖出复核”等为规则化交易前核对标签，不构成投资建议，也不自动下单。示例数据仅用于演示。",
]


def _run_bond_decision(payload: dict) -> dict:
    wf = _SPECS["bond_decision"]
    side = str(payload.get("side") or "buy").strip()
    if side not in ("buy", "sell"):
        raise ToolError("评估方向只能是评估买入或评估卖出")
    mode = str(payload.get("mode") or "yield").strip()
    if mode not in ("yield", "price"):
        raise ToolError("报价输入方式只能是收益率或净价")
    face = to_float(payload.get("face", 100), "面值")
    coupon = to_float(payload.get("coupon"), "票面利率")
    position = to_float(payload.get("position"), "面额")
    if position <= 0:
        raise ToolError("面额必须大于 0")
    hurdle = to_float(payload.get("hurdle_yield"), "目标/要求收益率")
    funding = to_float(payload.get("funding_rate"), "资金成本")
    horizon_f = to_float(payload.get("horizon_days"), "持有期")
    horizon = int(round(horizon_f))
    if horizon < 0:
        raise ToolError("持有期天数须为 0 或正数")
    yield_change = opt_float(payload.get("yield_change_bp"))
    yield_change = 0.0 if yield_change is None else float(yield_change)
    benchmark = opt_float(payload.get("benchmark_yield"))
    min_spread = opt_float(payload.get("min_spread_bp"))
    target_duration = opt_float(payload.get("target_duration")) or 0.0
    duration_tol = opt_float(payload.get("duration_tolerance"))
    duration_tol = 0.5 if duration_tol is None else max(0.0, float(duration_tol))
    if mode == "yield":
        ytm_input = to_float(payload.get("ytm"), "到期收益率")
        clean_input = opt_float(payload.get("clean_price")) or 100.0
    else:
        clean_input = to_float(payload.get("clean_price"), "净价")
        ytm_input = opt_float(payload.get("ytm"))
        ytm_input = 0.0 if ytm_input is None else float(ytm_input)

    base_payload = {
        "face": face, "coupon": coupon,
        "frequency": str(payload.get("frequency") or "1"),
        "maturity": payload.get("maturity"), "settle": payload.get("settle"),
        "day_count": str(payload.get("day_count") or "ACT/ACT"),
        "mode": mode, "ytm": ytm_input, "clean_price": clean_input,
        "position": position, "horizon_days": horizon, "funding_rate": funding,
        "yield_change_bp": yield_change,
    }
    base = _call_tool("bondcalc", base_payload)
    mm = _metrics_map(base)
    ytm = _num_metric(mm, "到期收益率")
    clean = _num_metric(mm, "净价")
    dirty = _num_metric(mm, "全价")
    accrued = _num_metric(mm, "应计利息")
    modified = _num_metric(mm, "修正久期")
    convexity = _num_metric(mm, "凸性")
    dv01 = _num_metric(mm, "DV01（持仓）")
    coupon_income = _num_metric(mm, "持有期票息")
    funding_cost = _num_metric(mm, "资金成本")
    price_pnl = _num_metric(mm, "价格损益（情景）")
    total_pnl = _num_metric(mm, "持有期合计")
    breakeven = _num_metric(mm, "盈亏平衡收益率变动")
    required = {"到期收益率": ytm, "净价": clean, "全价": dirty, "修正久期": modified, "DV01（持仓）": dv01}
    missing = [k for k, v in required.items() if v is None]
    if missing:
        raise ToolError("债券计算器返回的关键指标缺失：" + "、".join(missing))

    coupon_income = float(coupon_income or 0.0)
    funding_cost = float(funding_cost or 0.0)
    price_pnl = float(price_pnl or 0.0)
    total_pnl = float(total_pnl or 0.0)
    breakeven = float(breakeven or 0.0)
    carry = coupon_income - funding_cost
    market_value = position * dirty / 100.0  # 万元
    carry_yield = carry / market_value * (365.0 / horizon) * 100.0 if horizon > 0 and market_value > 0 else 0.0
    hurdle_gap = (ytm - hurdle) * 100.0
    spread = (ytm - benchmark) * 100.0 if benchmark is not None else None

    scenario_rows = []
    for bp in (-50, -25, 0, 25, 50):
        if abs(bp - yield_change) < 1e-9:
            sm = mm
        else:
            sr = _call_tool("bondcalc", {**base_payload, "yield_change_bp": bp})
            sm = _metrics_map(sr)
        scenario_rows.append({
            "scenario": f"{bp:+d}bp" if bp else "0bp",
            "price_pnl": _text_metric(sm, "价格损益（情景）"),
            "total_pnl": _text_metric(sm, "持有期合计"),
        })

    value_ok = ytm >= hurdle - 1e-9
    carry_ok = carry >= -1e-9
    spread_ok = True
    if benchmark is not None:
        if min_spread is not None:
            spread_ok = spread >= min_spread - 1e-9
    duration_ok = True
    if target_duration > 0:
        duration_ok = abs(modified - target_duration) <= duration_tol + 1e-9

    checks = [
        _check("value", "收益率门槛", "good" if value_ok else "bad",
               f"到期收益率 {ytm:.4f}% vs 要求 {hurdle:.4f}%，相对门槛 {hurdle_gap:+.1f}bp",
               "YTM ≥ 门槛 → 通过"),
        _check("carry", "持有期票息与资金成本", "good" if carry_ok else "bad",
               f"持有期票息 {coupon_income:.2f} 万元 − 资金成本 {funding_cost:.2f} 万元 = {carry:+.2f} 万元；年化持有收益 {carry_yield:+.2f}%；盈亏平衡收益率变动 {breakeven:+.2f}bp",
               "票息 − 资金成本 ≥ 0 → 通过"),
    ]
    if benchmark is None:
        checks.append(_check("spread", "基准利差", "neutral", "未填写同期限基准收益率，跳过收益率利差核对", "可选口径"))
    elif min_spread is None:
        checks.append(_check("spread", "基准利差", "neutral",
                             f"基准利差 ({ytm:.4f}% − {benchmark:.4f}%) × 100 = {spread:+.1f}bp；未设最低要求",
                             "可选口径"))
    else:
        checks.append(_check("spread", "基准利差", "good" if spread_ok else "bad",
                             f"基准利差 {spread:+.1f}bp vs 最低 {min_spread:g}bp",
                             "基准利差 ≥ 最低要求 → 通过"))
    if target_duration > 0:
        checks.append(_check("duration", "修正久期匹配", "good" if duration_ok else "bad",
                             f"修正久期 {modified:.2f} 年 vs 目标 {target_duration:.2f}±{duration_tol:.2f} 年，偏离 {modified - target_duration:+.2f} 年",
                             "|修正久期 − 目标| ≤ 容忍区间 → 通过"))
    else:
        checks.append(_check("duration", "修正久期匹配", "neutral", "目标修正久期未设置（0 或留空），跳过", "可选口径"))
    scenario_totals = []
    for row in scenario_rows:
        try:
            scenario_totals.append(float(str(row["total_pnl"]).replace(",", "")))
        except ValueError:
            pass
    if scenario_totals:
        checks.append(_check("scenario", "利率情景压力测试", "neutral",
                             f"±25/±50bp 情景下持有期合计最低 {min(scenario_totals):+.2f} 万元、最高 {max(scenario_totals):+.2f} 万元；明细见下表",
                             "一阶久期近似，仅作情景参考"))

    reasons: list[str] = []
    if not value_ok:
        reasons.append(f"收益率低于门槛 {abs(hurdle_gap):.1f}bp")
    if not carry_ok:
        reasons.append(f"票息未覆盖资金成本 {abs(carry):.2f} 万元")
    if target_duration > 0 and not duration_ok:
        reasons.append(f"修正久期偏离目标 {modified - target_duration:+.2f} 年")
    if benchmark is not None and min_spread is not None and not spread_ok:
        reasons.append(f"基准利差低于下限 {abs(spread - min_spread):.1f}bp")

    if side == "buy":
        if value_ok and carry_ok and duration_ok and spread_ok:
            verdict = {
                "label": "买入关注",
                "tone": "buy",
                "summary": "规则核对全部通过：收益率达到门槛、持有期票息覆盖资金成本、久期匹配且基准利差达标。可进入报价、限额与信用复核。",
            }
        elif (not value_ok) and (not carry_ok):
            verdict = {
                "label": "回避 / 不满足入池条件",
                "tone": "bad",
                "summary": "规则核对未通过：" + "；".join(reasons) + "。",
            }
        else:
            verdict = {
                "label": "暂缓 / 观察",
                "tone": "watch",
                "summary": "部分条件未通过：" + "；".join(reasons) + "。建议结合信用、流动性与组合限额再评估。",
            }
    else:
        triggers: list[str] = []
        if not value_ok:
            triggers.append(f"收益率低于门槛 {abs(hurdle_gap):.1f}bp")
        if not carry_ok:
            triggers.append(f"票息未覆盖资金成本 {abs(carry):.2f} 万元")
        if target_duration > 0 and modified > target_duration + duration_tol:
            triggers.append(f"修正久期高于目标上限 {modified - target_duration - duration_tol:+.2f} 年")
        if benchmark is not None and min_spread is not None and not spread_ok:
            triggers.append(f"基准利差低于下限 {abs(spread - min_spread):.1f}bp")
        if triggers:
            verdict = {
                "label": "减持 / 卖出复核",
                "tone": "sell",
                "summary": "触发项：" + "；".join(triggers) + "。可进入卖出/减持前复核；实际执行需结合信用、流动性与授权限额。",
            }
        else:
            verdict = {
                "label": "继续持有观察",
                "tone": "good",
                "summary": "规则核对未触发减持条件；继续跟踪估值、信用与流动性变化。",
            }

    extras = [
        {"label": "相对门槛（bp）", "value": f"{hurdle_gap:+.1f}", "unit": "bp"},
        {"label": "基准利差（bp）", "value": f"{spread:+.1f}" if spread is not None else "—", "unit": "bp"},
        {"label": "年化持有收益（%）", "value": f"{carry_yield:+.2f}", "unit": "%"},
        {"label": "目标久期偏离（年）", "value": (f"{modified - target_duration:+.2f}" if target_duration > 0 else "—"), "unit": "年"},
    ]
    metrics = extras + list(base.get("metrics") or [])
    tables = [{
        "title": "利率情景压力测试（持有期合计）",
        "columns": [
            {"key": "scenario", "label": "收益率变动"},
            {"key": "price_pnl", "label": "价格损益(万元)", "align": "right"},
            {"key": "total_pnl", "label": "持有期合计(万元)", "align": "right"},
        ],
        "rows": scenario_rows,
        "note": f"持有期 {horizon} 天；票息、资金成本与价格损益按债券计算器口径；基准情景收益率变动 {yield_change:+g}bp。",
    }]
    side_text = "评估买入 / 建仓" if side == "buy" else "评估卖出 / 减持"
    label_text = str(payload.get("bond_name") or "").strip()
    code_text = str(payload.get("bond_code") or "").strip()
    ident = " ".join(x for x in (code_text, label_text) if x) or "示例债券"
    summary_text = "\n".join([
        f"【{wf['name']}】{ident} · {side_text}",
        f"到期收益率 {ytm:.4f}%；净价 {clean:.4f}；全价 {dirty:.4f}；应计利息 {accrued:.4f}；修正久期 {modified:.2f} 年；凸性 {convexity:.2f}；DV01（持仓）{dv01:.2f} 万元/bp",
        f"面额 {position:g} 万元；持有期 {horizon} 天、资金成本 {funding:g}%：票息 {coupon_income:.2f} 万元 − 资金成本 {funding_cost:.2f} 万元 = {carry:+.2f} 万元；年化持有收益 {carry_yield:+.2f}%；盈亏平衡收益率变动 {breakeven:+.2f}bp",
        f"收益率门槛 {hurdle:g}%（相对 {hurdle_gap:+.1f}bp）；基准利差 {spread:+.1f}bp" if spread is not None else f"收益率门槛 {hurdle:g}%（相对 {hurdle_gap:+.1f}bp）；未填基准收益率",
        f"规则结论：{verdict['label']} — {verdict['summary']}",
        "说明：按所填输入与明示阈值核对，不含实时行情、信用事件、流动性/税费评估；仅作交易前辅助。",
    ])
    notes = _BOND_DECISION_NOTES + (list(base.get("warnings") or []))
    next_actions = [
        _action("在债券计算器中复核", "bondcalc"),
        _action("生成报价要素", "quoteline"),
        _action("生成结算文本", "settlementtext"),
        _action("测算组合风险", "portfoliorisk"),
    ]
    if side == "sell":
        next_actions = [
            _action("在债券计算器中复核", "bondcalc"),
            _action("测算组合风险", "portfoliorisk"),
            _action("生成结算文本", "settlementtext"),
        ]
    steps = [
        _step("债券定价与风险指标", "bondcalc", "按条款与报价求解净价/全价、应计利息、YTM、修正久期、凸性、DV01 与持有期情景"),
        _step("利率情景压力测试", "bondcalc", "自动计算 -50/-25/0/+25/+50bp 收益率变动下的持有期合计"),
        _step("规则核对与结论", "workflow", "按收益率门槛、持有期票息、久期匹配与基准利差逐项核对，输出买入/卖出复核提示"),
    ]
    return _envelope(wf, verdict=verdict, metrics=metrics, checks=checks, tables=tables,
                     text_blocks=[{"title": "交易核对摘要（可复制）", "text": summary_text}],
                     steps=steps, next_actions=next_actions,
                     warnings=list(base.get("warnings") or []), notes=_BOND_DECISION_NOTES)


# ---------------------------------------------------------------------------
# 2) 单券报价与结算
# ---------------------------------------------------------------------------

_QUOTE_SECTIONS = [
    {"title": "标的与债券条款", "desc": "录入债券条款、结算日与票面信息。", "fields": _bond_terms_fields()},
    {"title": "交易与报价", "desc": "报价可按到期收益率或净价输入；工作流自动换算另一口径并计算结算金额。", "fields": [
        select_field("side", "交易方向", [("buy", "买入"), ("sell", "卖出")], "buy"),
        field("notional", "交易面额（万元）", "number", default=10000, step=1, required=True),
        select_field("mode", "报价输入方式", [("yield", "按到期收益率报价"), ("price", "按净价报价")], "yield"),
        field("ytm", "到期收益率（%）", "number", default=2.30, step=0.01, hint="按收益率报价时使用"),
        field("clean_price", "净价（按净价报价时使用）", "number", default=100.00, step=0.0001),
        field("counterparty", "交易对手（可选）", "text", default=""),
    ]},
]

_QUOTE_NOTES = [
    "工作流自动调用原生「债券计算器」，按报价方向换算净价/全价/YTM 与应计利息，再按“结算金额 = 面额 × 全价 ÷ 100”生成结算金额和要素卡片。",
    "结算金额未扣交易费用、税费与可能的净额清算调整；实际结算以成交单、托管机构规则和 T+0/T+1 约定为准。",
    "示例数据仅用于演示，不代表真实债券或报价。",
]


def _run_quote_settlement(payload: dict) -> dict:
    wf = _SPECS["quote_settlement"]
    side = str(payload.get("side") or "buy").strip()
    if side not in ("buy", "sell"):
        raise ToolError("交易方向只能是买入或卖出")
    mode = str(payload.get("mode") or "yield").strip()
    if mode not in ("yield", "price"):
        raise ToolError("报价输入方式只能是收益率或净价")
    notional = to_float(payload.get("notional"), "交易面额")
    if notional <= 0:
        raise ToolError("交易面额必须大于 0")
    face = to_float(payload.get("face", 100), "面值")
    if mode == "yield":
        ytm_input = to_float(payload.get("ytm"), "到期收益率")
        clean_input = opt_float(payload.get("clean_price")) or 100.0
    else:
        clean_input = to_float(payload.get("clean_price"), "净价")
        ytm_input = opt_float(payload.get("ytm"))
        ytm_input = 0.0 if ytm_input is None else float(ytm_input)

    base_payload = {
        "face": face, "coupon": to_float(payload.get("coupon"), "票面利率"),
        "frequency": str(payload.get("frequency") or "1"),
        "maturity": payload.get("maturity"), "settle": payload.get("settle"),
        "day_count": str(payload.get("day_count") or "ACT/ACT"),
        "mode": mode, "ytm": ytm_input, "clean_price": clean_input,
        "position": notional, "horizon_days": 0, "funding_rate": 0.0, "yield_change_bp": 0.0,
    }
    base = _call_tool("bondcalc", base_payload)
    mm = _metrics_map(base)
    ytm = _num_metric(mm, "到期收益率")
    clean = _num_metric(mm, "净价")
    dirty = _num_metric(mm, "全价")
    accrued = _num_metric(mm, "应计利息")
    modified = _num_metric(mm, "修正久期")
    convexity = _num_metric(mm, "凸性")
    dv01 = _num_metric(mm, "DV01（持仓）")
    if None in (ytm, clean, dirty, accrued):
        raise ToolError("债券计算器返回的净价、全价、应计利息或 YTM 缺失")
    amount_wan = notional * dirty / 100.0
    amount_yi = amount_wan / 10000.0
    price_diff = dirty - (clean + accrued)
    side_label = "买入" if side == "buy" else "卖出"
    code = str(payload.get("bond_code") or "").strip()
    name = str(payload.get("bond_name") or "").strip()
    counterparty = str(payload.get("counterparty") or "").strip()
    settle = str(payload.get("settle") or "")
    day_count = str(payload.get("day_count") or "ACT/ACT")

    checks = [
        _check("identity", "全价与净价、应计利息勾稽", "good" if abs(price_diff) <= 0.01 else "bad",
               f"全价 {dirty:.4f} = 净价 {clean:.4f} + 应计利息 {accrued:.4f}（差 {price_diff:+.4f} 元/百元）",
               "全价 = 净价 + 应计利息"),
        _check("settlement", "结算金额与方向", "neutral",
               f"{side_label}：结算金额 {amount_wan:,.2f} 万元（{amount_yi:.4f} 亿元）= 面额 {notional:g} 万元 × 全价 {dirty:.4f} ÷ 100；"
               + ("买方需准备资金" if side == "buy" else "卖方预计回笼资金") + "，未含费用与税费",
               "面额 × 全价 ÷ 100"),
        _check("quote", "报价口径", "neutral",
               (f"按到期收益率 {ytm:.4f}% 计算" if mode == "yield" else f"按净价 {clean:.4f} 反推到期收益率 {ytm:.4f}%")
               + f"；修正久期 {modified:.2f} 年；凸性 {convexity:.2f}；DV01（持仓）{dv01:,.2f} 万元/bp",
               "收益率 ↔ 净价自动换算"),
    ]
    verdict = {
        "label": f"{side_label}结算要素已生成",
        "tone": "neutral",
        "summary": f"{side_label} {notional:g} 万元：净价 {clean:.4f}，全价 {dirty:.4f}，应计利息 {accrued:.4f}，到期收益率 {ytm:.4f}%，结算金额 {amount_wan:,.2f} 万元。",
    }
    metrics = [
        {"label": "到期收益率", "value": fmt(ytm, 4), "unit": "%"},
        {"label": "净价", "value": fmt(clean, 4), "unit": "元"},
        {"label": "全价", "value": fmt(dirty, 4), "unit": "元"},
        {"label": "应计利息", "value": fmt(accrued, 4), "unit": "元"},
        {"label": "结算金额（万元）", "value": fmt(amount_wan), "unit": "万元"},
        {"label": "结算金额（亿元）", "value": fmt(amount_yi, 4), "unit": "亿元"},
        {"label": "修正久期", "value": fmt(modified, 4), "unit": "年"},
        {"label": "凸性", "value": fmt(convexity, 4), "unit": ""},
        {"label": "DV01（持仓）", "value": fmt(dv01), "unit": "万元/bp"},
    ]
    tables = list(base.get("tables") or [])
    ident = " ".join(x for x in (code, name) if x) or "示例债券"
    text = "\n".join([
        f"{side_label} {ident}",
        f"面额：{notional:g} 万元 | 净价：{clean:.4f} | 全价：{dirty:.4f} | 应计利息：{accrued:.4f}",
        f"到期收益率：{ytm:.4f}% | 结算日：{settle} | 计息基准：{day_count}",
        f"结算金额：{amount_wan:,.2f} 万元（{amount_yi:.4f} 亿元）",
        f"交易对手：{counterparty or '—'}",
    ])
    steps = [
        _step("债券定价与应计利息", "bondcalc", "根据交易方向与报价输入换算净价/全价、应计利息与到期收益率"),
        _step("结算金额与要素文本", "workflow", "按面额 × 全价 ÷ 100 计算结算金额，生成可复制交易要素"),
    ]
    next_actions = [
        _action("在债券计算器中复核", "bondcalc"),
        _action("生成标准报价行", "quoteline"),
        _action("生成结算金额文本", "settlementtext"),
    ]
    return _envelope(wf, verdict=verdict, metrics=metrics, checks=checks, tables=tables,
                     text_blocks=[{"title": "交易要素（可复制）", "text": text}],
                     steps=steps, next_actions=next_actions,
                     warnings=list(base.get("warnings") or []), notes=_QUOTE_NOTES)


# ---------------------------------------------------------------------------
# 3) 持仓风险与调仓复核
# ---------------------------------------------------------------------------

_PORTFOLIO_COLUMNS = [
    {"key": "code", "label": "代码", "type": "text", "aliases": ["债券代码"]},
    {"key": "name", "label": "名称", "type": "text", "aliases": ["债券简称", "简称"]},
    {"key": "market_value", "label": "市值(万元)", "type": "number", "aliases": ["市值", "市值（万元）"]},
    {"key": "modified_duration", "label": "修正久期", "type": "number", "aliases": ["久期", "修正久期(年)"]},
    {"key": "rating", "label": "评级", "type": "text", "aliases": ["主体评级", "债项评级"]},
    {"key": "industry", "label": "行业", "type": "text", "aliases": ["行业分类"]},
]

_PORTFOLIO_SAMPLE = [
    {"code": "2405253.IB", "name": "24浙江债07", "market_value": 5000, "modified_duration": 7.20, "rating": "AAA", "industry": "地方政府债"},
    {"code": "102683905.IB", "name": "26上饶产投MTN001", "market_value": 3000, "modified_duration": 3.10, "rating": "AA+", "industry": "城投"},
    {"code": "212480001.IB", "name": "26宁波银行债01", "market_value": 2000, "modified_duration": 2.80, "rating": "AAA", "industry": "金融"},
    {"code": "012480090.IB", "name": "26中石化SCP004", "market_value": 1500, "modified_duration": 0.80, "rating": "AAA", "industry": "产业"},
    {"code": "102280012.IB", "name": "26杭城投MTN002", "market_value": 1000, "modified_duration": 4.60, "rating": "AA+", "industry": "城投"},
]

_PORTFOLIO_SECTIONS = [
    {"title": "复核参数", "desc": "目标久期与限额由你设定；规则按明示阈值给出调仓复核提示。", "fields": [
        field("shock_bp", "利率情景（bp）", "number", default=25, step=1, required=True),
        field("target_duration", "目标组合修正久期（年，0=跳过）", "number", default=5.0, step=0.1),
        field("duration_tolerance", "久期容忍区间（±年）", "number", default=0.3, step=0.05),
        field("max_position_pct", "单券市值占比上限（%）", "number", default=30, step=1, required=True),
        field("max_low_rating_pct", "非 AAA 占比上限（%）", "number", default=35, step=1, required=True),
    ]},
    {"title": "持仓明细", "desc": "市值单位万元，久期为修正久期（年）；支持手工增删行或从 Excel/CSV 导入。", "fields": [
        field("holdings", "持仓", "table", min_rows=1, columns=_PORTFOLIO_COLUMNS,
              default_rows=copy.deepcopy(_PORTFOLIO_SAMPLE), **{"import": True}),
    ]},
]

_PORTFOLIO_NOTES = [
    "工作流调用原生「组合风险快照」，计算总市值、加权修正久期、总 DV01、利率情景区与评级/行业分布，再按阈值核对目标久期、单券集中度和非 AAA 占比。",
    "调仓提示为规则化复核清单，不构成投资建议；实际调仓需结合信用研究、流动性、授权限额与合规要求执行，工作流不自动下单。",
    "组合 DV01 与情景损益按一阶久期近似；目标是组合修正久期，非总资产/杠杆目标。示例持仓仅用于演示。",
]


def _run_portfolio_review(payload: dict) -> dict:
    wf = _SPECS["portfolio_review"]
    shock = to_float(payload.get("shock_bp"), "利率情景")
    if shock <= 0:
        raise ToolError("利率情景须为正数（bp）")
    target = opt_float(payload.get("target_duration")) or 0.0
    tol = opt_float(payload.get("duration_tolerance"))
    tol = 0.3 if tol is None else max(0.0, float(tol))
    max_pos = to_float(payload.get("max_position_pct"), "单券集中度上限")
    max_low = to_float(payload.get("max_low_rating_pct"), "非 AAA 占比上限")
    for label, value in (("单券集中度上限", max_pos), ("非 AAA 占比上限", max_low)):
        if value < 0 or value > 100:
            raise ToolError(f"{label}须介于 0 和 100 之间")
    raw_holdings = payload.get("holdings") if isinstance(payload.get("holdings"), list) else []
    base = _call_tool("portfoliorisk", {"shock_bp": shock, "holdings": raw_holdings})
    mm = _metrics_map(base)
    total = _num_metric(mm, "总市值") or 0.0
    weighted = _num_metric(mm, "加权修正久期")
    dv01 = _num_metric(mm, "总 DV01")
    up_pnl = None
    down_pnl = None
    for label in mm:
        if label.startswith("利率 +"):
            up_pnl = _num_metric(mm, label)
        elif label.startswith("利率 -"):
            down_pnl = _num_metric(mm, label)
    if weighted is None or total <= 0:
        raise ToolError("组合风险快照返回的总市值或加权久期缺失")

    effective = []
    for row in raw_holdings:
        if not isinstance(row, dict):
            continue
        try:
            mv = float(str(row.get("market_value", "")).replace(",", ""))
            dur = float(str(row.get("modified_duration", "")).replace(",", ""))
        except ValueError:
            continue
        if mv > 0 and dur >= 0:
            effective.append({
                "code": str(row.get("code") or ""), "name": str(row.get("name") or "").strip(),
                "market_value": mv, "modified_duration": dur,
                "rating": str(row.get("rating") or "").strip(), "industry": str(row.get("industry") or "").strip(),
            })
    if not effective or total <= 0:
        raise ToolError("未找到有效持仓")
    for row in effective:
        row["weight"] = row["market_value"] / total * 100.0
    by_weight = sorted(effective, key=lambda r: -r["market_value"])
    top = by_weight[0]
    max_weight = top["weight"]
    low_value = sum(r["market_value"] for r in effective if str(r["rating"]).strip().upper() != "AAA")
    low_pct = low_value / total * 100.0
    low_over = low_pct > max_low + 1e-9
    concentration_over = max_weight > max_pos + 1e-9
    duration_diff = (weighted - target) if target > 0 else None
    duration_ok = True if target <= 0 else abs(weighted - target) <= tol + 1e-9

    checks = []
    if target > 0:
        checks.append(_check("duration", "目标久期核对", "good" if duration_ok else "bad",
                             f"加权修正久期 {weighted:.4f} 年 vs 目标 {target:.2f}±{tol:.2f} 年，偏离 {duration_diff:+.2f} 年",
                             "|组合久期 − 目标| ≤ 容忍区间 → 通过"))
    else:
        checks.append(_check("duration", "目标久期核对", "neutral", "目标久期未设置（0 或留空），跳过", "可选口径"))
    checks.append(_check("concentration", "单券集中度", "good" if not concentration_over else "bad",
                         f"最大单券 {top.get('name') or top.get('code') or '未命名'} 市值占比 {max_weight:.2f}% vs 上限 {max_pos:g}%",
                         "单券占比 ≤ 上限 → 通过"))
    checks.append(_check("rating", "非 AAA / 未评级占比", "good" if not low_over else "bad",
                         f"非 AAA 市值 {low_value:,.2f} 万元，占比 {low_pct:.2f}% vs 上限 {max_low:g}%",
                         "非 AAA（AA+ 及以下或未评级）占比 ≤ 上限 → 通过"))
    checks.append(_check("shock", "利率情景", "neutral",
                         f"利率 +{shock:g}bp 情景损益 {up_pnl if up_pnl is not None else '—'} 万元；-{shock:g}bp 情景损益 {down_pnl if down_pnl is not None else '—'} 万元；总 DV01 {dv01 if dv01 is not None else '—'} 万元/bp",
                         "一阶久期近似，仅作情景参考"))

    issues: list[str] = []
    tips_overall: list[str] = []
    if target > 0 and not duration_ok:
        direction = "高于目标上限" if duration_diff > 0 else "低于目标下限"
        issues.append(f"组合久期{direction} {abs(duration_diff):.2f} 年")
        if duration_diff > 0:
            tips_overall.append("组合久期高于目标：可考虑减持/低配长久期券，或用国债期货/利率互换等工具对冲（按授权与限额执行）。")
        else:
            tips_overall.append("组合久期低于目标：可考虑增配长久期利率债/高等级信用债，或用相关衍生品调整久期敞口（按授权与限额执行）。")
    if concentration_over:
        names = "、".join(f"{r.get('name') or r.get('code') or '未命名'}({r['weight']:.1f}%)" for r in by_weight if r["weight"] > max_pos + 1e-9)
        issues.append(f"单券集中度超上限（{max_weight:.2f}% > {max_pos:g}%）")
        tips_overall.append(f"单券集中度超上限：{names}；可考虑分批减持至上限内，分散至同评级、同久期的其他券。")
    if low_over:
        issues.append(f"非 AAA 占比超上限（{low_pct:.2f}% > {max_low:g}%）")
        tips_overall.append("非 AAA / 未评级占比高于设定上限：可考虑减持低评级个券、增配高等级利率债/AAA 信用债，并复核内部信用额度。")

    if issues:
        verdict = {"label": "需要调仓复核", "tone": "watch",
                   "summary": "触发项：" + "；".join(issues) + "。按下方个券与组合提示评估增配、减持或对冲；实际执行需结合信用与限额复核。"}
    else:
        verdict = {"label": "结构在设定限额内", "tone": "good",
                   "summary": "组合加权久期、单券集中度与非 AAA 占比均在设定范围内；继续按限额与市场变化监控。"}

    enrich_rows = []
    for row in by_weight:
        tips = []
        if row["weight"] > max_pos + 1e-9:
            tips.append("超单券集中度上限：考虑分批减持/分散")
        if str(row["rating"]).strip().upper() != "AAA":
            if not str(row["rating"]).strip():
                tips.append("评级缺失：补充内部评级/复核信用")
            elif low_over:
                tips.append("低评级占比超限：复核信用敞口，可考虑减持")
            else:
                tips.append("评级低于 AAA：持续跟踪信用")
        if target > 0 and not duration_ok:
            if duration_diff > 0 and row["modified_duration"] >= weighted:
                tips.append("长久期贡献较大：可纳入减持/对冲候选")
            elif duration_diff < 0 and row["modified_duration"] <= weighted:
                tips.append("短久期贡献较大：可考虑置换拉长久期")
        enrich_rows.append({
            "code": row["code"], "name": row["name"], "mv": fmt(row["market_value"]),
            "weight": fmt(row["weight"]), "duration": fmt(row["modified_duration"], 4),
            "rating": row["rating"], "tips": "；".join(tips) if tips else "正常",
        })
    enriched_table = {
        "title": "持仓与个券复核提示",
        "columns": [
            {"key": "code", "label": "代码"}, {"key": "name", "label": "名称"},
            {"key": "mv", "label": "市值(万元)", "align": "right"},
            {"key": "weight", "label": "占比(%)", "align": "right"},
            {"key": "duration", "label": "修正久期", "align": "right"},
            {"key": "rating", "label": "评级"}, {"key": "tips", "label": "复核提示"},
        ],
        "rows": enrich_rows,
        "note": "“正常”表示未触发本次设定阈值；不代表无信用、流动性或估值风险。",
    }
    other_tables = [t for t in (base.get("tables") or []) if isinstance(t, dict) and t.get("title") not in ("持仓明细", "前五大持仓")]
    tables = [enriched_table] + other_tables

    extras = [
        {"label": "单券最高占比（%）", "value": fmt(max_weight), "unit": "%"},
        {"label": "非AAA占比（%）", "value": fmt(low_pct), "unit": "%"},
    ]
    if target > 0 and duration_diff is not None:
        extras.insert(0, {"label": "目标久期偏离（年）", "value": f"{duration_diff:+.2f}", "unit": "年"})
    metrics = list(base.get("metrics") or []) + extras

    tip_lines = [
        f"【{wf['name']}】{verdict['label']}",
        f"组合总市值 {total:,.2f} 万元；加权修正久期 {weighted:.4f} 年；总 DV01 {dv01 if dv01 is not None else '—'} 万元/bp；利率 ±{shock:g}bp 情景损益约 {up_pnl if up_pnl is not None else '—'} / {down_pnl if down_pnl is not None else '—'} 万元。",
        f"单券最高占比 {max_weight:.2f}%（上限 {max_pos:g}%）；非 AAA 占比 {low_pct:.2f}%（上限 {max_low:g}%）。",
    ]
    tip_lines += [f"• {tip}" for tip in (tips_overall or ["当前无需仅因本规则发起调仓；继续跟踪估值、信用与流动性变化。"])]
    tip_lines.append("说明：规则化复核清单，不构成投资建议，不自动下单。")
    steps = [
        _step("组合风险快照", "portfoliorisk", "按持仓市值、修正久期、评级与行业计算加权久期、总 DV01、集中度与利率情景"),
        _step("限额与调仓复核", "workflow", "对比目标久期、单券集中度与非 AAA 占比，生成组合与个券复核提示"),
    ]
    next_actions = [
        _action("打开组合风险快照", "portfoliorisk"),
        _action("用债券计算器评估个券", "bondcalc"),
        _action("测算国债期货对冲", "futuresbasis"),
    ]
    return _envelope(wf, verdict=verdict, metrics=metrics, checks=checks, tables=tables,
                     text_blocks=[{"title": "调仓复核提示（规则生成，可复制）", "text": "\n".join(tip_lines)}],
                     steps=steps, next_actions=next_actions,
                     warnings=list(base.get("warnings") or []), notes=_PORTFOLIO_NOTES)


# ---------------------------------------------------------------------------
# registry
# ---------------------------------------------------------------------------

_RESEARCH_BOND = {
    "basis": "现券交易方式与交易时间参考中国货币网；估值与收益率曲线参考中债编制说明；久期/凸性/持有收益与信用利差框架参考 CFA Institute 与公开卖方研究。",
    "sources": [
        "https://www.chinamoney.com.cn/chinese/mgbbcphjy/",
        "https://www.chinamoney.com.cn/chinese/bbzqscjbgz/20260403/3309686.html",
        "https://valuation.chinabond.com.cn/cbweb-mn/int/int_main?locale=zh_CN",
        "https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/overview-fixed-income-portfolio-management",
    ],
}
_RESEARCH_PORTFOLIO = {
    "basis": "交易前/中/后台职责与限额核对参考基金业协会《证券基金经营机构债券投资交易业务内控指引》及银行间市场自律规则；组合风险指标参考 CFA 固定收益组合管理。",
    "sources": [
        "https://www.amac.org.cn/xwfb/hydt/202005/t20200511_18803.html",
        "https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/overview-fixed-income-portfolio-management",
        "https://www.chinamoney.com.cn/chinese/mgbbcphjy/",
    ],
}

_SPECS: dict[str, dict] = {
    "bond_decision": _spec(
        wid="bond_decision", name="单券交易决策", en="BOND TRADE REVIEW",
        tagline="选一只债，先算清收益、久期、DV01 与持有收益，再决定要不要买/卖",
        desc="输入债券条款、报价方向与门槛参数，自动调用债券计算器算出净价/全价、YTM、修正久期、凸性、DV01、持有期票息与资金成本，并追加 ±25/±50bp 情景和买入/卖出核对结论。",
        group="交易决策", priority="high", icon="trending", submit_label="运行交易决策",
        sections=_BOND_DECISION_SECTIONS,
        outputs_preview=["收益率门槛差", "净价 / 全价", "YTM / 修正久期 / 凸性", "DV01（持仓）", "持有期票息与资金成本", "±25 / ±50bp 情景", "买入 / 卖出复核结论"],
        ports={"inputs": [{"key": "bond", "label": "债券条款与报价", "source": "manual", "hint": "手工录入；可接入 iFinD/Wind/内部系统后带入"}],
               "outputs": [{"key": "decision", "label": "指标卡 + 规则核对 + 情景表 + 可复制摘要", "api": "POST /api/workflows/bond_decision/run"}]},
        research=_RESEARCH_BOND, notes=_BOND_DECISION_NOTES,
    ),
    "quote_settlement": _spec(
        wid="quote_settlement", name="单券报价与结算", en="QUOTE TO SETTLEMENT",
        tagline="收益率与净价互转，自动算结算金额，生成可直接复制的交易要素",
        desc="输入债券条款、方向、面额与报价（收益率或净价），自动完成净价/全价/应计/YTM 换算、久期/DV01 展示、结算金额计算与交易要素卡片。",
        group="交易执行", priority="high", icon="fileCheck", submit_label="生成报价与结算要素",
        sections=_QUOTE_SECTIONS,
        outputs_preview=["净价 / 全价 / 应计利息", "YTM（收益率 ↔ 净价）", "修正久期 / 凸性 / DV01", "结算金额（万元 / 亿元）", "未来现金流表", "可复制交易要素"],
        ports={"inputs": [{"key": "quote", "label": "债券条款与报价方向/数值", "source": "manual", "hint": "手工录入；可接入内部报价/成交接口"}],
               "outputs": [{"key": "settlement", "label": "结算金额 + 交易要素 + 现金流表", "api": "POST /api/workflows/quote_settlement/run"}]},
        research=_RESEARCH_BOND, notes=_QUOTE_NOTES,
    ),
    "portfolio_review": _spec(
        wid="portfolio_review", name="持仓风险与调仓复核", en="PORTFOLIO RISK REVIEW",
        tagline="组合久期、DV01、集中度一键体检，多个券自动给出增配/减持线索",
        desc="导入或录入持仓，自动调用组合风险快照计算加权久期、总 DV01、利率情景与评级/行业分布，并对照目标久期、单券集中度和非 AAA 占比生成调仓复核提示。",
        group="组合管理", priority="medium", icon="shield", submit_label="生成组合复核",
        sections=_PORTFOLIO_SECTIONS,
        outputs_preview=["总市值 / 加权久期", "总 DV01 / ±利率情景", "单券集中度 / 非AAA占比", "评级 / 行业分布", "个券复核提示", "组合调仓建议"],
        ports={"inputs": [{"key": "holdings", "label": "持仓表（代码/名称/市值/久期/评级/行业）", "source": "manual_or_import", "hint": "手工录入、Excel/CSV 导入或接入 OMS/持仓接口"}],
               "outputs": [{"key": "rebalance", "label": "风险指标 + 限额核对 + 个券/组合调仓提示", "api": "POST /api/workflows/portfolio_review/run"}]},
        research=_RESEARCH_PORTFOLIO, notes=_PORTFOLIO_NOTES,
    ),
}

_RUNNERS = {
    "bond_decision": _run_bond_decision,
    "quote_settlement": _run_quote_settlement,
    "portfolio_review": _run_portfolio_review,
}


def list_workflows() -> list[dict]:
    out = []
    for spec in _SPECS.values():
        item = {key: copy.deepcopy(spec[key]) for key in (
            "id", "name", "en", "tagline", "desc", "group", "priority", "icon",
            "outputsPreview", "ports", "research", "submitLabel",
        )}
        out.append(item)
    return out


def get_workflow(workflow_id: str) -> dict:
    if workflow_id not in _SPECS:
        raise KeyError(f"未知工作流：{workflow_id}")
    return copy.deepcopy(_SPECS[workflow_id])


def run_workflow(workflow_id: str, payload: dict | None) -> dict:
    if workflow_id not in _SPECS:
        raise KeyError(f"未知工作流：{workflow_id}")
    try:
        result = _RUNNERS[workflow_id](payload if isinstance(payload, dict) else {})
    except ToolError as exc:
        return {"ok": False, "workflowId": workflow_id, "error": str(exc)}
    except ValueError as exc:
        return {"ok": False, "workflowId": workflow_id, "error": str(exc)}
    except Exception as exc:  # noqa: BLE001 - keep API contract stable
        return {"ok": False, "workflowId": workflow_id, "error": f"工作流执行异常：{type(exc).__name__}: {exc}"}
    if not isinstance(result, dict):
        return {"ok": False, "workflowId": workflow_id, "error": "工作流返回格式异常"}
    result.setdefault("ok", True)
    return result
