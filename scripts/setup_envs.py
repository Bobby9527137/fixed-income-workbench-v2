"""Create this installation's shared Python envs under <FIW2_HOME>/runtime/envs.

Needs network (pip) on first run. For fully offline deploys, build a wheelhouse
and pass --find-links (see docs/ENV.md).

    python scripts/setup_envs.py                 # all envs
    python scripts/setup_envs.py --env toolbox   # one env
"""

from __future__ import annotations

import sys as _sys
for _stream in (_sys.stdout, _sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import paths  # noqa: E402

REQ_BY_ENV = {
    "ocr": "requirements/ocr.txt",
    "stdlib": "requirements/stdlib.txt",
    "toolbox": "requirements/toolbox.txt",
    "streamlit": "requirements/streamlit.txt",
    "bidbook": "requirements/bidbook.txt",
}


def create_env(env: str, python: str, find_links: str | None) -> None:
    base = paths.envs_dir() / env
    if base.exists():
        print(f"[{env}] 已存在: {base}")
        return
    print(f"[{env}] 创建 venv: {base}")
    subprocess.run([python, "-m", "venv", str(base)], check=True)
    exe = base / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    req = ROOT / REQ_BY_ENV[env]
    if env == "stdlib" or not req.exists():
        print(f"[{env}] 无需安装依赖")
        return
    cmd = [str(exe), "-m", "pip", "install", "--disable-pip-version-check", "-r", str(req)]
    if find_links:
        cmd += ["--no-index", "--find-links", find_links]
    print(f"[{env}] pip install ...")
    subprocess.run(cmd, check=True)
    print(f"[{env}] 完成")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env", action="append", choices=sorted(REQ_BY_ENV),
                        help="只建指定环境（可重复）；V2 原生工具只需 OCR 可选环境")
    parser.add_argument("--python", default=sys.executable, help="用于创建 venv 的 Python（ocr 建议 3.11/3.12）")
    parser.add_argument("--find-links", default=None, help="离线 wheelhouse 目录（与 --no-index 一起使用）")
    args = parser.parse_args()
    paths.ensure_dirs()
    envs = args.env or ["ocr"]
    for env in envs:
        create_env(env, args.python, args.find_links)
    return 0


if __name__ == "__main__":
    sys.exit(main())
