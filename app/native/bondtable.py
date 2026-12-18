"""境内债制表（V2 原生实现）：Excel 原始表 → 地方债 / 信用债标准 11 列表 + 待发行播报。"""

from __future__ import annotations

import json
import re
from collections import OrderedDict
from datetime import date, datetime, timedelta
from pathlib import Path

from .common import ToolError, b64, field, output_text, output_xlsx, select_field, decode_b64_file
from . import xlsx

CONFIG_PATH = Path(__file__).with_name("bondtable_mapping.json")
BOND_TYPES = ("地方债", "信用债")
BOND_ALIASES = {"地方债": ("地方政府债",), "信用债": ("商金债",)}
_EPOCH = datetime(1899, 12, 30)


def load_config() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def _norm_header(h) -> str:
    return re.sub(r"[\s\u3000]+", "", str(h if h is not None else ""))


def _is_missing(v) -> bool:
    return v is None or (isinstance(v, str) and v.strip() == "")


def _text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _serial(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if 20000 <= f <= 80000 and not isinstance(v, bool):
        return _EPOCH + timedelta(days=f)
    return None


def normalize_date(v) -> str:
    if _is_missing(v):
        return ""
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, date):
        return v.isoformat()
    ser = _serial(v)
    if ser is not None:
        return ser.strftime("%Y-%m-%d")
    s = _text(v)
    s = re.sub(r"\s+00:00:00(\.0)?$", "", s)
    m = re.match(r"^(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})日?$", s)
    if m:
        y, mo, dd = (int(x) for x in m.groups())
        return f"{y:04d}-{mo:02d}-{dd:02d}"
    m = re.match(r"^(\d{5})(\.0)?$", s)
    if m and 40000 <= int(m.group(1)) <= 60000:
        return (_EPOCH + timedelta(days=int(m.group(1)))).strftime("%Y-%m-%d")
    return s


def normalize_time(v) -> str:
    if _is_missing(v):
        return ""
    if isinstance(v, (datetime,)):
        return v.strftime("%H:%M")
    s = _text(v)
    dm = re.match(r"^\d{4}[-/.年]\d{1,2}[-/.月]\d{1,2}日?\s*", s)
    if dm:
        s = s[dm.end():]
    return re.sub(r"(\d{1,2}):(\d{1,2})(?::\d{1,2})?", lambda m: f"{int(m.group(1)):02d}:{int(m.group(2)):02d}", s)


def normalize_deadline(v) -> str:
    if _is_missing(v):
        return ""
    if isinstance(v, datetime):
        base = v.strftime("%m-%d")
        return f"{base} {v.strftime('%H:%M')}" if (v.hour or v.minute) else base
    if isinstance(v, date):
        return v.strftime("%m-%d")
    ser = _serial(v)
    if ser is not None:
        base = ser.strftime("%m-%d")
        return f"{base} {ser.strftime('%H:%M')}" if (ser.hour or ser.minute) else base
    s = _text(v)
    m = re.search(r"(?:(\d{4})[-/.年])?(\d{1,2})[-/.月](\d{1,2})日?(?:\s*(\d{1,2}):(\d{1,2}))?", s)
    if not m:
        return s
    mo, dd = int(m.group(2)), int(m.group(3))
    if not (1 <= mo <= 12 and 1 <= dd <= 31):
        return s
    out = f"{mo:02d}-{dd:02d}"
    if m.group(4) is not None:
        out += f" {int(m.group(4)):02d}:{int(m.group(5)):02d}"
    return out


def compose_deadline(row) -> str:
    d_raw = row[0] if row else None
    t_raw = row[1] if len(row) > 1 else None
    if _is_missing(d_raw):
        return ""
    ds = normalize_date(d_raw)
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", ds)
    base = f"{m.group(2)}-{m.group(3)}" if m else ds
    ts = "" if _is_missing(t_raw) else normalize_time(t_raw).strip()
    return f"{base} {ts}" if ts else base


def compose_range(row) -> str:
    low = row[0] if row else None
    high = row[1] if len(row) > 1 else None
    if _is_missing(low) or _is_missing(high):
        return ""
    return f"{_text(low)}-{_text(high)}"


