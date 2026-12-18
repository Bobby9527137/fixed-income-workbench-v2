# 架构说明（固收工作台 V2）

## 1. 分层

```
┌──────────────────────────────────────────────────────────────────────┐
│ L4 表现层  app/web/（原生 SPA：index.html + style.css + app.js）       │
│            统一设计系统：浅/深色、侧栏、顶栏、卡片、命令面板、Toast     │
├──────────────────────────────────────────────────────────────────────┤
│ L3 接口层  app/server.py 本地 HTTP API（/api/*） + app/mcp_server.py │
│            （stdio MCP 桥，供 DSH / 其它 MCP 客户端调用）              │
├──────────────────────────────────────────────────────────────────────┤
│ L2 领域层  scenarios/（场景工作流 JSON）· providers/（终端能力目录与   │
│            Provider 协议）· storage.py（本地 SQLite 台账/收件箱/审计） │
├──────────────────────────────────────────────────────────────────────┤
│ L1 运行层  manager.py（13 个工具子进程生命周期/端口/健康/日志）·        │
│            envs.py（Python 环境解析）· config.py · paths.py            │
├──────────────────────────────────────────────────────────────────────┤
│ L0 工具内核（同级原有仓库，未改动）                                    │
│ ../境内债制表工具 ../bidbook_tool ../wacc-tool ../上市要素整理          │
│ ../固收工具箱 ../结算金额文本输出                                       │
└──────────────────────────────────────────────────────────────────────┘
```

**为什么工作台不直接复制工具代码**：工具是独立维护的仓库、依赖不同（Streamlit / FastAPI / 纯标准库），直接复制会形成多份漂移源码；新工作台只做“启动 + 统一外壳 + 数据/流程编排”，保持单一事实来源，后续工具升级自动生效。

## 2. 运行流程

### 2.1 启动

1. `启动工作台.command` / `.bat` 找到 Python → `python start.py`。
2. `start.py`：
   - 仅依赖标准库；导入 `app.updater` 调用 `apply_pending_update(ROOT)`（若有暂存更新）；
   - 清理 `sys.modules` 中 `app.*` 后 `from app import main as app_main`；
   - 透传 `--port/--no-browser` 参数。
3. `app.main` → `server.run_server`：
   - 读取 `tools.json` → 校验 → `AppContext`（`paths.ensure_dirs()`、`storage.init_db()`、`ToolManager`、场景加载）；
   - 端口尝试 `tools.json.workbench.port`（默认 8790）起，顺延最多 20 个；
   - 启动后台更新检查线程（可被 `FIW2_NO_UPDATE_CHECK` 关闭）；
   - `ThreadingHTTPServer` 服务；退出时 `manager.stop_all()`。

### 2.2 工具生命周期（`app/manager.py`）

- `start(id)`：
  - 已存活 → 直接返回 runtime；
  - 解析解释器（`envs.resolve_python`）；校验入口存在；
  - 选端口：`connect_ex` 探活 + 无 `SO_REUSEADDR` 的 `bind` 探测（Windows 上 `SO_REUSEADDR` 允许重复绑定，已避免）；
  - 命令：
    - Streamlit：`python -m streamlit run <entry> --server.address 127.0.0.1 --server.port P --server.headless true --browser.gatherUsageStats false --server.fileWatcherType none`
    - python-entry：`python <entry> --port P --no-browser`（来自 `tools.json.args`，`{port}` 占位）
  - 新进程组/无窗口（Windows `CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW`；POSIX `start_new_session=True`）；stdout/stderr 追加到 `<FIW2_HOME>/runtime/logs/<id>.log`；
  - 后台线程每 0.35s 探测健康路径（`healthPath`），60s 超时 → 状态 `starting → running / failed`。
- `stop(id)`：Windows `taskkill /PID <pid> /T /F`；POSIX `killpg(SIGTERM)` 再 `SIGKILL`。
- `state()`：静态元数据 + 运行时状态/端口/URL/健康/错误/日志路径；写 `pids.json` 记录。
- `logs(id, tail)`：读日志尾部。
- `recent_files()`：扫描 `tools.json` 中 `outputs` 目录，按修改时间倒序（当前为境内债制表 `data/输出`）。

状态机：`stopped → starting → running → stopped`；失败分支 `starting → failed`（保留错误与日志）。

### 2.3 环境解析（`app/envs.py`）

优先级见 README。关键点：
- 兼容旧版工作台遗留的环境（`~/固收工作台/runtime/envs/*`）和工具自带的 `.venv` / `.venv-lite`，让新工作台在本机零迁移成本可用；
- 新部署建议用 `scripts/setup_envs.py` 建 `<FIW2_HOME>/runtime/envs/*`；
- `stdlib` 兜底使用当前解释器。

## 3. 数据模型（SQLite，`~/.fiw2/data/workbench.db`）

| 表 | 用途 |
|---|---|
| `meta` | schema_version 等 |
| `inbox` | 本地收件箱：id / created_at / kind / title / payload |
| `audit_log` | 审计：ts / event / detail（工具启停、收件箱新增等） |
| `instruments` | 债券主数据占位（code/name/kind/issuer/rating/updated_at），待终端适配器填充 |
| `artifacts` | 产物登记占位（tool_id/title/path/created_at） |

