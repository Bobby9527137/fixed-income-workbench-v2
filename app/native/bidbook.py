"""投标簿记提取（V2 原生实现）。

Flow: (optional) screenshot OCR → editable table rows; paste bond text lines; (optional) margin values;
match by bond short name (one-to-one, threshold) → compose fixed-format lines ("待定" for missing values).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field as dc_field
from datetime import datetime
from difflib import SequenceMatcher
from typing import Any

from .common import ToolError, decode_b64_file, opt_float, output_text, select_field

# ---------------------------------------------------------------------------
# normalisation & bond-name helpers
# ---------------------------------------------------------------------------
_FULL2HALF = {
    "０": "0", "１": "1", "２": "2", "３": "3", "４": "4", "５": "5", "６": "6", "７": "7", "８": "8", "９": "9",
    "Ａ": "A", "Ｂ": "B", "Ｃ": "C", "Ｄ": "D", "Ｅ": "E", "Ｆ": "F", "Ｇ": "G", "Ｈ": "H", "Ｉ": "I",
    "Ｊ": "J", "Ｋ": "K", "Ｌ": "L", "Ｍ": "M", "Ｎ": "N", "Ｏ": "O", "Ｐ": "P", "Ｑ": "Q", "Ｒ": "R",
    "Ｓ": "S", "Ｔ": "T", "Ｕ": "U", "Ｖ": "V", "Ｗ": "W", "Ｘ": "X", "Ｙ": "Y", "Ｚ": "Z",
    "．": ".", "，": ",", "％": "%", "　": " ",
}
_CHAR_FIX = str.maketrans({
    "淲": "武", "斌": "武", "诚": "城", "缄": "城", "圓": "圆", "圆": "圆", "産": "产", "業": "业",
    "國": "国", "開": "开", "發": "发", "債": "债", "証": "证",
})


def norm_text(text: Any) -> str:
    if not text:
        return ""
    out = []
    for ch in str(text):
        if ch in ("\u200b", "\ufeff", "\u200e", "\u200f"):
            continue
        out.append(_FULL2HALF.get(ch, ch))
    return re.sub(r"\s+", "", "".join(out))


def normalise_angle_text(text: str) -> str:
    t = norm_text(text).translate(_CHAR_FIX)
    t = t.replace("（", "(").replace("）", ")")
    t = re.sub(r"[·・\.\-_—–]", "", t)
    return t.upper()


def match_key(text: str) -> str:
    t = normalise_angle_text(text)
    return re.sub(r"(MTN|PPN|SCP|CP|GN|PR|DFI|ABN|债|债券)$", "", t)


BOND_HINT_RE = re.compile(r"(MTN|PPN|SCP|CP|GN|PR|债|存单|国债|票据|中期|短期|超短|公司债|企业债|金融债)", re.IGNORECASE)
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def looks_like_bond_name(text: str) -> bool:
    t = (text or "").strip()
    if len(t) < 4 or not _CJK_RE.search(t):
        return False
    return bool(re.search(r"\d", t) or re.search(r"[A-Za-z]", t) or BOND_HINT_RE.search(t))


# ---------------------------------------------------------------------------
# input rows
# ---------------------------------------------------------------------------
RANGE_RE = re.compile(r"[【\[]\s*([\-−~～至]?\s*[\d]+(?:\.\d+)?\s*[\-−~～至]\s*[\d]+(?:\.\d+)?%?)\s*[】\]]")
TIME_PREFIX_RE = re.compile(r"^\s*\d{1,2}\s*[:：]\s*\d{2}\s*")
TIME_ANY_RE = re.compile(r"\b\d{1,2}\s*[:：]\s*\d{2}\b")
TENOR_RE = re.compile(r"^(\d+(?:\.\d+)?)\s*(Y|y|年|M|m|月)$")
SCALE_RE = re.compile(r"^(\d+(?:\.\d+)?)\s*(亿|万亿|万|万元|亿元)?$")
RATING_RE = re.compile(r"^(AAA|AA\+|AA-|AA|A\+|A-|A|BBB\+|BBB|BB|B|CCC|CC|C|D)$", re.IGNORECASE)
SCHEDULE_RE = re.compile(r"(簿记|缴款|交款|上市|起息|发行|截止|建档|定价)")
GARBAGE_RE = re.compile(r"^[\-\u2014\u2013\s:：;；,，.。/]+$")


@dataclass
class InputRow:
    raw: str
    index: int
    code: str = ""
    name: str = ""
    display_name: str = ""
    tenor_text: str = ""
    scale_text: str = ""
    rating_text: str = ""
    schedule_text: str = ""
    range_text: str = ""
    time_hint: str = ""
    parsed_ok: bool = True
    notes: list[str] = dc_field(default_factory=list)

    def prefix(self) -> str:
        range_part = f"【{self.range_text}】" if self.range_text else ""
        parts = [self.display_name or self.name]
        for value in (self.tenor_text, self.scale_text, self.rating_text):
            if value:
                parts.append(value)
        return range_part + "，".join(parts)


@dataclass
class TableRow:
    code: str = ""
    name: str = ""
    raw_name: str = ""
    margin_rate: float | None = None
    full_ratio: float | None = None
    edge_ratio: float | None = None
    index: int = 0
    missing: list[str] = dc_field(default_factory=list)


@dataclass
class RowResult:
    input: InputRow
    matched: TableRow | None = None
    score: float = 0.0
    mode: str = "目前边际"
    line: str = ""
    review: bool = False
    review_reason: str = ""
    text_values: dict[str, str] = dc_field(default_factory=dict)
    values_score: float = 0.0
    values_source: str = ""
    has_data: bool = False
    pending: list[str] = dc_field(default_factory=list)
    values_name: str = ""
    best_name: str = ""
    source_note: str = ""
    warn_text: str = ""


VALUE_KEYS = ("margin_rate", "full_ratio", "edge_ratio")
VALUE_NAMES = {"margin_rate": "边际利率/价格", "full_ratio": "全场倍数", "edge_ratio": "边际倍数"}
VALUE_LABELS = {
    "margin_rate": ("边际利率", "边际价格", "票面利率", "边际", "票面", "利率"),
    "full_ratio": ("全场倍数", "全场倍", "全场"),
    "edge_ratio": ("边际倍数", "边际倍", "边倍数", "边倍"),
}
LABEL_PAIRS = sorted(((label, key) for key, labels in VALUE_LABELS.items() for label in labels), key=lambda p: len(p[0]), reverse=True)
VALUE_SPLIT_RE = re.compile(r"[\s,，;；\t|/]+")
PLAIN_NUMBER_RE = re.compile(r"^\d+(?:\.\d+)?$")
V_NUM = r"\d+(?:\.\d+)?"
V_RANGE_SEP = r"[-~～—–―至到]"
V_RANGE_RE = re.compile(r"^(" + V_NUM + r")\s*(?:%|倍)?\s*" + V_RANGE_SEP + r"\s*(" + V_NUM + r")\s*(?:%|倍)?$")
V_DATE_LIKE_RE = re.compile(r"^\d{1,2}\s*" + V_RANGE_SEP + r"\s*\d{1,2}$")
RATE_WINDOW = (0.1, 9.0)
RATIO_WINDOW = (0.1, 100.0)
VALUE_BLACKLIST = ("簿记", "缴款", "交款", "上市", "起息", "发行", "截止", "建档", "定价")
WARN_SCORE = 0.90
DEFAULT_THRESHOLD = 0.90
FINAL_SLOT = "18:00"
TIME_SLOTS = ["17:30", "17:40", "17:50", "18:00"]


def normalize_scale(text: str) -> str:
    t = norm_text(text)
    m = re.match(r"^(\d+(?:\.\d+)?)(亿|万亿|万|万元|亿元)?", t)
    if not m:
        return text.strip()
    value, unit = m.group(1), m.group(2) or ""
    if unit == "万元":
        unit = "万"
    if unit == "亿元":
        unit = "亿"
    return f"{value}{unit}"


def _split_records(line: str) -> list[str]:
    matches = list(RANGE_RE.finditer(line))
    if len(matches) <= 1:
        return [line]
    cuts = [m.start() for m in matches]
    if cuts[0] != 0:
        cuts = [0] + cuts
    pieces = []
    for a, b in zip(cuts, cuts[1:] + [len(line)]):
        chunk = line[a:b].strip().strip("，,;；")
        if chunk:
            pieces.append(chunk)
    return pieces


def _parse_one(line: str, index: int, auto_mode: str | None = None) -> InputRow | None:
    original = line.rstrip()
    line = line.strip().strip("，,;；")
    if not line or GARBAGE_RE.match(line):
        return None
    row = InputRow(raw=original, index=index)

    m = TIME_PREFIX_RE.match(line)
    if m:
        row.time_hint = m.group(0).strip()
        line = TIME_PREFIX_RE.sub("", line, count=1).lstrip("，,;；:：-— ")
    if not row.time_hint:
        found = TIME_ANY_RE.search(line)
        if found:
            row.time_hint = found.group(0)
    if not row.time_hint and auto_mode:
        row.time_hint = auto_mode

    m = RANGE_RE.search(line)
    if m:
        row.range_text = m.group(1).replace("−", "-").replace("～", "-").replace("~", "-").replace("至", "-")
        row.range_text = re.sub(r"\s*-\s*", "-", row.range_text)
        line = line[: m.start()] + " " + line[m.end():]

    segments = [s.strip() for s in re.split(r"[，,；;]", line) if s.strip()]
    leftover: list[str] = []
    for seg in segments:
        seg = seg.strip(" 。.")
        if not seg:
            continue
        seg = TIME_PREFIX_RE.sub("", seg).strip()
        if not seg:
            continue
        if RATING_RE.match(seg) and not row.rating_text:
            row.rating_text = seg.upper()
            continue
        if SCHEDULE_RE.search(seg):
            row.schedule_text = (row.schedule_text + "；" + seg) if row.schedule_text else seg
            continue
        m_tenor = TENOR_RE.match(seg)
        if m_tenor and not row.tenor_text:
            unit = m_tenor.group(2).upper()
            row.tenor_text = f"{m_tenor.group(1)}{'Y' if unit in ('Y', '年') else 'M'}"
            continue
        m_scale = SCALE_RE.match(seg)
        if m_scale and not row.scale_text and ("亿" in seg or "万" in seg):
            row.scale_text = normalize_scale(seg)
            continue
        leftover.append(seg)

    if leftover:
        best = max(leftover, key=lambda s: (bool(re.search(r"[\u4e00-\u9fff]", s)), len(s)))
        row.display_name = best.strip()
        code_match = re.search(r"(\d{2}[A-Za-z0-9]*[\u4e00-\u9fff]+[A-Za-z]*\d*)", best)
        if code_match:
            row.code = normalise_angle_text(code_match.group(1))
        else:
            m_bond = re.search(r"[A-Za-z0-9]*[\u4e00-\u9fff]+[A-Za-z0-9]*", best)
            row.code = normalise_angle_text(m_bond.group(0)) if m_bond else normalise_angle_text(best)
        row.name = row.code
    if not row.name:
        row.parsed_ok = False
        row.notes.append("没能从这一行里认出债券简称，请检查格式")
    return row


def parse_input(text: str, *, auto_mode: str | None = None, strict: bool = True):
    rows: list[InputRow] = []
    skipped: list[str] = []
    for raw_line in (text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        for piece in _split_records(line):
            row = _parse_one(piece, len(rows) + 1, auto_mode=auto_mode)
            if row is None:
                continue
            if strict and not looks_like_bond_name(row.display_name or row.name):
                skipped.append(piece.strip())
                continue
            rows.append(row)
    return rows, skipped


# ---------------------------------------------------------------------------
# values text
# ---------------------------------------------------------------------------
@dataclass
class ValueRow:
    raw: str
    index: int
    name: str = ""
    margin_rate: str = ""
    full_ratio: str = ""
    edge_ratio: str = ""
    notes: list[str] = dc_field(default_factory=list)

    def values(self) -> dict[str, str]:
        return {k: str(getattr(self, k)) for k in VALUE_KEYS if getattr(self, k) not in (None, "")}


def _in_window(low: float, high: float, window) -> bool:
    return window[0] <= low <= window[1] and window[0] <= high <= window[1]


def _number_from_token(token: str, kind: str | None = None) -> str | None:
    text = str(token or "").strip().strip(" .,，。;；:：、()（）[]【】")
    if not text:
        return None
    m = V_RANGE_RE.match(text)
    if m:
        low, high = float(m.group(1)), float(m.group(2))
        has_unit = ("%" in text) or ("倍" in text)
        rate_ok = _in_window(low, high, RATE_WINDOW)
        ratio_ok = _in_window(low, high, RATIO_WINDOW)
        if has_unit:
            ok = True
        elif kind == "margin_rate":
            ok = rate_ok
        elif kind in ("full_ratio", "edge_ratio"):
            ok = ratio_ok
        elif rate_ok:
            ok = True
        else:
            ok = ratio_ok and not V_DATE_LIKE_RE.match(text)
        if not ok:
            return None
        return m.group(2) if high >= low else m.group(1)
    if PLAIN_NUMBER_RE.match(text.rstrip("%倍")):
        return text.rstrip("%倍")
    return None


def check_values_text(text: str) -> str:
    for word in VALUE_BLACKLIST:
        if word in str(text or ""):
            return word
    return ""


def _parse_value_line(line: str, index: int) -> ValueRow | None:
    row = ValueRow(raw=line, index=index)
    work = line
    for label, key in LABEL_PAIRS:
        if getattr(row, key):
            continue
        pattern = re.compile(
            re.escape(label) + r"\s*[:：=]?\s*(" + V_NUM + r"(?:\s*(?:%|倍)?\s*" + V_RANGE_SEP + r"\s*" + V_NUM + r")?)\s*(?:%|倍)?"
        )
        m = pattern.search(work)
        if not m:
            continue
        value = _number_from_token(m.group(1), kind=key)
        if value is None:
            continue
        setattr(row, key, value)
        work = work[: m.start()] + " " + work[m.end():]
    numbers: list[str] = []
    bracketed: list[str] = []
    for raw_token in VALUE_SPLIT_RE.split(work):
        token = raw_token.strip()
        if not token:
            continue
        value = _number_from_token(token)
        if value is not None:
            if token == token.strip(" .,，。;；:：、()（）[]【】"):
                numbers.append(value)
            else:
                bracketed.append(value)
        elif not row.name and looks_like_bond_name(token):
            row.name = token
        else:
            row.notes.append(f"没看懂的片段「{token}」")
    if not row.name:
        return None
    if not numbers:
        numbers = bracketed
    if numbers:
        for key, value in zip(VALUE_KEYS, numbers):
            if not getattr(row, key):
                setattr(row, key, value)
        extra = numbers[len(VALUE_KEYS):]
        if extra:
            row.notes.append("多出来的数没用上：" + "、".join(extra))
    return row


def parse_values(text: str, problems: list[str] | None = None) -> list[ValueRow]:
    hit = check_values_text(text)
    if hit:
        if problems is not None:
            problems.append(f"窗口2输入错误（出现「{hit}」）：该窗口仅接受「债券简称+边际利率/倍数」，请勿粘贴完整簿记文本，请清理内容后重试")
        return []
    rows: list[ValueRow] = []
    for raw_line in (text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        row = _parse_value_line(line, len(rows) + 1)
        if row is None or not row.values():
            if problems is not None:
                problems.append(line)
            continue
        rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# name scoring & matching
# ---------------------------------------------------------------------------
BOND_YEAR_RE = re.compile(r"^(\d{4}|\d{2})(?!\d)")
BOND_VARIETY_RE = re.compile(r"(SCP|MTN|PPN|CP|GN|ABN|PR)", re.IGNORECASE)
BOND_ISSUE_RE = re.compile(r"(\d{1,4})(?!\d)\D*$")


def _bond_keys(text: str) -> dict[str, str]:
    raw = normalise_angle_text(str(text or "")).upper()
    keys: dict[str, str] = {}
    m = BOND_YEAR_RE.match(raw)
    if m:
        keys["year"] = m.group(1)[-2:]
    m = BOND_VARIETY_RE.search(raw)
    if m:
        keys["variety"] = m.group(1).upper()
    m = BOND_ISSUE_RE.search(raw)
    if m and m.start(1) > 0:
        keys["issue"] = str(int(m.group(1)))
    return keys


def _name_score(left: str, right: str) -> float:
    a, b = match_key(left), match_key(right)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    ka, kb = _bond_keys(left), _bond_keys(right)
    for k in ("year", "variety", "issue"):
        if k in ka and k in kb and ka[k] != kb[k]:
            return 0.0
    base = SequenceMatcher(None, a, b).ratio()
    if a in b or b in a:
        base = min(1.0, base + 0.03)
    if any(len(a) >= n and a[:n] in b for n in (3, 4)):
        base = min(1.0, base + 0.05)
    return base


def _pair_score(row: InputRow, t_row: TableRow) -> float:
    base = _name_score(row.name, t_row.name)
    if base <= 0:
        return 0.0
    if row.tenor_text:
        t_tenor = re.search(r"(\d+(?:\.\d+)?)", t_row.raw_name or "") or re.search(r"(\d+(?:\.\d+)?)", t_row.name or "")
        if t_tenor and abs(float(t_tenor.group(1)) - float(re.sub(r"[^\d\.]", "", row.tenor_text) or 0)) < 0.01:
            base = min(1.0, base + 0.03)
    return base


def _attach_values(results, value_rows, threshold):
    if not value_rows:
        return
    used: set[int] = set()
    for r in results:
        best_idx, best_score = -1, 0.0
        for i, vr in enumerate(value_rows):
            if i in used:
                continue
            score = _name_score(r.input.name or r.input.display_name, vr.name)
            if score > best_score + 1e-9:
                best_idx, best_score = i, score
        if best_idx >= 0 and best_score >= threshold:
            used.add(best_idx)
            r.text_values = value_rows[best_idx].values()
            r.values_score = best_score
            r.values_name = value_rows[best_idx].name or ""


def _flag_outliers(results) -> None:
    values = [r.matched.margin_rate for r in results if r.matched and r.matched.margin_rate is not None]
    if len(values) < 3:
        return
    ordered = sorted(values)
    median = ordered[len(ordered) // 2]
    if median <= 0:
        return
    for r in results:
        if not r.matched or r.matched.margin_rate is None:
            continue
        if abs(r.matched.margin_rate - median) / median > 0.35:
            r.review = True
            r.review_reason = f"边际利率 {r.matched.margin_rate:g}% 与同批中位数 {median:g}% 偏离较大，建议核对截图"


def match_rows(inputs, table_rows, *, threshold=DEFAULT_THRESHOLD, value_rows=None):
    used: set[int] = set()
    results: list[RowResult] = []
    for row in inputs:
        best_idx, best_score = -1, 0.0
        for t_idx, t_row in enumerate(table_rows):
            score = _pair_score(row, t_row)
            if score > best_score + 1e-9:
                best_idx, best_score = t_idx, score
        if best_idx >= 0 and best_idx in used:
            alt_idx, alt_score = -1, 0.0
            for t_idx, t_row in enumerate(table_rows):
                if t_idx in used:
                    continue
                score = _pair_score(row, t_row) * 0.99
                if score > alt_score:
                    alt_idx, alt_score = t_idx, score
            if alt_idx >= 0 and alt_score >= threshold:
                best_idx, best_score = alt_idx, alt_score
        matched = table_rows[best_idx] if best_idx >= 0 and best_score >= threshold else None
        if matched is not None:
            used.add(best_idx)
        results.append(RowResult(
            input=row, matched=matched, score=best_score,
            best_name=((table_rows[best_idx].name or table_rows[best_idx].raw_name or "") if best_idx >= 0 else ""),
            review=matched is None,
            review_reason="" if matched else "没有在表格里找到对应的债券简称",
        ))
    _attach_values(results, list(value_rows or []), threshold)
    _flag_outliers(results)
    return results


# ---------------------------------------------------------------------------
# time slots & output
# ---------------------------------------------------------------------------
def _slot_minutes(slot: str) -> int:
    h, m = slot.split(":")
    return int(h) * 60 + int(m)


def clock_slot(now: datetime | None = None) -> str:
    t = now or datetime.now()
    minutes = t.hour * 60 + t.minute
    for slot in reversed(TIME_SLOTS):
        if minutes >= _slot_minutes(slot):
            return slot
    return TIME_SLOTS[0]


def resolve_default_time(choice: str = "auto", now: datetime | None = None) -> str:
    value = (choice or "auto").strip()
    key = value.lower()
    if key in ("auto", "clock", "now", "自动"):
        return clock_slot(now)
    if key in ("current", "目前边际", "目前"):
        slot = clock_slot(now)
        return "17:50" if slot == FINAL_SLOT else slot
    if key in ("final", "最终边际", "最终"):
        return FINAL_SLOT
    return value


def resolve_mode(time_hint: str, default_time: str = "17:30"):
    notes: list[str] = []
    t = (time_hint or default_time or "17:30").strip().replace("：", ":")
    m = re.match(r"^(\d{1,2}):(\d{2})$", t)
    if not m:
        notes.append(f"时间「{time_hint}」看不懂，已按 {default_time} 处理")
        t = default_time
    else:
        t = f"{int(m.group(1)):02d}:{m.group(2)}"
    if t == FINAL_SLOT:
        return "最终边际", t, notes
    if t in TIME_SLOTS:
        return "目前边际", t, notes
    notes.append(f"{t} 不在 17:30/17:40/17:50/18:00 四个时点里，已按「目前边际」处理")
    return "目前边际", t, notes


def _clean_num(value: str) -> str:
    t = str(value).strip().replace("%", "").replace("倍", "")
    try:
        return f"{float(t):.2f}"
    except ValueError:
        return t


def build_line(row: InputRow, matched: TableRow | None, mode: str, *, overrides: dict[str, str] | None = None,
               show_time: bool = False, warn_text: str = "", source_note: str = "") -> str:
    overrides = overrides or {}
    rate = overrides.get("margin_rate")
    full = overrides.get("full_ratio")
    edge = overrides.get("edge_ratio")
    if rate is None and matched is not None and matched.margin_rate is not None:
        rate = f"{matched.margin_rate:.2f}"
    if full is None and matched is not None and matched.full_ratio is not None:
        full = f"{matched.full_ratio:.2f}"
    if edge is None and matched is not None and matched.edge_ratio is not None:
        edge = f"{matched.edge_ratio:.2f}"
    label = "最终边际" if mode == "最终边际" else "目前边际"
    tail_parts = [
        f"{label}{_clean_num(rate)}%" if rate not in (None, "") else f"{label}待定",
        f"全场倍数{_clean_num(full)}倍" if full not in (None, "") else "全场倍数待定",
        f"边际倍数{_clean_num(edge)}倍" if edge not in (None, "") else "边际倍数待定",
    ]
    head = row.prefix()
    time_part = f"{row.time_hint} " if (show_time and row.time_hint) else ""
    return f"{warn_text}{time_part}{head}；" + "，".join(tail_parts) + "。" + (source_note or "")


def _to_float(value) -> float:
    try:
        return float(str(value).replace("%", "").replace("倍", "").strip())
    except (TypeError, ValueError):
        return float("nan")


def _pick_values(r: RowResult, overrides: dict[str, str]):
    picked: dict[str, str] = {}
    from_text: list[str] = []
    conflicts: list[str] = []
    for key in VALUE_KEYS:
        override = overrides.get(key)
        if override not in (None, ""):
            picked[key] = str(override)
            continue
        image = getattr(r.matched, key, None) if r.matched is not None else None
        text = r.text_values.get(key)
        if image is not None:
            picked[key] = f"{image:.2f}"
            if text not in (None, "") and abs(_to_float(text) - float(image)) >= 0.005:
                conflicts.append(key)
        elif text not in (None, ""):
            picked[key] = str(text)
            from_text.append(key)
    return picked, from_text, conflicts


def _source_note(r: RowResult) -> str:
    bits: list[str] = []
    if r.matched is not None:
        bits.append(f"截图匹配，匹配度{r.score:.2f}，匹配标的：{r.matched.name or r.matched.raw_name}")
    if r.text_values:
        bits.append(f"窗口2文本，匹配度{r.values_score:.2f}，匹配标的：{r.values_name or r.input.name}")
    if not bits:
        if r.best_name:
            return f"【来源：未匹配，最相似标的：{r.best_name}，匹配分数：{r.score:.2f}】"
        return "【来源：未匹配】"
    return "【来源：" + "；".join(bits) + "】"


def _warn_text(r: RowResult) -> str:
    if r.matched is not None:
        score, name = r.score, (r.matched.name or r.matched.raw_name)
    elif r.text_values:
        score, name = r.values_score, (r.values_name or r.input.name)
    else:
        score, name = r.score, r.best_name
    if score and name and score < WARN_SCORE:
        return f"⚠️疑似匹配不准，最相似标的：{name}，匹配分数：{score:.2f} "
    return ""


def _pending_reason(r: RowResult) -> str:
    names = "、".join(VALUE_NAMES.get(k, k) for k in r.pending)
    if r.matched is None:
        return "没有对应的数据（截图里没找到这个简称），写的是待定：" + names
    if r.matched.missing:
        return "截图里这几列没识别到，写的是待定：" + names
    return "这几项没有数，写的是待定：" + names


def format_results(rows, *, default_time="17:30", show_time=False, separator="\n"):
    lines: list[str] = []
    for r in rows:
        mode, slot, notes = resolve_mode(r.input.time_hint, default_time)
        r.input.time_hint = slot
        r.mode = mode
        r.input.notes = [n for n in r.input.notes if not n.startswith("时间「")]
        for note in notes:
            if note not in r.input.notes:
                r.input.notes.append(note)
        picked, from_text, conflicts = _pick_values(r, {})
        r.has_data = any(picked.get(k) not in (None, "") for k in VALUE_KEYS)
        r.pending = [k for k in VALUE_KEYS if picked.get(k) in (None, "")]
        if r.matched is not None and from_text:
            r.values_source = "截图+文本"
        elif r.matched is not None:
            r.values_source = "截图"
        elif from_text:
            r.values_source = "文本"
        else:
            r.values_source = ""
        for key in conflicts:
            note = f"边际数据窗口里的「{VALUE_NAMES[key]}」和截图不一样，以截图为准"
            if note not in r.input.notes:
                r.input.notes.append(note)
        r.source_note = _source_note(r)
        r.warn_text = _warn_text(r)
        r.line = build_line(r.input, r.matched, mode, overrides=picked, show_time=show_time,
                            warn_text=r.warn_text, source_note=r.source_note)
        lines.append(r.line)
        if r.pending:
            reason = _pending_reason(r)
            if r.matched is not None and r.review and r.review_reason:
                reason = r.review_reason + "；" + reason
            r.review = True
            r.review_reason = reason
        elif not r.review and r.matched is not None and r.matched.missing:
            r.review = True
            r.review_reason = "截图里这几列没识别到：" + "、".join(r.matched.missing)
    return separator.join(lines), list(rows)


# ---------------------------------------------------------------------------
# OCR table reconstruction (stdlib; uses boxes + optional grid from ocr_helper)
# ---------------------------------------------------------------------------
CANONICAL_HEADERS = [
    "操作提示", "债券代码", "债券简称", "债券全称", "是否中标", "本机构投标量（万元）", "本机构中标量（万元）",
    "交款日", "总投单量（万元）", "边际利率/价格", "边际投单量（万元）", "全场倍数", "边际倍数",
    "簿记过程信息更新时间", "簿记过程信息更新频率（分钟）",
]
HEADER_ALIASES = {
    "操作提示": ["操作提示", "提示", "操作"],
    "债券代码": ["债券代码", "代码", "债券编码", "证券代码"],
    "债券简称": ["债券简称", "简称", "债券名称", "证券简称", "债券缩写"],
    "债券全称": ["债券全称", "全称"],
    "是否中标": ["是否中标", "中标", "是否"],
    "本机构投标量（万元）": ["本机构投标量（万元）", "本机构投标量", "投标量（万元）", "投标量", "本机构投标（万元）"],
    "本机构中标量（万元）": ["本机构中标量（万元）", "本机构中标量", "中标量（万元）", "中标量"],
    "交款日": ["交款日", "缴款日", "交款日期"],
    "总投单量（万元）": ["总投单量（万元）", "总投单量", "总投标量（万元）", "总投标量", "总投单"],
    "边际利率/价格": ["边际利率/价格", "边际利率/价", "边际利率", "边际价格", "目前边际", "当前边际", "边际"],
    "边际投单量（万元）": ["边际投单量（万元）", "边际投单量", "边际量（万元）", "边际量"],
    "全场倍数": ["全场倍数", "全场", "全场倍数（倍）"],
    "边际倍数": ["边际倍数", "边际", "边际倍数（倍）"],
    "簿记过程信息更新时间": ["簿记过程信息更新时间", "更新时间", "簿记更新时间"],
    "簿记过程信息更新频率（分钟）": ["簿记过程信息更新频率（分钟）", "更新频率", "频率（分钟）", "更新频率（分钟）"],
}


def _hkey(text: str) -> str:
    return re.sub(r"[\s\(\)（）\/、,，.。:：]", "", norm_text(text).upper())


_ALIAS_INDEX = sorted(
    [(canon, _hkey(alias)) for canon, aliases in HEADER_ALIASES.items() for alias in aliases],
    key=lambda p: len(p[1]), reverse=True,
)


def _match_header(text: str) -> tuple[str, float]:
    t = _hkey(text)
    if not t:
        return "", 0.0
    best = ("", 0.0)
    for canon, alias in _ALIAS_INDEX:
        if not alias:
            continue
        if t == alias:
            score = 1.0
        elif alias in t:
            score = min(0.95, 0.55 + len(alias) / max(len(t), len(alias)))
        elif t in alias and len(t) >= 2:
            score = 0.55 + len(t) / max(len(alias), 1) * 0.3
        else:
            continue
        if score > best[1]:
            best = (canon, score)
    return best


FIRST_NUM_RE = re.compile(r"-?\d+(?:\.\d+)?")


def first_number(text: Any) -> float | None:
    if text is None:
        return None
    s = norm_text(str(text)).replace(",", "")
    s = re.sub(r"(?<![0-9A-Za-z])([OoIl])(?=[0-9.])", lambda m: {"O": "0", "o": "0", "l": "1", "I": "1"}[m.group(1)], s)
    s = re.sub(r"(?<=[0-9.])([OoIl])", lambda m: {"O": "0", "o": "0", "l": "1", "I": "1"}[m.group(1)], s)
    m = FIRST_NUM_RE.search(s)
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None


def _clean_bond_name(text: str) -> str:
    t = norm_text(text)
    t = re.sub(r"^[\-\u2014:：]+", "", t).replace("(", "").replace(")", "")
    return re.sub(r"^\d{4,6}(?=[\u4e00-\u9fff])", "", t)


def _merge_box_text(items: list[dict]) -> str:
    if not items:
        return ""
    items = sorted(items, key=lambda b: (b["y0"], b["x0"]))
    return " ".join(str(b["text"]) for b in items if b.get("text"))


def _cluster_rows(boxes: list[dict], height: float) -> list[tuple[float, float]]:
    if not boxes:
        return [(0.0, height)]
    hs = sorted(b["y1"] - b["y0"] for b in boxes)
    median_h = hs[len(hs) // 2]
    tol = max(6.0, median_h * 0.6)
    centers = sorted((b["y0"] + b["y1"]) / 2 for b in boxes)
    groups: list[list[float]] = []
    for v in centers:
        if groups and v - groups[-1][-1] <= tol:
            groups[-1].append(v)
        else:
            groups.append([v])
    cs = [sum(g) / len(g) for g in groups]
    edges = [0.0]
    for a, b in zip(cs, cs[1:]):
        edges.append((a + b) / 2)
    edges.append(float(height))
    return list(zip(edges, edges[1:]))


def _cluster_columns(boxes: list[dict], header_band: tuple[float, float] | None):
    """Return list of (x0, x1) column spans. Prefer boxes in header band, then all boxes' x ranges."""
    if header_band:
        hb = [b for b in boxes if header_band[0] <= (b["y0"] + b["y1"]) / 2 < header_band[1]]
    else:
        hb = []
    source = hb or boxes
    if not source:
        return []
    items = sorted(source, key=lambda b: b["x0"])
    spans = []
    for i, b in enumerate(items):
        x0 = b["x0"]
        x1 = b["x1"]
        if i > 0:
            prev = items[i - 1]
            x0 = max(x0, (prev["x1"] + b["x0"]) / 2) if prev["x1"] <= b["x0"] else x0
        if i + 1 < len(items):
            nxt = items[i + 1]
            if b["x1"] <= nxt["x0"]:
                x1 = (b["x1"] + nxt["x0"]) / 2
        if x1 - x0 > 4:
            spans.append((x0, x1))
    # merge overlapping spans
    merged = []
    for s in spans:
        if merged and s[0] < merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], s[0] + s[1]))
        else:
            merged.append(s)
    return merged


