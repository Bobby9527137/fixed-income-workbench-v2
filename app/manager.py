"""Tool process manager for 固收工作台 V2.

Keeps the existing 13 tool kernels untouched: every tool is started as an
independent subprocess on 127.0.0.1, with its own port, log file and health
probe. The workbench only owns process lifecycle and metadata.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import signal
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import envs, paths, storage
from .config import tool_root

_START_TIMEOUT = 60.0
_PORT_TRIES = 20


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        return None


_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())


def _port_free(port: int) -> bool:
    # A connect probe catches listening sockets; on Windows bind alone with SO_REUSEADDR
    # can succeed even when another process owns the port, so never set SO_REUSEADDR here.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.15)
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            return False
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def _http_ok(port: int, path: str, timeout: float = 1.2) -> bool:
    url = f"http://127.0.0.1:{port}{path}"
    try:
        with _OPENER.open(url, timeout=timeout) as resp:
            return 200 <= int(resp.status) < 400
    except urllib.error.HTTPError as exc:
        return 200 <= int(exc.code) < 400
    except Exception:
        return False


def _now() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


@dataclass
class _Run:
    proc: subprocess.Popen[bytes] | None = None
    port: int = 0
    status: str = "stopped"  # stopped | starting | running | failed
    error: str | None = None
    started_at: str | None = None
    healthy_at: float = 0.0
    healthy: bool = False
    log_path: str = ""


class ToolManager:
    def __init__(self, config: dict[str, Any]):
        self.config = config
        self._tools: dict[str, dict[str, Any]] = {str(t["id"]): t for t in config["tools"]}
        self._runs: dict[str, _Run] = {}
        self._lock = threading.RLock()

    # ---- queries ---------------------------------------------------------
    def tools(self) -> list[dict[str, Any]]:
        return list(self.config["tools"])

    def tool(self, tool_id: str) -> dict[str, Any]:
        if tool_id not in self._tools:
            raise KeyError(f"未知工具: {tool_id}")
        return self._tools[tool_id]

    def _health_cached(self, run: _Run, tool: dict[str, Any], ttl: float = 2.0) -> bool:
        now = time.monotonic()
        if now - run.healthy_at < ttl:
            return run.healthy
        run.healthy = _http_ok(run.port, str(tool["healthPath"]))
        run.healthy_at = now
        return run.healthy

    def runtime(self, tool_id: str) -> dict[str, Any]:
        tool = self.tool(tool_id)
        with self._lock:
            run = self._runs.get(tool_id)
        if run is None:
            return {
                "id": tool_id,
                "status": "stopped",
                "port": tool["port"],
                "url": None,
                "healthy": False,
                "error": None,
                "startedAt": None,
                "logPath": None,
            }
        if run.proc is not None and run.proc.poll() is not None:
            code = run.proc.returncode
            if run.status in ("starting", "running"):
                run.status = "failed"
                run.error = f"进程已退出（退出码 {code}）"
            run.healthy = False
        healthy = run.status == "running" and self._health_cached(run, tool)
        return {
            "id": tool_id,
            "status": run.status,
            "port": run.port or tool["port"],
            "url": f"http://127.0.0.1:{run.port or tool['port']}/" if run.status == "running" else None,
            "healthy": bool(healthy),
            "error": run.error,
            "startedAt": run.started_at,
            "logPath": run.log_path or None,
        }

    def state(self) -> list[dict[str, Any]]:
        result = []
        for tool in self.config["tools"]:
            item = {
                "id": tool["id"],
                "name": tool["name"],
                "en": tool.get("en", ""),
                "desc": tool.get("desc", ""),
                "group": tool.get("group", "其他工具"),
                "priority": tool.get("priority", "medium"),
                "env": tool.get("environment", ""),
            }
            item.update(self.runtime(str(tool["id"])))
            result.append(item)
        return result

    # ---- lifecycle -------------------------------------------------------
    def _pick_port(self, preferred: int) -> int:
        with self._lock:
            used = {r.port for r in self._runs.values() if r.proc is not None and r.proc.poll() is None}
        for offset in range(_PORT_TRIES):
            port = preferred + offset
            if port in used:
                continue
            if _port_free(port):
                return port
        raise RuntimeError(f"端口 {preferred}–{preferred + _PORT_TRIES - 1} 都被占用")

    def _log(self, tool_id: str, text: str) -> None:
        paths.ensure_dirs()
        p = paths.logs_dir() / f"{tool_id}.log"
        with p.open("a", encoding="utf-8") as fh:
            fh.write(f"[{_now()}] {text}\n")

    def _command(self, tool: dict[str, Any], python_exe: Path, port: int, root: Path) -> list[str]:
        entry = str(tool["entry"])
        if tool["kind"] == "streamlit":
            return [
                str(python_exe), "-m", "streamlit", "run", entry,
                "--server.address", "127.0.0.1",
                "--server.port", str(port),
                "--server.headless", "true",
                "--browser.gatherUsageStats", "false",
                "--server.fileWatcherType", "none",
            ]
        args = [str(a).replace("{port}", str(port)) for a in (tool.get("args") or [])]
        return [str(python_exe), entry, *args]

    def _write_pids(self) -> None:
        try:
            with self._lock:
                data = {
                    tid: {"pid": r.proc.pid, "port": r.port, "status": r.status}
                    for tid, r in self._runs.items()
                    if r.proc is not None and r.proc.poll() is None
                }
            paths.ensure_dirs()
            paths.pids_file().write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass

    def start(self, tool_id: str) -> dict[str, Any]:
        tool = self.tool(tool_id)
        with self._lock:
            existing = self._runs.get(tool_id)
            if existing is not None and existing.proc is not None and existing.proc.poll() is None:
                return self.runtime(tool_id)

        root = tool_root(tool)
        if not root.is_dir():
            raise RuntimeError(f"工具目录不存在: {root}")
        entry = root / str(tool["entry"])
        if not entry.is_file():
            raise RuntimeError(f"工具入口不存在: {entry}")
        python_exe = envs.resolve_python(self.config, tool)
        if python_exe is None:
            env_name = tool["environment"]
            raise RuntimeError(
                f"找不到 Python 环境 [{env_name}]；请先在设置里配置 {env_name} 环境"
                f"（可设置环境变量 FIW2_PY_{str(env_name).upper()} 指向解释器）"
            )

        port = self._pick_port(int(tool["port"]))
        cmd = self._command(tool, python_exe, port, root)
        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUNBUFFERED"] = "1"
        env["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] = "false"
        env["STREAMLIT_SERVER_HEADLESS"] = "true"
        for key, value in (self.config.get("envs", {}).get(tool["environment"], {}).get("env", {}) or {}).items():
            env[str(key)] = str(value)

        paths.ensure_dirs()
        log_path = paths.logs_dir() / f"{tool_id}.log"
        self._log(tool_id, "启动命令: " + " ".join(cmd))
        fh = log_path.open("ab")
        kwargs: dict[str, Any] = {}
        if os.name == "nt":
            kwargs["creationflags"] = (
                getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                | getattr(subprocess, "CREATE_NO_WINDOW", 0)
            )
        else:
            kwargs["start_new_session"] = True
        try:
            proc = subprocess.Popen(  # noqa: S603 - fixed local tool entries from tools.json
                cmd,
                cwd=str(root),
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=fh,
                stderr=subprocess.STDOUT,
                **kwargs,
            )
        except OSError as exc:
            fh.close()
            raise RuntimeError(f"启动 {tool['name']} 失败: {exc}") from exc
        finally:
            try:
                fh.close()
            except OSError:
                pass

        run = _Run(proc=proc, port=port, status="starting", started_at=_now(), log_path=str(log_path))
        with self._lock:
            self._runs[tool_id] = run
        self._write_pids()
        storage.audit("tool.start", {"id": tool_id, "port": port, "pid": proc.pid})
        threading.Thread(target=self._wait_ready, args=(tool_id, proc, port), daemon=True).start()
        return self.runtime(tool_id)

    def _wait_ready(self, tool_id: str, proc: subprocess.Popen[bytes], port: int) -> None:
        tool = self._tools[tool_id]
        deadline = time.monotonic() + _START_TIMEOUT
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                with self._lock:
                    run = self._runs.get(tool_id)
                    if run is not None and run.proc is proc:
                        run.status = "failed"
                        run.error = f"进程已退出（退出码 {proc.returncode}）"
                return
            if _http_ok(port, str(tool["healthPath"])):
                with self._lock:
                    run = self._runs.get(tool_id)
                    if run is not None and run.proc is proc and run.status == "starting":
                        run.status = "running"
                        run.healthy = True
                        run.healthy_at = time.monotonic()
                return
            time.sleep(0.35)
        with self._lock:
            run = self._runs.get(tool_id)
            if run is not None and run.proc is proc and run.status == "starting":
                run.status = "failed"
                run.error = f"启动超时（{int(_START_TIMEOUT)} 秒内未就绪），请查看日志"

    def stop(self, tool_id: str, timeout: float = 6.0) -> dict[str, Any]:
        self.tool(tool_id)
        with self._lock:
            run = self._runs.get(tool_id)
        if run is None or run.proc is None or run.proc.poll() is not None:
            if run is not None:
                run.status = "stopped"
                run.error = None
                run.healthy = False
            return self.runtime(tool_id)

        proc = run.proc
        try:
            if os.name == "nt":
                subprocess.run(  # noqa: S603 - taskkill with fixed args
                    ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                    capture_output=True, timeout=timeout, check=False,
                )
            else:
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
                except ProcessLookupError:
                    pass
        except Exception:
            pass
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                if os.name == "nt":
                    proc.kill()
                else:
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except Exception:
                pass
            try:
                proc.wait(timeout=2)
            except Exception:
                pass
        with self._lock:
            run.status = "stopped"
            run.error = None
            run.healthy = False
            run.port = 0
        self._write_pids()
        self._log(tool_id, "已停止")
        storage.audit("tool.stop", {"id": tool_id})
        return self.runtime(tool_id)

    def stop_all(self) -> None:
        with self._lock:
            ids = [tid for tid, r in self._runs.items() if r.proc is not None and r.proc.poll() is None]
        for tid in ids:
            try:
                self.stop(tid)
            except Exception:
                pass

    # ---- logs & files ----------------------------------------------------
    def logs(self, tool_id: str, tail: int = 200) -> dict[str, Any]:
        self.tool(tool_id)
        p = paths.logs_dir() / f"{tool_id}.log"
        if not p.exists():
            return {"id": tool_id, "path": str(p), "lines": []}
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        lines = text.splitlines()[-max(1, min(int(tail), 2000)):]
        return {"id": tool_id, "path": str(p), "lines": lines}

    def recent_files(self, limit: int = 20) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 100))
        found: list[dict[str, Any]] = []
        for tool in self.config["tools"]:
            root = tool_root(tool)
            for rel in tool.get("outputs") or []:
                directory = (root / str(rel)).resolve()
                if not directory.is_dir():
                    continue
                try:
                    files = [p for p in directory.rglob("*") if p.is_file() and not p.name.startswith("~$")]
                except OSError:
                    continue
                for p in files:
                    try:
                        st = p.stat()
                    except OSError:
                        continue
                    found.append({
                        "tool": tool["id"],
                        "toolName": tool["name"],
                        "name": p.name,
                        "path": str(p),
                        "size": st.st_size,
                        "mtime": _dt.datetime.fromtimestamp(st.st_mtime).astimezone().isoformat(timespec="seconds"),
                        "_ts": st.st_mtime,
                    })
        found.sort(key=lambda x: x["_ts"], reverse=True)
        for item in found:
            item.pop("_ts", None)
        return found[:limit]
