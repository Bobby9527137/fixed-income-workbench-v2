"""交易要素提取（V2 原生实现）：聊天/邮件交易文本 → 结构化台账 + Excel。"""

from __future__ import annotations

import re
import unicodedata

from .common import ToolError, defaults_from_sections, field, fmt, output_xlsx

SAMPLE_TEXT = """买入 102683905.IB 26上饶产投MTN001 5000万 2.35% T+1 江城银行
卖出 102683800.IB 26杭州城建MTN002 3000万 净价100.12 T+0 龙头证券
买入 26宁波银行债01 2000万 1.95% T+1 华信信托
卖出 102280012.IB 26杭城投MTN002 1500万 净价100.45 T+2 中金基金
买入 012480090.IB 26中石化SCP004 8000万 2.00% T+0 国泰保险资管"""

CODE_RE = re.compile(r"(?<![A-Za-z0-9])(\d{6,9})(?:\.(IB|SH|SZ|BJ))?(?![A-Za-z0-9])", re.IGNORECASE)
AMOUNT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(万亿|亿元|亿|万元|万)")
PRICE_RE = re.compile(r"(?:净价|价格)\s*[:：]?\s*(\d+(?:\.\d+)?)")
YIELD_RE = re.compile(r"(\d+(?:\.\d+)?)\s*%")
SETTLE_RE = re.compile(r"\bT\s*\+\s*\d+\b|\b\d{1,2}\s*[-/月]\s*\d{1,2}\s*日?\b", re.IGNORECASE)
CP_RE = re.compile(r"([\u4e00-\u9fa5A-Za-z]{2,20}(?:农商行|城商行|银行|证券|基金|信托|资管|保险))")
NAME_RE = re.compile(r"\d{2}(?=[\u4e00-\u9fa5A-Za-z0-9]*[\u4e00-\u9fa5])[\u4e00-\u9fa5A-Za-z0-9]+")

SPEC = {
    "id": "tradeextract",
    "name": "交易要素提取",
    "en": "TRADE EXTRACT",
    "desc": "交易聊天文本 → 结构化台账 + Excel",
    "group": "二级交易",
    "priority": "medium",
    "icon": "list",
    "intro": "把一行一笔的交易聊天粘贴进来，自动拆出方向、债券代码/简称、金额、收益率/净价、结算方式与对手方。",
    "submitLabel": "提取交易要素",
    "sections": [
        {"title": "交易文本", "desc": "一行一笔；金额支持 万/亿 单位并统一换算为万元；收益率与净价按原文识别。", "fields": [
            field("text", "交易文本（一行一笔）", "textarea", rows=10, required=True,
                  placeholder="买入 102683905.IB 26上饶产投MTN001 5000万 2.35% T+1 江城银行"),
        ]},
    ],
    "notes": ["金额统一换算成万元；收益率和净价按原文识别，未做取舍；未识别的字段留空并提示。"],
}


def defaults() -> dict:
    return defaults_from_sections(SPEC["sections"])


def sample() -> dict:
    return {"text": SAMPLE_TEXT}