_MATCH_LIST = sorted(
    {(canon, _hkey(alias)) for canon, aliases in HEADER_ALIASES.items() for alias in aliases} |
    {(canon, _hkey(canon)) for canon in HEADER_ALIASES},
    key=lambda p: len(p[1]), reverse=True,
)


def _map_header_band(band_boxes: list[dict], spans: list[tuple[float, float]]) -> dict[int, str]:
    """Map canonical header names to column indexes from the header band's boxes.

    Handles OCR boxes that span two adjacent narrow columns (e.g. a header text that
    overflows into the next cell): the alias position inside the box text is estimated
    proportionally by its horizontal extent, and longest aliases are consumed first.
    """
    mapped: dict[int, str] = {}
    if not spans:
        return mapped
    for box in band_boxes:
        text = _hkey(box.get("text", ""))
        if not text:
            continue
        masked = list(text)
        for canon, alias in _MATCH_LIST:
            if not alias:
                continue
            current = "".join(masked)
            idx = current.find(alias)
            if idx < 0:
                continue
            frac = (idx + len(alias) / 2) / max(len(current), 1)
            x = float(box.get("x0", 0)) + frac * (float(box.get("x1", 0)) - float(box.get("x0", 0)))
            ci = None
            for i, (x0, x1) in enumerate(spans):
                if x0 <= x < x1:
                    ci = i
                    break
            if ci is None:
                ci = min(range(len(spans)), key=lambda i: abs((spans[i][0] + spans[i][1]) / 2 - x))
            if ci not in mapped:
                mapped[ci] = canon
            for k in range(idx, idx + len(alias)):
                masked[k] = "\u0000"
    return mapped


