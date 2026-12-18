"""结算金额文本输出（V2 原生实现）。"""

from __future__ import annotations

import re
import unicodedata
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from .common import ToolError, defaults_from_sections, field, output_text

YI = Decimal("100000000")
WAN = Decimal("10000")
_BRACKETS = str.maketrans({"(": None, ")": None, "（": None, "）": None})
_BUY_TOTAL_RE = re.compile(
    r"买入总额\s*[（(]?\s*元?\s*[)）]?\s*[:：]?\s*([0-9][0-9,]*(?:\.[0-9]+)?)"
)
_MAX_DECIMALS = 12

SAMPLE_QUOTE = "(4.23Y  2528003.IB  25江苏债18  1.628  2E  11月12日+1  华泰证券 出给 招商银行)"
SAMPLE_WIND = "万得持有期计算器（示例）\n买入总额\n204,429,200.00"


def normalize_quote(text: str) -> str:
    quote = (text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    return quote.translate(_BRACKETS).strip()


def extract_buy_total(text: str) -> Decimal | None:
    normalized = unicodedata.normalize("NFKC", text or "")
    match = _BUY_TOTAL_RE.search(normalized)
    if not match:
        return None
    try:
        return Decimal(match.group(1).replace(",", ""))
    except InvalidOperation:
        return None


def _quantize(value: Decimal, digits: int) -> str:
    quantum = Decimal(1).scaleb(-digits)
    return format(value.quantize(quantum, rounding=ROUND_HALF_UP), "f")


def _significant_digits(text: str) -> int:
    digits = text.lstrip("-").replace(".", "").lstrip("0")
    return len(digits)


def format_amount(amount: Decimal) -> str:
    if amount < 0:
        return "-" + format_amount(-amount)
    if amount == 0:
        return "0.00万元"
    if amount >= YI:
        value, unit, digits = amount / YI, "亿元", 4
    else:
        value, unit, digits = amount / WAN, "万元", 2
    text = _quantize(value, digits)
    while _significant_digits(text) < 5 and digits < _MAX_DECIMALS:
        digits += 1
        text = _quantize(value, digits)
    return f"{text}{unit}"


def compose(quote: str, wind: str) -> dict:
    cleaned = normalize_quote(quote if isinstance(quote, str) else "")
    if not cleaned:
        raise ToolError("请先粘贴询价行（括号会一并去掉）")
    amount = extract_buy_total(wind if isinstance(wind, str) else "")
    if amount is None:
        raise ToolError("未识别到买入总额：请确认粘贴的是万得持有期计算器结果，且包含「买入总额」一行")
    amount_text = format_amount(amount)
    return {
        "output": f"{cleaned}\n结算金额：{amount_text}",
        "amount": format(amount, "f"),
        "amountDisplay": format(amount, ",.2f"),
        "amountText": amount_text,
    }


SPEC = {
    "id": "settlementtext",
    "name": "结算金额文本输出",
    "en": "SETTLEMENT",
    "desc": "询价行 + 持有期结果 → 带结算金额的成交文本",
    "group": "二级交易",
    "priority": "high",
    "icon": "coins",
    "intro": "粘贴询价行与万得持有期计算器结果（买入总额那一行），生成可直接发送的成交文本与结算金额。",
    "submitLabel": "生成成交文本",
    "sections": [
        {"title": "询价行", "desc": "整行原样粘贴，全角/半角括号会被去掉，其余字符保持不变。", "fields": [
            field("quote", "询价行", "textarea", rows=3, required=True, placeholder="(4.23Y  2528003.IB  25江苏债18  1.628  2E  11月12日+1  华泰证券 出给 招商银行)"),
        ]},
        {"title": "万得持有期计算器结果", "desc": "只抓「买入总额」后面紧挨着的数字；抓不到不猜数。", "fields": [
            field("wind", "万得结果文本", "textarea", rows=8, required=True, placeholder="万得持有期计算器（示例）\n买入总额\n204,429,200.00"),
        ]},
    ],
    "notes": ["≥1 亿用亿元（4 位小数）；<1 亿用万元（2 位小数）；有效数字不足 5 位时自动加小数位。", "只做本地文本处理：不识别债券要素、不算净价、不联网。"],
}


def defaults() -> dict:
    return defaults_from_sections(SPEC["sections"])


def sample() -> dict:
    return {"quote": SAMPLE_QUOTE, "wind": SAMPLE_WIND}


def run(payload: dict) -> dict:
    quote = str(payload.get("quote") or "")
    wind = str(payload.get("wind") or "")
    res = compose(quote, wind)
    metrics = [
        {"label": "结算金额", "value": res["amountText"]},
        {"label": "买入总额（元）", "value": res["amountDisplay"]},
    ]
    return {
        "text": res["output"],
        "textBlocks": [{"title": "成交文本", "text": res["output"], "copy": True}],
        "metrics": metrics,
        "warnings": [],
        "outputs": [output_text("成交文本.txt", res["output"])],
    }
