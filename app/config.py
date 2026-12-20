"""Configuration loading: tools.json catalog + user settings (JSON)."""

from __future__ import annotations

import copy
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from . import paths

CONFIG_FILE = paths.ROOT / "tools.json"

_TOOL_REQUIRED = ("id", "name", "root", "kind", "entry", "environment", "port", "healthPath")
_TOOL_KINDS = ("streamlit", "python-entry")


class ConfigError(ValueError):
    """Raised when tools.json is malformed."""


def load_tools_config(path: str | os.PathLike[str] | None = None) -> dict[str, Any]:
    source = Path(path) if path is not None else CONFIG_FILE
    try:
        raw = source.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"无法读取配置文件 {source}: {exc}") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"tools.json 不是合法 JSON: {exc}") from exc
    validate_config(data)
    return data


def validate_config(data: dict[str, Any]) -> None:
    if not isinstance(data, dict):
        raise ConfigError("tools.json 顶层必须是对象")
    tools = data.get("tools")
    if not isinstance(tools, list) or not tools:
        raise ConfigError("tools.json.tools 必须是非空数组")
    seen: set[str] = set()
    envs = data.get("envs", {})
    if not isinstance(envs, dict):
        raise ConfigError("tools.json.envs 必须是对象")
    for tool in tools:
        if not isinstance(tool, dict):
            raise ConfigError("tools.json.tools 的每一项必须是对象")
        for key in _TOOL_REQUIRED:
            if key not in tool:
                raise ConfigError(f"工具缺少字段 {key}: {tool.get('id', tool.get('name', '?'))}")
        tid = str(tool["id"])
        if tid in seen:
            raise ConfigError(f"工具 id 重复: {tid}")
        seen.add(tid)
        if tool["kind"] not in _TOOL_KINDS:
            raise ConfigError(f"工具 {tid} 的 kind 非法: {tool['kind']}")
        if not isinstance(tool["port"], int) or not (1 <= tool["port"] <= 65535):
            raise ConfigError(f"工具 {tid} 的 port 非法")
        if tool["environment"] not in envs:
            raise ConfigError(f"工具 {tid} 引用了未定义的 environment: {tool['environment']}")
        if not str(tool["healthPath"]).startswith("/"):
            raise ConfigError(f"工具 {tid} 的 healthPath 必须以 / 开头")


def tool_root(tool: dict[str, Any]) -> Path:
    raw = str(tool["root"])
    p = Path(raw)
    if not p.is_absolute():
        p = (paths.ROOT / p).resolve()
    return p


def default_settings(config: dict[str, Any]) -> dict[str, Any]:
    upd = copy.deepcopy(config.get("update", {}))
    return {
        "update": {
            "enabled": bool(upd.get("enabled", True)),
            "repo": str(upd.get("repo", "Bobby9527137/fixed-income-workbench-v2")),
            "gitcodeRepo": str(upd.get("gitcodeRepo", "Keen-neeK/fixed-income-workbench-v2") or "").strip(),
            "checkOnLaunch": bool(upd.get("checkOnLaunch", True)),
            "checkOnVisit": bool(upd.get("checkOnVisit", True)),
            "autoStage": bool(upd.get("autoStage", True)),
            "autoApply": bool(upd.get("autoApply", True)),
            "mirror": str(upd.get("mirror", "") or "").strip(),
            "checkIntervalMinutes": int(upd.get("checkIntervalMinutes", 30)),
        },
        "ocr": {"engine": "auto"},
    }


def _deep_merge(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def load_settings(config: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = config if config is not None else load_tools_config()
    merged = default_settings(cfg)
    try:
        raw = paths.settings_file().read_text(encoding="utf-8")
        patch = json.loads(raw)
        if isinstance(patch, dict):
            merged = _deep_merge(merged, patch)
    except (OSError, json.JSONDecodeError):
        pass
    return merged


def save_settings(patch: dict[str, Any], config: dict[str, Any] | None = None) -> dict[str, Any]:
    current = load_settings(config)
    merged = _deep_merge(current, patch)
    paths.home().mkdir(parents=True, exist_ok=True)
    target = paths.settings_file()
    fd, tmp = tempfile.mkstemp(prefix="settings-", suffix=".json", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(merged, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        os.replace(tmp, target)
    finally:
        try:
            if os.path.exists(tmp):
                os.unlink(tmp)
        except OSError:
            pass
    return merged
