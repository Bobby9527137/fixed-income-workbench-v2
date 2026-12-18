"""WACC 批量计算（V2 原生实现）：统一表格录入 / Excel·CSV 导入，逐行计算并跳过异常样本。"""

from __future__ import annotations

import math

from .common import ToolError, defaults_from_sections, field, fmt, opt_float, output_csv, output_xlsx, select_field

COLUMNS = [
    {"key": "sample_id", "label": "样本标识", "type": "text", "width": 12, "aliases": ["样本", "公司", "名称", "代码", "序号", "编号", "证券简称"]},
    {"key": "E", "label": "股权价值 E", "type": "number", "aliases": ["E", "股权价值E", "股权价值", "股权市值"]},
    {"key": "D", "label": "债务价值 D", "type": "number", "aliases": ["D", "债务价值D", "债务价值", "有息负债"]},
    {"key": "DE", "label": "D/E", "type": "number", "aliases": ["D/E", "D/E比值", "债务权益比", "债务权益比D/E", "产权比率"]},
    {"key": "Re", "label": "股权成本 Re(%)", "type": "number", "aliases": ["Re", "股权成本", "股权成本Re", "股权成本(%)"]},
    {"key": "Rf", "label": "无风险利率 Rf(%)", "type": "number", "aliases": ["Rf", "无风险利率", "无风险利率Rf"]},
    {"key": "beta", "label": "β", "type": "number", "aliases": ["beta", "Beta", "β", "贝塔", "贝塔β"]},
    {"key": "ERP", "label": "市场风险溢价 ERP(%)", "type": "number", "aliases": ["ERP", "市场风险溢价", "市场风险溢价ERP", "风险溢价"]},
    {"key": "Rd", "label": "债务成本 Rd(%)", "type": "number", "aliases": ["Rd", "债务成本", "债务成本Rd", "税前债务成本"]},
    {"key": "Tc", "label": "所得税率 Tc(%)", "type": "number", "aliases": ["Tc", "所得税率", "所得税率Tc", "税率"]},
]

SPEC = {
    "id": "wacc",
    "name": "WACC 批量计算",
    "en": "WACC",
    "desc": "批量 WACC：E/D 或 D/E、直接 Re 或 CAPM",
    "group": "分析计算",
    "priority": "low",
    "icon": "percent",
    "intro": "批量计算加权平均资本成本。可以直接在表格里录入，也可以导入 Excel/CSV；表头按列名自动匹配，空行自动忽略，异常行跳过并说明原因。",
    "submitLabel": "批量计算 WACC",
    "sections": [
        {"title": "解析选项", "fields": [
            select_field("pct_mode", "利率/税费率解读方式", [
                ("auto", "自动识别（>1 视为百分比）"), ("percent", "按百分比解读"), ("decimal", "按小数解读"),
            ], "auto", hint="只影响 Re、Rf、ERP、Rd、Tc；E、D、D/E、β 永不参与百分比换算。"),
        ]},
        {"title": "样本数据", "desc": "必填：资本结构（E+D 或 D/E）、股权成本（Re 或 Rf+β+ERP）、Rd、Tc。金额单位只需 E 与 D 一致。", "fields": [
            field("rows", "样本", "table", min_rows=1, **{"import": True}, columns=COLUMNS,
                  default_rows=[{"sample_id": "示例1", "E": 100, "D": 50, "DE": None, "Re": 8.5, "Rf": None,
                                 "beta": None, "ERP": None, "Rd": 4.0, "Tc": 25}]),
        ]},
    ],
    "notes": [
        "WACC = (E/V) × Re + (D/V) × Rd × (1 − Tc)；Re 未直接给出时按 Rf + β × ERP 计算。",
        "只给 D/E 时按 E=1 换算权重；仅给 E 与 D/E 时推算 D；仅给 D 与 D/E 时反推 E（D/E=0 会跳过并说明）。",
        "Excel/CSV 导入只做表头匹配：表头行自动定位，不需要的列忽略即可。",
    ],
}