SQLite 连接使用 `closing(connect())` 确保 Windows 上句柄释放；WAL 模式。

## 4. 场景工作流（`app/scenarios/`）

- 每个 JSON 一个场景包：`id, name, tagline, group, priority, tools[], steps[{title, tool, detail}], outputs[]`。
- 加载顺序：内置（`app/scenarios/*.json`）→ 用户（`<FIW2_HOME>/scenarios/*.json`）；按 `id` 去重（内置优先）。
- 校验：工具 id 必须存在于 `tools.json`，否则该包被跳过。
- v0.1 为“引导式流程”：点击步骤/开始会打开对应工具；后续可在场景包上挂自动填充/校验逻辑。

## 5. Provider 与终端接入

- `app/providers/protocols.py`：`BondInfo` / `CurvePoint` / `Valuation` / `IssuanceEvent` / `Position` / `ProviderResult` 数据模型；`BondInfoProvider` / `MarketDataProvider` / `IssuanceProvider` / `PositionProvider` / `NewsProvider` 协议。
- `app/providers/registry.py`：返回每个数据源的能力、状态、平台、接入说明（纯本地探测：环境变量 / importlib / 平台）。
- 接入步骤（后续）：
  1. 新文件 `app/providers/<vendor>.py` 实现协议（只读优先）；
  2. 在 `registry.py` 注册 + 状态探测；
  3. 在 `tools.json`/设置中放基地址与凭据的“引用名”（环境变量名），不存明文；
  4. 在 `mcp_server.py` 增加数据工具（如 `market_data_query`）或在场景端点里调用；
  5. 测试：新增 `tests/test_<vendor>.py`（可用本地 mock HTTP）。

调研与能力清单：`docs/TERMINAL_API_RESEARCH.md`。

## 6. 安全模型

- 绑定 `127.0.0.1`（`--host` 可改但默认最安全）；`Host` 必须为回环；写请求校验 `Origin`（若存在）。
- 无 CORS 头；静态资源防目录穿越（`resolve()` 后必须位于 `app/web/` 内）；`no-store` 缓存头。
- 工具子进程由 `tools.json` 白名单定义；命令参数列表传递，不拼 shell。
- 更新完整性：GitHub Release 资产 + `SHA256SUMS.txt`/`.sha256`/asset digest → SHA-256 校验 → 防路径穿越解压 → 应用前备份 → 失败回滚。
- 凭据：只通过环境变量读取（如 `FIW2_GITHUB_TOKEN` 仅用于私有仓库更新检查；`TUSHARE_TOKEN`、`ifind_api_refresh_token` 等由 Provider 读取），不写日志/数据库/代码。
- 本地数据仅本机；AI/MCP 联动由使用方显式配置。

## 7. 前端设计与实现

- 文件：`app/web/index.html`、`app/web/assets/style.css`、`app/web/assets/app.js`（无构建、无依赖、离线）。
- 设计令牌：`--bg / --surface / --text / --line / --accent / --green / --orange / --red / --shadow-* / --r-*`；深色通过 `:root[data-theme="dark"]` 覆盖；主题选择存 `localStorage`，默认跟随系统。
- 字体：系统栈（SF Pro / PingFang SC / Microsoft YaHei / Segoe UI…）；等宽用于代码/路径。
- 组件：侧栏导航、顶栏（搜索触发器、主题、更新胶囊）、Hero、快速开始卡、工具状态行、最近产物、场景卡（步骤时间线）、工具卡网格、工具工作区（统一 ws-bar + iframe）、数据页（收件箱表单/列表 + Provider 卡）、设置页（开关/数字/信息 kv）、日志 Modal、⌘K 命令面板、Toast、更新 Banner。
- 交互：hash 路由（`#/home`、`#/tools`、`#/tool/<id>`、`#/scenarios`、`#/data`、`#/settings`）；2.5s 轮询 `/api/state`，仅在状态签名变化时重绘（工作区页只同步 iframe 状态，不重载 iframe）；`Ctrl/Cmd+K` 命令面板；`Esc` 关闭浮层；错误提示用 Toast。
- 可访问性：按钮语义、`aria-label`、focus 样式由系统提供；响应式断点 1180/980/720。

## 8. 自动更新子系统

见 `docs/UPDATE.md`。模块：`app/updater.py` + `start.py` + `scripts/build_release.py` + `scripts/check_update.py`。

## 9. 目录与用户数据

- 仓库根：`app/`、`start.py`、`tools.json`、`VERSION`、启动器、`scripts/`、`tests/`、`docs/`、`requirements/`。
- 用户数据（`FIW2_HOME`，默认 `~/.fiw2`）：`runtime/{logs,envs,pids.json}`、`data/workbench.db`、`updates/{state.json, downloads/, staged/, backups/, pending.json}`、`settings.json`、`scenarios/`（用户场景包）。
