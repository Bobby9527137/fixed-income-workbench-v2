# 验收记录（2026-12-18）

> 仓库：`Bobby9527137/fixed-income-workbench-v2` ｜ Release：https://github.com/Bobby9527137/fixed-income-workbench-v2/releases/tag/v0.1.0
> 平台：**macOS 为优先目标，Windows 做全流程实测**（当前工作机为 Windows；macOS 真机运行验收清单见 §3）。

## 1. Windows 实测（已完成）

### 1.1 自动化

| 项 | 结果 |
|---|---|
| `py -3.11 -m unittest discover -s tests -v` | **Ran 23 tests … OK** |
| `python -m unittest discover -s tests -v`（3.14） | **Ran 23 tests … OK** |
| `python scripts/audit_platform.py` | **PASSED**（启动器 LF/shebang/python3、bat 纯 ASCII、14 个 py 文件无硬编码盘符、平台守卫、前端离线无外链、tools.json 13 工具路径全部存在） |
| `python scripts/build_release.py` | 生成 `dist/fiw2-v0.1.0.zip`（58,848 bytes）+ `SHA256SUMS.txt` |

覆盖范围：配置校验、环境解析、版本比较/校验和/资产选择/路径穿越/暂存应用/备份/旧版本忽略、HTTP 服务（health/state/scenarios/providers/inbox CRUD/Host 校验/静态穿越/日志/工具启停全生命周期）、MCP 协议（initialize/tools/list/notifications/未知方法）、发布构建。

### 1.2 服务与真实工具启动

工作台 `python start.py --port 8790 --no-browser` 实测：

| 检查 | 结果 |
|---|---|
| `GET /api/health` | `{"ok":true,"version":"0.1.0","platform":"windows"}` |
| `GET /api/state` | 13 个工具；版本 0.1.0 |
| 启动 `listing`（stdlib→当前解释器） | 状态 `running`，端口 8513，健康检查通过 |
| 启动 `bondcalc`（toolbox→旧版共享 env） | 状态 `running`，端口 8514，健康检查通过 |
| 启动 `bondtable`（streamlit→境内债制表工具 `.venv`） | 状态 `running`，端口 8511，健康检查 `/_stcore/health` 通过 |
| 启动 `bidbook`（bidbook→`.venv-lite`） | **发现并修复 bug**：Windows 下 `SO_REUSEADDR` 导致占用端口探测误判为可用 → 启动器改用 `connect_ex + 无 REUSEADDR bind`；修复后自动避开被占端口，8766 启动成功并健康，RapidOCR 已加载 |
| 停止工具 | `/api/tools/<id>/stop` 后进程终止、状态 `stopped`；`/api/shutdown` 优雅退出并停掉所有子进程 |

> 说明：本机 8765 端口被其它进程占用，工作台自动顺延到 8766 —— 顺延逻辑在真实场景得到验证。

### 1.3 本地 MCP 桥

用独立 stdio 客户端进程实测：

- `initialize` → `serverInfo={name: fiw2-workbench, version: 0.1.0}`，`protocolVersion=2025-03-26`
- `tools/list` → 9 个工具：`workbench_state, list_tools, start_tool, stop_tool, list_scenarios, list_providers, inbox_add, inbox_list, update_check`
- `tools/call list_tools` → 13 个工具（含状态）
- `tools/call inbox_add` → 返回新条目 id=1

### 1.4 前端 UI（Playwright / Chromium，1440×920）

已截图并人工检查：概览（浅色/深色）、全部工具、场景工作流、数据与接口、设置、工具工作区（iframe 嵌入真实「上市要素整理」页面）、⌘K 命令面板。

- 控制台错误：`[]`（无 JS 报错）。
- 视觉：浅/深色变量切换正常；侧栏/顶栏/卡片层级清晰；iframe 工作区与外壳无缝衔接；字体统一为系统栈（PingFang SC / Microsoft YaHei 回退）。
- 首屏「最近产物」自动读出 `境内债制表工具/data/输出` 的最新 xlsx（13 条）；场景卡片 5 个正常显示。
- 已知小优化（不阻塞）：全宽下「启动并打开」按钮较醒目；工作区页侧栏运行数不随轮询刷新（仅工具页/首页刷新，属小瑕疵）。

