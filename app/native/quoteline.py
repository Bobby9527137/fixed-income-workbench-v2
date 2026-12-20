"""报价要素生成（V2 原生实现）：交易行文本 + DM 截图 → 固定格式报价行。

纯标准库的文本解析/合并/拼装；截图识别通过可选 OCR 桥完成（OCR 只提供文本框，字段提取在本文件）。
"""

from __future__ import annotations

import base64
import re
from decimal import Decimal, ROUND_HALF_UP

from .common import ToolError, decode_b64_file, field as _field, output_text

FIELD_ORDER = ("term", "code", "name", "offering", "price", "volume", "rating_main", "rating_bond", "cbt", "coupon")
FIELD_LABELS = {
    "term": "剩余期限", "code": "债券代码", "name": "债券简称", "offering": "公募/私募", "price": "OFR 价格",
    "volume": "带量", "rating_main": "主体评级", "rating_bond": "债项评级", "cbt": "中债估值", "coupon": "票面利率",
}
OCR_FIRST = frozenset({"offering", "rating_main", "rating_bond", "cbt", "coupon"})

_FULL2HALF = {0xFF01 + i: chr(0x21 + i) for i in range(0x5E)}
_FULL2HALF.update({0x3000: " ", 0x3001: " ", 0x3002: " ", 0x2018: "'", 0x2019: "'", 0x201C: '"', 0x201D: '"',
                   0x2013: "-", 0x2014: "-", 0x2212: "-"})


