"""Build an update/release asset: dist/fiw2-v<version>.zip + dist/SHA256SUMS.txt.

The zip contains only `app/**` and `VERSION` — exactly what the updater stages.
User-editable files (tools.json, launchers) stay untouched by updates.
"""

from __future__ import annotations

import sys as _sys
for _stream in (_sys.stdout, _sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import argparse
import hashlib
import os
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def build(out_dir: Path | None = None) -> tuple[Path, Path, str, str]:
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    dist = out_dir or (ROOT / "dist")
    dist.mkdir(parents=True, exist_ok=True)
    name = f"fiw2-v{version}.zip"
    zip_path = dist / name
    app = ROOT / "app"
    files = [p for p in app.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.suffix not in (".pyc", ".pyo")]
    files.append(ROOT / "VERSION")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        # deterministic-ish order
        for p in sorted(files):
            arc = p.relative_to(ROOT).as_posix()
            zf.write(p, arc)
    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    sums = dist / "SHA256SUMS.txt"
    sums.write_text(f"{digest}  {name}\n", encoding="utf-8")
    return zip_path, sums, digest, version


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=None, help="输出目录（默认 dist/）")
    args = parser.parse_args()
    out = Path(args.out).resolve() if args.out else None
    zip_path, sums, digest, version = build(out)
    print(f"built {zip_path}")
    print(f"sha256 {digest}")
    print(f"sums {sums}")
    print(f"version {version}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