def table_rows_from_ocr(boxes: list[dict], grid: dict | None, width: float, height: float) -> tuple[list[dict], list[str]]:
    warnings: list[str] = []
    if not boxes:
        return [], ["没有识别到任何文字"]
    if grid and grid.get("rows") and grid.get("cols"):
        row_edges = grid["rows"]
        col_edges = grid["cols"]
        bands = list(zip(row_edges, row_edges[1:]))
        spans = list(zip(col_edges, col_edges[1:]))
        method = "grid"
    else:
        method = "cluster"
        warnings.append("没检测到完整表格框线，已按文字坐标重建，请核对表格数据")
        bands = _cluster_rows(boxes, height)
        spans = _cluster_columns(boxes, bands[0] if bands else None)
    if not spans:
        return [], warnings + ["没能划分出任何列"]
    rows_out: list[list[str]] = []
    band_boxes_kept: list[list[dict]] = []
    for y0, y1 in bands:
        cells_text = []
        any_cell = False
        for x0, x1 in spans:
            cell_boxes = []
            for b in boxes:
                cx = (b["x0"] + b["x1"]) / 2
                cy = (b["y0"] + b["y1"]) / 2
                if x0 <= cx < x1 and y0 <= cy < y1:
                    cell_boxes.append(b)
            txt = _merge_box_text(cell_boxes)
            cells_text.append(txt)
            if txt:
                any_cell = True
        if any_cell:
            rows_out.append(cells_text)
            band_boxes_kept.append([b for b in boxes if y0 <= (b["y0"] + b["y1"]) / 2 < y1])
    if not rows_out:
        return [], warnings + ["没有解析出表格行"]

    # header row = the band whose boxes match the most canonical headers (spanning boxes handled)
    best_idx, best_map, best_score = 0, {}, 0
    for i, bxs in enumerate(band_boxes_kept):
        m = _map_header_band(bxs, spans)
        score = len(set(m.values()))
        if score > best_score:
            best_idx, best_map, best_score = i, m, score
    header_map: dict[int, str] = best_map
    if not header_map:
        warnings.append("表头文字与固定表头清单对不上，已尝试按列位置推断")
    data_rows = rows_out[best_idx + 1:]

    def _col_of(field_name: str, fallback: int) -> int:
        for ci, name in header_map.items():
            if name == field_name:
                return ci
        return fallback

    col_code = _col_of("债券代码", 0)
    col_name = _col_of("债券简称", 1)
    col_margin = _col_of("边际利率/价格", -1)
    col_full = _col_of("全场倍数", -1)
    col_edge = _col_of("边际倍数", -1)

    out: list[dict] = []
    for row in data_rows:
        def at(i):
            return row[i] if 0 <= i < len(row) else ""
        name = _clean_bond_name(at(col_name))
        code = norm_text(at(col_code))
        # fallback: guess name column (most CJK) and numeric columns if headers missing
        if not name and not code:
            best_ci, best_len = -1, 0
            for ci, txt in enumerate(row):
                if _CJK_RE.search(txt or "") and len(txt) > best_len and not re.search(r"(万元|亿元|倍|%|^\\d)", txt or ""):
                    best_ci, best_len = ci, len(txt)
            if best_ci >= 0:
                name = _clean_bond_name(row[best_ci])
        if not name:
            continue
        margin = col_margin
        full = col_full
        edge = col_edge
        if margin < 0 or full < 0 or edge < 0:
            numeric = [ci for ci, txt in enumerate(row) if txt and re.search(r"\d", txt) and not _CJK_RE.search(txt or "") or (txt and re.fullmatch(r"[0-9.]+%?", txt or ""))]
            if margin < 0:
                for ci in numeric:
                    if "%" in (row[ci] or ""):
                        margin = ci
                        break
            rest = [ci for ci in numeric if ci != margin and ci != col_name and ci != col_code]
            if edge < 0 and rest:
                edge = rest[-1]
                rest = rest[:-1]
            if full < 0 and rest:
                full = rest[-1]
        margin_v = first_number(row[margin]) if margin >= 0 else None
        full_v = first_number(row[full]) if full >= 0 else None
        edge_v = first_number(row[edge]) if edge >= 0 else None
        missing = []
        if margin_v is None:
            missing.append("边际利率/价格")
        if full_v is None:
            missing.append("全场倍数")
        if edge_v is None:
            missing.append("边际倍数")
        out.append({"code": code, "name": name, "raw_name": at(col_name), "margin_rate": margin_v,
                    "full_ratio": full_v, "edge_ratio": edge_v, "missing": missing})
    if not out:
        warnings.append("没有从表格中提取出带债券简称的数据行")
    return out, warnings


