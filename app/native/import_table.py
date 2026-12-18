"""Import tabular data (xlsx/csv) into rows matching a native table field schema."""

from __future__ import annotations

import re
from typing import Any

from . import xlsx
from .common import ToolError, parse_date_any, decode_b64_file


def _nh(text: Any) -> str:
    s = re.sub(r"[\s\u3000]+", "", str(text if text is not None else "")).upper()
    s = s.replace("（", "(").replace("）", ")").replace("／", "/")
    return s


def _column_candidates(col: dict) -> list[str]:
    names = [col.get("key", ""), col.get("label", "")]
    names += list(col.get("aliases") or [])
    return [_nh(n) for n in names if str(n or "").strip()]


def _guess_header(rows: list[list], columns: list[dict], max_scan: int = 15) -> tuple[int, dict[int, dict], int]:
    """Return (header_index, {col_index: column}, matched_count)."""
    cands = {i: _column_candidates(col) for i, col in enumerate(columns)}
    best_row, best_map, best_hits = 0, {}, 0
    for r_idx, row in enumerate(rows[:max_scan]):
        mapping: dict[int, dict] = {}
        used_keys: set[str] = set()
        hits = 0
        for c_idx, cell in enumerate(row):
            key = _nh(cell)
            if not key:
                continue
            for i, names in cands.items():
                if columns[i]["key"] in used_keys:
                    continue
                if key in names:
                    mapping[c_idx] = columns[i]
                    used_keys.add(columns[i]["key"])
                    hits += 1
                    break
        if hits > best_hits:
            best_row, best_map, best_hits = r_idx, mapping, hits
    return best_row, best_map, best_hits


def _coerce(value: Any, col: dict) -> Any:
    if value is None or (isinstance(value, str) and value.strip() == ""):
        return None if col.get("type") in ("number", "date") else ""
    kind = col.get("type")
    if kind == "number":
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return value
        text = str(value).strip().replace(",", "").replace("，", "").replace("%", "").replace("％", "")
        try:
            f = float(text)
            return int(f) if f.is_integer() else f
        except ValueError:
            return str(value).strip()
    if kind == "date":
        try:
            return parse_date_any(value).isoformat()
        except ToolError:
            return str(value).strip()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def import_rows(filename: str, data: bytes, columns: list[dict]) -> dict:
    tables = xlsx.read_tables(filename, data)
    if not tables:
        raise ToolError("文件里没有读到任何工作表")
    chosen = None
    chosen_info = None
    for sheet in tables:
        rows = sheet.get("rows") or []
        if not rows:
            continue
        header_idx, mapping, hits = _guess_header(rows, columns)
        score = (hits, len(rows))
        if chosen_info is None or score > chosen_info[0]:
            chosen, chosen_info = (sheet, header_idx, mapping, hits), (score, sheet.get("name", ""))
    if chosen is None:
        raise ToolError("文件里没有数据")
    sheet, header_idx, mapping, hits = chosen
    rows = sheet.get("rows") or []
    warnings: list[str] = []
    if hits == 0:
        # positional fallback
        width = max((len(r) for r in rows), default=0)
        mapping = {i: columns[i] for i in range(min(len(columns), width))}
        header_idx = 0
        warnings.append("没有匹配到表头名称，已按列顺序导入，请核对每列对应关系")
    missing = [c["label"] for c in columns if c["key"] not in {m["key"] for m in mapping.values()}]
    if missing and hits > 0:
        warnings.append("未在文件中找到这些列（将留空或手工补充）：" + "、".join(missing))
    out: list[dict] = []
    for raw in rows[header_idx + 1:]:
        if not raw or all(v is None or str(v).strip() == "" for v in raw):
            continue
        item: dict[str, Any] = {c["key"]: (None if c.get("type") in ("number", "date") else "") for c in columns}
        for c_idx, col in mapping.items():
            if c_idx < len(raw):
                item[col["key"]] = _coerce(raw[c_idx], col)
        if all(v in (None, "") for v in item.values()):
            continue
        out.append(item)
    return {"ok": True, "rows": out, "sheet": sheet.get("name", ""), "matchedColumns": hits, "warnings": warnings, "totalRows": len(out)}


def import_from_payload(payload: dict) -> dict:
    columns = payload.get("columns")
    if not isinstance(columns, list) or not columns:
        raise ToolError("缺少列定义")
    file_value = payload.get("file") or {"name": payload.get("filename", ""), "base64": payload.get("data_base64", "")}
    filename, data = decode_b64_file(file_value)
    return import_rows(filename, data, columns)
