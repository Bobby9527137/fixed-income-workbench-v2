"""CLI for the updater: check, stage, or apply a pending update.

Examples:
    python scripts/check_update.py            # force a check (throttle bypassed)
    python scripts/check_update.py --apply    # apply staged update, then exit
"""

from __future__ import annotations

import sys as _sys
for _stream in (_sys.stdout, _sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import updater  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="应用已暂存的更新（不改动运行中的服务）")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出")
    args = parser.parse_args()
    if args.apply:
        info = updater.apply_pending_update(ROOT)
        print(json.dumps(info or {"applied": None}, ensure_ascii=False))
        return 0
    state = updater.check_update(force=True)
    print(json.dumps(state, ensure_ascii=False, indent=2) if args.json else json.dumps(state, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