def ocr_table(images: list) -> dict:
    """OCR one or more table screenshots and return editable table rows."""
    from . import ocr as ocr_engine

    info = ocr_engine.resolve()
    if not info["available"]:
        raise ToolError("OCR 引擎不可用：" + (info["error"] or "请安装 OCR 依赖（scripts/setup_envs.py --env ocr），或直接手工填写下方表格"))

    all_rows: list[dict] = []
    warnings: list[str] = []
    engine_id = info.get("engine")
    engine_used = ocr_engine.engine_label(engine_id)
    for idx, item in enumerate(images or [], start=1):
        name, data = decode_b64_file(item)
        import base64 as _b64

        result = ocr_engine.run_image(_b64.b64encode(data).decode("ascii"), grid=True)
        boxes = result.get("boxes") or []
        grid = result.get("grid")
        rows, ws = table_rows_from_ocr(boxes, grid, float(result.get("width") or 0), float(result.get("height") or 0))
        engine_id = result.get("engine") or engine_id
        engine_used = ocr_engine.engine_label(engine_id)
        for r in rows:
            r["index"] = len(all_rows) + 1
            all_rows.append(r)
        prefix = f"第 {idx} 张图（{name}）：" if len(images or []) > 1 else ""
        for w in ws:
            warnings.append(prefix + w)
        if not rows:
            warnings.append(prefix + "没有识别出数据行，可尝试更清晰的原图或在下方表格手工录入")
    if not all_rows and images:
        warnings.append("所有截图都没有提取出表格行（OCR 文本共 %d 段），可在下方表格手工录入或在文本区粘贴债券行" % 0)
    return {"ok": True, "rows": all_rows, "warnings": warnings,
            "ocr": {"engine": engine_used, "engineId": engine_id, "images": len(images or [])}}


