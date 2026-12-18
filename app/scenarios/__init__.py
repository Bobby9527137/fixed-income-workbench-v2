"""Scenario packs: small, declarative workflow definitions shipped with the workbench."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SCENARIO_DIR = Path(__file__).resolve().parent


def _validate(data: Any, source: Path) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError(f"{source.name}: scenario must be an object")
    for key in ("id", "name", "tagline", "tools", "steps"):
        if key not in data:
            raise ValueError(f"{source.name}: missing field {key}")
    if not isinstance(data["tools"], list) or not data["tools"]:
        raise ValueError(f"{source.name}: tools must be a non-empty list")
    if not isinstance(data["steps"], list) or not data["steps"]:
        raise ValueError(f"{source.name}: steps must be a non-empty list")
    return data


def _dirs() -> list[Path]:
    """Shipped scenario packs first, then user packs in <FIW2_HOME>/scenarios (never overwritten by updates)."""
    dirs = [SCENARIO_DIR]
    try:
        from .. import paths as _paths
        user_dir = _paths.home() / "scenarios"
        if user_dir.is_dir():
            dirs.append(user_dir)
    except Exception:
        pass
    return dirs


def load_scenarios(known_tool_ids: set[str] | None = None) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for directory in _dirs():
        if not directory.is_dir():
            continue
        for path in sorted(directory.glob("*.json")):
            try:
                data = _validate(json.loads(path.read_text(encoding="utf-8")), path)
            except (OSError, ValueError, json.JSONDecodeError):
                continue
            if known_tool_ids is not None:
                if any(t not in known_tool_ids for t in data["tools"]):
                    continue
                if any(str(step.get("tool", "")) not in known_tool_ids for step in data["steps"]):
                    continue
            if str(data["id"]) in seen_ids:
                continue
            seen_ids.add(str(data["id"]))
            data.setdefault("group", "其他")
            data.setdefault("priority", "medium")
            data.setdefault("outputs", [])
            items.append(data)
    return items
