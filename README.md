# 固收工作台 V2

> 独立的新一代个人固收工作台：**保留 13 个既有工具内核（不复制源码）**，重做统一外壳与视觉标准，新增本地收件箱、数据源能力目录、场景工作流、本地 MCP 桥与完整的自动更新链路。
>
> 与旧仓库 `fixed-income-workbench`（v0.3.0）**完全分离**：新仓库、新版本线、新架构；可继续升级，不受旧代码约束。

![platform](https://img.shields.io/badge/platform-macOS%20first%20%7C%20Windows%20verified-blue) ![python](https://img.shields.io/badge/python-3.10%2B%20stdlib%20backend-3776AB) ![license](https://img.shields.io/badge/license-MIT-green)

---

## 这个工作台是什么

- **统一入口**：13 个固收工具（境内债制表、投标簿记提取、报价要素生成、结算金额文本输出、交易要素提取、上市要素整理、投标/中标统计、债券计算器、国债期货基差、回购/资金计算器、现金流/付息日历、组合风险快照、WACC）统一启停、统一窗口、统一字体与配色。
- **保留内核**：工具仍是同级目录下的原有仓库（`../境内债制表工具` 等），本仓库**不复制、不改写**它们的业务代码；通过子进程 + 健康检查接入。
- **新增能力**：
  - **本地收件箱**（SQLite）：先把询价行、聊天记录、公告片段收进来，后续场景/适配器直接消费；只在本机。
  - **场景工作流**：声明式 JSON 场景包（一级投标簿记、二级报价→成交→结算、日终持仓/资金、待发行播报、交易台账）。
  - **数据源能力目录**：Wind / iFinD / Choice / Tushare / AKShare / 公开披露 / 内部 API 的可用状态、能力与接入说明（自动探测，不联网）。
  - **Provider 抽象**：`BondInfoProvider` / `MarketDataProvider` / `IssuanceProvider` / `PositionProvider` 接口已定义，接入终端只需新增适配器。
  - **本地 MCP 桥**：`python -m app.mcp_server`，把工作台状态、工具启停、场景、收件箱等能力暴露给支持 MCP 的客户端（DSH 等）。
  - **自动更新**：启动 / 每次页面访问（节流）/ 手动检查 GitHub Releases → 下载 → **SHA-256 校验** → 暂存 → 下次启动由稳定启动器原子应用（失败自动回滚，保留上一版备份）。
  - **统一设计系统**：参考飞书 / Apple 工作软件——克制的浅色与深色主题、统一图标/字体/间距/圆角、侧栏 + 顶栏 + 卡片化布局、⌘K 命令面板、状态胶囊、骨架加载、Toast 提示。
- **离线优先**：后端仅 Python 标准库，前端无框架无 CDN 无网络字体；断网时除更新检查外一切可用，更新失败不影响使用。

---

## 快速开始

### macOS（优先平台）

1. 双击 `启动工作台.command`（首次可能被 Gatekeeper 拦截：右键 → 打开 → 再点「打开」；或在终端 `chmod +x 启动工作台.command`）。
2. 浏览器打开 `http://127.0.0.1:8790/`（默认端口；被占会自动顺延）。
3. 首次使用建议先创建共享 Python 环境（可选；若机器上已有旧版 `~/固收工作台/runtime/envs` 或工具自带的 `.venv`，会自动复用）：
   ```bash
   python3 scripts/setup_envs.py
   ```

### Windows（已验证）

1. 双击 `启动工作台.bat`（纯 ASCII 启动器，自动找 `py -3.11` / `py` / `python`）。
2. 浏览器打开 `http://127.0.0.1:8790/`。
3. 需要新建共享环境时：`py -3.11 scripts/setup_envs.py`。

### 命令行

```bash
python start.py                # 应用暂存更新 → 启动并打开浏览器
python start.py --port 8790 --no-browser
python -m app.main --version
```

---

## 工具环境（Python 解释器）解析顺序

每个工具需要自己的 Python 环境（`streamlit` / `bidbook` / `toolbox` / `stdlib`）。解析顺序：

1. 环境变量 `FIW2_PY_<ENV>`（如 `FIW2_PY_STREAMLIT=/path/to/python`）
2. `tools.json` 中该工具的 `python` 覆盖
3. 本安装共享环境：`<FIW2_HOME>/runtime/envs/<env>/`
4. 工具目录内自带 venv：`.venv` / `.venv-lite`
5. `tools.json` 中配置的旧版环境（`~/固收工作台/runtime/envs/<env>` 等）
6. 仅 `stdlib` 环境：回退到运行本工作台的 Python

依赖定义在 `requirements/*.txt`（与原工具版本钉版一致）。完整离线交付时可在构建机预先下载 wheelhouse，再用 `scripts/setup_envs.py --find-links <dir>` 离线安装（见 `docs/ENV.md`）。

> 用户数据（日志、数据库、更新、设置）默认位于 `~/.fiw2/`，可用 `FIW2_HOME` 覆盖。

---

## 目录结构

```
fixed-income-workbench-v2/
├── start.py                 # 稳定启动器：应用暂存更新 → 导入 app.main
├── 启动工作台.command        # macOS 双击入口
├── 启动工作台.bat            # Windows 双击入口（ASCII）
├── VERSION                  # 版本号（更新比较依据）
├── tools.json               # 13 个工具目录（用户可编辑；更新不覆盖）
├── app/                     # 应用代码（更新时整体替换；用户自定义放 ~/.fiw2）
│   ├── main.py              # CLI 入口
│   ├── server.py            # 本地 HTTP 服务（Host/Origin 校验、API、静态资源）
│   ├── manager.py           # 工具进程生命周期、端口、健康检查、日志
│   ├── envs.py              # Python 环境解析
│   ├── config.py            # tools.json 校验 + 设置读写
│   ├── paths.py             # 路径与版本
│   ├── storage.py           # SQLite 本地台账（收件箱/审计/主数据 stub）
│   ├── updater.py           # 检查/下载/校验/暂存/应用/回滚
│   ├── mcp_server.py        # stdio MCP 桥（JSON-RPC 2.0）
│   ├── providers/           # Provider 协议 + 数据源能力注册表
│   ├── scenarios/           # 场景包 JSON（另有 ~/.fiw2/scenarios 用户包）
│   └── web/                 # 原生前端：index.html / assets/style.css / assets/app.js
├── scripts/
│   ├── build_release.py     # 生成 dist/fiw2-v<ver>.zip + SHA256SUMS.txt
│   ├── check_update.py      # 命令行检查/应用更新
│   ├── setup_envs.py        # 创建 runtime/envs 共享环境（可离线）
│   └── audit_platform.py    # 跨平台代码审计（macOS/Windows 假设检查）
├── tests/                   # unittest（23 条，覆盖配置/环境/更新/服务/MCP/发布）
├── requirements/            # 钉版依赖（4 个环境）
└── docs/                    # 架构 / 更新 / 终端调研 / 验收 / 环境
```

---

## HTTP API（本机）

| Method | Path | 说明 |
|---|---|---|
| GET | `/api/health` | 健康检查 |
| GET | `/api/state` | 工作台状态、13 工具运行状态、更新摘要 |
| GET | `/api/scenarios` | 场景工作流列表 |
| GET | `/api/providers` | 数据源能力清单（含状态/平台） |
| GET/POST | `/api/inbox` | 本地收件箱列表 / 新增 |
| DELETE | `/api/inbox/{id}` | 删除收件箱条目 |
| GET | `/api/files/recent` | 最近产物 |
| GET | `/api/settings`；POST | 读取 / 保存更新设置（白名单字段） |
| POST | `/api/tools/{id}/start|stop` | 启动 / 停止工具 |
| POST | `/api/tools/stop-all` | 停止全部工具 |
| GET | `/api/tools/{id}/logs?tail=200` | 日志尾部 |
| POST | `/api/update/check` | 检查更新 `{force}` |
| GET | `/api/update/status` | 更新状态 |
| POST | `/api/shutdown` | 优雅退出 |

只绑定 `127.0.0.1`；校验 Host/Origin 为回环地址；无 CORS；无重定向。

---

## MCP 桥

工作台启动后：

```bash
python -m app.mcp_server          # cwd = 本仓库根目录；或 FIW2_URL=http://127.0.0.1:8790
```

stdio JSON-RPC（MCP 2025-03-26 风格），已提供工具：`workbench_state`、`list_tools`、`start_tool`、`stop_tool`、`list_scenarios`、`list_providers`、`inbox_add`、`inbox_list`、`update_check`。  
后续终端数据适配器可继续以 MCP tool 形式暴露（如 `market_data_query`）。

---

## 自动更新（概要）

- 约定：Release tag `vX.Y.Z`，资产 `fiw2-vX.Y.Z.zip`（内容：`app/**` + `VERSION`）与 `SHA256SUMS.txt`。
- 检查时机：启动时（后台）、每次页面访问（服务端按 `checkIntervalMinutes` 节流）、设置页/侧栏手动点击。
- 发现新版本 → 自动下载（可关）→ **校验 SHA-256** → 安全解压到 `~/.fiw2/updates/staged/<ver>/` → 写 `pending.json` → 界面提示「重启生效」。
- 下次启动：`start.py` 在导入应用前调用 `apply_pending_update()`：备份当前 `app/` → 替换为新版本 → 写入新 `VERSION`；任何异常自动回滚；`tools.json`、启动器、用户数据不会被覆盖。
- 详细设计与发布步骤见 `docs/UPDATE.md`。

---

## 终端与数据接口

无账号时的当前路线：手工输入 / Excel / 截图 / 收件箱 + 13 个工具内核。  
终端调研（Wind / iFinD / Choice / Tushare / AKShare / 公开披露 / 公司内部）及接入后的能力预设见 **[docs/TERMINAL_API_RESEARCH.md](docs/TERMINAL_API_RESEARCH.md)**。

---

## 测试与发布

```bash
# 单元 + 集成（Windows 用 py -3.11 / macOS 用 python3）
python -m unittest discover -s tests -v

# 跨平台代码审计
python scripts/audit_platform.py

# 生成发布资产
python scripts/build_release.py
# 发布（示例）
gh release create v0.1.0 dist/fiw2-v0.1.0.zip dist/SHA256SUMS.txt --title "v0.1.0" --notes-file …
```

---

## 文档

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — 分层、模块、API、数据模型、安全模型
- [docs/UPDATE.md](docs/UPDATE.md) — 自动更新设计、发布流程、回滚
- [docs/TERMINAL_API_RESEARCH.md](docs/TERMINAL_API_RESEARCH.md) — 金融终端 API/MCP 调研与预设
- [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md) — Windows 实测记录 + macOS 审核清单
- [docs/ENV.md](docs/ENV.md) — 环境与离线部署

## 许可

MIT