# ---------------------------------------------------------------------------
# spec & run
# ---------------------------------------------------------------------------
TABLE_COLUMNS = [
    {"key": "code", "label": "债券代码", "type": "text"},
    {"key": "name", "label": "债券简称", "type": "text"},
    {"key": "margin_rate", "label": "边际利率/价格", "type": "number"},
    {"key": "full_ratio", "label": "全场倍数", "type": "number"},
    {"key": "edge_ratio", "label": "边际倍数", "type": "number"},
]

SPEC = {
    "id": "bidbook",
    "name": "投标簿记提取",
    "en": "BID BOOK",
    "desc": "投标量表截图 + 债券文本 → 标准簿记文案",
    "group": "一级发行",
    "priority": "high",
    "icon": "fileCheck",
    "intro": "把「投标量固定表头」的表格截图与聊天/邮件里的债券文本行合成固定格式的簿记文案；边际数据可从截图、文本或手工修改取得。",
    "submitLabel": "生成簿记文案",
    "action": {"key": "ocr", "label": "识别截图并提取表格", "section": 0},
    "sections": [
        {"title": "截图识别（可选）", "desc": "上传投标量表截图（可多张）→ 点「识别截图并提取表格」→ 识别结果出现在下方表格，可直接改数。不上传截图也可以直接粘贴/录入表格数据。", "fields": [
            {"key": "images", "label": "投标量表截图", "type": "images", "accept": "image/*", "multiple": True},
            {"key": "tableRows", "label": "截图表格数据（可手工修改）", "type": "table", "min_rows": 0, "columns": TABLE_COLUMNS, "default_rows": []},
        ]},
        {"title": "债券文本行（必填）", "desc": "一行一只。程序只取【区间】、简称、期限、规模、评级；简称是唯一对接口。", "fields": [
            {"key": "bondsText", "label": "债券文本行", "type": "textarea", "rows": 6, "required": True,
             "placeholder": "17:30 【1.3-2.3】，26武清经开MTN007，2Y，1.5亿，AA+，10-12 簿记，10-13 缴款，10-14 上市"},
        ]},
        {"title": "边际数据（可选）", "desc": "截图里没有识别到的边际利率/价格、全场倍数、边际倍数可在这里补充；带标签最稳，否则按顺序识别。", "fields": [
            {"key": "valuesText", "label": "边际数据文本", "type": "textarea", "rows": 4,
             "placeholder": "26天津城投CP001 边际2.30% 全场1.55倍 边际倍数3.10倍"},
        ]},
        {"title": "输出选项", "fields": [
            select_field("defaultTime", "输出时点", [("auto", "自动（按电脑时间）"), ("current", "目前边际"), ("final", "最终边际")], "auto"),
            {"key": "threshold", "label": "简称匹配门槛（0.5–1.0）", "type": "number", "default": 0.90, "step": 0.01},
            {"key": "showTime", "label": "每行前显示时点", "type": "bool", "default": False},
        ]},
    ],
    "notes": [
        "一行一只、一个不少：没匹配到或没识别到的项写「待定」，绝不猜数；17:30/17:40/17:50 → 目前边际，18:00 → 最终边际。",
        "数值优先级：手工修改（表格内改）> 截图 > 边际数据文本；两者不一致时以截图为准并在提示中说明。",
        "截图识别需要可用的 OCR 引擎：macOS 自带 Apple Vision（免安装，设置中可选）或开源 RapidOCR（可选环境 python scripts/setup_envs.py --env ocr）；没有 OCR 时文本与表格路径照常可用。",
    ],
}