def _parse_line(raw: str) -> dict:
    line = unicodedata.normalize("NFKC", raw).strip()
    line = re.sub(r"\s+", " ", line)
    row = {"direction": "", "code": "", "name": "", "amount": "", "yield": "", "price": "",
           "settlement": "", "counterparty": "", "raw": raw.strip(), "warnings": []}
    if not line:
        return row
    if re.search(r"买入|买", line):
        row["direction"] = "买入"
    elif re.search(r"卖出|卖", line):
        row["direction"] = "卖出"

    m = CODE_RE.search(line)
    if m:
        row["code"] = m.group(1) + (("." + m.group(2).upper()) if m.group(2) else "")
        line = line[: m.start()] + " " + line[m.end():]

    m = AMOUNT_RE.search(line)
    if m:
        value = float(m.group(1))
        unit = m.group(2)
        amount = value * 10000 if unit in ("亿", "亿元", "万亿") else value
        if unit == "万亿":
            amount = value * 100000000
        row["amount"] = fmt(amount)
        line = line[: m.start()] + " " + line[m.end():]

    m = PRICE_RE.search(line)
    if m:
        row["price"] = m.group(1)
        line = line[: m.start()] + " " + line[m.end():]

    m = YIELD_RE.search(line)
    if m:
        row["yield"] = m.group(1)
        line = line[: m.start()] + " " + line[m.end():]

    m = SETTLE_RE.search(line)
    if m:
        row["settlement"] = m.group(0).replace(" ", "")
        line = line[: m.start()] + " " + line[m.end():]

    # 先认债券简称，再认对手方：避免「26宁波银行债01」里的“银行”被当成对手方。
    names = list(NAME_RE.finditer(line))
    if names:
        best = max(names, key=lambda match: len(match.group(0)))
        row["name"] = best.group(0)
        line = line[: best.start()] + " " + line[best.end():]

    for cp in CP_RE.finditer(line):
        if cp.start() > 0 and line[cp.start() - 1].isdigit():
            continue
        row["counterparty"] = cp.group(1)
        break

    if not row["code"] and not row["name"]:
        row["warnings"].append("没有认出债券代码/简称")
    if not row["amount"]:
        row["warnings"].append("没有认出金额")
    if not row["direction"]:
        row["warnings"].append("没有认出买入/卖出")
    return row


def run(payload: dict) -> dict:
    text = str(payload.get("text") or "")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        raise ToolError("请至少粘贴一行交易文本")
    rows = [_parse_line(line) for line in lines]
    warnings = []
    for i, row in enumerate(rows, start=1):
        for w in row["warnings"]:
            warnings.append(f"第 {i} 行：{w}")

    def _sum(direction: str) -> float:
        total = 0.0
        for row in rows:
            if row["direction"] == direction and row["amount"]:
                total += float(row["amount"].replace(",", ""))
        return total

    buy_total, sell_total = _sum("买入"), _sum("卖出")
    parsed = sum(1 for row in rows if row["code"] or row["name"])
    metrics = [
        {"label": "文本行数", "value": str(len(rows)), "unit": "行"},
        {"label": "识别成功", "value": str(parsed), "unit": "行"},
        {"label": "买入合计", "value": fmt(buy_total), "unit": "万元"},
        {"label": "卖出合计", "value": fmt(sell_total), "unit": "万元"},
        {"label": "净买入", "value": fmt(buy_total - sell_total), "unit": "万元"},
    ]
    display_rows = [{k: row[k] for k in ("direction", "code", "name", "amount", "yield", "price", "settlement", "counterparty", "raw")} for row in rows]
    tables = [{
        "title": "交易台账",
        "columns": [
            {"key": "direction", "label": "方向"}, {"key": "code", "label": "代码"}, {"key": "name", "label": "名称"},
            {"key": "amount", "label": "金额(万元)", "align": "right"}, {"key": "yield", "label": "收益率(%)", "align": "right"},
            {"key": "price", "label": "净价", "align": "right"}, {"key": "settlement", "label": "结算"},
            {"key": "counterparty", "label": "对手方"}, {"key": "raw", "label": "原文"},
        ],
        "rows": display_rows,
        "note": "金额统一换算成万元；收益率和净价按原文识别，未做取舍。",
    }]
    outputs = [output_xlsx("交易台账.xlsx", [{
        "name": "交易台账",
        "columns": [
            {"key": "direction", "label": "方向", "width": 8}, {"key": "code", "label": "代码", "width": 16},
            {"key": "name", "label": "名称", "width": 24}, {"key": "amount", "label": "金额(万元)", "width": 14},
            {"key": "yield", "label": "收益率(%)", "width": 12}, {"key": "price", "label": "净价", "width": 10},
            {"key": "settlement", "label": "结算", "width": 10}, {"key": "counterparty", "label": "对手方", "width": 18},
            {"key": "raw", "label": "原文", "width": 50},
        ],
        "rows": display_rows,
    }])]
    return {"metrics": metrics, "tables": tables, "warnings": warnings, "outputs": outputs}