### 1.5 自动更新（对真实 GitHub Release）

- 仓库：`https://github.com/Bobby9527137/fixed-income-workbench-v2`（public，与旧 `fixed-income-workbench` 完全分离）。
- Release `v0.1.0`：资产 `fiw2-v0.1.0.zip` + `SHA256SUMS.txt`。
- `POST /api/update/check {"force":true}` → `latest=0.1.0, hasUpdate=false, error=null, asset=fiw2-v0.1.0.zip`。
- 真实下载演练：`stage_update` 拉取 Release 资产 → SHA-256 与 `SHA256SUMS.txt` 一致（`02949153595e…ff2b`）→ 解压出 `app/main.py` 等 23 个文件 → `staged: true`（演练后清理暂存）。
- 应用/回滚路径由单测覆盖（`test_apply_pending_update_end_to_end`：旧版 0.1.0 → 新版 0.2.0，备份存在，pending 清除；`test_apply_pending_ignores_older_version`；`test_safe_extract_rejects_traversal`）。

## 2. 已知问题 / 后续

1. **macOS 真机运行**尚未在本机执行（无 Mac 环境）——见 §3 清单，需在 Mac 上跑一遍。
2. 自动更新只覆盖 `app/` 与 `VERSION`；若未来新增根级文件（如新启动器），需要同步扩大更新包（当前不需要）。
3. 工作区页侧栏的运行数不实时（见 §1.4）。
4. 场景工作流 v0.1 是引导式（打开工具/步骤），有待接入 Provider 数据后做自动填充与校验。
5. 离线 Python 运行时（内置解释器/ wheelhouse）尚未随仓库分发；当前离线要求由“stdlib 后端 + 本地 venv + 可选 wheelhouse 脚本”满足。

## 3. macOS 验收清单（需在 Mac 上执行）

```bash
# 0. 环境：macOS 11+，Python 3.10+（python3 --version）
cd fixed-income-workbench-v2
chmod +x 启动工作台.command
xattr -dr com.apple.quarantine . 2>/dev/null || true   # 首次被 Gatekeeper 拦截后使用

# 1. 自动化
python3 scripts/audit_platform.py                      # 期望 PASSED
python3 -m unittest discover -s tests -v               # 期望 OK（23 条）

# 2. 启动工作台
./启动工作台.command --no-browser
# 另开终端：
curl -s http://127.0.0.1:8790/api/health               # 期望 ok
# 浏览器打开 http://127.0.0.1:8790 ，确认首屏/深色/命令面板/设置页

# 3. 工具环境（首次）：建共享 env，或复用同级工具自带 .venv
python3 scripts/setup_envs.py
# 启动：listing（stdlib）、bondcalc（toolbox）、bondtable（streamlit）、bidbook（bidbook）
# 在 UI 里点「启动并打开」，确认 iframe 页正常加载；点停止后进程退出

# 4. 更新：设置页点「检查更新」→ 期望 latest=0.1.0、已是最新；若发布 v0.1.1 则自动暂存并在下次启动生效
```

**静态审核结论（已在本机完成，`audit_platform.py` 通过）**：
- `.command` 为 LF、带 `#!/bin/bash`、使用 `python3`；`.bat` 为纯 ASCII；
- `app/` 内无硬编码 Windows 盘符；`taskkill` / `CREATE_NO_WINDOW` / `killpg` 均在 `os.name` 分支内；
- 环境解析同时覆盖 `Scripts/python.exe` 与 `bin/python3`；
- 前端无外部资源加载；
- macOS 上还需人工确认：Gatekeeper 首启、系统 Python 版本、Streamlit 在 iframe 中的 WebSocket/剪贴板表现（与 Windows 路径同一套浏览器代码）、`os.killpg` 停止行为。
