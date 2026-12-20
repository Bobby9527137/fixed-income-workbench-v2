"""Local HTTP server for 固收工作台 V2 (stdlib only).

Security model: binds 127.0.0.1 by default, validates Host and (when present)
Origin as loopback, no CORS headers, no redirects, no network calls except the
optional GitHub update check.
"""

from __future__ import annotations

import base64
import datetime as _dt
import json
import mimetypes
import os
import re
import sys
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from . import config as _config
from . import envs, native, paths, storage, updater
from .manager import ToolManager
from .native import import_table as native_import
from .providers import provider_summary
from .remote_assist import RemoteAssistManager
from .scenarios import load_scenarios

MAX_BODY = 30_000_000
_LOOPBACK = {"127.0.0.1", "localhost", "::1", "[::1]"}

_MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
    ".txt": "text/plain; charset=utf-8",
}


def _now() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _platform_name() -> str:
    if sys.platform == "darwin":
        return "macos"
    if sys.platform.startswith("win"):
        return "windows"
    return "linux"


def _jsonable(value: Any) -> Any:
    import dataclasses

    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return dataclasses.asdict(value)
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return value


def _safe_name(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|\r\n]+', "_", str(name or "output")).strip() or "output"


def _save_native_outputs(tool_id: str, result: dict[str, Any]) -> None:
    """Persist generated files under <FIW2_HOME>/exports and register artifacts."""
    outputs = result.get("outputs") or []
    if not outputs:
        return
    stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    export_dir = paths.home() / "exports"
    export_dir.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []
    for out in outputs:
        try:
            raw = base64.b64decode(str(out.get("base64") or ""), validate=False)
            if not raw:
                continue
            name = _safe_name(out.get("name") or "output")
            target = export_dir / f"{stamp}_{name}"
            n = 1
            while target.exists():
                target = export_dir / f"{stamp}_{n}_{name}"
                n += 1
            target.write_bytes(raw)
            storage.artifact_add(tool_id, name, str(target))
            saved.append(target.name)
        except Exception:  # noqa: BLE001 - saving an artifact must not break a successful run
            continue
    if saved:
        result["saved"] = saved


def _recent_artifacts(limit: int) -> list[dict[str, Any]]:
    names = {t["id"]: t["name"] for t in native.list_tools()}
    items: list[dict[str, Any]] = []
    for row in storage.artifact_list(limit):
        path = Path(row["path"])
        try:
            stat = path.stat()
            size = stat.st_size
            mtime = _dt.datetime.fromtimestamp(stat.st_mtime).astimezone().isoformat(timespec="seconds")
        except OSError:
            size = 0
            mtime = row.get("created_at") or ""
        items.append({
            "id": row.get("id"),
            "name": row.get("title") or path.name,
            "tool": row.get("tool_id") or "",
            "toolName": names.get(row.get("tool_id") or "", row.get("tool_id") or ""),
            "size": size,
            "mtime": mtime,
            "createdAt": row.get("created_at") or "",
            "path": str(path),
        })
    return items


class AppContext:
    def __init__(self, config: dict[str, Any] | None = None):
        self.config = config if config is not None else _config.load_tools_config()
        paths.ensure_dirs()
        storage.init_db()
        self.manager = ToolManager(self.config)
        self.started_at = _now()
        tool_ids = {str(t["id"]) for t in self.config["tools"]}
        self.scenarios = load_scenarios(tool_ids)
        self.lock = threading.RLock()

    # ---- state -----------------------------------------------------------
    def settings(self) -> dict[str, Any]:
        return _config.load_settings(self.config)

    def update_summary(self) -> dict[str, Any]:
        settings = self.settings().get("update", {})
        state = updater.get_state()
        state["enabled"] = bool(settings.get("enabled", True))
        state["repo"] = settings.get("repo", state.get("repo", ""))
        state["autoStage"] = bool(settings.get("autoStage", True))
        state["autoApply"] = bool(settings.get("autoApply", True))
        return state

    def state(self) -> dict[str, Any]:
        tools = self.manager.state()
        native_tools = native.list_tools()
        return {
            "name": self.config.get("workbench", {}).get("name", "固收工作台"),
            "title": self.config.get("workbench", {}).get("title", "固收工作台"),
            "version": paths.read_version(),
            "platform": _platform_name(),
            "now": _now(),
            "startedAt": self.started_at,
            "tools": tools,
            "nativeTools": native_tools,
            "counts": {
                "tools": len(native_tools),
                "native": len(native_tools),
                "legacy": len(tools),
                "running": sum(1 for t in tools if t.get("status") == "running"),
            },
            "update": self.update_summary(),
            "updateConfig": self.settings().get("update", {}),
        }


class WorkbenchHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, addr: tuple[str, int], ctx: AppContext):
        self.ctx = ctx
        super().__init__(addr, WorkbenchHandler)


class WorkbenchHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "FIW2/1.0"

    # ---- plumbing --------------------------------------------------------
    def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003 - stdlib signature
        return

    def _ctx(self) -> AppContext:
        return self.server.ctx  # type: ignore[attr-defined]

    def _host_ok(self) -> bool:
        raw = (self.headers.get("Host") or "").strip()
        if not raw:
            return False
        hostname = urllib.parse.urlsplit("//" + raw).hostname or ""
        return hostname in _LOOPBACK

    def _origin_ok(self) -> bool:
        raw = (self.headers.get("Origin") or "").strip()
        if not raw:
            return True
        try:
            hostname = urllib.parse.urlsplit(raw).hostname or ""
        except ValueError:
            return False
        return hostname in _LOOPBACK

    def _send(self, status: int, body: bytes, content_type: str, extra: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, status: int, data: Any) -> None:
        self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _error(self, status: int, message: str) -> None:
        self._json(status, {"ok": False, "error": message})

    def _read_json(self) -> dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError as exc:
            raise ValueError("Content-Length 非法") from exc
        if length < 0 or length > MAX_BODY:
            raise ValueError("请求体过大")
        raw = self.rfile.read(length) if length else b""
        if not raw:
            return {}
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("请求体不是合法 JSON") from exc
        if not isinstance(data, dict):
            raise ValueError("请求体必须是 JSON 对象")
        return data

    def _guard(self, write: bool = False) -> bool:
        if not self._host_ok():
            self._error(403, "Host 不被允许（只接受本机回环地址）")
            return False
        if write and not self._origin_ok():
            self._error(403, "Origin 不被允许")
            return False
        return True

    # ---- static ----------------------------------------------------------
    def _serve_static(self, url_path: str) -> None:
        rel = urllib.parse.unquote(url_path).lstrip("/") or "index.html"
        base = paths.WEB_DIR.resolve()
        target = (base / rel).resolve()
        if target != base and base not in target.parents:
            self._error(403, "非法路径")
            return
        if target.is_dir():
            target = target / "index.html"
        if not target.is_file():
            # SPA-friendly fallback for non-API paths without extension
            if "." not in Path(rel).name:
                target = base / "index.html"
            else:
                self._error(404, "Not Found")
                return
        try:
            data = target.read_bytes()
        except OSError:
            self._error(404, "Not Found")
            return
        ctype = _MIME.get(target.suffix.lower()) or mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        self._send(200, data, ctype)

    # ---- GET -------------------------------------------------------------
    def do_GET(self) -> None:  # noqa: N802
        if not self._guard():
            return
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)
        ctx = self._ctx()
        try:
            if path == "/api/health":
                self._json(200, {
                    "ok": True,
                    "name": ctx.config.get("workbench", {}).get("name", "固收工作台"),
                    "version": paths.read_version(),
                    "pid": os.getpid(),
                    "platform": _platform_name(),
                })
                return
            if path == "/api/state":
                self._json(200, ctx.state())
                return
            if path == "/api/scenarios":
                self._json(200, {"scenarios": ctx.scenarios})
                return
            if path == "/api/workflows":
                from . import workflows

                self._json(200, {"ok": True, "workflows": workflows.list_workflows()})
                return
            m = re.match(r"^/api/workflows/([^/]+)$", path)
            if m:
                from . import workflows

                wf_id = urllib.parse.unquote(m.group(1))
                self._json(200, {"ok": True, "workflow": workflows.get_workflow(wf_id), "version": paths.read_version()})
                return
            if path == "/api/providers":
                self._json(200, provider_summary())
                return
            if path == "/api/inbox":
                limit = int((query.get("limit") or ["50"])[0])
                self._json(200, {"items": storage.inbox_list(limit)})
                return
            if path == "/api/db/stats":
                self._json(200, storage.stats())
                return
            if path == "/api/files/recent":
                limit = int((query.get("limit") or ["20"])[0])
                items = _recent_artifacts(limit)
                if not items:
                    items = ctx.manager.recent_files(limit)
                self._json(200, {"items": items})
                return
            if path == "/api/native/tools":
                self._json(200, {"ok": True, "tools": native.list_tools()})
                return
            m = re.match(r"^/api/native/tool/([^/]+)/sample$", path)
            if m:
                tool_id = urllib.parse.unquote(m.group(1))
                self._json(200, native.sample_tool(tool_id))
                return
            m = re.match(r"^/api/native/tool/([^/]+)$", path)
            if m:
                tool_id = urllib.parse.unquote(m.group(1))
                spec = native.get_tool_spec(tool_id)
                payload: dict[str, Any] = {"ok": True, "tool": spec, "version": paths.read_version()}
                if tool_id in ("bidbook", "quoteline"):
                    try:
                        from .native import ocr as ocr_engine
                        payload["ocr"] = ocr_engine.status()
                    except Exception as exc:  # noqa: BLE001
                        payload["ocr"] = {"available": False, "error": str(exc), "engines": [], "configured": "auto"}
                self._json(200, payload)
                return
            if path == "/api/update/status":
                self._json(200, ctx.update_summary())
                return
            if path == "/api/remote/status":
                manager = getattr(self.server, "remote", None)
                status = manager.status() if manager is not None else {"master": False, "running": False, "error": "远程协助未初始化"}
                self._json(200, {"ok": True, "remote": status})
                return
            if path == "/api/settings":
                ocr_info: dict[str, Any] = {"available": False, "error": "", "engines": [], "configured": "auto"}
                try:
                    from .native import ocr as ocr_engine
                    ocr_info = ocr_engine.status()
                except Exception as exc:  # noqa: BLE001
                    ocr_info = {"available": False, "error": str(exc), "engines": [], "configured": "auto"}
                self._json(200, {
                    "settings": ctx.settings(),
                    "update": ctx.update_summary(),
                    "paths": {"home": str(paths.home()), "data": str(paths.data_dir()), "logs": str(paths.logs_dir())},
                    "envs": envs.env_report(ctx.config),
                    "native": {"count": len(native.list_tools()), "ocr": ocr_info},
                    "version": paths.read_version(),
                })
                return
            m = re.match(r"^/api/tools/([^/]+)/logs$", path)
            if m:
                tool_id = urllib.parse.unquote(m.group(1))
                tail = int((query.get("tail") or ["200"])[0])
                self._json(200, ctx.manager.logs(tool_id, tail))
                return
            if path.startswith("/api/"):
                self._error(404, "未知 API")
                return
            self._serve_static(path)
        except KeyError as exc:
            self._error(404, str(exc).strip("'"))
        except ValueError as exc:
            self._error(400, str(exc))
        except Exception as exc:  # pragma: no cover - defensive
            self._error(500, str(exc))

    # ---- POST ------------------------------------------------------------
    def do_POST(self) -> None:  # noqa: N802
        if not self._guard(write=True):
            return
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        ctx = self._ctx()
        try:
            body = self._read_json()
            if path == "/api/providers/query":
                from .providers import query_provider

                provider = str(body.get("provider") or "").strip()
                action = str(body.get("action") or "").strip()
                params = body.get("params") if isinstance(body.get("params"), dict) else {}
                result = query_provider(provider, action, params)
                self._json(200, {"ok": bool(result.ok), "data": _jsonable(result.data), "error": result.error, "meta": _jsonable(result.meta)})
                return
            m = re.match(r"^/api/workflows/([^/]+)/run$", path)
            if m:
                from . import workflows

                wf_id = urllib.parse.unquote(m.group(1))
                result = workflows.run_workflow(wf_id, body)
                self._json(200, result)
                return
            m = re.match(r"^/api/native/tool/([^/]+)/run$", path)
            if m:
                tool_id = urllib.parse.unquote(m.group(1))
                result = native.run_tool(tool_id, body)
                if result.get("ok"):
                    _save_native_outputs(tool_id, result)
                self._json(200, result)
                return
            m = re.match(r"^/api/native/tool/([^/]+)/ocr$", path)
            if m:
                tool_id = urllib.parse.unquote(m.group(1))
                if tool_id != "bidbook":
                    self._error(404, "该工具不支持截图识别")
                    return
                mod = native.get_module("bidbook")
                images = body.get("images") if isinstance(body.get("images"), list) else []
                result = mod.ocr_table(images)
                self._json(200, result)
                return
            if path == "/api/native/import":
                result = native_import.import_from_payload(body)
                self._json(200, result)
                return
            m = re.match(r"^/api/tools/([^/]+)/(start|stop)$", path)
            if m:
                tool_id = urllib.parse.unquote(m.group(1))
                action = m.group(2)
                if action == "start":
                    runtime = ctx.manager.start(tool_id)
                else:
                    runtime = ctx.manager.stop(tool_id)
                self._json(200, {"ok": True, "tool": runtime})
                return
            if path == "/api/tools/stop-all":
                ctx.manager.stop_all()
                self._json(200, {"ok": True})
                return
            if path == "/api/inbox":
                text = body.get("text", "")
                if not isinstance(text, str) or not text.strip():
                    raise ValueError("text 不能为空")
                item = storage.inbox_add(
                    str(body.get("kind", "text") or "text"),
                    str(body.get("title", "") or "未命名内容"),
                    text,
                )
                self._json(201, {"ok": True, "item": item})
                return
            if path == "/api/update/check":
                force = bool(body.get("force", True))
                state = updater.check_update(force=force, config=ctx.config)
                self._json(200, {"ok": True, "update": state})
                return
            if path == "/api/update/apply":
                state = updater.check_update(force=True, config=ctx.config, stage=True)
                if state.get("staged") and not state.get("restarting"):
                    state = updater.apply_staged_and_restart()
                if not state.get("staged") and not state.get("restarting"):
                    self._json(200, {"ok": False, "error": state.get("error") or "当前没有可应用的更新", "update": state})
                    return
                self._json(200, {"ok": True, "update": state})
                return
            if path in ("/api/remote/start", "/api/remote/stop", "/api/remote/heartbeat"):
                manager = getattr(self.server, "remote", None)
                if manager is None:
                    raise RuntimeError("远程协助未初始化")
                if path.endswith("/start"):
                    status = manager.start()
                elif path.endswith("/stop"):
                    status = manager.stop()
                else:
                    status = manager.heartbeat()
                self._json(200, {"ok": not bool(status.get("error")), "error": status.get("error") or None, "remote": status})
                return
            if path == "/api/settings":
                patch = body.get("update") if isinstance(body.get("update"), dict) else {}
                clean: dict[str, Any] = {}
                if "enabled" in patch:
                    clean["enabled"] = bool(patch["enabled"])
                if "repo" in patch:
                    repo = str(patch["repo"]).strip()
                    if repo and not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
                        raise ValueError("repo 必须形如 owner/name")
                    clean["repo"] = repo
                for key in ("checkOnLaunch", "checkOnVisit", "autoStage", "autoApply"):
                    if key in patch:
                        clean[key] = bool(patch[key])
                if "gitcodeRepo" in patch:
                    gc_repo = str(patch["gitcodeRepo"] or "").strip()
                    if gc_repo and not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", gc_repo):
                        raise ValueError("gitcodeRepo 必须形如 owner/name")
                    if len(gc_repo) > 160:
                        raise ValueError("gitcodeRepo 过长")
                    clean["gitcodeRepo"] = gc_repo
                if "mirror" in patch:
                    mirror = str(patch["mirror"] or "").strip()
                    if mirror and not re.match(r"^https?://", mirror, re.I):
                        raise ValueError("更新镜像地址必须以 http:// 或 https:// 开头")
                    if len(mirror) > 500:
                        raise ValueError("更新镜像地址过长")
                    clean["mirror"] = mirror
                if "checkIntervalMinutes" in patch:
                    try:
                        minutes = int(patch["checkIntervalMinutes"])
                    except (TypeError, ValueError) as exc:
                        raise ValueError("checkIntervalMinutes 必须是整数") from exc
                    clean["checkIntervalMinutes"] = max(5, min(24 * 60, minutes))
                save_patch: dict[str, Any] = {"update": clean}
                ocr_patch = body.get("ocr")
                if isinstance(ocr_patch, dict) and "engine" in ocr_patch:
                    engine = str(ocr_patch.get("engine") or "").strip().lower()
                    if engine not in ("auto", "vision", "rapidocr"):
                        raise ValueError("ocr.engine 必须是 auto / vision / rapidocr")
                    save_patch["ocr"] = {"engine": engine}
                settings = _config.save_settings(save_patch, ctx.config)
                ocr_resp: dict[str, Any] = {}
                try:
                    from .native import ocr as ocr_engine
                    ocr_engine.reset_cache()
                    ocr_resp = ocr_engine.status()
                except Exception as exc:  # noqa: BLE001
                    ocr_resp = {"available": False, "error": str(exc), "engines": [], "configured": "auto"}
                self._json(200, {"ok": True, "settings": settings, "update": ctx.update_summary(), "ocr": ocr_resp})
                return
            if path == "/api/shutdown":
                self._json(200, {"ok": True})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
            self._error(404, "未知 API")
        except KeyError as exc:
            self._error(404, str(exc).strip("'"))
        except ValueError as exc:
            self._error(400, str(exc))
        except Exception as exc:
            self._error(500, str(exc))

    def do_DELETE(self) -> None:  # noqa: N802
        if not self._guard(write=True):
            return
        path = urllib.parse.urlsplit(self.path).path
        ctx = self._ctx()
        try:
            m = re.match(r"^/api/inbox/(\d+)$", path)
            if not m:
                self._error(404, "未知 API")
                return
            item_id = int(m.group(1))
            removed = storage.inbox_delete(item_id)
            if not removed:
                self._error(404, "收件箱条目不存在")
                return
            self._json(200, {"ok": True})
        except Exception as exc:
            self._error(500, str(exc))


