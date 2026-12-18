"""V2 native tools: all 13 workbench tools implemented in this repository.

No external service, no iframe, no dependency on the legacy tool repositories at
runtime. Each tool module exposes ``SPEC`` (schema for the unified UI),
``defaults()``, ``sample()`` and ``run(payload) -> result``.
"""

from __future__ import annotations

from typing import Any

from .common import ToolError

# Import order defines the order on the "全部工具" page.
_MODULES = (
    "bondtable",
    "bidbook",
    "quoteline",
    "settlement",
    "trade",
    "listing",
    "bidstats",
    "bondcalc",
    "futures",
    "repo",
    "cashflow",
    "portfolio",
    "wacc",
)

_REGISTRY: dict[str, Any] = {}


def _load() -> None:
    if _REGISTRY:
        return
    import importlib

    for name in _MODULES:
        mod = importlib.import_module(f"{__name__}.{name}")
        _REGISTRY[mod.SPEC["id"]] = mod


def tool_ids() -> list[str]:
    _load()
    return list(_REGISTRY)


def get_module(tool_id: str):
    _load()
    if tool_id not in _REGISTRY:
        raise KeyError(f"未知工具：{tool_id}")
    return _REGISTRY[tool_id]


def list_tools() -> list[dict[str, Any]]:
    _load()
    out = []
    for tid in tool_ids():
        spec = _REGISTRY[tid].SPEC
        out.append({
            "id": spec["id"],
            "name": spec["name"],
            "en": spec.get("en", ""),
            "desc": spec.get("desc", ""),
            "group": spec.get("group", ""),
            "priority": spec.get("priority", "medium"),
            "icon": spec.get("icon", "grid"),
        })
    return out


def get_tool_spec(tool_id: str) -> dict[str, Any]:
    mod = get_module(tool_id)
    spec = dict(mod.SPEC)
    spec["defaults"] = mod.defaults()
    try:
        spec["sample"] = mod.sample()
    except Exception:  # noqa: BLE001 - a broken sample must not hide the tool
        spec["sample"] = {}
    return spec


def run_tool(tool_id: str, payload: dict | None) -> dict[str, Any]:
    mod = get_module(tool_id)
    try:
        result = mod.run(payload if isinstance(payload, dict) else {})
    except ToolError as exc:
        return {"ok": False, "error": str(exc)}
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    except Exception as exc:  # noqa: BLE001 - keep the API contract stable
        return {"ok": False, "error": f"计算时发生内部错误：{type(exc).__name__}: {exc}"}
    if not isinstance(result, dict):
        return {"ok": False, "error": "工具返回了无法识别的结果"}
    result.setdefault("ok", True)
    return result


def sample_tool(tool_id: str) -> dict[str, Any]:
    mod = get_module(tool_id)
    return {"ok": True, "data": mod.sample()}