def defaults() -> dict:
    return defaults_from_sections(SPEC["sections"])


def sample() -> dict:
    return {
        "pct_mode": "auto",
        "rows": [
            {"sample_id": "S1 完整参数", "E": 100, "D": 50, "DE": None, "Re": 9.0, "Rf": 3.0, "beta": 1.0, "ERP": 6.0, "Rd": 4.0, "Tc": 25},
            {"sample_id": "S2 仅 D/E + CAPM", "E": None, "D": None, "DE": 0.8, "Re": None, "Rf": 2.8, "beta": 1.2, "ERP": 5.5, "Rd": 4.2, "Tc": 25},
            {"sample_id": "S3 小数税率", "E": 1200, "D": 300, "DE": None, "Re": 7.5, "Rf": None, "beta": None, "ERP": None, "Rd": 4.0, "Tc": 0.25},
            {"sample_id": "S4 CAPM", "E": 800, "D": 200, "DE": None, "Re": None, "Rf": 2.5, "beta": 1.1, "ERP": 6.0, "Rd": 4.5, "Tc": 15},
            {"sample_id": "S5 异常（缺 Rd）", "E": 500, "D": 100, "DE": None, "Re": 8.0, "Rf": None, "beta": None, "ERP": None, "Rd": None, "Tc": 25},
        ],
    }


class WaccError(ValueError):
    pass


_NA = {"", "-", "--", "---", "—", "–", "na", "n/a", "nan", "null", "none", "无", "空"}


def _num(value, field_label: str = "") -> float | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise WaccError(f"{field_label}：「{value}」不是有效数字")
    if isinstance(value, (int, float)):
        num = float(value)
        if math.isnan(num) or math.isinf(num):
            return None
        return num
    text = str(value).strip()
    if text.lower() in _NA:
        return None
    cleaned = text.replace(",", "").replace("，", "").replace("%", "").replace("％", "").replace(" ", "").replace("\u00a0", "")
    try:
        return float(cleaned)
    except ValueError:
        raise WaccError(f"{field_label}：「{text}」无法解析为数字") from None


def resolve_rate(value: float | None, pct_mode: str = "auto") -> float | None:
    if value is None:
        return None
    if pct_mode == "percent":
        return value / 100.0
    if pct_mode == "decimal":
        return value
    return value / 100.0 if abs(value) > 1.0 else value


def _resolve_weights(E, D, de):
    notes: list[str] = []
    if E is not None and D is not None:
        return E, D, E + D, notes
    if E is not None and de is not None:
        return E, E * de, E + E * de, notes + ["由 E 与 D/E 推算 D"]
    if D is not None and de is not None:
        if de == 0:
            raise WaccError("D/E：D/E 为 0，无法反推 E")
        e_eff = D / de
        return e_eff, D, e_eff + D, notes + ["由 D 与 D/E 推算 E"]
    if de is not None:
        return 1.0, float(de), 1.0 + float(de), notes + ["仅提供 D/E，已按 E=1 换算权重"]
    raise WaccError("缺少资本结构：需要提供 E 与 D，或提供 D/E")


