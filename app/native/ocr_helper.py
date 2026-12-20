"""Optional OCR helper for V2 native tools (runs in a Python with RapidOCR + Pillow + numpy + OpenCV).

Protocol: read one JSON object from stdin, print one JSON object to stdout.
Request: {"image_base64": "...", "ops": {"crop_top_ratio": 0.0, "invert": false, "autocontrast": false, "scale": 1.0}, "grid": true}
         Optional "grid_only": true returns only the detected table grid (used by the Apple Vision engine
         when the RapidOCR environment is also installed; no RapidOCR inference is run).
Response: {"ok": true, "engine": "rapidocr", "width": W, "height": H, "boxes": [...], "grid": {...} | null}
          {"ok": false, "error": "..."}
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import sys


def _check() -> dict:
    try:
        import numpy  # noqa: F401
        from PIL import Image  # noqa: F401
        try:
            import rapidocr_onnxruntime  # noqa: F401
            engine = "rapidocr"
        except Exception:
            import rapidocr  # noqa: F401
            engine = "rapidocr"
        return {"ok": True, "engine": engine}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"OCR 依赖不可用：{type(exc).__name__}: {exc}"}


def _rapidocr_class():
    for module_name in ("rapidocr_onnxruntime", "rapidocr"):
        try:
            mod = __import__(module_name, fromlist=["RapidOCR"])
            return getattr(mod, "RapidOCR")
        except Exception:
            continue
    raise RuntimeError("未安装 RapidOCR（rapidocr-onnxruntime 或 rapidocr）")


_ENGINE = None


def _get_engine():
    global _ENGINE
    if _ENGINE is None:
        cls = _rapidocr_class()
        _ENGINE = cls()
    return _ENGINE


def _parse_result(result) -> list[dict]:
    """Normalise RapidOCR's various return shapes into list of {text,x0,y0,x1,y1,score}."""
    payload = result
    if isinstance(result, tuple):
        payload = result[0] if result else None
    if payload is None:
        return []
    boxes = getattr(payload, "boxes", None)
    txts = getattr(payload, "txts", None)
    scores = getattr(payload, "scores", None)
    items = []
    if boxes is not None and txts is not None:
        txt_list = list(txts)
        score_list = list(scores) if scores is not None else [1.0] * len(txt_list)
        for idx, (box, text) in enumerate(zip(boxes, txt_list)):
            items.append((box, text, score_list[idx] if idx < len(score_list) else 1.0))
    elif isinstance(payload, (list, tuple)):
        for item in payload:
            if item is None:
                continue
            if isinstance(item, dict):
                box = item.get("box") or item.get("boxes") or item.get("dt_box")
                text = item.get("text") or item.get("txt") or item.get("transcription") or ""
                score = item.get("score", item.get("confidence", 1.0)) or 1.0
                items.append((box, text, score))
            elif isinstance(item, (list, tuple)) and len(item) >= 2:
                points, text = item[0], item[1]
                score = item[2] if len(item) > 2 else 1.0
                if isinstance(text, (list, tuple)):
                    text = text[0] if text else ""
                items.append((points, text, score))
    out = []
    for points, text, score in items:
        try:
            xs = [float(p[0]) for p in points]
            ys = [float(p[1]) for p in points]
        except Exception:
            continue
        if not xs or not ys:
            continue
        out.append({
            "text": "".join(str(text or "").split()),
            "x0": min(xs), "y0": min(ys), "x1": max(xs), "y1": max(ys),
            "score": float(score or 1.0),
        })
    return out


def _group_positions(indices: list[int], gap: int = 4) -> list[int]:
    if not indices:
        return []
    groups: list[list[int]] = [[indices[0]]]
    for v in indices[1:]:
        if v - groups[-1][-1] <= gap:
            groups[-1].append(v)
        else:
            groups.append([v])
    return [int(round(sum(g) / len(g))) for g in groups]


def _detect_grid(rgb, np, cv2) -> dict | None:
    h, w = rgb.shape[:2]
    if h < 30 or w < 30:
        return None
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    _, bw = cv2.threshold(gray, 200, 255, cv2.THRESH_BINARY_INV)
    if (bw > 0).sum() < w * 2:
        bw = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 25, 10)
    hk = cv2.getStructuringElement(cv2.MORPH_RECT, (max(25, w // 20), 1))
    horiz = cv2.morphologyEx(bw, cv2.MORPH_OPEN, hk)
    row_proj = (horiz > 0).sum(axis=1)
    row_idx = np.where(row_proj > max(30, int(w * 0.25)))[0]
    row_lines = _group_positions([int(v) for v in row_idx])
    if len(row_lines) < 2:
        return None
    top, bottom = row_lines[0], row_lines[-1]
    if bottom - top < 20:
        return None
    vk = cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(20, (bottom - top) // 4)))
    vert = cv2.morphologyEx(bw, cv2.MORPH_OPEN, vk)
    band = vert[top:bottom + 1]
    col_proj = (band > 0).sum(axis=0)
    col_idx = np.where(col_proj > max(12, int((bottom - top) * 0.5)))[0]
    col_lines = _group_positions([int(v) for v in col_idx])
    if len(col_lines) < 2:
        return None
    return {
        "rows": row_lines, "cols": col_lines,
        "bbox": [col_lines[0], row_lines[0], col_lines[-1], row_lines[-1]],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        print(json.dumps(_check(), ensure_ascii=False))
        return 0
    try:
        payload = json.loads(sys.stdin.read() or "{}")
        raw = payload.get("image_base64") or ""
        if raw.startswith("data:"):
            raw = raw.split(",", 1)[-1]
        data = base64.b64decode(raw)
        import numpy as np
        import cv2
        from PIL import Image, ImageOps

        img = Image.open(io.BytesIO(data)).convert("RGB")
        ops = payload.get("ops") or {}
        if ops.get("crop_top_ratio"):
            ratio = float(ops["crop_top_ratio"])
            crop_h = min(img.height, max(1, int(img.height * ratio)))
            img = img.crop((0, 0, img.width, crop_h))
        if ops.get("invert"):
            img = ImageOps.autocontrast(ImageOps.invert(img))
        if ops.get("autocontrast"):
            img = ImageOps.autocontrast(img)
        scale = float(ops.get("scale") or 1.0)
        if scale != 1.0 and scale > 0:
            img = img.resize((max(1, int(img.width * scale)), max(1, int(img.height * scale))), Image.LANCZOS)
        arr = np.array(img)
        if payload.get("grid_only"):
            out_grid = None
            if payload.get("grid"):
                try:
                    out_grid = _detect_grid(arr, np, cv2)
                except Exception as exc:  # noqa: BLE001 - grid is optional
                    print(json.dumps({"ok": True, "grid": None, "grid_error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False))
                    return 0
            print(json.dumps({"ok": True, "grid": out_grid}, ensure_ascii=False))
            return 0
        bgr = arr[:, :, ::-1].copy()
        engine = _get_engine()
        result = engine(bgr)
        boxes = _parse_result(result)
        out = {
            "ok": True, "engine": "rapidocr", "width": img.width, "height": img.height, "boxes": boxes,
        }
        if payload.get("grid"):
            try:
                out["grid"] = _detect_grid(arr, np, cv2)
            except Exception as exc:  # noqa: BLE001 - grid is optional
                out["grid"] = None
                out["grid_error"] = f"{type(exc).__name__}: {exc}"
        print(json.dumps(out, ensure_ascii=False))
        return 0
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False))
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
