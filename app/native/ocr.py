"""OCR bridge for V2 native tools (stdlib side).

Selects a Python interpreter that has RapidOCR/Pillow/numpy/OpenCV installed,
invokes ``ocr_helper.py`` via stdin/stdout JSON, and caches the selection.
Candidate order:
  1. env FIW2_OCR_PYTHON
  2. <FIW2_HOME>/runtime/envs/ocr/ (bin/python3 or Scripts/python.exe)
  3. legacy dev fallback: sibling bidbook_tool/.venv-lite or .venv
The actual OCR code is in this repository; third-party packages only provide OCR.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from .. import paths

HELPER = Path(__file__).with_name("ocr_helper.py")
_CACHE: dict = {"checked": False, "python": None, "error": ""}


def _candidates() -> list[Path]:
    out: list[Path] = []
    env_py = os.environ.get("FIW2_OCR_PYTHON")
    if env_py:
        out.append(Path(env_py))
    home = paths.home()
    env_dir = home / "runtime" / "envs" / "ocr"
    out.extend([
        env_dir / "Scripts" / "python.exe",
        env_dir / "bin" / "python3",
        env_dir / "bin" / "python",
    ])
    # legacy dev convenience (old tool env already has rapidocr on this machine); optional
    base = Path(__file__).resolve().parents[2].parent  # 01_固收工作台
    bidbook = base / "bidbook_tool"
    out.extend([
        bidbook / ".venv-lite" / "Scripts" / "python.exe",
        bidbook / ".venv" / "Scripts" / "python.exe",
        bidbook / ".venv-lite" / "bin" / "python3",
        bidbook / ".venv" / "bin" / "python3",
        bidbook / ".venv-macos" / "bin" / "python3",
    ])
    out.append(Path(sys.executable))
    seen = set()
    uniq = []
    for p in out:
        key = str(p).lower()
        if key not in seen:
            seen.add(key)
            uniq.append(p)
    return uniq


def resolve() -> dict:
    if _CACHE["checked"]:
        return {"available": bool(_CACHE["python"]), "python": _CACHE["python"], "error": _CACHE["error"]}
    _CACHE["checked"] = True
    errors = []
    for py in _candidates():
        if not py.is_file():
            continue
        try:
            proc = subprocess.run([str(py), str(HELPER), "--check"], capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=25,
                                  creationflags=_creationflags())
            data = json.loads((proc.stdout or "").strip().splitlines()[-1]) if proc.stdout.strip() else {}
            if data.get("ok"):
                _CACHE["python"] = str(py)
                return {"available": True, "python": str(py), "error": ""}
            errors.append(f"{py}: {data.get('error') or proc.stderr[-200:]}")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{py}: {exc}")
    _CACHE["error"] = "；".join(errors)[-500:] if errors else "未找到可用的 OCR 解释器（可用 scripts/setup_envs.py --env ocr 创建）"
    return {"available": False, "python": None, "error": _CACHE["error"]}


def _creationflags() -> int:
    if os.name == "nt":
        return getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return 0


def _invoke(payload: dict, timeout: int = 180) -> dict:
    info = resolve()
    if not info["available"]:
        raise RuntimeError("OCR 引擎不可用：" + info["error"])
    proc = subprocess.run(
        [info["python"], str(HELPER)],
        input=json.dumps(payload, ensure_ascii=False),
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
        creationflags=_creationflags(),
    )
    raw = (proc.stdout or "").strip()
    if not raw:
        raise RuntimeError(f"OCR helper 无输出：{proc.stderr[-300:]}")
    try:
        data = json.loads(raw.splitlines()[-1])
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"OCR helper 返回无法解析：{raw[:200]}") from exc
    if not data.get("ok"):
        raise RuntimeError(data.get("error") or "OCR 失败")
    return data


def run_image(image_base64: str, *, crop_top_ratio: float | None = None, invert: bool = False,
              autocontrast: bool = False, scale: float = 1.0, grid: bool = False) -> dict:
    ops: dict = {"crop_top_ratio": crop_top_ratio, "invert": invert, "autocontrast": autocontrast, "scale": scale}
    return _invoke({"image_base64": image_base64, "ops": ops, "grid": grid})
