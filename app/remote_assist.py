"""Built-in remote assistance (LAN/Tailscale friendly, no cloud relay).

Roles:
  * client (default, shipped in GitHub release): the assisted computer. Its user opens
    「远程协助」, starts a session and shares the address + one-time code. A local reverse
    proxy (default port 8792) exposes the workbench UI on the LAN/Tailscale network only
    while the session is alive and the page is heartbeating.
  * master (the assistant's computer; enabled locally with ``~/.fiw2/remote.json``
    ``{"master": true}`` or ``FIW2_REMOTE_MASTER=1``): enters the client address + code
    and opens the remote workbench in a browser tab. The master never listens for remote
    control, so a client can never connect back into the master's workbench.

Only a pairing code grants access; the code is random per session, redirects to a cookie,
expires after 30 minutes, and is invalid after 45 seconds without the client page's
heartbeat. Intended for trusted LAN/Tailscale/VPN links, not for exposing to the Internet.
"""

from __future__ import annotations

import hmac
import http.client
import json
import os
import secrets
import socket
import threading
import time
import urllib.parse
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from . import paths

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
DEFAULT_PORT = 8792
SESSION_TTL = 30 * 60
HEARTBEAT_TTL = 45
COOKIE_NAME = "fiw2_remote_code"
_HOP_BY_HOP = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "te", "trailers", "transfer-encoding", "upgrade", "content-length",
}


def master_enabled() -> bool:
    env = os.environ.get("FIW2_REMOTE_MASTER", "").strip().lower()
    if env in ("1", "true", "yes", "on"):
        return True
    if env in ("0", "false", "no", "off"):
        return False
    try:
        data = json.loads((paths.home() / "remote.json").read_text(encoding="utf-8"))
        return bool(isinstance(data, dict) and data.get("master"))
    except (OSError, json.JSONDecodeError):
        return False


def _normalize_code(value: str) -> str:
    return str(value or "").replace("-", "").replace(" ", "").strip().upper()


def _local_ips() -> list[str]:
    ips: list[str] = []
    try:
        host = socket.gethostname()
        for info in socket.getaddrinfo(host, None, socket.AF_INET):
            ip = str(info[4][0])
            if ip not in ips:
                ips.append(ip)
    except OSError:
        pass
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(("10.255.255.255", 1))
            ip = sock.getsockname()[0]
            if ip not in ips:
                ips.append(ip)
        finally:
            sock.close()
    except OSError:
        pass
    out = []
    for ip in ips:
        if ip.startswith("127.") or ip.startswith("169.254.") or ip == "0.0.0.0":
            continue
        out.append(ip)
    return out


class RemoteAssistManager:
    def __init__(self, workbench_port: int):
        self.workbench_port = int(workbench_port)
        try:
            self.default_port = int(os.environ.get("FIW2_REMOTE_PORT", str(DEFAULT_PORT)))
        except ValueError:
            self.default_port = DEFAULT_PORT
        self._lock = threading.RLock()
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._code = ""
        self._port = self.default_port
        self._started_at = 0.0
        self._expires_at = 0.0
        self._last_heartbeat = 0.0
        self._error = ""

    # ---- session lifecycle ------------------------------------------------
    def _stop_locked(self) -> None:
        srv = self._server
        self._server = None
        self._thread = None
        self._code = ""
        self._started_at = 0.0
        self._expires_at = 0.0
        self._last_heartbeat = 0.0
        if srv is not None:
            try:
                srv.shutdown()
            except Exception:  # noqa: BLE001
                pass
            try:
                srv.server_close()
            except Exception:  # noqa: BLE001
                pass

    def stop(self) -> dict[str, Any]:
        with self._lock:
            self._stop_locked()
            self._error = ""
            return self.status()

    def _new_code(self) -> str:
        raw = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
        return raw[:4] + "-" + raw[4:]

    def _is_alive_locked(self, now: float | None = None) -> bool:
        if self._server is None or not self._code:
            return False
        now = time.time() if now is None else now
        if now > self._expires_at:
            return False
        if self._last_heartbeat and now - self._last_heartbeat > HEARTBEAT_TTL:
            return False
        return True

    def start(self, port: int | None = None) -> dict[str, Any]:
        with self._lock:
            self._stop_locked()
            self._error = ""
            use_port = self.default_port if port is None else int(port)
            try:
                server = _RemoteHTTPServer(("0.0.0.0", use_port), _RemoteProxyHandler)
                server.manager = self
                server.remote_port = server.server_address[1]
                self._port = int(server.server_address[1])
                self._code = self._new_code()
                now = time.time()
                self._started_at = now
                self._last_heartbeat = now
                self._expires_at = now + SESSION_TTL
                self._server = server
                self._thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.25}, name="fiw2-remote-assist", daemon=True)
                self._thread.start()
            except OSError as exc:
                self._error = f"无法监听端口 {use_port}: {exc}"
                self._code = ""
            return self.status()

    def heartbeat(self) -> dict[str, Any]:
        with self._lock:
            if self._server is not None and self._code:
                now = time.time()
                if now <= self._expires_at:
                    self._last_heartbeat = now
                else:
                    self._stop_locked()
            return self.status()

    def _ensure_alive(self) -> bool:
        with self._lock:
            return self._is_alive_locked()

    def status(self) -> dict[str, Any]:
        with self._lock:
            if self._server is not None and not self._is_alive_locked():
                try:
                    self._stop_locked()
                    self._error = "协助会话已过期或客户端页面已关闭"
                except Exception:  # noqa: BLE001
                    pass
            running = self._server is not None and bool(self._code)
            urls = [f"http://{ip}:{self._port}/" for ip in _local_ips()] if running else []
            return {
                "master": master_enabled(),
                "running": running,
                "code": self._code if running else "",
                "port": self._port,
                "urls": urls,
                "expiresAt": self._expires_at if running else 0,
                "startedAt": self._started_at if running else 0,
                "lastHeartbeat": self._last_heartbeat if running else 0,
                "ttlSeconds": SESSION_TTL,
                "heartbeatTtlSeconds": HEARTBEAT_TTL,
                "error": self._error,
            }


