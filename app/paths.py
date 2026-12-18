"""Runtime paths and app version for 固收工作台 V2.

Layout (repository / installation root):
    <root>/app/            application code (updated by the updater)
    <root>/tools.json      tool catalog (user-editable, never overwritten by updates)
    <root>/VERSION         current version
    <root>/start.py        stable launcher (applies staged updates, then runs app/main.py)

User data lives outside the repository in FIW2_HOME (default ~/.fiw2):
    <home>/runtime/logs/       per-tool logs
    <home>/runtime/envs/       optional per-install Python envs
    <home>/runtime/pids.json   running tool pid bookkeeping
    <home>/data/workbench.db   local SQLite ledger
    <home>/updates/            staged updates / backups / state
    <home>/settings.json       user settings
"""

from __future__ import annotations

import os
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
ROOT = APP_DIR.parent
WEB_DIR = APP_DIR / "web"
VERSION_FILE = ROOT / "VERSION"


def home() -> Path:
    """User data root. Override with FIW2_HOME (used by tests and portable installs)."""
    raw = os.environ.get("FIW2_HOME", "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    return (Path.home() / ".fiw2").resolve()


def runtime_dir() -> Path:
    return home() / "runtime"


def logs_dir() -> Path:
    return runtime_dir() / "logs"


def envs_dir() -> Path:
    return runtime_dir() / "envs"


def data_dir() -> Path:
    return home() / "data"


def updates_dir() -> Path:
    return home() / "updates"


def settings_file() -> Path:
    return home() / "settings.json"


def pids_file() -> Path:
    return runtime_dir() / "pids.json"


def db_path() -> Path:
    return data_dir() / "workbench.db"


def ensure_dirs() -> None:
    for d in (runtime_dir(), logs_dir(), envs_dir(), data_dir(), updates_dir()):
        d.mkdir(parents=True, exist_ok=True)


def read_version() -> str:
    try:
        value = VERSION_FILE.read_text(encoding="utf-8").strip()
        return value or "0.0.0"
    except OSError:
        return "0.0.0"