def defaults() -> dict:
    return {"images": [], "tableRows": [], "bondsText": "", "valuesText": "", "defaultTime": "auto", "threshold": 0.90, "showTime": False}


def sample() -> dict:
    return {
        "images": [],
        "tableRows": [
            {"code": "", "name": "26武清经开MTN007", "margin_rate": 1.81, "full_ratio": 1.77, "edge_ratio": 2.00},
            {"code": "", "name": "26武清经开MTN008", "margin_rate": 1.87, "full_ratio": 1.55, "edge_ratio": 3.10},
            {"code": "", "name": "26武清经开MTN009", "margin_rate": 1.95, "full_ratio": 1.20, "edge_ratio": 1.50},
        ],
        "bondsText": "17:30 【1.3-2.3】，26武清经开MTN007，2Y，1.5亿，AA+，10-12 簿记，10-13 缴款，10-14 上市\n【1.5-2.5】，26武清经开MTN008，2.5Y，1.4亿，AA+，10-13 簿记\n【2.0-3.0】，26武清经开MTN009，3Y，1.8亿，AA+，10-12 簿记\n18:00 【1.8-2.8】，26天津城投CP001，1Y，2亿，AAA，10-14 簿记",
        "valuesText": "26天津城投CP001 边际2.15% 全场1.65倍 边际倍数1.20倍",
        "defaultTime": "auto",
        "threshold": 0.90,
        "showTime": False,
    }