def compute_one(row: dict | None = None, pct_mode: str = "auto", **kw) -> dict:
    """Compute one sample. Accepts a row dict or keyword arguments (E=, D=, DE=, ...)."""
    if row is None:
        row = kw
    elif kw:
        row = {**row, **kw}
    notes: list[str] = []
    e_val = _num(row.get("E"), "股权价值 E")
    d_val = _num(row.get("D"), "债务价值 D")
    de_val = _num(row.get("DE"), "债务权益比 D/E")
    beta_val = _num(row.get("beta"), "贝塔 β")
    if e_val is not None and e_val < 0:
        raise WaccError("股权价值 E：股权价值不能为负数")
    if d_val is not None and d_val < 0:
        raise WaccError("债务价值 D：债务价值不能为负数")
    e_use, d_use, v_val, w_notes = _resolve_weights(e_val, d_val, de_val)
    notes.extend(w_notes)
    if v_val <= 0:
        raise WaccError("E + D 必须大于 0，无法计算资本结构权重")
    w_e, w_d = e_use / v_val, d_use / v_val

    rd_val = resolve_rate(_num(row.get("Rd"), "债务成本 Rd"), pct_mode)
    if rd_val is None:
        raise WaccError("债务成本 Rd：必填，但为空")
    tc_val = resolve_rate(_num(row.get("Tc"), "所得税率 Tc"), pct_mode)
    if tc_val is None:
        raise WaccError("所得税率 Tc：必填，但为空")
    if tc_val < 0 or tc_val > 1:
        raise WaccError(f"所得税率 Tc：换算后为 {tc_val:.4f}，应在 0~1 之间（0~100%）")

    re_in = _num(row.get("Re"), "股权成本 Re")
    rf_in = _num(row.get("Rf"), "无风险利率 Rf")
    erp_in = _num(row.get("ERP"), "市场风险溢价 ERP")
    if re_in is not None:
        re_val = resolve_rate(re_in, pct_mode)
    elif rf_in is not None and beta_val is not None and erp_in is not None:
        re_val = resolve_rate(rf_in, pct_mode) + beta_val * resolve_rate(erp_in, pct_mode)
        notes.append("Re 由 CAPM（Rf + β×ERP）计算")
    else:
        raise WaccError("缺少股权成本：需要直接给出 Re，或同时给出 Rf、β、ERP")

    rd_after = rd_val * (1.0 - tc_val)
    wacc = w_e * re_val + w_d * rd_after
    rf_val = resolve_rate(rf_in, pct_mode) if rf_in is not None else None
    erp_val = resolve_rate(erp_in, pct_mode) if erp_in is not None else None
    note_text = "；".join(notes)
    sid = str(row.get("sample_id") if row.get("sample_id") is not None else (row.get("样本标识") or "")).strip()
    return {
        # internal keys
        "sample_id": sid,
        "E": e_use, "D": d_use, "DE": (d_use / e_use) if e_use else None, "V": v_val,
        "w_e": w_e, "w_d": w_d, "Re": re_val, "Rf": rf_val, "beta": beta_val, "ERP": erp_val,
        "Rd": rd_val, "Tc": tc_val, "Rd_after": rd_after, "wacc": wacc, "notes": note_text,
        # legacy-compatible keys
        "样本标识": sid, "D/E": (d_use / e_use) if e_use else None, "V=E+D": v_val,
        "E/V": w_e, "D/V": w_d, "β": beta_val, "税后Rd": rd_after, "WACC": wacc, "备注": note_text,
    }


def _row_display(res: dict) -> dict:
    def pct(v):
        return "—" if v is None else f"{v * 100:.2f}%"

    return {
        "sample_id": res["sample_id"], "E": fmt(res["E"]), "D": fmt(res["D"]),
        "DE": "—" if res["DE"] is None else fmt(res["DE"], 4), "V": fmt(res["V"]),
        "w_e": pct(res["w_e"]), "w_d": pct(res["w_d"]), "Re": pct(res["Re"]),
        "Rf": pct(res["Rf"]), "beta": "—" if res["beta"] is None else fmt(res["beta"], 3),
        "ERP": pct(res["ERP"]), "Rd": pct(res["Rd"]), "Tc": pct(res["Tc"]),
        "Rd_after": pct(res["Rd_after"]), "wacc": pct(res["wacc"]), "notes": res["notes"],
    }


