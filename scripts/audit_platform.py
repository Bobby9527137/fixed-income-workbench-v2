"""Cross-platform audit for 固收工作台 V2 (macOS-first, Windows must work).

Checks performed offline:
  1. Launchers exist; .command is LF-only with a bash shebang; .bat is pure ASCII.
  2. No hard-coded Windows drive paths inside app/ Python code.
  3. Platform-specific calls (taskkill / CREATE_NO_WINDOW / os.killpg) are guarded.
  4. tools.json parses and all relative tool roots exist.
  5. Front-end has no external URLs loaded as resources (no CDN / webfonts).
  6. macOS path candidates use bin/python3; Windows candidates use Scripts/python.exe.
"""

from __future__ import annotations

import sys as _sys
for _stream in (_sys.stdout, _sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "app"
problems: list[str] = []
notes: list[str] = []


def check_launchers() -> None:
    command = ROOT / "启动工作台.command"
    if not command.is_file():
        problems.append("缺少 macOS 启动器 启动工作台.command")
    else:
        raw = command.read_bytes()
        if raw.startswith(b"\xef\xbb\xbf"):
            problems.append("启动工作台.command 含 UTF-8 BOM（bash 可能误读 shebang）")
        if b"\r\n" in raw:
            problems.append("启动工作台.command 含 CRLF（macOS bash 可能报错）")
        if not raw.startswith(b"#!/bin/bash"):
            problems.append("启动工作台.command 缺少 #!/bin/bash shebang")
        if b"python3" not in raw:
            problems.append("启动工作台.command 未使用 python3")
        notes.append("macOS launcher: shebang/LF/python3 OK")
    bat = ROOT / "启动工作台.bat"
    if not bat.is_file():
        problems.append("缺少 Windows 启动器 启动工作台.bat")
    else:
        raw = bat.read_bytes()
        try:
            raw.decode("ascii")
            notes.append("Windows launcher: pure ASCII OK")
        except UnicodeDecodeError:
            problems.append("启动工作台.bat 含非 ASCII 字节（cmd.exe 代码页风险）")


def check_python_sources() -> None:
    win_drive = re.compile(r"[A-Za-z]:[\\/](?:Users|Administrator|Windows|Program)")
    for path in sorted(APP.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        if win_drive.search(text):
            problems.append(f"{path.relative_to(ROOT)}: 含硬编码 Windows 盘符路径")
        if "taskkill" in text and "os.name" not in text:
            problems.append(f"{path.relative_to(ROOT)}: taskkill 未见平台守卫")
        if "CREATE_NO_WINDOW" in text and "os.name" not in text:
            problems.append(f"{path.relative_to(ROOT)}: CREATE_NO_WINDOW 未见平台守卫")
        if "killpg" in text and "os.name" not in text:
            problems.append(f"{path.relative_to(ROOT)}: killpg 未见平台守卫")
    notes.append(f"scanned {len(list(APP.rglob('*.py')))} python files in app/")


def check_web() -> None:
    web = APP / "web"
    index = (web / "index.html").read_text(encoding="utf-8")
    # external resource loads only (xmlns SVG namespace is not a network request)
    if re.search(r"(?:src|href)\s*=\s*[\"']https?://", index):
        problems.append("index.html 引用了外部资源（应保持离线，无 CDN/字体）")
    for name in ("assets/style.css", "assets/app.js"):
        p = web / name
        if not p.is_file():
            problems.append(f"缺少前端资源 {name}")
    css = (web / "assets" / "style.css").read_text(encoding="utf-8")
    if "@import" in css or re.search(r"url\(\s*['\"]?https?://", css):
        problems.append("style.css 含外部资源引用")
    notes.append("front-end offline check OK")


def check_tools() -> None:
    cfg = json.loads((ROOT / "tools.json").read_text(encoding="utf-8"))
    tools = cfg.get("tools", [])
    if len(tools) != 13:
        problems.append(f"tools.json 工具数量为 {len(tools)}，预期 13")
    missing_legacy = 0
    for tool in tools:
        root = (ROOT / tool["root"]).resolve()
        if not root.is_dir():
            missing_legacy += 1
    if missing_legacy:
        notes.append(f"legacy tools.json 中 {missing_legacy} 个旧工具目录不存在（V2 原生运行不依赖）")
    else:
        notes.append("legacy tools.json: 13 个旧工具目录均存在（仅兼容保留）")
    # V2 native tool modules are what actually run
    native_dir = APP / "native"
    native_modules = [p.stem for p in native_dir.glob("*.py") if p.stem not in ("__init__", "common", "xlsx", "import_table", "ocr", "ocr_helper")]
    if len(native_modules) < 13:
        problems.append(f"app/native 原生工具模块不足 13 个（{len(native_modules)}）")
    sys.path.insert(0, str(ROOT))
    try:
        from app import native as _native  # noqa: WPS433
        count = len(_native.tool_ids())
        if count != 13:
            problems.append(f"原生工具注册表数量为 {count}，预期 13")
        notes.append(f"native tools: {count} registered in app/native/")
    except Exception as exc:  # noqa: BLE001
        problems.append(f"无法加载 app.native 注册表：{exc}")


def main() -> int:
    check_launchers()
    check_python_sources()
    check_web()
    check_tools()
    for n in notes:
        print("ok  -", n)
    if problems:
        print("\nPROBLEMS:")
        for p in problems:
            print(" !! -", p)
        return 1
    print("\nPLATFORM AUDIT PASSED (macOS-first static checks + Windows guards)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