def _table_row_from_dict(raw: dict, index: int) -> TableRow:
    name = str(raw.get("name") or raw.get("code") or "").strip()
    code = str(raw.get("code") or "").strip()
    vals = {}
    missing = []
    for key, label in (("margin_rate", "边际利率/价格"), ("full_ratio", "全场倍数"), ("edge_ratio", "边际倍数")):
        v = raw.get(key)
        if v in (None, ""):
            vals[key] = None
            missing.append(label)
        else:
            try:
                vals[key] = opt_float(v)
            except ToolError as exc:
                raise ToolError(f"表格第 {index} 行「{label}」不是有效数字：{v}") from exc
            if vals[key] is None:
                missing.append(label)
    return TableRow(code=code, name=name, raw_name=name, margin_rate=vals["margin_rate"], full_ratio=vals["full_ratio"],
                    edge_ratio=vals["edge_ratio"], index=index, missing=missing)


def run(payload: dict) -> dict:
    threshold = opt_float(payload.get("threshold"))
    threshold = 0.90 if threshold is None else float(threshold)
    if not (0.3 <= threshold <= 1.0):
        raise ToolError("简称匹配门槛应在 0.3–1.0 之间")
    choice = str(payload.get("defaultTime") or "auto")
    show_time = bool(payload.get("showTime"))
    auto_mode = resolve_default_time(choice)

    raw_table = payload.get("tableRows") if isinstance(payload.get("tableRows"), list) else []
    table_rows: list[TableRow] = []
    for i, row in enumerate(raw_table, start=1):
        if not isinstance(row, dict):
            continue
        if all(row.get(k) in (None, "") for k in ("code", "name", "margin_rate", "full_ratio", "edge_ratio")):
            continue
        table_rows.append(_table_row_from_dict(row, len(table_rows) + 1))

    bonds_text = str(payload.get("bondsText") or "")
    if not bonds_text.strip():
        raise ToolError("请粘贴至少一行债券文本（如：17:30 【1.3-2.3】，26武清经开MTN007，2Y，1.5亿，AA+，10-12 簿记）")
    inputs, skipped = parse_input(bonds_text, auto_mode=auto_mode, strict=True)
    if not inputs:
        raise ToolError("债券文本行里没有识别到有效的债券行；请确认每行包含【区间】、债券简称、期限、规模、评级等信息")

    problems: list[str] = []
    value_rows = parse_values(str(payload.get("valuesText") or ""), problems)

    results = match_rows(inputs, table_rows, threshold=threshold, value_rows=value_rows)
    text, results = format_results(results, default_time=auto_mode, show_time=show_time)

    warnings: list[str] = []
    for s in skipped:
        warnings.append(f"已跳过不像债券说明的行：{s[:60]}")
    for p in problems:
        warnings.append(p)
    for i, r in enumerate(results, start=1):
        for note in r.input.notes:
            warnings.append(f"第 {i} 行（{r.input.display_name or r.input.name}）：{note}")
        if r.review and r.review_reason:
            warnings.append(f"第 {i} 行：{r.review_reason}")

    detail_rows = []
    for i, r in enumerate(results, start=1):
        detail_rows.append({
            "index": str(i),
            "input": r.input.display_name or r.input.name,
            "matched": (r.matched.name if r.matched else "—"),
            "source": r.values_source or "—",
            "mode": r.mode,
            "status": "需核对" if r.review else "已匹配",
        })
    tables = [{
        "title": "逐行明细",
        "columns": [
            {"key": "index", "label": "序号"}, {"key": "input", "label": "输入债券"},
            {"key": "matched", "label": "匹配表格行"}, {"key": "source", "label": "数据来源"},
            {"key": "mode", "label": "时点模式"}, {"key": "status", "label": "状态"},
        ],
        "rows": detail_rows,
    }]
    metrics = [
        {"label": "债券行数", "value": str(len(results)), "unit": "只"},
        {"label": "截图匹配", "value": str(sum(1 for r in results if r.matched is not None)), "unit": "只"},
        {"label": "需核对", "value": str(sum(1 for r in results if r.review)), "unit": "只"},
        {"label": "输出时点", "value": auto_mode},
    ]
    return {
        "text": text,
        "textBlocks": [{"title": "簿记文案（可直接发送）", "text": text, "copy": True}],
        "metrics": metrics,
        "tables": tables,
        "warnings": warnings,
        "outputs": [output_text("簿记文案.txt", text)],
    }