class _RemoteHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    manager: RemoteAssistManager
    remote_port: int


def _auth_page(message: str = "", status_text: str = "输入协助码以连接被协助的电脑") -> bytes:
    html = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>固收工作台 · 远程协助</title>
<style>
body{{margin:0;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC',sans-serif;background:#f4f6fb;color:#1d2129;display:grid;place-items:center;min-height:100vh}}
.card{{width:min(440px,92vw);background:#fff;border-radius:16px;padding:28px;box-shadow:0 18px 50px rgba(31,45,77,.16)}}
h1{{margin:0 0 8px;font-size:20px}}p{{color:#4e5969;font-size:13px;line-height:1.6}}
input{{box-sizing:border-box;width:100%;padding:12px 14px;border:1px solid #d6dce8;border-radius:10px;font-size:18px;letter-spacing:2px;text-transform:uppercase;margin:10px 0}}
button{{width:100%;padding:11px;border:0;border-radius:10px;background:#3370ff;color:#fff;font-size:15px;cursor:pointer}}
.err{{color:#d93025;font-size:13px;margin-top:10px}}
</style></head><body><div class="card">
<h1>固收工作台 · 远程协助</h1>
<p>{message or status_text}</p>
<form method="GET" action="/"><input name="code" autocomplete="off" autofocus placeholder="例如 ABCD-EFGH"><button type="submit">连接被协助电脑</button></form>
<p>仅支持可信局域网 / Tailscale / VPN。协助码由被协助端工作台页面生成，页面关闭后会自动失效。</p>
</div></body></html>"""
    return html.encode("utf-8")


class _RemoteProxyHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "FIW2Remote/1.0"

    def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003
        return

    def _cookie_code(self) -> str:
        raw = self.headers.get("Cookie", "")
        if not raw:
            return ""
        try:
            jar = SimpleCookie()
            jar.load(raw)
            morsel = jar.get(COOKIE_NAME)
            return _normalize_code(morsel.value) if morsel else ""
        except Exception:  # noqa: BLE001
            return ""

    def _send_bytes(self, status: int, body: bytes, ctype: str, extra: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if extra:
            for key, value in extra.items():
                self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _authorized(self, query_code: str, cookie_code: str) -> bool:
        mgr: RemoteAssistManager = self.server.manager  # type: ignore[attr-defined]
        with mgr._lock:  # noqa: SLF001
            if not mgr._is_alive_locked():  # noqa: SLF001
                return False
            code = _normalize_code(mgr._code)  # noqa: SLF001
        provided = _normalize_code(query_code or cookie_code)
        return bool(provided and code and hmac.compare_digest(provided, code))

    def _handle(self) -> None:
        mgr: RemoteAssistManager = self.server.manager  # type: ignore[attr-defined]
        parsed = urllib.parse.urlsplit(self.path)
        qs = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
        query_code = (qs.get("code") or [""])[0]
        cookie_code = self._cookie_code()
        if not mgr._ensure_alive():
            self._send_bytes(410, _auth_page("协助会话已结束或已过期，请让被协助端重新开启「接受协助」。"), "text/html; charset=utf-8")
            return
        if not self._authorized(query_code, cookie_code):
            if query_code:
                self._send_bytes(403, _auth_page("协助码不正确，或会话刚已过期。"), "text/html; charset=utf-8")
            else:
                self._send_bytes(200, _auth_page(), "text/html; charset=utf-8")
            return
        # Put the code into an HttpOnly cookie and strip it from the URL.
        if query_code and not cookie_code:
            clean_qs = [(k, v) for k, vals in qs.items() if k != "code" for v in vals]
            target = parsed.path or "/"
            if clean_qs:
                target += "?" + urllib.parse.urlencode(clean_qs)
            code = _normalize_code(query_code)
            display = code[:4] + "-" + code[4:] if len(code) == 8 else code
            cookie = f"{COOKIE_NAME}={display}; Path=/; HttpOnly; SameSite=Lax"
            self._send_bytes(302, b"", "text/plain; charset=utf-8", {"Location": target, "Set-Cookie": cookie})
            return
        self._proxy(parsed.path or "/", parsed.query)

    def _proxy(self, path: str, query: str) -> None:
        mgr: RemoteAssistManager = self.server.manager  # type: ignore[attr-defined]
        # Only the local client page may extend/end the session; a remote tab must not keep it alive.
        if path in ("/api/remote/start", "/api/remote/stop", "/api/remote/heartbeat"):
            self._send_bytes(403, "远程协助会话控制只能由被协助端本机页面操作。".encode("utf-8"), "text/plain; charset=utf-8")
            return
        target = path + ("?" + query if query else "")
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        body = self.rfile.read(length) if length > 0 else None
        lp = f"http://127.0.0.1:{mgr.workbench_port}"
        headers: dict[str, str] = {}
        for key, value in self.headers.items():
            lk = key.lower()
            if lk in _HOP_BY_HOP or lk in ("host", "origin", "referer", "cookie", "accept-encoding"):
                continue
            headers[key] = value
        headers["Host"] = f"127.0.0.1:{mgr.workbench_port}"
        # Forward only the workbench cookies (not our pairing-code cookie).
        raw_cookie = self.headers.get("Cookie", "")
        if raw_cookie:
            keep = []
            try:
                jar = SimpleCookie()
                jar.load(raw_cookie)
                for name, morsel in jar.items():
                    if name != COOKIE_NAME:
                        keep.append(f"{name}={morsel.value}")
            except Exception:  # noqa: BLE001
                keep = []
            if keep:
                headers["Cookie"] = "; ".join(keep)
        origin = self.headers.get("Origin")
        if origin:
            headers["Origin"] = lp
        referer = self.headers.get("Referer")
        if referer:
            try:
                rp = urllib.parse.urlsplit(referer)
                headers["Referer"] = lp + (rp.path or "/") + ("?" + rp.query if rp.query else "")
            except ValueError:
                pass
        headers["Accept-Encoding"] = "identity"
        conn = http.client.HTTPConnection("127.0.0.1", mgr.workbench_port, timeout=60)
        try:
            conn.request(self.command, target, body=body, headers=headers)
            resp = conn.getresponse()
            data = resp.read()
            self.send_response(resp.status, resp.reason)
            for key, value in resp.getheaders():
                if key.lower() in _HOP_BY_HOP or key.lower() in ("content-encoding", "transfer-encoding"):
                    continue
                if key.lower() == "content-length":
                    continue
                self.send_header(key, value)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            if self.command != "HEAD":
                try:
                    self.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError):
                    pass
        except Exception as exc:  # noqa: BLE001
            body_err = f"无法连接被协助端工作台服务：{exc}".encode("utf-8")
            self._send_bytes(502, body_err, "text/plain; charset=utf-8")
        finally:
            try:
                conn.close()
            except Exception:  # noqa: BLE001
                pass

    def do_GET(self) -> None:  # noqa: N802
        self._handle()

    def do_HEAD(self) -> None:  # noqa: N802
        self._handle()

    def do_POST(self) -> None:  # noqa: N802
        self._handle()

    def do_PUT(self) -> None:  # noqa: N802
        self._handle()

    def do_PATCH(self) -> None:  # noqa: N802
        self._handle()

    def do_DELETE(self) -> None:  # noqa: N802
        self._handle()

    def do_OPTIONS(self) -> None:  # noqa: N802
        self._handle()
