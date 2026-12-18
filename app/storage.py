"""Local SQLite ledger for the workbench (inbox, audit trail, master data stub).

Everything stays on the local machine. The schema is intentionally small and
forward-compatible: scenario packs and providers can add tables via migrations
in later versions.
"""

from __future__ import annotations

import datetime as _dt
import json
import sqlite3
from contextlib import closing
from typing import Any

from . import paths

SCHEMA_VERSION = 1

_DDL = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS inbox (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    event TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS instruments (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT '',
    issuer TEXT NOT NULL DEFAULT '',
    rating TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS artifacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    tool_id TEXT NOT NULL,
    title TEXT NOT NULL,
    path TEXT NOT NULL
);
"""


def _now() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    paths.ensure_dirs()
    conn = sqlite3.connect(str(paths.db_path()), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db() -> None:
    with closing(connect()) as conn:
        conn.executescript(_DDL)
        conn.execute(
            "INSERT OR IGNORE INTO meta(key, value) VALUES('schema_version', ?)",
            (str(SCHEMA_VERSION),),
        )
        conn.commit()


def audit(event: str, detail: Any = "") -> None:
    if not isinstance(detail, str):
        detail = json.dumps(detail, ensure_ascii=False)
    try:
        init_db()
        with closing(connect()) as conn:
            conn.execute(
                "INSERT INTO audit_log(ts, event, detail) VALUES(?, ?, ?)",
                (_now(), event, detail[:4000]),
            )
            conn.commit()
    except sqlite3.Error:
        pass


def inbox_add(kind: str, title: str, payload: str) -> dict[str, Any]:
    init_db()
    kind = (kind or "text")[:40]
    title = (title or "未命名内容")[:200]
    payload = payload[:200_000]
    with closing(connect()) as conn:
        cur = conn.execute(
            "INSERT INTO inbox(created_at, kind, title, payload) VALUES(?, ?, ?, ?)",
            (_now(), kind, title, payload),
        )
        item_id = int(cur.lastrowid)
        conn.commit()
    audit("inbox.add", {"id": item_id, "kind": kind})
    return inbox_get(item_id)


def inbox_get(item_id: int) -> dict[str, Any]:
    init_db()
    with closing(connect()) as conn:
        row = conn.execute("SELECT * FROM inbox WHERE id = ?", (item_id,)).fetchone()
    if row is None:
        raise KeyError(f"inbox item {item_id} not found")
    return dict(row)


def inbox_list(limit: int = 50) -> list[dict[str, Any]]:
    init_db()
    limit = max(1, min(int(limit), 200))
    with closing(connect()) as conn:
        rows = conn.execute(
            "SELECT * FROM inbox ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def inbox_delete(item_id: int) -> bool:
    init_db()
    with closing(connect()) as conn:
        cur = conn.execute("DELETE FROM inbox WHERE id = ?", (item_id,))
        conn.commit()
        return cur.rowcount > 0


def artifact_add(tool_id: str, title: str, path: str) -> int:
    init_db()
    with closing(connect()) as conn:
        cur = conn.execute(
            "INSERT INTO artifacts(created_at, tool_id, title, path) VALUES(?, ?, ?, ?)",
            (_now(), tool_id, title, path),
        )
        artifact_id = int(cur.lastrowid)
        conn.commit()
    return artifact_id


def artifact_list(limit: int = 20) -> list[dict[str, Any]]:
    init_db()
    limit = max(1, min(int(limit), 100))
    with closing(connect()) as conn:
        rows = conn.execute(
            "SELECT * FROM artifacts ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def stats() -> dict[str, Any]:
    init_db()
    counts = {}
    with closing(connect()) as conn:
        for table in ("inbox", "audit_log", "instruments", "artifacts"):
            counts[table] = int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
    return {"db": str(paths.db_path()), "tables": counts}


__all__ = [
    "init_db", "audit", "inbox_add", "inbox_get", "inbox_list", "inbox_delete",
    "artifact_add", "artifact_list", "stats",
]