def compose_rating(row) -> str:
    main = row[0] if row else None
    sub = row[1] if len(row) > 1 else None
    m_miss, s_miss = _is_missing(main), _is_missing(sub)
    if m_miss and s_miss:
        return ""
    return f"{'' if m_miss else _text(main)}/{'' if s_miss else _text(sub)}"


def compose_first(row):
    for v in row:
        if not _is_missing(v):
            return v
    return ""


def keep_text(v) -> str:
    if _is_missing(v):
        return ""
    s = _text(v)
    if re.fullmatch(r"-?\d+\.0+", s):
        s = s.split(".", 1)[0]
    return s


def normalize_period(v) -> str:
    if _is_missing(v):
        return ""
    s = _text(v).replace("年", "Y")
    if s.lower().endswith("y"):
        return s[:-1] + "Y"
    if re.fullmatch(r"\d+(\.\d+)?", s):
        return f"{s}Y"
    return s


def format_amount(v):
    if _is_missing(v):
        return ""
    try:
        f = float(str(v).replace(",", ""))
        return round(f, 10) if not f.is_integer() else int(f)
    except ValueError:
        return v


TRANSFORMS = {
    "date_normalize": normalize_date,
    "time_normalize": normalize_time,
    "deadline_normalize": normalize_deadline,
    "deadline_compose": compose_deadline,
    "range_compose": compose_range,
    "rating_compose": compose_rating,
    "first_nonempty": compose_first,
    "keep_text": keep_text,
    "period_y": normalize_period,
}


def detect_bond_type(name: str) -> str | None:
    s = str(name or "")
    for key in BOND_TYPES:
        if key in s:
            return key
    for key, aliases in BOND_ALIASES.items():
        if any(a in s for a in aliases):
            return key
    return None


def _find_header_row(rows: list[list], known_norm: set[str], max_scan: int = 10) -> int:
    best_row, best_hits = 0, 0
    for i, row in enumerate(rows[:max_scan]):
        hits = sum(1 for v in row if _norm_header(v) in known_norm)
        if hits > best_hits:
            best_row, best_hits = i, hits
    return best_row if best_hits >= 5 else 0


def _lookup(row: list, known_norm: set[str]) -> dict[str, int]:
    lookup: dict[str, int] = {}
    for idx, cell in enumerate(row):
        k = _norm_header(cell)
        if k and k not in lookup:
            lookup[k] = idx
    return lookup


def _cell(row: list, idx: int):
    return row[idx] if 0 <= idx < len(row) else None


def convert_sheet(rows: list[list], config: dict, bond_type: str):
    bt = config["bond_types"][bond_type]
    mapping = bt["column_mapping"]
    source_norm = {_norm_header(h) for h in bt.get("source_headers", [])}
    header_idx = _find_header_row(rows, source_norm)
    if not rows:
        return [], [], []
    header = [_text(c) for c in rows[header_idx]]
    lookup = _lookup(header, source_norm)
    warnings: list[str] = []
    out_rows: list[dict] = []
    for raw in rows[header_idx + 1:]:
        if all(_is_missing(v) for v in raw):
            continue
        item: dict = {}
        for target in bt["target_headers"]:
            spec = mapping.get(target, {})
            if spec.get("mode") == "placeholder_empty":
                item[target] = ""
                continue
            src_names = spec.get("sources") or ([spec["source"]] if spec.get("source") else [])
            src_norms = [_norm_header(s) for s in src_names]
            if not src_names or any(s not in lookup for s in src_norms):
                missing = "、".join(n for n, s in zip(src_names, src_norms) if s not in lookup) or target
                msg = f"原始表中未找到列【{missing}】，目标列【{target}】整列留空，请核对表头"
                if msg not in warnings:
                    warnings.append(msg)
                item[target] = ""
                continue
            vals = [_cell(raw, lookup[s]) for s in src_norms]
            fn = TRANSFORMS.get(spec.get("transform") or "")
            if len(src_norms) > 1:
                value = fn(tuple(vals)) if fn else compose_first(vals)
            else:
                value = fn(vals[0]) if fn else vals[0]
            if _is_missing(value):
                value = ""
            elif isinstance(value, str):
                value = value.strip()
            item[target] = value
        if "发行量(亿)" in item:
            item["发行量(亿)"] = format_amount(item["发行量(亿)"])
        if all(_is_missing(v) for v in item.values()):
            continue
        out_rows.append(item)

    # stable sort (blank sort key last) — e.g. 地方债 by 发行日
    order_cfg = bt.get("row_order") or {}
    sort_key = order_cfg.get("sort_by")
    if sort_key and sort_key in bt["target_headers"]:
        def keyfn(pair):
            i, row = pair
            v = _text(row.get(sort_key))
            return (v == "", v, i)
        out_rows = [row for _, row in sorted(enumerate(out_rows), key=keyfn)]

    # highlight rows (kept in place)
    highlight_rows: list[int] = []
    hl = bt.get("row_highlight") or {}
    match_col = hl.get("match_column")
    keywords = hl.get("keywords") or []
    if match_col and keywords:
        highlight_rows = [i for i, row in enumerate(out_rows) if any(k in _text(row.get(match_col)) for k in keywords)]
    return out_rows, warnings, highlight_rows


