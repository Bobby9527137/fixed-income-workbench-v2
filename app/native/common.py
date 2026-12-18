"""Shared helpers for V2 native tools (stdlib only)."""

from __future__ import annotations

import base64
import copy
import datetime as _dt
import math
import re
from typing import Any


class ToolError(ValueError):
    """A user-facing validation error."""


def is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() == ""
    if isinstance(value, float) and math.isnan(value):
        return True
    return False


def opt_float(value: Any) -> float | None:
    """Parse a number loosely; blank -> None; invalid -> ToolError."""
    if is_blank(value):
        return None
    if isinstance(value, bool):
        raise ToolError(f"「{value}」不是有效数字")
    if isinstance(value, (int, float)):
        num = float(value)
        if math.isnan(num) or math.isinf(num):
            return None
        return num
    text = str(value).strip().replace(",", "").replace("，", "").replace("%", "").replace("％", "").replace(" ", "")
    if text in ("-", "--", "—", "N/A", "n/a", "na", "NA", "无"):
        return None
    try:
        return float(text)
    except ValueError:
        raise ToolError(f"「{value}」无法解析为数字") from None


def to_float(value: Any, label: str = "数值") -> float:
    num = opt_float(value)
    if num is None:
        raise ToolError(f"{label}不能为空")
    return num


def opt_int(value: Any) -> int | None:
    num = opt_float(value)
    return None if num is None else int(round(num))


def parse_date_any(value: Any, label: str = "日期") -> _dt.date:
    """Parse common date inputs, including Excel serial numbers (1900 date system)."""
    if isinstance(value, _dt.datetime):
        return value.date()
    if isinstance(value, _dt.date):
        return value
    if is_blank(value):
        raise ToolError(f"{label}不能为空")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        n = float(value)
        if 20000 <= n <= 80000:  # 1954..2119, Excel serial
            return _dt.date(1899, 12, 30) + _dt.timedelta(days=int(n))
        raise ToolError(f"{label}格式不对：{value}")
    text = str(value).strip()
    if re.fullmatch(r"\d{5}(\.0+)?", text):
        n = float(text)
        if 20000 <= n <= 80000:
            return _dt.date(1899, 12, 30) + _dt.timedelta(days=int(n))
    text = text.replace("/", "-").replace(".", "-")
    m = re.match(r"^(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日?$", text)
    if m:
        text = f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    if re.fullmatch(r"\d{8}", text):
        text = f"{text[:4]}-{text[4:6]}-{text[6:]}"
    try:
        return _dt.date.fromisoformat(text[:10])
    except ValueError as exc:
        raise ToolError(f"{label}格式不对：{value}（应为 YYYY-MM-DD）") from exc


def fmt(value: Any, digits: int = 2) -> str:
    if value is None:
        return ""
    try:
        f = float(value)
    except (TypeError, ValueError):
        return str(value)
    if math.isnan(f) or math.isinf(f):
        return ""
    return f"{f:,.{digits}f}"


def numstr(value: Any, digits: int = 2) -> str:
    """Plain decimal string without thousands separators."""
    try:
        f = float(value)
    except (TypeError, ValueError):
        return str(value)
    return f"{f:.{digits}f}"


def text_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def clean_row(row: Any) -> dict[str, Any]:
    return row if isinstance(row, dict) else {}


def defaults_from_sections(sections: list[dict]) -> dict[str, Any]:
    data: dict[str, Any] = {}
    for section in sections:
        for field in section.get("fields", []):
            key = field["key"]
            kind = field.get("type")
            if kind == "table":
                data[key] = [dict(r) for r in field.get("default_rows", [])]
            elif kind in ("images", "image"):
                data[key] = [] if kind == "images" else None
            elif kind == "file":
                data[key] = None
            elif kind == "bool":
                data[key] = bool(field.get("default", False))
            else:
                data[key] = field.get("default", "")
    return data


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def decode_b64_file(value: Any) -> tuple[str, bytes]:
    """Accept {name, base64} or {filename, data_base64} or a data URL string."""
    if isinstance(value, dict):
        name = str(value.get("name") or value.get("filename") or "upload.bin")
        raw = value.get("base64") or value.get("data_base64") or value.get("data") or ""
    elif isinstance(value, str):
        name = "upload.bin"
        raw = value
    else:
        raise ToolError("文件内容缺失")
    raw = str(raw)
    if raw.startswith("data:"):
        raw = raw.split(",", 1)[-1]
    try:
        return name, base64.b64decode(raw, validate=False)
    except Exception as exc:  # noqa: BLE001
        raise ToolError("文件内容不是合法的 Base64") from exc


def deep_copy(value: Any) -> Any:
    return copy.deepcopy(value)


def table_rows(payload: dict, key: str) -> list[dict]:
    rows = payload.get(key)
    if not isinstance(rows, list):
        return []
    return [r for r in rows if isinstance(r, dict)]


def output_xlsx(name: str, sheets: list[dict]) -> dict[str, Any]:
    from . import xlsx

    data = xlsx.write_xlsx(sheets)
    return {
        "name": name,
        "mime": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "base64": b64(data),
    }


def output_csv(name: str, header: list[str], rows: list[list[Any]]) -> dict[str, Any]:
    import csv
    import io

    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(header)
    for row in rows:
        writer.writerow(row)
    data = buf.getvalue().encode("utf-8-sig")
    return {"name": name, "mime": "text/csv; charset=utf-8", "base64": b64(data)}


def output_text(name: str, text: str) -> dict[str, Any]:
    return {"name": name, "mime": "text/plain; charset=utf-8", "base64": b64(text.encode("utf-8"))}


def field(key: str, label: str, kind: str, **kw: Any) -> dict[str, Any]:
    d = {"key": key, "label": label, "type": kind}
    d.update(kw)
    return d


def select_field(key: str, label: str, options: list[tuple[Any, str]], default: Any, **kw: Any) -> dict[str, Any]:
    return field(key, label, "select", default=default, options=[{"value": v, "label": l} for v, l in options], **kw)
