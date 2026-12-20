"""Selectable OCR bridge for V2 native tools (stdlib side).

Supported engines
-----------------
- ``vision``   Apple Vision (built into macOS 10.15+; invoked through JXA/osascript,
               no extra Python packages required). Preferred on macOS in ``auto`` mode.
- ``rapidocr`` RapidOCR (open-source PaddleOCR PP-OCR models on ONNX Runtime;
               optional Python env created with ``scripts/setup_envs.py --env ocr``).
               Cross-platform fallback and explicit selectable option.

Selection precedence: ``FIW2_OCR_ENGINE`` environment variable (auto/vision/rapidocr)
> settings.json ``ocr.engine`` (Settings page) > ``auto``. In ``auto`` mode macOS
prefers Apple Vision and falls back to RapidOCR; other platforms use RapidOCR.
The actual OCR code lives in this repository (ocr_vision.js / ocr_helper.py).
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from .. import paths

HELPER = Path(__file__).with_name("ocr_helper.py")
RAPID_HELPER = HELPER
VISION_HELPER = Path(__file__).with_name("ocr_vision.js")
OSASCRIPT = Path("/usr/bin/osascript")

ENGINE_AUTO = "auto"
ENGINE_VISION = "vision"
ENGINE_RAPID = "rapidocr"
VALID_ENGINES = (ENGINE_AUTO, ENGINE_VISION, ENGINE_RAPID)

_ENGINE_INFO: dict[str, dict] = {
    ENGINE_VISION: {
        "id": ENGINE_VISION,
        "name": "Apple Vision（macOS 系统自带）",
        "short": "Apple Vision",
        "description": "苹果系统自带 Vision 文字识别，免安装、中文/英文/数字识别稳定；仅 macOS 可用。",
    },
    ENGINE_RAPID: {
        "id": ENGINE_RAPID,
        "name": "RapidOCR（开源 · PaddleOCR PP-OCR 模型）",
        "short": "RapidOCR",
        "description": "Apache-2.0 开源 OCR（PP-OCR 深度模型，ONNX Runtime 推理），离线、跨平台；需运行 scripts/setup_envs.py --env ocr 安装可选环境。",
    },
}
_OPTIONS = [
    {"value": ENGINE_AUTO, "label": "自动（macOS 优先 Apple Vision，其余平台用 RapidOCR）"},
    {"value": ENGINE_VISION, "label": "Apple Vision（macOS 系统自带）"},
    {"value": ENGINE_RAPID, "label": "RapidOCR（开源 PP-OCR）"},
]

_RAPID_CACHE: dict = {"checked": False, "python": None, "error": ""}


def engine_label(engine_id: str | None) -> str:
    """Human-readable short engine name used in tool results."""
    if not engine_id:
        return "未就绪"
    meta = _ENGINE_INFO.get(str(engine_id).strip().lower())
    return meta["short"] if meta else str(engine_id)


def _creationflags() -> int:
    if os.name == "nt":
        return getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return 0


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


def _rapidocr_info(refresh: bool = False) -> dict:
    """Probe for a Python env with RapidOCR/Pillow/numpy/OpenCV (cached)."""
    if _RAPID_CACHE["checked"] and not refresh:
        return {
            "available": bool(_RAPID_CACHE["python"]),
            "python": _RAPID_CACHE["python"],
            "error": _RAPID_CACHE["error"],
        }
    _RAPID_CACHE["checked"] = True
    errors = []
    for py in _candidates():
        if not py.is_file():
            continue
        try:
            proc = subprocess.run(
                [str(py), str(RAPID_HELPER), "--check"], capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=25, creationflags=_creationflags(),
            )
            data = json.loads((proc.stdout or "").strip().splitlines()[-1]) if proc.stdout.strip() else {}
            if data.get("ok"):
                _RAPID_CACHE["python"] = str(py)
                _RAPID_CACHE["error"] = ""
                return {"available": True, "python": str(py), "error": ""}
            errors.append(f"{py}: {data.get('error') or proc.stderr[-200:]}")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{py}: {exc}")
    _RAPID_CACHE["python"] = None
    _RAPID_CACHE["error"] = "；".join(errors)[-500:] if errors else "未找到可用的 RapidOCR 解释器（可用 python scripts/setup_envs.py --env ocr 创建）"
    return {"available": False, "python": None, "error": _RAPID_CACHE["error"]}


def _vision_info() -> dict:
    """Check whether Apple Vision via osascript/JXA is available."""
    if sys.platform != "darwin":
        return {"available": False, "error": f"Apple Vision 仅 macOS 可用（当前平台：{sys.platform}）"}
    if not OSASCRIPT.is_file():
        return {"available": False, "error": "未找到系统 /usr/bin/osascript"}
    if not VISION_HELPER.is_file():
        return {"available": False, "error": f"缺少 Vision 辅助脚本：{VISION_HELPER.name}"}
    if not Path("/System/Library/Frameworks/Vision.framework").exists():
        return {"available": False, "error": "系统缺少 Vision.framework（需要 macOS 10.15+）"}
    return {"available": True, "error": ""}


def configured_engine() -> str:
    """Return configured engine id (auto/vision/rapidocr); env overrides settings."""
    env_val = os.environ.get("FIW2_OCR_ENGINE", "").strip().lower()
    if env_val in VALID_ENGINES:
        return env_val
    try:
        from .. import config

        settings = config.load_settings()
        val = str(((settings.get("ocr") or {}) if isinstance(settings, dict) else {}).get("engine") or "auto").strip().lower()
        if val in VALID_ENGINES:
            return val
    except Exception:  # noqa: BLE001 - settings must never break OCR probing
        pass
    return ENGINE_AUTO


def status(engine: str | None = None) -> dict:
    """Engine availability/status for UI, API and diagnostics."""
    configured = (engine or "").strip().lower() if engine else configured_engine()
    if configured not in VALID_ENGINES:
        raise ValueError(f"未知 OCR 引擎：{configured}（可选 auto / vision / rapidocr）")
    vision = _vision_info()
    rapid = _rapidocr_info()
    avail = {ENGINE_VISION: vision, ENGINE_RAPID: rapid}
    engines = []
    for eid in (ENGINE_VISION, ENGINE_RAPID):
        info = avail[eid]
        meta = _ENGINE_INFO[eid]
        if info["available"]:
            err = ""
        elif eid == ENGINE_RAPID:
            err = "未找到可用的 RapidOCR 环境（可运行 python scripts/setup_envs.py --env ocr 安装，或设置 FIW2_OCR_PYTHON）"
        else:
            err = info["error"]
        engines.append({
            "id": eid,
            "name": meta["name"],
            "short": meta["short"],
            "description": meta["description"],
            "available": bool(info["available"]),
            "error": err,
        })
    by_id = {e["id"]: e for e in engines}
    order = (ENGINE_VISION, ENGINE_RAPID) if sys.platform == "darwin" else (ENGINE_RAPID, ENGINE_VISION)
    resolved = None
    error = ""
    if configured == ENGINE_AUTO:
        for eid in order:
            if by_id[eid]["available"]:
                resolved = eid
                break
        if not resolved:
            detail = "；".join(f"{e['short']}：{e['error'] or '不可用'}" for e in engines)
            error = "未找到可用的 OCR 引擎（" + detail + "）"
    else:
        if by_id[configured]["available"]:
            resolved = configured
        else:
            error = f"已选择 {by_id[configured]['name']}，但当前不可用：{by_id[configured]['error'] or '未就绪'}"
    return {
        "available": bool(resolved),
        "engine": resolved,
        "resolved": resolved,
        "configured": configured,
        "error": error,
        "engines": engines,
        "options": _OPTIONS,
    }


def resolve(engine: str | None = None) -> dict:
    """Backward-compatible resolver; also carries the resolved engine and availability list."""
    st = status(engine=engine)
    python = None
    if st.get("engine") == ENGINE_RAPID:
        python = _rapidocr_info().get("python")
    return {
        "available": st["available"],
        "python": python,
        "error": st["error"],
        "engine": st["engine"],
        "configured": st["configured"],
        "engines": st["engines"],
        "options": st["options"],
    }


def reset_cache() -> None:
    """Clear env probes (called after OCR settings change or in tests)."""
    _RAPID_CACHE.update({"checked": False, "python": None, "error": ""})


def _run_helper(python: str, payload: dict, timeout: int = 180) -> dict:
    proc = subprocess.run(
        [python, str(RAPID_HELPER)],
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


def _invoke_rapid(payload: dict, timeout: int = 180) -> dict:
    info = _rapidocr_info()
    if not info["available"]:
        raise RuntimeError("RapidOCR 引擎不可用：" + (info["error"] or "请运行 scripts/setup_envs.py --env ocr"))
    return _run_helper(info["python"], payload, timeout=timeout)


def _image_suffix(data: bytes) -> str:
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if data[:2] == b"\xff\xd8":
        return ".jpg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    if data[:4] in (b"II*\x00", b"MM\x00*"):
        return ".tiff"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return ".png"


def _normalise_boxes(raw_boxes) -> list[dict]:
    out = []
    for b in raw_boxes or []:
        if not isinstance(b, dict):
            continue
        try:
            text = "".join(str(b.get("text") or "").split())
            if not text:
                continue
            out.append({
                "text": text,
                "x0": float(b["x0"]), "y0": float(b["y0"]),
                "x1": float(b["x1"]), "y1": float(b["y1"]),
                "score": float(b.get("score", 1.0) or 1.0),
            })
        except Exception:  # noqa: BLE001 - skip malformed box
            continue
    return out


def _run_vision(image_base64: str, ops: dict, grid: bool) -> dict:
    raw = image_base64 or ""
    if raw.startswith("data:"):
        raw = raw.split(",", 1)[-1]
    try:
        data = base64.b64decode(raw)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"图片 base64 解码失败：{exc}") from exc
    if not data:
        raise RuntimeError("图片为空")
    fd, tmp = tempfile.mkstemp(prefix="fiw2-ocr-", suffix=_image_suffix(data))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        proc = subprocess.run(
            [str(OSASCRIPT), "-l", "JavaScript", str(VISION_HELPER), tmp, json.dumps(ops, ensure_ascii=False)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
            creationflags=_creationflags(),
        )
        raw_out = (proc.stdout or "").strip()
        if not raw_out:
            raise RuntimeError(f"Apple Vision 无输出：{(proc.stderr or '')[-300:]}")
        try:
            out_data = json.loads(raw_out.splitlines()[-1])
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Apple Vision 返回无法解析：{raw_out[:200]}") from exc
        if not out_data.get("ok"):
            raise RuntimeError("Apple Vision 识别失败：" + str(out_data.get("error") or (proc.stderr or "")[-200:]))
        out = {
            "ok": True,
            "engine": ENGINE_VISION,
            "width": int(out_data.get("width") or 0),
            "height": int(out_data.get("height") or 0),
            "boxes": _normalise_boxes(out_data.get("boxes")),
        }
        if grid:
            # Apple Vision does not detect table ruling lines; reuse the optional RapidOCR env's
            # OpenCV detector for better table reconstruction when it happens to be installed.
            rapid = _rapidocr_info()
            if rapid["available"]:
                try:
                    gdata = _run_helper(rapid["python"], {
                        "image_base64": raw, "ops": ops, "grid": True, "grid_only": True,
                    }, timeout=60)
                    out["grid"] = gdata.get("grid")
                    if gdata.get("grid_error"):
                        out["grid_error"] = gdata["grid_error"]
                except Exception as exc:  # noqa: BLE001 - optional grid
                    out["grid"] = None
                    out["grid_error"] = f"{type(exc).__name__}: {exc}"
            else:
                out["grid"] = None
        return out
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def run_image(image_base64: str, *, crop_top_ratio: float | None = None, invert: bool = False,
              autocontrast: bool = False, scale: float = 1.0, grid: bool = False,
              engine: str | None = None) -> dict:
    info = resolve(engine=engine)
    if not info["available"]:
        raise RuntimeError("OCR 引擎不可用：" + (info["error"] or "未找到可用 OCR 引擎"))
    ops: dict = {"crop_top_ratio": crop_top_ratio, "invert": invert, "autocontrast": autocontrast, "scale": scale}
    if info["engine"] == ENGINE_VISION:
        return _run_vision(image_base64, ops, grid=grid)
    return _invoke_rapid({"image_base64": image_base64, "ops": ops, "grid": grid})