# --------------------------------------------------------------------------
# entry
# --------------------------------------------------------------------------
def create_server(host: str, port: int, config: dict[str, Any] | None = None) -> WorkbenchHTTPServer:
    ctx = AppContext(config)
    server = WorkbenchHTTPServer((host, port), ctx)
    server.remote = RemoteAssistManager(server.server_address[1])  # type: ignore[attr-defined]
    return server


def start_background_update_check(ctx: AppContext) -> None:
    if os.environ.get("FIW2_NO_UPDATE_CHECK", "").strip():
        return
    upd = ctx.settings().get("update", {})
    if upd.get("enabled", True) and upd.get("checkOnLaunch", True):
        updater.start_background_check()
    if not upd.get("enabled", True):
        return
    interval = max(5, int(upd.get("checkIntervalMinutes", 30))) * 60

    def _poll_loop() -> None:
        # Prefetch updates while the workbench stays open, so a later click is instant.
        while True:
            time.sleep(interval)
            try:
                current = ctx.settings().get("update", {})
                if current.get("enabled", True):
                    updater.check_update(force=True, config=ctx.config)
            except Exception:
                pass

    threading.Thread(target=_poll_loop, name="fiw2-update-poller", daemon=True).start()


def run_server(
    host: str = "127.0.0.1",
    port: int | None = None,
    open_browser: bool = True,
    config: dict[str, Any] | None = None,
) -> int:
    cfg = config if config is not None else _config.load_tools_config()
    desired = int(port if port is not None else cfg.get("workbench", {}).get("port", 8790))
    server: WorkbenchHTTPServer | None = None
    last_error: OSError | None = None
    for offset in range(20):
        try:
            server = create_server(host, desired + offset, cfg)
            break
        except OSError as exc:
            last_error = exc
    if server is None:
        raise RuntimeError(f"无法绑定端口 {desired}–{desired + 19}: {last_error}")
    actual_port = server.server_address[1]
    os.environ["FIW2_PORT"] = str(actual_port)
    url = f"http://127.0.0.1:{actual_port}/"
    print(f"固收工作台 V2 {paths.read_version()} 运行中: {url}", flush=True)
    print(f"数据目录: {paths.home()}", flush=True)
    start_background_update_check(server.ctx)  # type: ignore[attr-defined]
    if open_browser:
        def _open() -> None:
            time.sleep(0.6)
            try:
                webbrowser.open(url)
            except Exception:
                pass
        threading.Thread(target=_open, daemon=True).start()
    try:
        server.serve_forever(poll_interval=0.4)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            manager = getattr(server, "remote", None)
            if manager is not None:
                manager.stop()
        finally:
            try:
                server.ctx.manager.stop_all()  # type: ignore[attr-defined]
            finally:
                server.server_close()
    return 0