def normalize_input(text: str) -> str:
    if not text:
        return ""
    s = str(text).translate(_FULL2HALF)
    for ch in ("\u200b", "\ufeff", "\u200e", "\u200f"):
        s = s.replace(ch, "")
    s = re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", s)
    s = re.sub(r"[\t\r\n]+", " ", s)
    s = re.sub(r"[，,；;、。|]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _tokens(text: str) -> list[str]:
    return [t for t in re.split(r"\s+", text) if t]


def _token_spans(text: str) -> list[tuple[str, int]]:
    return [(m.group(0), m.start()) for m in re.finditer(r"\S+", text)]


def _normalize_dash(value: str) -> str:
    v = (value or "").strip().replace("—", "-").replace("–", "-").replace("－", "-").replace("−", "-")
    if v in ("--", "-", "——", "无", "/", ""):
        return "--" if v else ""
    return v


_CODE_RE = re.compile(r"(?<![0-9A-Za-z])(\d{6,9}(?:\s*\.\s*(?:IB|SH|SZ|BJ|CF))?)(?![0-9A-Za-z])", re.IGNORECASE)
_BOND_SUFFIX_RE = re.compile(r"(SCP|MTN|CP|PPN|GN|PRN|次级|永续|转债|可转|私募债|公司债|企业债)", re.IGNORECASE)
_LABEL_WORDS = ("公募", "私募", "票面", "中债", "中证", "估值", "评级", "主体", "债项", "昨日", "今日", "带量", "价格",
                "代码", "简称", "期限", "剩余", "收益率", "净价", "全价", "流动性", "隐含")
_KEYWORDS = frozenset({"ofr", "of", "offer", "bid", "ofr价", "bid价", "卖", "买", "报", "报价", "万", "亿", "量", "w", "y", "d"})


def _looks_like_date(value: str) -> bool:
    if not re.fullmatch(r"\d{8}", value):
        return False
    y, m, d = int(value[:4]), int(value[4:6]), int(value[6:8])
    return 1990 <= y <= 2099 and 1 <= m <= 12 and 1 <= d <= 31


def normalize_code(value: str) -> str:
    if not value:
        return ""
    code = re.sub(r"\s*\.\s*", ".", str(value).strip())
    code = re.sub(r"\s+", "", code)
    return code.upper()


def find_code(text: str) -> str:
    text = normalize_input(text)
    if not text:
        return ""
    matches = [m.group(1) for m in _CODE_RE.finditer(text)]
    if not matches:
        return ""
    with_suffix = [m for m in matches if "." in m]
    pool = with_suffix or matches
    code = max(pool, key=lambda item: (len(item), item))
    code = normalize_code(code)
    if "." not in code and _looks_like_date(code):
        return ""
    return code


def _strip_code(text: str) -> str:
    cleaned = _CODE_RE.sub("", text or "").strip("()（）[]【】{}<>")
    return re.sub(r"\s+", "", cleaned)


def _name_score(raw: str, index: int, code_index) -> int:
    score = 0
    if re.match(r"^\d{2}[\u4e00-\u9fff]", raw):
        score += 5
    if _BOND_SUFFIX_RE.search(raw):
        score += 4
    if code_index is not None and abs(index - code_index) <= 1:
        score += 3
    if len(raw) >= 4:
        score += 1
    if raw.lower() in _KEYWORDS:
        score -= 10
    if raw in ("公募", "私募", "公开", "非公开"):
        score -= 10
    if any(w in raw for w in _LABEL_WORDS):
        score -= 8
    if re.fullmatch(r"[\d.]+", raw):
        score -= 10
    if not re.search(r"[\u4e00-\u9fff]", raw):
        score -= 20
    return score


def find_name(text: str) -> str:
    text = normalize_input(text)
    if not text:
        return ""
    tokens = _tokens(text)
    if not tokens:
        return ""
    code_index = None
    for idx, token in enumerate(tokens):
        if find_code(token):
            code_index = idx
            break
    best, best_score = "", -999
    for idx, token in enumerate(tokens):
        raw = _strip_code(token)
        if not raw:
            continue
        score = _name_score(raw, idx, code_index)
        if score > best_score:
            best_score, best = score, raw
    if best_score <= 0:
        return ""
    if not _BOND_SUFFIX_RE.search(best):
        for idx, token in enumerate(tokens):
            if _strip_code(token) != best:
                continue
            for neighbor in (idx - 1, idx + 1):
                if 0 <= neighbor < len(tokens):
                    part = _strip_code(tokens[neighbor])
                    if re.fullmatch(r"(SCP|MTN|CP|PPN|GN|PRN)\d{0,4}[A-Z]?", part, re.I):
                        return (best + part) if neighbor > idx else (part + best)
    return best


_TERM_RE = re.compile(r"(?<![0-9A-Za-z])(\d{1,3}(?:\.\d{1,3})?)\s*(D|Y|M|天|年|月)(?![0-9A-Za-z])", re.IGNORECASE)


def _format_term(number: str, unit: str) -> str:
    return f"{number}{unit.upper() if (unit or '').upper() in ('D', 'Y', 'M') else unit}"


def find_term(text: str) -> str:
    text = normalize_input(text)
    if not text:
        return ""
    m = _TERM_RE.search(text)
    return _format_term(m.group(1), m.group(2)) if m else ""


_PRICE_TOKEN_RE = re.compile(r"^(\d{1,3}(?:\.\d{1,4})?)(\*{0,3})$")
_VOLUME_TOKEN_RE = re.compile(r"^\d+(?:\.\d+)?\s*(?:w|W|万|萬|亿|億)$")


def _is_price_token(token: str) -> bool:
    return bool(_PRICE_TOKEN_RE.match(token or ""))


def _is_volume_token(token: str) -> bool:
    return bool(_VOLUME_TOKEN_RE.match(token or ""))


def _near_keyword(text: str, start: int, keywords, window: int = 12) -> bool:
    prefix = text[max(0, start - window):start].lower()
    return any(word.lower() in prefix for word in keywords)


def _format_price(value: str) -> str:
    try:
        return str(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    except Exception:  # noqa: BLE001
        return ""


def find_price(text: str) -> str:
    text = normalize_input(text)
    if not text:
        return ""
    candidates: list[tuple[int, int, str]] = []
    tokens = _token_spans(text)
    for idx, (token, start) in enumerate(tokens):
        m = _PRICE_TOKEN_RE.match(token)
        if not m:
            continue
        if find_code(token):
            continue
        if _near_keyword(text, start, ("票面", "中债", "中证", "估值", "收益率", "净价", "全价")):
            continue
        number = m.group(1)
        try:
            value = float(number)
        except ValueError:
            continue
        if not 0.05 <= value <= 1000:
            continue
        score = 0
        if m.group(2):
            score += 4
        if "." in number:
            score += 2
            if len(number.split(".", 1)[1]) >= 2:
                score += 1
        else:
            score -= 2
        if idx + 1 < len(tokens) and _is_volume_token(tokens[idx + 1][0]):
            score += 3
        if _near_keyword(text, start, ("OFR", "OFFER", "OF", "卖", "报")):
            score += 3
        candidates.append((score, idx, number))
    if not candidates:
        pair = re.search(r"(?<![\d.])(\d{1,3}\.\d{1,4})\s*/\s*(\d{1,3}\.\d{1,4})(?![\d.])", text)
        if pair and not _near_keyword(text, pair.start(), ("中债", "中证", "估值")):
            return _format_price(pair.group(1))
        return ""
    candidates.sort(key=lambda item: (-item[0], item[1]))
    return _format_price(candidates[0][2])


_VOLUME_RE = re.compile(r"(?<![0-9A-Za-z])(\d+(?:\.\d+)?)\s*(w|W|万|萬|亿|億)(?![0-9A-Za-z])")


def _format_volume(number: float, unit: str) -> str:
    if unit in ("亿", "億"):
        number *= 10000.0
    text = str(int(round(number))) if abs(number - round(number)) < 1e-9 else f"{number:.4f}".rstrip("0").rstrip(".")
    return f"{text}w"


def find_volume(text: str) -> str:
    text = normalize_input(text)
    if not text:
        return ""
    matches = list(_VOLUME_RE.finditer(text))
    if matches:
        preferred = None
        for m in matches:
            prefix = text[max(0, m.start() - 8):m.start()]
            if any(w in prefix for w in ("带量", "量", "成交")):
                preferred = m
                break
        m = preferred or matches[-1]
        try:
            return _format_volume(float(m.group(1)), m.group(2))
        except ValueError:
            return ""
    fallback = re.search(r"(?:带量|成交量|量)\s*[:：]?\s*(\d+(?:\.\d+)?)", text)
    if fallback:
        try:
            return _format_volume(float(fallback.group(1)), "w")
        except ValueError:
            return ""
    return ""


_RATINGS = ("AAA", "AA+", "AA-", "AA", "A+", "A-", "A", "BBB+", "BBB-", "BBB", "BB+", "BB-", "BB", "B+", "B-", "B",
            "CCC", "CC", "C", "D")
_RATING_ALT = "|".join(re.escape(item) for item in sorted(_RATINGS, key=len, reverse=True))
_RATING_SEARCH_RE = re.compile(rf"(?<![A-Za-z0-9+])({_RATING_ALT})(?![A-Za-z0-9+])")
_RATING_PAIR_RE = re.compile(rf"(?<![A-Za-z0-9+])({_RATING_ALT}|--|—|－)\s*/\s*({_RATING_ALT}|--|—|－)(?![A-Za-z0-9+])")
_MAIN_LABEL_RE = re.compile(rf"主体(?:评级)?\s*[:：]?\s*({_RATING_ALT}|--|—|－)")
_BOND_LABEL_RE = re.compile(rf"债项(?:评级)?\s*[:：]?\s*({_RATING_ALT}|--|—|－)")


def normalize_rating(value: str) -> str:
    v = (value or "").strip().replace("—", "-").replace("–", "-").replace("－", "-").replace("−", "-")
    if v in ("--", "-", "——", "无", "/", ""):
        return "--" if v else ""
    upper = v.upper()
    return upper if upper in _RATINGS else ""


def find_ratings(text: str) -> tuple[str, str]:
    text = normalize_input(text)
    if not text:
        return "", ""
    main = bond = ""
    m = _MAIN_LABEL_RE.search(text)
    if m:
        main = normalize_rating(m.group(1))
    m = _BOND_LABEL_RE.search(text)
    if m:
        bond = normalize_rating(m.group(1))
    if main or bond:
        return main, bond
    pair = _RATING_PAIR_RE.search(text)
    if pair:
        return normalize_rating(pair.group(1)), normalize_rating(pair.group(2))
    single = _RATING_SEARCH_RE.search(text)
    if single:
        main = normalize_rating(single.group(1))
    return main, bond


def find_offering(text: str) -> str:
    text = normalize_input(text)
    if not text:
        return ""
    if "非公开" in text:
        return "私募"
    if "公募" in text:
        return "公募"
    if "私募" in text:
        return "私募"
    if "公开" in text:
        return "公募"
    return ""


_COUPON_LABEL_RE = re.compile(r"票面(?:利率)?\s*[:：]?\s*(\d{1,2}(?:\.\d{1,4})?)\s*%?")
_PERCENT_RE = re.compile(r"(?<![0-9A-Za-z])(\d{1,2}(?:\.\d{1,4})?)\s*%")


def find_coupon(text: str) -> str:
    text = normalize_input(text)
    if not text:
        return ""
    m = _COUPON_LABEL_RE.search(text)
    if m:
        return f"{m.group(1)}%"
    m = _PERCENT_RE.search(text)
    return f"{m.group(1)}%" if m else ""


_CBT_RE = re.compile(r"(?:昨日)?中债(?:估值)?\s*[:：]?\s*(--|—|－|\d+(?:\.\d+)?)(?:\s*/\s*(?:--|—|－|\d+(?:\.\d+)?))?")


def find_cbt(text: str) -> str:
    text = normalize_input(text)
    if not text:
        return ""
    m = _CBT_RE.search(text)
    if not m:
        return ""
    value = _normalize_dash(m.group(1))
    if value == "--":
        return "--"
    tail = text[m.start(1) + len(m.group(1)):]
    if value.isdigit() and re.match(r"^\s*-\s*\d{2}\b", tail):
        return ""
    return value


def parse_trade_text(text: str) -> dict[str, str]:
    normalized = normalize_input(text)
    if not normalized:
        return {}
    rating_main, rating_bond = find_ratings(normalized)
    values = {
        "term": find_term(normalized), "code": find_code(normalized), "name": find_name(normalized),
        "offering": find_offering(normalized), "price": find_price(normalized), "volume": find_volume(normalized),
        "rating_main": rating_main, "rating_bond": rating_bond, "cbt": find_cbt(normalized), "coupon": find_coupon(normalized),
    }
    return {k: v for k, v in values.items() if v}


def merge_fields(text_fields, ocr_fields):
    text_fields, ocr_fields = text_fields or {}, ocr_fields or {}
    fields: dict[str, str] = {}
    sources: dict[str, str] = {}
    for key in FIELD_ORDER:
        tv = (text_fields.get(key) or "").strip()
        ov = (ocr_fields.get(key) or "").strip()
        if key in OCR_FIRST:
            if ov:
                fields[key], sources[key] = ov, "ocr"
            elif tv:
                fields[key], sources[key] = tv, "text"
            else:
                fields[key], sources[key] = "", "default"
        else:
            if tv:
                fields[key], sources[key] = tv, "text"
            elif ov:
                fields[key], sources[key] = ov, "ocr"
            else:
                fields[key], sources[key] = "", "default"
    if not fields.get("rating_main"):
        fields["rating_main"], sources["rating_main"] = "--", "default"
    if not fields.get("rating_bond"):
        fields["rating_bond"], sources["rating_bond"] = "--", "default"
    return fields, sources


def build_line(fields: dict) -> str:
    fields = fields or {}
    term = fields.get("term") or "--"
    code = fields.get("code") or "--"
    name = fields.get("name") or "--"
    offering = fields.get("offering") or "--"
    price = (fields.get("price") or "").strip().rstrip("*")
    price_part = f"--/{price}*" if price else "--/--"
    volume = (fields.get("volume") or "").strip()
    if volume and not volume.lower().endswith("w"):
        volume = f"{volume}w"
    volume_part = f"--/{volume}" if volume else "--/--"
    tail_volume = volume or "--"
    rating_main = fields.get("rating_main") or "--"
    rating_bond = fields.get("rating_bond") or "--"
    cbt = fields.get("cbt") or "--"
    coupon = fields.get("coupon") or "--"
    return " ".join([term, code, name, offering, price_part, volume_part, f"{rating_main}/{rating_bond}", "昨日中债", cbt, "票面", coupon, tail_volume])


def _same_name(left: str, right: str) -> bool:
    if not left or not right:
        return True

    def clean(v: str) -> str:
        return re.sub(r"[\s()（）\[\]【】<>《》\-_/]+", "", v).upper()

    a, b = clean(left), clean(right)
    return bool(a and b and (a in b or b in a))


def build_warnings(text_fields, ocr_fields, fields, sources, *, has_image: bool) -> list[str]:
    warnings: list[str] = []
    if not text_fields and not ocr_fields:
        warnings.append("没有可解析的内容：请粘贴交易行文本，或上传 DM 截图。")
        return warnings
    if not has_image:
        warnings.append("没有上传 DM 截图：公募/私募、票面、中债估值、评级只能从交易行文本里取。")
    for key in ("term", "code", "name", "price", "volume"):
        if not fields.get(key):
            warnings.append(f"交易行里没找到{FIELD_LABELS[key]}。")
    if sources.get("offering") == "default":
        warnings.append("没识别到公募/私募，已写 --。")
    if sources.get("cbt") == "default":
        warnings.append("截图和交易行里都没找到中债估值，已写 --。")
    if sources.get("coupon") == "default":
        warnings.append("截图和交易行里都没找到票面利率，已写 --。")
    if sources.get("rating_main") == "default" and sources.get("rating_bond") == "default":
        warnings.append("截图和交易行里都没找到评级，已写 --/--。")
    tc, oc = text_fields.get("code") or "", ocr_fields.get("code") or ""
    if tc and oc and normalize_code(tc) != normalize_code(oc):
        warnings.append(f"交易行代码（{normalize_code(tc)}）和截图（{normalize_code(oc)}）不一致，已按交易行输出。")
    tn, on = text_fields.get("name") or "", ocr_fields.get("name") or ""
    if tn and on and not _same_name(tn, on):
        warnings.append(f"交易行简称（{tn}）和截图（{on}）不一致，已按交易行输出。")
    return warnings


def generate(trade_text: str, ocr_fields: dict | None = None, *, has_image: bool = False) -> dict:
    text_fields = parse_trade_text(trade_text)
    ocr_fields = dict(ocr_fields or {})
    fields, sources = merge_fields(text_fields, ocr_fields)
    line = build_line(fields)
    warnings = build_warnings(text_fields, ocr_fields, fields, sources, has_image=has_image)
    return {"line": line, "fields": fields, "sources": sources, "warnings": warnings, "text_fields": text_fields, "ocr_fields": ocr_fields}


SAMPLE_TEXT = "26济南城建SCP004 012681631.IB 3D 1.80* 3000w"
SAMPLE_OCR = {"code": "012681631.IB", "name": "26济南城建SCP004", "offering": "公募", "term": "3D", "coupon": "1.3600%", "cbt": "--", "rating_main": "AAA"}
SAMPLE_EXPECTED = "3D 012681631.IB 26济南城建SCP004 公募 --/1.80* --/3000w AAA/-- 昨日中债 -- 票面 1.3600% 3000w"


# ---------------------------------------------------------------------------
# OCR box field extraction (layout-aware, ported concept from the legacy quote tool)
# ---------------------------------------------------------------------------
class _Box:
    __slots__ = ("text", "x0", "y0", "x1", "y1", "score")

    def __init__(self, text, x0, y0, x1, y1, score=1.0):
        self.text, self.x0, self.y0, self.x1, self.y1, self.score = text, x0, y0, x1, y1, score

    @property
    def cx(self):
        return (self.x0 + self.x1) / 2

    @property
    def cy(self):
        return (self.y0 + self.y1) / 2

    @property
    def w(self):
        return max(1.0, self.x1 - self.x0)

    @property
    def h(self):
        return max(1.0, self.y1 - self.y0)


def _prepare_boxes(boxes) -> list[_Box]:
    prepared = []
    for item in boxes or []:
        text = normalize_input(item.get("text") if isinstance(item, dict) else getattr(item, "text", ""))
        if not text:
            continue
        if isinstance(item, dict):
            prepared.append(_Box(text, float(item.get("x0", 0)), float(item.get("y0", 0)), float(item.get("x1", 0)), float(item.get("y1", 0)), float(item.get("score", 1.0) or 1.0)))
        else:
            prepared.append(_Box(text, float(getattr(item, "x0", 0)), float(getattr(item, "y0", 0)), float(getattr(item, "x1", 0)), float(getattr(item, "y1", 0))))
    prepared.sort(key=lambda b: (b.y0, b.x0))
    return prepared


def _label_kind(text: str) -> str:
    text = normalize_input(text)
    if not text:
        return ""
    if "剩余期限" in text or ("剩余" in text and "期限" in text):
        return "term"
    if "票面利率" in text or ("票面" in text and ("利率" in text or "率" in text)):
        return "coupon"
    if "中债" in text and ("估值" in text or "值" in text or "价" in text) and "中证" not in text and "中証" not in text:
        return "cbt"
    if "债项" in text and "评级" in text and "变化" not in text:
        return "bond_rating"
    if "主体" in text and "评级" in text and "变化" not in text:
        return "main_rating"
    return ""


def _trailing_value(text: str, kind: str) -> str:
    text = normalize_input(text)
    patterns = {
        "term": (r"^.*?剩余期限",), "coupon": (r"^.*?票面利率", r"^.*?票面"), "cbt": (r"^.*?中债估值", r"^.*?中债"),
        "bond_rating": (r"^.*?债项评级", r"^.*?债项"), "main_rating": (r"^.*?主体评级", r"^.*?主体"),
    }
    for pattern in patterns.get(kind, ()):
        new_text = re.sub(pattern, "", text)
        if new_text != text:
            return new_text.strip()
    return ""


def _value_term(text: str) -> str:
    return find_term(text)


def _value_coupon(text: str) -> str:
    return find_coupon(text)


def _value_cbt(text: str) -> str:
    text = normalize_input(text)
    if not text:
        return ""
    part = re.split(r"[/|]", text, 1)[0].strip()
    part = part.replace("—", "-").replace("–", "-").replace("－", "-").replace("−", "-")
    if part in ("--", "-", "——", "无"):
        return "--"
    if re.fullmatch(r"\d{2}-\d{2}", part):
        return ""
    m = re.search(r"\d+(?:\.\d+)?", part)
    return m.group(0) if m else ""


def _value_rating(text: str) -> str:
    text = normalize_input(text)
    if not text:
        return ""
    if text in ("--", "-", "——", "无"):
        return "--"
    main, bond = find_ratings(text)
    return main or bond


def _value_offering(text: str) -> str:
    return find_offering(text)


_VALIDATORS = {"term": _value_term, "coupon": _value_coupon, "cbt": _value_cbt, "bond_rating": _value_rating, "main_rating": _value_rating}


def _find_label(boxes, kind):
    matches = [b for b in boxes if _label_kind(b.text) == kind]
    return min(matches, key=lambda b: (b.y0, b.x0)) if matches else None


def _horizontal_match(label: _Box, candidate: _Box) -> bool:
    overlap = min(label.x1, candidate.x1) - max(label.x0, candidate.x0)
    if overlap >= max(4.0, 0.15 * min(label.w, candidate.w)):
        return True
    return label.x0 - 0.3 * label.w <= candidate.cx <= label.x1 + 0.3 * label.w


def _pick_value(label: _Box, boxes, validator) -> str:
    max_gap = max(60.0, label.h * 4.0)
    below = []
    for b in boxes:
        if b is label or _label_kind(b.text):
            continue
        gap = b.y0 - label.y1
        if gap < -4.0 or gap > max_gap or not _horizontal_match(label, b):
            continue
        value = validator(b.text)
        if value:
            below.append((max(0.0, gap) + 0.2 * abs(b.cx - label.cx), b))
    if below:
        return validator(min(below, key=lambda item: item[0])[1].text)
    right = []
    for b in boxes:
        if b is label or _label_kind(b.text):
            continue
        if abs(b.cy - label.cy) > max(6.0, label.h * 0.6) or b.x0 < label.x1 - 2.0 or b.x0 - label.x1 > max(40.0, label.w * 3.0):
            continue
        value = validator(b.text)
        if value:
            right.append((b.x0 - label.x1 + 0.1 * abs(b.cy - label.cy), b))
    if right:
        return validator(min(right, key=lambda item: item[0])[1].text)
    return ""


def _header_y(boxes, height):
    for kind in ("term", "coupon", "cbt", "bond_rating"):
        matches = [b for b in boxes if _label_kind(b.text) == kind]
        if matches:
            return min(b.y0 for b in matches)
    return height * 0.25 if height else max((b.y1 for b in boxes), default=0.0)


def _title_fields(boxes, header_y):
    above = [b for b in boxes if find_code(b.text) and b.y1 <= header_y + 8.0]
    candidates = above or [b for b in boxes if find_code(b.text)]
    if not candidates:
        return "", ""
    title = max(candidates, key=lambda b: (b.y1, -b.x0))
    code = find_code(title.text)
    name = find_name(title.text)
    if not name:
        left = [b for b in boxes if abs(b.cy - title.cy) <= max(8.0, title.h * 0.8) and b.x1 <= title.x0 + 8.0 and find_name(b.text)]
        if left:
            name = find_name(max(left, key=lambda b: b.x1).text)
    return code, name


def extract_quote_fields(boxes, width: float = 0.0, height: float = 0.0) -> dict[str, str]:
    prepared = _prepare_boxes(boxes)
    if not prepared:
        return {}
    header_y = _header_y(prepared, height)
    limit_y = header_y + max(120.0, height * 0.12)
    result: dict[str, str] = {}
    code, name = _title_fields(prepared, header_y)
    if code:
        result["code"] = code
    if name:
        result["name"] = name
    offering_boxes = [b for b in prepared if b.y0 <= limit_y and _value_offering(b.text)]
    if offering_boxes:
        result["offering"] = _value_offering(min(offering_boxes, key=lambda b: (b.y0, b.x0)).text)
    for kind, key in (("term", "term"), ("coupon", "coupon"), ("cbt", "cbt"), ("bond_rating", "rating_bond"), ("main_rating", "rating_main")):
        label = _find_label(prepared, kind)
        if label is None:
            continue
        validator = _VALIDATORS[kind]
        trailing = _trailing_value(label.text, kind)
        value = validator(trailing) if trailing else ""
        if not value:
            value = _pick_value(label, prepared, validator)
        if value:
            result[key] = value
    return result


def ocr_quote_fields(image_b64: str) -> tuple[dict[str, str], dict]:
    """Run OCR on a DM screenshot (top crop, second inverted pass if fields missing)."""
    from . import ocr as ocr_engine

    info = ocr_engine.resolve()
    if not info["available"]:
        raise ToolError("OCR 引擎不可用：" + (info["error"] or "请安装 OCR 依赖（scripts/setup_envs.py --env ocr）"))
    first = ocr_engine.run_image(image_b64, crop_top_ratio=0.32, grid=False)
    width, height = float(first.get("width") or 0), float(first.get("height") or 0)
    boxes = first.get("boxes") or []
    fields = extract_quote_fields(boxes, width, height)
    engine = ocr_engine.engine_label(first.get("engine") or "rapidocr")
    key_fields = ("code", "name", "term", "coupon", "cbt", "rating_main")
    if any(not fields.get(k) for k in key_fields):
        try:
            scale = 2.0 if (width and width < 1400) else 1.0
            second = ocr_engine.run_image(image_b64, crop_top_ratio=0.32, invert=True, autocontrast=True, scale=scale, grid=False)
            alt = extract_quote_fields(second.get("boxes") or [], float(second.get("width") or 0), float(second.get("height") or 0))
            for k, v in alt.items():
                if v and not fields.get(k):
                    fields[k] = v
        except Exception:  # noqa: BLE001 - inverted pass is a fallback only
            pass
    return fields, {"engine": engine, "boxes": len(boxes), "width": width, "height": height}


# ---------------------------------------------------------------------------
# spec & run
# ---------------------------------------------------------------------------
SPEC = {
    "id": "quoteline",
    "name": "报价要素生成",
    "en": "QUOTE LINE",
    "desc": "交易行文本 + DM 截图 → 一行标准报价",
    "group": "二级交易",
    "priority": "high",
    "icon": "message",
    "intro": "粘贴交易行文本（可配合 DM 截图），生成固定格式的报价行：期限/代码/简称/公募私募/OFR价格/带量/评级/中债估值/票面。",
    "submitLabel": "生成报价行",
    "sections": [
        {"title": "交易行文本（至少填写此项或上传截图）", "desc": "交易行优先：剩余期限、债券代码、简称、OFR 价格、带量。", "fields": [
            {"key": "tradeText", "label": "交易行文本", "type": "textarea", "rows": 3,
             "placeholder": "26济南城建SCP004 012681631.IB 3D 1.80* 3000w"},
        ]},
        {"title": "DM 截图（可选）", "desc": "截图优先：公募/私募、主体评级、债项评级、中债估值、票面利率；只读「中债估值」，不读中证估值。", "fields": [
            {"key": "image", "label": "DM 窗口截图", "type": "image", "accept": "image/*"},
        ]},
    ],
    "notes": [
        "固定格式：[剩余期限] [债券代码] [债券简称] [公募/私募] --/[OFR价格]* --/[带量]w [主体评级]/[债项评级] 昨日中债 [中债估值] 票面 [票面利率] [带量]w",
        "缺字段以 -- 占位并给出提示；交易行代码/简称与截图不一致时以交易行为准并提醒。",
        "截图识别需要可用的 OCR 引擎：macOS 自带 Apple Vision（免安装，设置中可选）或开源 RapidOCR（可选环境 python scripts/setup_envs.py --env ocr）；没有 OCR 时仅用交易行文本也可生成。",
    ],
}


def defaults() -> dict:
    return {"tradeText": "", "image": None}


def sample() -> dict:
    return {"tradeText": SAMPLE_TEXT, "image": None}


def run(payload: dict) -> dict:
    trade_text = str(payload.get("tradeText") or "")
    image = payload.get("image")
    ocr_fields: dict = {}
    has_image = bool(image)
    if has_image:
        if isinstance(image, dict):
            raw = image.get("base64") or image.get("data_base64") or ""
        else:
            raw = str(image)
        if raw:
            if raw.startswith("data:"):
                raw = raw.split(",", 1)[-1]
            ocr_fields, _meta = ocr_quote_fields(raw)
        else:
            has_image = False
    if not trade_text.strip() and not ocr_fields:
        raise ToolError("没有可解析的内容：请粘贴交易行文本，或上传 DM 截图")

    result = generate(trade_text, ocr_fields, has_image=has_image)
    fields = result["fields"]
    sources = result["sources"]
    rows = []
    for key in FIELD_ORDER:
        rows.append({"field": FIELD_LABELS[key], "value": fields.get(key) or "--", "source": {"ocr": "截图", "text": "交易行", "default": "默认占位"}.get(sources.get(key, ""), "")})
    tables = [{"title": "字段与来源", "columns": [{"key": "field", "label": "字段"}, {"key": "value", "label": "取值"}, {"key": "source", "label": "来源"}], "rows": rows}]
    metrics = [{"label": "报价字段完成度", "value": f"{sum(1 for k in FIELD_ORDER if fields.get(k) and fields.get(k) not in ('--',))} / {len(FIELD_ORDER)}"}]
    line = result["line"]
    return {
        "text": line,
        "textBlocks": [{"title": "报价行", "text": line, "copy": True}],
        "metrics": metrics,
        "tables": tables,
        "warnings": result["warnings"],
        "outputs": [output_text("报价行.txt", line)],
    }
