"""Minimal, dependency-free .xlsx reader/writer and CSV reader for V2 native tools.

Reader: supports shared strings, inline strings, numbers, booleans, multiple sheets,
sparse cells, workbook relationship targets. It does not evaluate formulas; cached
values (<v>) are used.

Writer: produces a valid OOXML workbook with header styling, borders, column widths,
freeze pane and optional per-row highlight fill. Strings are written as inlineStr.
"""

from __future__ import annotations

import csv
import io
import math
import re
import zipfile
from datetime import datetime, timedelta
from typing import Any
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape as _xml_escape

_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _col_to_index(letters: str) -> int:
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def _index_to_col(idx: int) -> str:
    s = ""
    n = idx + 1
    while n:
        n, rem = divmod(n - 1, 26)
        s = chr(65 + rem) + s
    return s


def _text_of(el: ET.Element) -> str:
    """All <t> text inside an element (si / is)."""
    parts = []
    for child in el.iter():
        if _local(child.tag) == "t" and child.text:
            parts.append(child.text)
    return "".join(parts)


def read_xlsx(data: bytes) -> list[dict[str, Any]]:
    """Return [{"name": sheet_name, "rows": [[cell, ...], ...]}, ...]."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise ValueError("无法读取该文件：不是有效的 .xlsx 文件（旧版 .xls 请先在 Excel 中另存为 .xlsx）") from exc
    names = set(zf.namelist())
    shared: list[str] = []
    if "xl/sharedStrings.xml" in names:
        try:
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root:
                if _local(si.tag) == "si":
                    shared.append(_text_of(si))
        except ET.ParseError:
            shared = []

    # workbook → sheet name + r:id
    sheet_defs: list[tuple[str, str]] = []
    if "xl/workbook.xml" in names:
        wb = ET.fromstring(zf.read("xl/workbook.xml"))
        for el in wb.iter():
            if _local(el.tag) == "sheet":
                name = el.attrib.get("name", f"Sheet{len(sheet_defs) + 1}")
                rid = None
                for k, v in el.attrib.items():
                    if _local(k) == "id" or k.endswith("}id"):
                        rid = v
                        break
                sheet_defs.append((name, rid or f"rId{len(sheet_defs) + 1}"))
    # relationships
    targets: dict[str, str] = {}
    if "xl/_rels/workbook.xml.rels" in names:
        rel_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        for rel in rel_root:
            if _local(rel.tag) == "Relationship":
                rid = rel.attrib.get("Id", "")
                target = rel.attrib.get("Target", "")
                if target.startswith("/"):
                    path = target.lstrip("/")
                elif target.startswith("xl/"):
                    path = target
                else:
                    path = "xl/" + target
                targets[rid] = path
    if not sheet_defs:  # fallback: enumerate worksheet files
        sheets = sorted(n for n in names if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
        sheet_defs = [(f"Sheet{i + 1}", "") for i in range(len(sheets))]
        targets = {}
        for i, s in enumerate(sheets):
            targets[str(i)] = s
        sheet_defs = [(name, str(i)) for i, (name, _) in enumerate(sheet_defs)]

    result: list[dict[str, Any]] = []
    for idx, (name, rid) in enumerate(sheet_defs):
        path = targets.get(rid)
        if not path or path not in names:
            alt = f"xl/worksheets/sheet{idx + 1}.xml"
            path = alt if alt in names else None
        if path is None:
            continue
        try:
            root = ET.fromstring(zf.read(path))
        except ET.ParseError:
            continue
        rows: list[list[Any]] = []
        for row_el in root.iter():
            if _local(row_el.tag) != "row":
                continue
            cells: dict[int, Any] = {}
            max_col = -1
            seq = 0
            for c in row_el:
                if _local(c.tag) != "c":
                    continue
                ref = c.attrib.get("r", "")
                m = re.match(r"([A-Z]+)", ref or "")
                col = _col_to_index(m.group(1)) if m else seq
                seq = col + 1
                t = c.attrib.get("t", "")
                value: Any = None
                if t == "inlineStr":
                    is_el = None
                    for ch in c:
                        if _local(ch.tag) == "is":
                            is_el = ch
                            break
                    value = _text_of(is_el) if is_el is not None else (_text_of(c) or None)
                else:
                    v_el = None
                    for ch in c:
                        if _local(ch.tag) == "v":
                            v_el = ch
                            break
                    raw = v_el.text if v_el is not None else None
                    if raw is None:
                        value = None
                    elif t == "s":
                        try:
                            value = shared[int(raw)]
                        except (ValueError, IndexError):
                            value = ""
                    elif t in ("str", "e"):
                        value = raw
                    elif t == "b":
                        value = raw == "1"
                    elif t == "d":
                        value = raw
                    else:
                        try:
                            f = float(raw)
                            value = int(f) if f.is_integer() and abs(f) < 1e15 else f
                        except ValueError:
                            value = raw
                cells[col] = value
                max_col = max(max_col, col)
            if max_col >= 0:
                arr = [cells.get(i) for i in range(max_col + 1)]
                if any(v is not None and v != "" for v in arr):
                    rows.append(arr)
        # trim trailing empty columns
        if rows:
            width = max((len(r) for r in rows), default=0)
            while width > 0 and all(len(r) < width or r[width - 1] in (None, "") for r in rows):
                width -= 1
            rows = [r[:width] + [None] * (width - len(r[:width])) for r in rows]
        result.append({"name": name, "rows": rows})
    return result


def read_csv(data: bytes) -> list[list[Any]]:
    text = None
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        text = data.decode("utf-8", "replace")
    reader = csv.reader(io.StringIO(text))
    rows: list[list[Any]] = []
    for row in reader:
        if not row or all(str(c).strip() == "" for c in row):
            continue
        parsed = []
        for cell in row:
            s = cell.strip()
            if s == "":
                parsed.append(None)
                continue
            try:
                f = float(s.replace(",", ""))
                parsed.append(int(f) if f.is_integer() and abs(f) < 1e15 else f)
            except ValueError:
                parsed.append(cell)
        rows.append(parsed)
    return rows


def read_tables(filename: str, data: bytes) -> list[dict[str, Any]]:
    name = (filename or "").lower()
    if name.endswith(".csv"):
        return [{"name": "CSV", "rows": read_csv(data)}]
    return read_xlsx(data)


def excel_serial_to_iso(value: Any) -> str | None:
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    if not (20000 <= f <= 80000):
        return None
    return (datetime(1899, 12, 30) + timedelta(days=int(f))).strftime("%Y-%m-%d")


def _safe_sheet_name(name: str, used: set[str]) -> str:
    clean = re.sub(r"[\[\]:*?/\\]", "_", str(name or "Sheet")).strip("'") or "Sheet"
    clean = clean[:31]
    base = clean
    n = 2
    while clean.lower() in used:
        suffix = f"_{n}"
        clean = base[: 31 - len(suffix)] + suffix
        n += 1
    used.add(clean.lower())
    return clean


def _col_widths(sheet: dict[str, Any]) -> list[int]:
    columns = sheet.get("columns", [])
    rows = sheet.get("rows", [])
    widths = []
    for i, col in enumerate(columns):
        w = col.get("width")
        if not w:
            label_w = sum(2 if ord(ch) > 127 else 1 for ch in str(col.get("label", "")))
            w = label_w + 6
            for r in rows[:200]:
                v = r.get(col["key"], "")
                if v is None:
                    continue
                disp = sum(2 if ord(ch) > 127 else 1 for ch in str(v))
                w = max(w, min(disp + 3, 50))
        widths.append(max(6, min(int(w), 60)))
    return widths


def write_xlsx(sheets: list[dict[str, Any]]) -> bytes:
    """sheets: [{name, columns:[{key,label,width?,number_format?}], rows:[{key:value}], highlight_rows?:[int]}]."""
    if not sheets:
        raise ValueError("没有可写出的工作表")
    used: set[str] = set()
    names: list[str] = []
    sheet_xml: list[str] = []
    for idx, sheet in enumerate(sheets):
        sname = _safe_sheet_name(sheet.get("name", f"Sheet{idx + 1}"), used)
        names.append(sname)
        columns = sheet.get("columns", [])
        rows = sheet.get("rows", [])
        highlight = set(sheet.get("highlight_rows") or [])
        widths = _col_widths(sheet)
        parts = [
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
            f'<worksheet xmlns="{_NS}">',
            '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>',
        ]
        if widths:
            parts.append("<cols>")
            for i, w in enumerate(widths, start=1):
                parts.append(f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>')
            parts.append("</cols>")
        parts.append("<sheetData>")
        # header
        parts.append('<row r="1">')
        for ci, col in enumerate(columns):
            ref = f"{_index_to_col(ci)}1"
            label = _xml_escape(str(col.get("label", col.get("key", ""))))
            parts.append(f'<c r="{ref}" s="1" t="inlineStr"><is><t xml:space="preserve">{label}</t></is></c>')
        parts.append("</row>")
        for ri, row in enumerate(rows):
            rnum = ri + 2
            hl = ri in highlight
            parts.append(f'<row r="{rnum}">')
            for ci, col in enumerate(columns):
                key = col.get("key")
                val = row.get(key) if isinstance(row, dict) else None
                ref = f"{_index_to_col(ci)}{rnum}"
                numfmt = col.get("number_format") or sheet.get("number_format")
                if val is None or val == "":
                    style = 3 if hl else 2
                    parts.append(f'<c r="{ref}" s="{style}"/>')
                    continue
                if isinstance(val, bool):
                    style = 3 if hl else 2
                    parts.append(f'<c r="{ref}" s="{style}" t="inlineStr"><is><t>{"是" if val else "否"}</t></is></c>')
                    continue
                if isinstance(val, (int, float)) and not (isinstance(val, float) and (math.isnan(val) or math.isinf(val))):
                    if numfmt == "0.00":
                        style = 5 if hl else 4
                    else:
                        style = 3 if hl else 2
                    parts.append(f'<c r="{ref}" s="{style}"><v>{val}</v></c>')
                else:
                    style = 3 if hl else 2
                    text = _xml_escape(str(val))
                    parts.append(f'<c r="{ref}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>')
            parts.append("</row>")
        parts.append("</sheetData></worksheet>")
        sheet_xml.append("".join(parts))

    n = len(sheet_xml)
    content_types = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
        '<Default Extension="xml" ContentType="application/xml"/>',
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>',
    ]
    for i in range(n):
        content_types.append(
            f'<Override PartName="/xl/worksheets/sheet{i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        )
    content_types.append("</Types>")

    rels_root = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Relationships xmlns="{_PKG_REL_NS}">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    wb_sheets = "".join(
        f'<sheet name="{_xml_attr(name)}" sheetId="{i + 1}" r:id="rId{i + 1}"/>' for i, name in enumerate(names)
    )
    workbook = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<workbook xmlns="{_NS}" xmlns:r="{_REL_NS}"><sheets>{wb_sheets}</sheets></workbook>'
    )
    wb_rels = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>', f'<Relationships xmlns="{_PKG_REL_NS}">']
    for i in range(n):
        wb_rels.append(
            f'<Relationship Id="rId{i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i + 1}.xml"/>'
        )
    wb_rels.append(
        f'<Relationship Id="rId{n + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
    )
    wb_rels.append("</Relationships>")

    styles = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<styleSheet xmlns="{_NS}">'
        '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
        '<fills count="4"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FFDDEBF7"/><bgColor indexed="64"/></patternFill></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FFFFFF00"/><bgColor indexed="64"/></patternFill></fill></fills>'
        '<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border>'
        '<border><left style="thin"><color rgb="FFBFBFBF"/></left><right style="thin"><color rgb="FFBFBFBF"/></right>'
        '<top style="thin"><color rgb="FFBFBFBF"/></top><bottom style="thin"><color rgb="FFBFBFBF"/></bottom><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="7">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment vertical="center"/></xf>'
        '<xf numFmtId="0" fontId="0" fillId="3" borderId="1" xfId="0" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center"/></xf>'
        '<xf numFmtId="2" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1" applyAlignment="1"><alignment vertical="center"/></xf>'
        '<xf numFmtId="2" fontId="0" fillId="3" borderId="1" xfId="0" applyNumberFormat="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center"/></xf>'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>'
        "</cellXfs>"
        "</styleSheet>"
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "".join(content_types))
        zf.writestr("_rels/.rels", rels_root)
        zf.writestr("xl/workbook.xml", workbook)
        zf.writestr("xl/_rels/workbook.xml.rels", "".join(wb_rels))
        zf.writestr("xl/styles.xml", styles)
        for i, xml in enumerate(sheet_xml):
            zf.writestr(f"xl/worksheets/sheet{i + 1}.xml", xml)
    return buf.getvalue()


def _xml_attr(value: str) -> str:
    return _xml_escape(str(value), {"\"": "&quot;"})