def run(payload: dict) -> dict:
    pct_mode = str(payload.get("pct_mode") or "auto")
    if pct_mode not in ("auto", "percent", "decimal"):
        raise ToolError("利率解读方式不在可选范围内")
    rows = payload.get("rows") if isinstance(payload.get("rows"), list) else []
    rows = [r for r in rows if isinstance(r, dict) and any(str(r.get(k) or "").strip() for k in ("sample_id", "E", "D", "DE", "Re", "Rf", "beta", "ERP", "Rd", "Tc"))]
    if not rows:
        raise ToolError("请至少填写一行样本")

    ok: list[dict] = []
    errors: list[dict] = []
    for idx, row in enumerate(rows, start=1):
        try:
            ok.append(compute_one(row, pct_mode))
        except WaccError as exc:
            errors.append({"row": idx, "sample_id": str(row.get("sample_id") or ""), "reason": str(exc)})
        except Exception as exc:  # noqa: BLE001
            errors.append({"row": idx, "sample_id": str(row.get("sample_id") or ""), "reason": f"未预期的错误：{exc}"})

    display_rows = [_row_display(r) for r in ok]
    metrics = [
        {"label": "输入样本", "value": str(len(rows)), "unit": "条"},
        {"label": "成功计算", "value": str(len(ok)), "unit": "条"},
        {"label": "跳过（异常）", "value": str(len(errors)), "unit": "条"},
    ]
    if ok:
        avg = sum(r["wacc"] for r in ok) / len(ok)
        metrics += [
            {"label": "平均 WACC", "value": f"{avg * 100:.2f}", "unit": "%"},
            {"label": "最低 WACC", "value": f"{min(r['wacc'] for r in ok) * 100:.2f}", "unit": "%"},
            {"label": "最高 WACC", "value": f"{max(r['wacc'] for r in ok) * 100:.2f}", "unit": "%"},
        ]
    columns = [
        {"key": "sample_id", "label": "样本标识"}, {"key": "E", "label": "E", "align": "right"}, {"key": "D", "label": "D", "align": "right"},
        {"key": "DE", "label": "D/E", "align": "right"}, {"key": "V", "label": "V=E+D", "align": "right"},
        {"key": "w_e", "label": "E/V", "align": "right"}, {"key": "w_d", "label": "D/V", "align": "right"},
        {"key": "Re", "label": "Re", "align": "right"}, {"key": "Rf", "label": "Rf", "align": "right"},
        {"key": "beta", "label": "β", "align": "right"}, {"key": "ERP", "label": "ERP", "align": "right"},
        {"key": "Rd", "label": "Rd", "align": "right"}, {"key": "Tc", "label": "Tc", "align": "right"},
        {"key": "Rd_after", "label": "税后 Rd", "align": "right"}, {"key": "wacc", "label": "WACC", "align": "right"},
        {"key": "notes", "label": "备注"},
    ]
    tables = []
    if display_rows:
        tables.append({"title": "计算结果", "columns": columns, "rows": display_rows})
    if errors:
        tables.append({"title": "跳过样本", "columns": [{"key": "row", "label": "行号"}, {"key": "sample_id", "label": "样本标识"}, {"key": "reason", "label": "原因"}], "rows": errors})
    warnings = [f"第 {e['row']} 行{e['sample_id'] and '（' + e['sample_id'] + '）'}：{e['reason']}" for e in errors]
    outputs = []
    if display_rows:
        xlsx_cols = [{"key": c["key"], "label": c["label"]} for c in columns]
        outputs.append(output_xlsx("WACC批量计算.xlsx", [
            {"name": "WACC", "columns": xlsx_cols, "rows": display_rows},
            *([{"name": "跳过样本", "columns": [{"key": "row", "label": "行号"}, {"key": "sample_id", "label": "样本标识"}, {"key": "reason", "label": "原因"}], "rows": errors}] if errors else []),
        ]))
        outputs.append(output_csv("WACC批量计算.csv", [c["label"] for c in columns], [[r[c["key"]] for c in columns] for r in display_rows]))
    return {"metrics": metrics, "tables": tables, "warnings": warnings, "outputs": outputs}
