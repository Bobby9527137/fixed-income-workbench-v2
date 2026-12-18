"""Python environment resolution for tool subprocesses.

Resolution order for a tool's environment:
  1. environment variable ``FIW2_PY_<ENV>`` (explicit interpreter path)
  2. the tool's own ``python`` override in tools.json
  3. this installation's shared env  <FIW2_HOME>/runtime/envs/<env>/
  4. a venv inside the tool directory: .venv / .venv-lite
  5. legacy env directories listed in tools.json envs.<env>.legacy
  6. for the dependency-free ``stdlib`` env only: the interpreter running the workbench

The existing tool kernels are not modified or copied; this module only finds an interpreter.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

from . import paths
from .config import tool_root

_BIN_CANDIDATES = (
    ("Scripts", "python.exe"),
    ("bin", "python3"),
    ("bin", "python"),
)


def _exe_in(base: Path) -> Path | None:
    for parts in _BIN_CANDIDATES:
        p = base.joinpath(*parts)
        if p.is_file():
            return p
    return None


def _looks_like_venv_dir(base: Path) -> Path | None:
    """Given an env directory or a venv directory, return its python executable."""
    direct = _exe_in(base)
    if direct is not None:
        return direct
    return None


def _candidate_paths(config: dict[str, Any], tool: dict[str, Any]) -> list[Path]:
    env_name = str(tool["environment"])
    out: list[Path] = []

    env_override = os.environ.get("FIW2_PY_" + env_name.upper().replace("-", "_"), "").strip()
    if env_override:
        p = Path(env_override).expanduser()
        out.append(p if p.is_file() else p)  # validated below

    explicit = str(tool.get("python", "")).strip()
    if explicit:
        p = Path(explicit).expanduser()
        if not p.is_absolute():
            p = (paths.ROOT / p).resolve()
        out.append(p)

    # this installation's shared runtime env
    shared = paths.envs_dir() / env_name
    for p in _iter_exe(shared):
        out.append(p)

    # tool-local venvs
    root = tool_root(tool)
    for venv_name in (".venv", ".venv-lite"):
        for p in _iter_exe(root / venv_name):
            out.append(p)

    # legacy environment directories
    envs_cfg = config.get("envs", {}).get(env_name, {})
    for raw in envs_cfg.get("legacy", []) or []:
        base = Path(str(raw)).expanduser()
        for p in _iter_exe(base):
            out.append(p)

    return out


def _iter_exe(base: Path):
    for parts in _BIN_CANDIDATES:
        p = base.joinpath(*parts)
        if p.is_file():
            yield p


def resolve_python(config: dict[str, Any], tool: dict[str, Any]) -> Path | None:
    """Return the first existing Python executable for this tool, else None."""
    env_name = str(tool["environment"])
    env_override = os.environ.get("FIW2_PY_" + env_name.upper().replace("-", "_"), "").strip()
    if env_override:
        p = Path(env_override).expanduser()
        if p.is_file():
            return p

    for cand in _candidate_paths(config, tool):
        if cand.is_file():
            return cand

    if env_name == "stdlib":
        exe = Path(sys.executable)
        if exe.is_file():
            return exe
    return None


def env_report(config: dict[str, Any]) -> dict[str, Any]:
    """Diagnostics: which interpreter each environment resolves to."""
    report: dict[str, Any] = {}
    envs = config.get("envs", {})
    for env_name in envs:
        probe_tool = {"environment": env_name, "root": "."}
        exe = resolve_python(config, probe_tool)
        report[env_name] = str(exe) if exe is not None else None
    return report