# ---------------------------------------------------------------------------
# 播报文本
# ---------------------------------------------------------------------------
def region_short(short_name) -> str:
    raw = str(short_name or "").strip()
    s = re.sub(r"^\d+", "", raw)
    if "债" in s:
        head = s.split("债", 1)[0]
    else:
        m = re.match(r"^[^\d]+", s)
        head = m.group(0) if m else s
    head = re.sub(r"[（(].*?[）)]", "", head).strip()
    while True:
        stripped = False
        for suf in ("续发", "续"):
            if head.endswith(suf) and len(head) > len(suf):
                head = head[: -len(suf)].strip()
                stripped = True
                break
        if not stripped:
            break
    return head or raw


def _term_sort_key(term: str):
    m = re.match(r"^(\d+(?:\.\d+)?)", str(term).strip())
    return (0, float(m.group(1))) if m else (1, 0.0)


def _num_or_zero(v) -> float:
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return 0.0


def _fmt_amount(v) -> str:
    try:
        f = float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return str(v)
    return f"{f:g}"


def _date_head(d: str) -> str:
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})$", d)
    return f"{int(m.group(2))}/{int(m.group(3))}" if m else d


def make_local_text(rows: list[dict], word: str = "本周") -> str:
    usable = [r for r in rows if _text(r.get("发行日"))]
    if not usable:
        return ""
    total = sum(_num_or_zero(r.get("发行量(亿)")) for r in usable)
    lines = [f"*{word}地方债待发行*【{total:.4f} 亿】"]
    dates = []
    for r in usable:
        d = _text(r.get("发行日"))
        if d not in dates:
            dates.append(d)
    for d in dates:
        lines.append("")
        lines.append(_date_head(d))
        group = [r for r in usable if _text(r.get("发行日")) == d]
        regions: OrderedDict[str, dict] = OrderedDict()
        for r in group:
            region = region_short(r.get("债券简称"))
            entry = regions.setdefault(region, {"amount": 0.0, "terms": []})
            entry["amount"] += _num_or_zero(r.get("发行量(亿)"))
            term = re.sub(r"[（(].*?[）)]", "", _text(r.get("期限"))).strip()
            if term and term not in entry["terms"]:
                entry["terms"].append(term)
        for region, entry in regions.items():
            terms = sorted(entry["terms"], key=_term_sort_key)
            per = f"（{' '.join(terms)}）" if terms else ""
            lines.append(f"{region} {entry['amount']:.4f} 亿{per}")
    return "\n".join(lines)


