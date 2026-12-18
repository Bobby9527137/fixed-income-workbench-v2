#!/usr/bin/env python3
"""Stable launcher for 固收工作台 V2.

Responsibilities (kept deliberately small so it rarely needs to change):
  1. Apply a staged update (if any) BEFORE importing the application.
  2. Drop already-imported ``app.*`` modules so the new version is loaded.
  3. Start the workbench server (``app.main``), passing through CLI arguments.

Usage:
    python3 start.py [--port 8790] [--no-browser]
"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _apply_staged_update() -> None:
    try:
        from app import updater as _updater
        info = _updater.apply_pending_update(ROOT)
        if info:
            print(f"[启动器] 已应用更新 v{info.get('applied')}，旧版本备份于 {info.get('backup')}", flush=True)
    except Exception as exc:  # never block startup on updater problems
        print(f"[启动器] 应用暂存更新失败，将继续使用当前版本: {exc}", flush=True)
        traceback.print_exc()
    # make sure the freshly copied app/ tree is what gets imported next
    for name in [n for n in list(sys.modules) if n == "app" or n.startswith("app.")]:
        sys.modules.pop(name, None)


def main() -> int:
    _apply_staged_update()
    from app import main as app_main
    return app_main.main(sys.argv[1:])


if __name__ == "__main__":
    raise SystemExit(main())
