"""Minimal stdio MCP server bridging to a running workbench (newline-delimited JSON-RPC).

Usage (after the workbench is running):
    python -m app.mcp_server                 # from the workbench root
    FIW2_URL=http://127.0.0.1:8790 python -m app.mcp_server

Protocol: MCP stdio transport (JSON-RPC 2.0, one message per line).
Tools exposed: workbench_state, list_tools, start_tool, stop_tool,
               list_scenarios, list_providers, inbox_add, inbox_list, update_check.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from typing import Any

DEFAULT_URL = os.environ.get("FIW2_URL", "http://127.0.0.1:8790").rstrip("/")
PROTOCOL_VERSION = "2025-03-26"
SERVER_NAME = "fiw2-workbench"


def _version() -> str:
    try:
        from .paths import read_version
        return read_version()
    except Exception:
        return "0.0.0"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())


def _http(method: str, path: str, payload: dict[str, Any] | None = None, timeout: float = 30.0) -> Any:
    url = DEFAULT_URL + path
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with _OPENER.open(req, timeout=timeout) as resp:
            raw = resp.read()
        return json.loads(raw.decode("utf-8")) if raw else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        try:
            parsed = json.loads(body)
            msg = parsed.get("error") or body
        except Exception:
            msg = body
        raise RuntimeError(f"HTTP {exc.code}: {msg}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"无法连接工作台 {DEFAULT_URL}：{exc.reason}") from exc


TOOLS: list[dict[str, Any]] = [
    {
        "name": "workbench_state",
        "description": "读取固收工作台状态（版本、工具运行状态、更新状态）。",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "list_tools",
        "description": "列出工作台内的 13 个 V2 原生固收工具（id、名称、说明、分组）。",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "get_tool_spec",
        "description": "读取某个原生工具的输入表单 schema、默认值、示例与说明（供构造 run_tool 的 payload）。",
        "inputSchema": {
            "type": "object",
            "properties": {"id": {"type": "string", "description": "工具 id（见 list_tools）"}},
            "required": ["id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "run_tool",
        "description": "运行某个 V2 原生工具并返回结果（指标/表格/文本/提示）。会写入本地 exports 归档；返回中省略文件的 base64 内容。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {"type": "string", "description": "工具 id，例如 bondcalc / settlementtext / listing"},
                "payload": {"type": "object", "description": "符合 get_tool_spec 表单结构的参数对象"},
            },
            "required": ["id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "start_tool",
        "description": "启动指定工具并返回访问地址（工具 id 见 list_tools）。",
        "inputSchema": {
            "type": "object",
            "properties": {"id": {"type": "string", "description": "工具 id，例如 bondtable / bidbook / bondcalc"}},
            "required": ["id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "stop_tool",
        "description": "停止指定工具。",
        "inputSchema": {
            "type": "object",
            "properties": {"id": {"type": "string"}},
            "required": ["id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_scenarios",
        "description": "列出内置场景工作流（一级投标、二级报价结算、日终持仓等）。",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "list_providers",
        "description": "列出数据源/终端 API 能力与当前状态（Wind、iFinD、Choice、手工等）。",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "inbox_add",
        "description": "把一段文本（询价行、聊天记录、公告片段等）存入本地收件箱。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "要保存的文本内容"},
                "title": {"type": "string", "description": "可选标题"},
                "kind": {"type": "string", "description": "可选类型，如 quote / chat / notice"},
            },
            "required": ["text"],
            "additionalProperties": False,
        },
    },
    {
        "name": "inbox_list",
        "description": "读取本地收件箱最近条目。",
        "inputSchema": {
            "type": "object",
            "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 200}},
            "additionalProperties": False,
        },
    },
    {
        "name": "update_check",
        "description": "立即检查工作台更新（GitHub Releases）。",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "provider_query",
        "description": "调用只读数据源适配器（tushare/ifind_http/wind_sdk/choice_api/akshare）。需本机已配置对应凭据或 SDK；动作见 /api/providers。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "provider": {"type": "string", "description": "数据源 id：tushare / ifind_http / wind_sdk / choice_api / akshare"},
                "action": {"type": "string", "description": "操作名：bond_info / snapshot / history / yield_curve / raw"},
                "params": {"type": "object", "description": "操作参数，如 {code} / {codes} / {start,end} / {function, body}"},
            },
            "required": ["provider", "action"],
            "additionalProperties": False,
        },
    },
]


def _tool_call(name: str, args: dict[str, Any]) -> str:
    if name == "workbench_state":
        return json.dumps(_http("GET", "/api/state"), ensure_ascii=False, indent=2)
    if name == "list_tools":
        data = _http("GET", "/api/native/tools")
        tools = data.get("tools", []) if isinstance(data, dict) else []
        slim = [{k: t.get(k) for k in ("id", "name", "en", "desc", "group", "priority")} for t in tools]
        return json.dumps(slim, ensure_ascii=False, indent=2)
    if name == "get_tool_spec":
        tid = str(args.get("id", "")).strip()
        if not tid:
            raise ValueError("缺少 id")
        data = _http("GET", f"/api/native/tool/{tid}")
        tool = data.get("tool", data) if isinstance(data, dict) else data
        if isinstance(tool, dict) and "sample" in tool:
            tool = {k: v for k, v in tool.items() if k != "sample"}
        return json.dumps(tool, ensure_ascii=False, indent=2)
    if name == "run_tool":
        tid = str(args.get("id", "")).strip()
        if not tid:
            raise ValueError("缺少 id")
        payload = args.get("payload")
        if not isinstance(payload, dict):
            payload = {}
        data = _http("POST", f"/api/native/tool/{tid}/run", payload)
        if isinstance(data, dict) and isinstance(data.get("outputs"), list):
            stripped = []
            for out in data["outputs"]:
                if isinstance(out, dict):
                    stripped.append({k: v for k, v in out.items() if k != "base64"})
            data["outputs"] = stripped
        return json.dumps(data, ensure_ascii=False, indent=2)
    if name == "start_tool":
        tid = str(args.get("id", "")).strip()
        if not tid:
            raise ValueError("缺少 id")
        return json.dumps(_http("POST", f"/api/tools/{tid}/start", {}), ensure_ascii=False, indent=2)
    if name == "stop_tool":
        tid = str(args.get("id", "")).strip()
        if not tid:
            raise ValueError("缺少 id")
        return json.dumps(_http("POST", f"/api/tools/{tid}/stop", {}), ensure_ascii=False, indent=2)
    if name == "list_scenarios":
        return json.dumps(_http("GET", "/api/scenarios"), ensure_ascii=False, indent=2)
    if name == "list_providers":
        return json.dumps(_http("GET", "/api/providers"), ensure_ascii=False, indent=2)
    if name == "inbox_add":
        text = str(args.get("text", ""))
        if not text.strip():
            raise ValueError("text 不能为空")
        body = {"text": text, "title": str(args.get("title", "") or ""), "kind": str(args.get("kind", "text") or "text")}
        return json.dumps(_http("POST", "/api/inbox", body), ensure_ascii=False, indent=2)
    if name == "inbox_list":
        limit = int(args.get("limit", 20) or 20)
        return json.dumps(_http("GET", f"/api/inbox?limit={limit}"), ensure_ascii=False, indent=2)
    if name == "update_check":
        return json.dumps(_http("POST", "/api/update/check", {"force": True}), ensure_ascii=False, indent=2)
    if name == "provider_query":
        body = {
            "provider": str(args.get("provider", "") or ""),
            "action": str(args.get("action", "") or ""),
            "params": args.get("params") if isinstance(args.get("params"), dict) else {},
        }
        return json.dumps(_http("POST", "/api/providers/query", body, timeout=90.0), ensure_ascii=False, indent=2)
    raise ValueError(f"未知工具: {name}")


def handle_message(msg: dict[str, Any]) -> dict[str, Any] | None:
    """Handle one JSON-RPC message. Returns a response or None for notifications."""
    method = msg.get("method")
    msg_id = msg.get("id")
    if method is None:
        return None
    if msg_id is None and str(method).startswith("notifications/"):
        return None

    if method == "initialize":
        result = {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": _version()},
        }
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = msg.get("params") or {}
        name = str(params.get("name", ""))
        args = params.get("arguments") or {}
        if not isinstance(args, dict):
            args = {}
        try:
            text = _tool_call(name, args)
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {"content": [{"type": "text", "text": text}], "isError": False},
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {"content": [{"type": "text", "text": str(exc)}], "isError": True},
            }
    if msg_id is None:
        return None
    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def _send(obj: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main() -> int:
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            _send({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
            continue
        if not isinstance(msg, dict):
            continue
        try:
            resp = handle_message(msg)
        except Exception as exc:  # never die on one bad message
            msg_id = msg.get("id") if isinstance(msg, dict) else None
            resp = {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32603, "message": str(exc)}}
        if resp is not None:
            _send(resp)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