def make_credit_text(rows: list[dict], word: str = "本周") -> str:
    usable = [r for r in rows if _text(r.get("发行日"))]
    if not usable:
        return ""
    total = sum(_num_or_zero(r.get("发行量(亿)")) for r in usable)
    lines = [f"*{word}商金债待发行*【{_fmt_amount(total)}亿】"]
    dates = []
    for r in usable:
        d = _text(r.get("发行日"))
        if d not in dates:
            dates.append(d)
    for d in dates:
        lines.append("")
        lines.append(_date_head(d))
        for r in usable:
            if _text(r.get("发行日")) != d:
                continue
            per = f"（{_text(r.get('期限'))}）" if _text(r.get("期限")) else ""
            lines.append(f"{_text(r.get('债券简称'))} {_fmt_amount(r.get('发行量(亿)'))}亿{per}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# UI schema
# ---------------------------------------------------------------------------
SPEC = {
    "id": "bondtable",
    "name": "境内债制表",
    "en": "BOND TABLE",
    "desc": "地方债 / 信用债原始表 → 标准表 + 待发行播报",
    "group": "一级发行",
    "priority": "high",
    "icon": "table",
    "intro": "上传地方债（35 列招标表）或信用债（52 列导出表）原始 Excel，一键生成 11 列标准表，并可生成今日/本周待发行播报。",
    "submitLabel": "生成标准表与播报",
    "sections": [
        {"title": "原始文件", "desc": "支持 .xlsx（旧版 .xls 请先在 Excel 中另存为 .xlsx）；多工作表时按工作表名/文件名自动识别债种，也可手动指定。", "fields": [
            field("file", "上传原始 Excel", "file", accept=".xlsx,.csv", required=True),
            select_field("bond_type", "债种", [("auto", "自动识别"), ("地方债", "地方债"), ("信用债", "信用债")], "auto"),
            select_field("word", "播报头行", [("本周", "本周"), ("今日", "今日")], "本周"),
        ]},
    ],
    "notes": [
        "地方债：发行日按招标日、发行时间按招标时间、招标系统按招标场所；标黄关键词（贵州/陕西/江西/西藏）整行标黄但不置顶，整表按发行日升序、空值最后。",
        "信用债：截标时间归一为 月-日 时:分；发行日取发行起始日；发行量=实际发行优先、空则计划发行；主/债评级=主体评级/债项评级；YY评级取 YY评分。",
        "播报头行的【】为全表发行量合计；地方债同日同地区合并，信用债每券一行。",
    ],
}


def defaults() -> dict:
    return {"file": None, "bond_type": "auto", "word": "本周"}


def _sample_file() -> dict:
    config = load_config()
    sheets = []
    local_rows = [
        {"招标日": "2026-09-24", "招标时间": "09:30-10:10", "招标场所": "中央国债登记结算有限责任公司", "债券代码": "019742", "债券简称": "26贵州债12", "类型": "专项", "性质": "新增", "期限": "5年", "发行量(亿元)": 12.5, "缴款日": "2026-09-25", "上市日": "2026-09-28"},
        {"招标日": "2026-09-24", "招标时间": "10:30-11:10", "招标场所": "中央国债登记结算有限责任公司", "债券代码": "019743", "债券简称": "26广东债40(续发)", "类型": "一般", "性质": "再融资", "期限": "10年", "发行量(亿元)": 30.1234, "缴款日": "2026-09-25", "上市日": "2026-09-28"},
        {"招标日": "2026-09-25", "招标时间": "9:30", "招标场所": "中央国债登记结算有限责任公司", "债券代码": "019744", "债券简称": "26内蒙古27", "类型": "专项", "性质": "新增", "期限": "20年", "发行量(亿元)": 40, "缴款日": "2026-09-26", "上市日": "2026-09-29"},
    ]
    credit_rows = [
        {"截标时间": "2026-09-24 17:00", "发行起始日": "2026-09-24", "债券简称": "26重庆银行债01", "发行期限": "3年", "计划发行(亿)": 20, "实际发行(亿)": None, "投标区间(%)": "1.8-2.5", "主体评级": "AAA", "债项评级": "AA+", "发行人": "重庆银行", "YY评分": "AA+", "缴款日": "2026-09-25", "公告日": "2026-09-23"},
    ]
    for bond_type, data_rows in (("地方债", local_rows), ("信用债", credit_rows)):
        headers = config["bond_types"][bond_type]["source_headers"]
        cols = [{"key": f"c{i}", "label": h, "width": 16} for i, h in enumerate(headers)]
        rows = []
        for src in data_rows:
            item = {}
            for i, h in enumerate(headers):
                item[f"c{i}"] = src.get(h)
            rows.append(item)
        sheets.append({"name": bond_type, "columns": cols, "rows": rows})
    data = xlsx.write_xlsx(sheets)
    return {"name": "示例_制表数据.xlsx", "base64": b64(data)}


def sample() -> dict:
    return {"file": _sample_file(), "bond_type": "auto", "word": "本周"}


def run(payload: dict) -> dict:
    if not payload.get("file"):
        raise ToolError("请先上传原始 Excel 文件")
    filename, data = decode_b64_file(payload.get("file"))
    try:
        tables = xlsx.read_tables(filename, data)
    except ValueError as exc:
        raise ToolError(str(exc)) from exc
    if not tables:
        raise ToolError("文件里没有读到任何工作表")
    config = load_config()
    forced = str(payload.get("bond_type") or "auto")
    if forced not in ("auto",) + BOND_TYPES:
        raise ToolError("债种不在可选范围内")
    word = str(payload.get("word") or "本周")

    results: dict[str, list[dict]] = {t: [] for t in BOND_TYPES}
    highlights: dict[str, list[int]] = {t: [] for t in BOND_TYPES}
    warnings: list[str] = []
    notes: list[str] = []
    for sheet in tables:
        sheet_name = str(sheet.get("name") or "")
        rows = sheet.get("rows") or []
        if not rows:
            continue
        btype = forced if forced != "auto" else (detect_bond_type(sheet_name) or detect_bond_type(filename))
        if btype not in BOND_TYPES:
            warnings.append(f"工作表「{sheet_name}」未识别出债种（文件名/表名无地方债/信用债关键词），已跳过；可手动选择债种后重试")
            continue
        converted, ws, hl = convert_sheet(rows, config, btype)
        offset = len(results[btype])
        results[btype].extend(converted)
        highlights[btype].extend(offset + i for i in hl)
        for w in ws:
            msg = f"[{btype}/{sheet_name}] {w}"
            if msg not in warnings:
                warnings.append(msg)
        notes.append(f"工作表「{sheet_name}」→ {btype}：{len(converted)} 行")

    if not results["地方债"] and not results["信用债"]:
        raise ToolError("没有识别到可处理的数据。请确认表头包含源表列名（地方债 35 列 / 信用债 52 列），或手动指定债种。")

    previews = []
    text_blocks = []
    outputs = []
    metrics = [{"label": "工作表数", "value": str(len(tables)), "unit": "个"}]
    for btype in BOND_TYPES:
        rows = results[btype]
        if not rows:
            continue
        headers = config["bond_types"][btype]["target_headers"]
        metrics.append({"label": f"{btype}行数", "value": str(len(rows)), "unit": "行"})
        previews.append({
            "title": f"{btype} · 标准表",
            "columns": [{"key": h, "label": h, "align": "right" if h == "发行量(亿)" else "left"} for h in headers],
            "rows": rows,
            "highlight_rows": highlights[btype],
            "highlight_note": "黄色高亮：简称含 贵州/陕西/江西/西藏" if btype == "地方债" and highlights[btype] else "",
        })
        columns = [{"key": h, "label": h, "width": 16 if h == "发行量(亿)" else None, "number_format": "0.00" if h == "发行量(亿)" else None} for h in headers]
        for c in columns:
            if not c.get("width"):
                c.pop("width", None)
            if not c.get("number_format"):
                c.pop("number_format", None)
        outputs.append(output_xlsx(f"{btype}_制表结果.xlsx", [{
            "name": btype, "columns": columns, "rows": rows, "highlight_rows": highlights[btype],
        }]))
        text = make_local_text(rows, word) if btype == "地方债" else make_credit_text(rows, word)
        if text:
            title = "地方债待发行播报" if btype == "地方债" else "商金债待发行播报"
            text_blocks.append({"title": f"{title}（{word}）", "text": text, "copy": True})
            outputs.append(output_text(f"{title}_{word}.txt", text))

    return {"metrics": metrics, "tables": previews, "textBlocks": text_blocks, "warnings": warnings, "notes": notes, "outputs": outputs}
