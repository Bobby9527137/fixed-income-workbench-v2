"""Capability registry for financial data sources.

Only local detection is performed (environment variables and module presence);
no network call is made here. Status values:
  ready | needs_auth | not_installed | needs_config | unavailable_platform | planned
"""

from __future__ import annotations

import importlib.util
import os
import sys
from typing import Any

IS_MAC = sys.platform == "darwin"
IS_WIN = sys.platform.startswith("win")
IS_LINUX = sys.platform.startswith("linux")
PLATFORM_LIST = ["macos", "windows", "linux"]


def _has_env(*names: str) -> bool:
    return any(bool(os.environ.get(n, "").strip()) for n in names)


def _module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def list_providers() -> list[dict[str, Any]]:
    providers: list[dict[str, Any]] = []

    providers.append({
        "id": "manual",
        "name": "本地手工 / Excel",
        "kind": "local",
        "status": "ready",
        "summary": "粘贴文本、导入 Excel、截图 OCR 与本地计算；完全离线，零账号。",
        "capabilities": [
            "文本/表格/截图本地处理（13 个工具内核）",
            "剪贴板/文件收件箱（本地 SQLite）",
            "Excel 导入导出",
        ],
        "setup": ["无需配置，开箱即用"],
        "platforms": PLATFORM_LIST,
        "docs": "",
    })

    providers.append({
        "id": "ifind_http",
        "name": "同花顺 iFinD HTTP API",
        "kind": "http",
        "status": "needs_auth" if not _has_env("ifind_api_refresh_token", "IFIND_API_REFRESH_TOKEN", "IFIND_REFRESH_TOKEN") else "ready",
        "summary": "iFinD 官方 HTTP 数据接口（refresh token）；跨平台，适合 macOS 优先路线。",
        "capabilities": [
            "基础数据 / 财务数据（THS_BD）",
            "日期序列（THS_DS）、历史行情（THS_HQ/HF）",
            "实时行情（THS_RQ）、日内快照（THS_SS）",
            "宏观 EDB、公告分类、交易日历",
            "组合管理（PMS）等官方 Skill 路径",
        ],
        "setup": [
            "向同花顺申请 iFinD HTTP API refresh token",
            "设置环境变量 ifind_api_refresh_token（或 IFIND_REFRESH_TOKEN）",
            "按官方文档确认套餐权限与配额",
        ],
        "platforms": PLATFORM_LIST,
        "docs": "https://quantapi.51ifind.com/",
        "mcp": "可用社区适配器 ifind-http-mcp（stdio）包装官方 HTTP API",
    })

    providers.append({
        "id": "ifind_local",
        "name": "同花顺 iFinD 本地 SDK（iFinDPy）",
        "kind": "local_sdk",
        "status": ("not_installed" if (IS_WIN and not _module("iFinDPy")) else
                   ("needs_auth" if _module("iFinDPy") else "unavailable_platform")),
        "summary": "随 iFinD 桌面客户端安装的 Python 接口（THS_iFinDLogin / THS_BD / THS_HQ ...）。",
        "capabilities": [
            "基础数据、行情、日期序列、宏观数据（需账号登录）",
            "与桌面终端同权限；适合 Windows 办公机",
        ],
        "setup": [
            "Windows 安装 iFinD 桌面端并开通量化接口权限",
            "在终端 Python 环境安装 iFinDPy 并用账号登录",
        ],
        "platforms": ["windows"],
        "docs": "https://www.51ifind.com/",
    })

    providers.append({
        "id": "wind_sdk",
        "name": "万得 Wind 本地接口（WindPy / Wind Excel 插件）",
        "kind": "local_sdk",
        "status": ("not_installed" if (IS_WIN and not _module("WindPy")) else
                   ("needs_auth" if _module("WindPy") else "unavailable_platform")),
        "summary": "Wind 金融终端本地 SDK（COM-based WindPy），覆盖股票/债券/基金/宏观/资讯。",
        "capabilities": [
            "WSD/WSQ/WSS/WSET 行情与截面数据",
            "EDB 宏观数据库、债券估值与收益率曲线",
            "发行与承销、公告资讯、组合数据",
        ],
        "setup": [
            "必须安装 Wind 金融终端并具备 API 权限（通常需单独授权）",
            "WindPy 当前为 Windows 本地 COM 接口；macOS 端只能走 Wind 其它产品/导出",
            "账号与终端由公司统一授权，个人工具不保存凭据",
        ],
        "platforms": ["windows"],
        "docs": "https://www.wind.com.cn/",
        "mcp": "社区有 Wind MCP（如 QmQsun/Wind-MCP，Windows + WindPy，23 tools）可参考",
    })

    providers.append({
        "id": "choice_api",
        "name": "东方财富 Choice 量化接口（EMQuantAPI）",
        "kind": "local_sdk",
        "status": "not_installed" if not _module("EmQuantAPI") else "needs_auth",
        "summary": "Choice 终端配套的量化数据接口；支持 Windows/Linux/macOS（需终端授权与激活）。",
        "capabilities": [
            "快照 / 序列 / 专题统计 / 宏观数据（css/csd/cec 等）",
            "债券、股票、基金与公告数据（视套餐权限）",
        ],
        "setup": [
            "申请 Choice 量化接口账号并在终端激活",
            "安装 EmQuantAPI 并绑定手机号",
        ],
        "platforms": PLATFORM_LIST,
        "docs": "https://quantapi.eastmoney.com/",
    })

    providers.append({
        "id": "tushare",
        "name": "Tushare Pro（网络 API）",
        "kind": "http",
        "status": "needs_auth" if not _has_env("TUSHARE_TOKEN") else "ready",
        "summary": "社区金融数据 API；无终端账号时的公开数据/研究补充（部分接口需积分）。",
        "capabilities": [
            "债券基础信息、发行与兑付（部分接口）",
            "日线行情、宏观数据、公告（视积分权限）",
        ],
        "setup": ["注册 Tushare Pro 并配置环境变量 TUSHARE_TOKEN", "注意：仅作研究辅助，核对来源与许可"],
        "platforms": PLATFORM_LIST,
        "docs": "https://tushare.pro/",
    })

    providers.append({
        "id": "akshare",
        "name": "AKShare（开源爬取库）",
        "kind": "local_lib",
        "status": "not_installed" if not _module("akshare") else "ready",
        "summary": "开源公开数据聚合库；免账号，但接口稳定性依赖上游页面，适合辅助核对。",
        "capabilities": ["公开发行公告、行情、宏观与债券相关数据（视接口）"],
        "setup": ["pip install akshare", "采集前确认目标网站许可与公司合规要求"],
        "platforms": PLATFORM_LIST,
        "docs": "https://akshare.akfamily.xyz/",
    })

    providers.append({
        "id": "public_web",
        "name": "公开披露渠道（交易所 / 中国货币网 / 中债）",
        "kind": "public",
        "status": "planned",
        "summary": "无终端账号时的公开数据兜底：发行公告、上市公告、估值/收益率曲线公开页面。",
        "capabilities": [
            "地方债/信用债发行公告与上市公告",
            "银行间/交易所公开行情与统计",
            "中债估值/收益率曲线（公开部分）",
        ],
        "setup": ["按需编写只读采集器；严格遵循网站条款与公司合规审批"],
        "platforms": PLATFORM_LIST,
        "docs": "",
    })

    providers.append({
        "id": "internal_http",
        "name": "公司内部系统 API（预留）",
        "kind": "http",
        "status": "needs_config" if not _has_env("FIW2_INTERNAL_API_BASE") else "ready",
        "summary": "预留接口：OMS/交易、持仓、CRM 等内部系统的只读适配（须公司 IT 批准）。",
        "capabilities": ["持仓/头寸", "交易/委托", "对手方与客户（视授权）"],
        "setup": [
            "向公司 IT/合规申请只读接口与最小权限",
            "设置 FIW2_INTERNAL_API_BASE 与受保护凭据（不写入代码库）",
        ],
        "platforms": PLATFORM_LIST,
        "docs": "",
    })

    providers.append({
        "id": "mcp_bridge",
        "name": "本地 MCP 桥（供 AI / 外部工具调用）",
        "kind": "mcp",
        "status": "ready",
        "summary": "内置 stdio MCP Server，可把工作台状态、工具启停、场景、收件箱等能力暴露给支持 MCP 的客户端。",
        "capabilities": [
            "workbench_state / list_tools / start_tool / stop_tool",
            "list_scenarios / list_providers / inbox_add / inbox_list",
        ],
        "setup": [
            "启动工作台后，MCP 客户端配置命令 python，参数 -m app.mcp_server（cwd=工作台根目录）",
            "默认连接 http://127.0.0.1:8790（可用 FIW2_URL 覆盖）",
        ],
        "platforms": PLATFORM_LIST,
        "docs": "docs/TERMINAL_API_RESEARCH.md",
    })

    return providers


def provider_summary() -> dict[str, Any]:
    items = list_providers()
    from .adapters import _ADAPTERS

    for item in items:
        cls = _ADAPTERS.get(item["id"])
        item["queryable"] = cls is not None
        if cls is not None:
            item["actions"] = list(cls.actions)
    current_platform = "macos" if IS_MAC else ("windows" if IS_WIN else "linux")
    return {
        "platform": current_platform,
        "providers": items,
        "ready": [p["id"] for p in items if p["status"] == "ready"],
    }
