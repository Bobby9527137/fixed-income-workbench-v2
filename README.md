# 固收工作台 V2

> **13 个固收工具全部在 V2 内原生重写**：同一套设计系统、同一套表单/表格/结果/导出交互，不再嵌套旧工具页面、不再启动旧子服务、不再依赖旧工具仓库即可运行。
>
> 仓库：`Bobby9527137/fixed-income-workbench-v2`（与旧 `fixed-income-workbench` 完全分离）

[![CI](https://github.com/Bobby9527137/fixed-income-workbench-v2/actions/workflows/ci.yml/badge.svg)](https://github.com/Bobby9527137/fixed-income-workbench-v2/actions/workflows/ci.yml) ![platform](https://img.shields.io/badge/platform-macOS%20first%20%7C%20Windows%20verified-blue) ![python](https://img.shields.io/badge/python-3.10%2B%20stdlib-3776AB) ![license](https://img.shields.io/badge/license-MIT-green)

---

## 它是什么

- **原生 13 工具**（`app/native/`，纯 Python 标准库，统一 UI）：
  - 一级发行：境内债制表、投标簿记提取、上市要素整理
  - 二级交易：报价要素生成、结算金额文本输出、交易要素提取
  - 资金头寸：回购/资金计算器、现金流/付息日历
  - 分析计算：债券计算器、国债期货基差、组合风险快照、投标/中标统计、WACC 批量计算
- **统一外壳与原生工具页**：飞书/Apple 风格设计系统（浅色/深色、侧栏+顶栏、卡片、⌘K 命令面板、Toast、响应式）；每个工具是同一套表单 → 结果指标 → 结果表格 → 文本输出 → 下载的交互，无 iframe。
- **离线优先**：后端仅 Python 标准库，前端无框架/无 CDN/无网络字体；除更新检查外不发起外部网络请求。
- **决策工作流（v0.4.0）**：3 个可运行流程——**单券交易决策**（自动算净价/全价、YTM、修正久期、凸性、DV01、持有收益与 ±50bp 情景，并给出买入/卖出复核结论）、**单券报价与结算**（收益率↔净价、结算金额与可复制交易要素）、**持仓风险与调仓复核**（组合久期、DV01、集中度、非 AAA 占比与个券调仓提示）。输入端口 → 原生计算 → 预置指标 → 明示规则核对 → 下一步人工复核；详见 [docs/WORKFLOWS.md](docs/WORKFLOWS.md)。
- **本地数据**：SQLite 收件箱/审计、结果自动归档到 `~/.fiw2/exports/`、最近产物、旧版引导式场景演练（5 个内置场景包 + 用户自定义场景；v0.4.0 起折叠在决策工作流页底部，自动用各工具内置示例填好并跑完每一步）。
- **数据源**：5 个只读适配器已实现（`app/providers/adapters.py`）——Tushare Pro HTTP、同花顺 iFinD HTTP、WindPy（本机终端）、Eastmoney Choice EmQuantAPI（本机终端）、AKShare；凭据只从环境变量读取。通过 `POST /api/providers/query` 或 MCP 的 `provider_query` 调用（`bond_info` / `snapshot` / `history` / `yield_curve` / `raw`，各适配器可用动作见 `/api/providers`）。真实联网调用需要本机已有对应账号/终端权限；未配置时返回明确中文错误。
- **MCP 桥**：`python -m app.mcp_server`（stdio），可列出/读取/运行 13 个原生工具，并可调用数据源查询；供 DSH 等 MCP 客户端调用。
- **自动更新（全自动 + 预下载 + 镜像 + GitCode 备用源）**：启动、页面访问、后台定时检查（预下载）→ 下载 → 优先用 GitHub asset digest 做 SHA-256 校验（无 digest 时回退校验文件）→ 暂存 → **默认自动应用并重启本地服务（macOS 通过 LaunchAgent `kickstart`，无需重启电脑/无需手动退出应用）**，页面自动刷新；手动点击版本号/“检查更新”即使关闭自动应用也会立即应用（`POST /api/update/apply`）；设置支持更新镜像地址（目录/模板，失败自动回退 GitHub）；**GitHub API 或更新包下载失败时自动回退 GitCode 备用仓库**（`update.gitcodeRepo`，默认 `Keen-neeK/fixed-income-workbench-v2`，用 GitCode Release 中的源码归档 SHA-256 标记校验）；保留旧版备份与回滚。详见 [docs/UPDATE.md](docs/UPDATE.md)、[docs/MIRRORS.md](docs/MIRRORS.md)。
- **内置教程中心（v0.5.4）**：右上角「教程」按钮，每次新版本更新后首次打开页面自动弹出按版本记录的教程；包含 13 个工具用法、3 个决策工作流、本地 API/数据源 API/凭据/端口、curl 示例、MCP 客户端配置、远程协助、更新与镜像说明（离线内置 `app/web/assets/guide.js`）。
- **远程协助（v0.5.4）**：GitHub Release 默认是被协助端（客户端），侧栏「远程协助」生成一次性协助码 + 局域网/Tailscale 地址（默认 8792），客户端页面保持打开并心跳（45 秒无心跳失效）；主控端只在本机 `~/.fiw2/remote.json` 写入 `{"master": true}` 后出现「发起协助」面板，输入地址+协助码打开被协助端工作台；主控端不监听远程控制入口，客户端无法反向控制主控端。详见 [docs/REMOTE.md](docs/REMOTE.md)。
- **可选 OCR（多引擎可切换）**：投标簿记 / 报价要素的截图识别支持 **Apple Vision（macOS 系统自带，免安装，默认优先）** 与 **RapidOCR（开源 Apache-2.0 · PaddleOCR PP-OCR 模型 ONNX 版，可选环境 `python scripts/setup_envs.py --env ocr`）**；自动模式在 macOS 优先 Vision、其他平台用 RapidOCR，也可在「设置 → OCR 截图识别」或 `FIW2_OCR_ENGINE` 环境变量手动选择。无可用 OCR 时文本/表格路径照常工作。详见 [docs/OCR.md](docs/OCR.md)。

> 旧工具仓库（`../境内债制表工具`、`../bidbook_tool` 等）保持原样、仅作参考；V2 运行不再需要它们。旧版 `tools.json` + `app/manager.py` 子服务能力仅作兼容保留，前台不再使用。

---

## 快速开始

### macOS（优先平台）

> **一键安装本地应用（当前默认：AppleScript 启动器，无需 App Store / 开发者证书 / Xcode）**：
> ```bash
> bash -c 'd=$(mktemp -d) && curl --http1.1 -fsSL --retry 5 --retry-all-errors https://github.com/Bobby9527137/fixed-income-workbench-v2/archive/refs/tags/v0.5.5.tar.gz -o "$d/src.tgz" && tar -xzf "$d/src.tgz" -C "$d" && bash "$d/fixed-income-workbench-v2-0.5.5/scripts/install_macos.sh"'
> ```
> 自动检查/安装 Python 3.10+、**完整覆盖安装**到 `~/fixed-income-workbench-v2`（无论之前是哪个版本，不残留旧版程序文件；`~/.fiw2` 用户数据、设置与导出产物保留）、生成 `~/Applications/固收工作台.app`、配置 LaunchAgent 登录自启并打开应用。完整教程（含更新、卸载、排错）见 [docs/INSTALL_MACOS.md](docs/INSTALL_MACOS.md)。

也可以手动启动：

1. 双击 `启动工作台.command`（首次可能被 Gatekeeper 拦截：右键 → 打开 → 再点「打开」）。
2. 浏览器打开 `http://127.0.0.1:8790/`。
3. OCR 截图识别（可选）：macOS 自带 **Apple Vision** 引擎免安装即用（自动默认）；如需开源 **RapidOCR** 引擎（离线/跨平台，可在「设置 → OCR 截图识别」切换）再执行：
   ```bash
   python3 scripts/setup_envs.py --env ocr    # 建议 Python 3.11 / 3.12
   ```
4. 本地 macOS 应用（**不走 App Store、无需开发者证书**，三种外壳均已试做，详见 [docs/LOCAL_APPS.md](docs/LOCAL_APPS.md)）：
   - **当前采用：AppleScript 启动器**（安装器已自动完成；无需 Xcode/CLT，打开默认浏览器，`osacompile` 生成，ad-hoc 签名）：
     ```bash
     bash scripts/make_local_mac_app.sh --app "$HOME/Applications/固收工作台.app" --port 8790
     ```
   - **Swift 原生 WKWebView**（独立窗口、自定义图标/菜单；备选，仅构建时需要免费 CLT）：
     ```bash
     xcode-select --install
     bash scripts/make_swift_mac_app.sh --app "$HOME/Applications/固收工作台 Swift.app" --port 8790
     ```
   - **pywebview + WKWebView**（Python 桌面壳备选，需先建 venv 安装 `pywebview==5.4` 与 PyObjC；见 docs/LOCAL_APPS.md）：
     ```bash
     bash scripts/make_webview_mac_app.sh --venv "$HOME/.fiw2/runtime/envs/desktop" --app "$HOME/Applications/固收工作台 WebView.app"
     ```
   - 或 Safari 17+ 打开工作台后 **文件 → 添加到程序坞…** 生成无地址栏 Web App。所有 `.app` 均只做 ad-hoc 签名：本机自用无需证书，对外分发时才需考虑 Gatekeeper 放行或 Developer ID + 公证。

### Windows（已验证）

1. 双击 `启动工作台.bat`（自动找 `py -3.11` / `py` / `python`）。
2. 浏览器打开 `http://127.0.0.1:8790/`。
3. 可选：`py -3.11 scripts/setup_envs.py --env ocr`

### 命令行

```bash
python start.py                      # 应用暂存更新 → 启动并打开浏览器
python start.py --port 8790 --no-browser
python -m app.main --version
```

`FIW2_HOME` 可覆盖用户数据目录（默认 `~/.fiw2`）。

---

## 13 个原生工具说明

| id | 名称 | 主要输入 | 主要输出 |
|---|---|---|---|
| `bondtable` | 境内债制表 | 地方债（35 列）/ 信用债（52 列）原始 Excel | 两类标准 11 列表 xlsx + 今日/本周待发行播报 |
| `bidbook` | 投标簿记提取 | 投标量表截图（可选）+ 债券文本行 + 边际数据（可选） | 标准簿记文案 + 逐行匹配明细 |
| `quoteline` | 报价要素生成 | 交易行文本 + DM 截图（可选） | 一行固定格式报价 + 字段来源 |
| `settlementtext` | 结算金额文本输出 | 询价行 + 万得持有期「买入总额」结果 | 带结算金额的成交文本 |
| `tradeextract` | 交易要素提取 | 交易聊天文本（一行一笔） | 结构化台账 + Excel |
| `listing` | 上市要素整理 | 任意排版的上市要素文本 | 固定模版文本 + 识别字段表 |
| `bidstats` | 投标/中标统计 | 投标明细表 | 按债券汇总：加权量/利率/中标率 |
| `bondcalc` | 债券计算器 | 条款、收益率或净价、持仓/情景 | 净价/全价/应计、YTM、久期、凸性、DV01、持有期情景、现金流 |
| `futuresbasis` | 国债期货基差 | CTD 净价/应计、CF、期货价、资金利率 | 发票价、基差、净基差、IRR、DV01、对冲手数 |
| `repo` | 回购/资金计算器 | 本金、利率、起止日、费用、质押率 | 到期金额、实际年化成本、质押券、杠杆 |
| `cashflow` | 现金流/付息日历 | 持仓表（可 Excel/CSV 导入） | 未来付息/兑付明细 + 年度汇总 |
| `portfoliorisk` | 组合风险快照 | 持仓市值/久期/评级/行业 | 加权久期、总 DV01、集中度分布、利率情景 |
| `wacc` | WACC 批量计算 | 表格录入或 Excel/CSV 导入 | 批量 WACC、跳过样本及原因、xlsx/csv 导出 |

**表格导入**：所有可导入字段支持 `.xlsx` / `.csv`，自动按表头别名匹配列并定位表头行；匹配失败时按列顺序导入并提示核对。

**WACC 说明**：`WACC = (E/V)×Re + (D/V)×Rd×(1−Tc)`；Re 可由 `Rf + β×ERP` 计算；只给 D/E 时按 E=1；利率/税费率支持自动/百分比/小数三种解读方式。

**投标簿记规则**：一行一只、一个不少；缺数写「待定」；17:30/17:40/17:50 → 目前边际，18:00 → 最终边际；匹配是一对一（阈值默认 0.90）；数值优先级：手工修改 > 截图 > 边际数据文本。

---

## 目录结构

```
fixed-income-workbench-v2/
├── start.py / 启动工作台.command / 启动工作台.bat
├── VERSION / tools.json
├── app/
│   ├── server.py            # 本地 HTTP API + 静态资源
│   ├── storage.py / updater.py / mcp_server.py / paths.py / config.py / envs.py / manager.py(legacy)
│   ├── native/              # ★ V2 原生工具层（13 个工具 + OCR + xlsx + import）
│   │   ├── bondcalc.py repo.py futures.py cashflow.py portfolio.py bidstats.py trade.py
│   │   ├── settlement.py listing.py wacc.py bondtable.py bidbook.py quoteline.py
│   │   ├── xlsx.py common.py import_table.py ocr.py ocr_helper.py bondtable_mapping.json
│   ├── providers/           # Provider 协议与数据源能力目录
│   ├── scenarios/           # 旧版引导式演练场景 JSON
│   ├── workflows/           # ★ 决策工作流引擎（bond_decision / quote_settlement / portfolio_review）
│   └── web/                 # 原生 SPA：index.html / assets/app.js + guide.js / assets/style.css
├── scripts/                 # build_release / check_update / setup_envs / audit_platform
├── tests/                   # 144 条 unittest（test_workbench + test_native + test_providers + test_workflows）
├── .github/workflows/ci.yml # macOS + Windows CI（测试/审计/服务烟测/启动器检查）
├── requirements/            # ocr.txt（可选）+ 旧环境依赖（兼容保留）
└── docs/                    # ARCHITECTURE / UPDATE / TERMINAL_API_RESEARCH / ACCEPTANCE / ENV / WORKFLOWS
```

---

## HTTP API（本机 127.0.0.1）

| Method | Path | 说明 |
|---|---|---|
| GET | `/api/health`, `/api/state` | 健康/状态（含 nativeTools 13 项） |
| GET | `/api/native/tools` | 原生工具列表 |
| GET | `/api/native/tool/{id}` | 工具表单 schema、默认值、示例、OCR 可用性 |
| GET | `/api/native/tool/{id}/sample` | 示例 payload |
| POST | `/api/native/tool/{id}/run` | 运行原生工具；文件结果归档到 `~/.fiw2/exports/` |
| POST | `/api/native/tool/bidbook/ocr` | 投标表截图 → OCR 表格行 |
| POST | `/api/native/import` | Excel/CSV → 表格字段数据行 |
| GET | `/api/workflows` | 决策工作流列表（含端口、预置输出与调研来源） |
| GET | `/api/workflows/{id}` | 单个工作流规格（sections / defaults / sample / ports / research） |
| POST | `/api/workflows/{id}/run` | 运行工作流；返回 verdict、指标卡、核对清单、表格、可复制文本、执行链与下一步 |
| GET | `/api/scenarios`, `/api/providers`, `/api/files/recent` | 旧版演练 / 数据源（含可调用动作清单）/ 最近产物 |
| POST | `/api/providers/query` | 只读数据源查询：`{provider, action, params}`（需本机凭据/SDK） |
| GET/POST/DELETE | `/api/inbox` | 本地收件箱 |
| GET/POST | `/api/settings` | 更新设置、OCR 引擎选择（`{ocr:{engine}}`，auto/vision/rapidocr）与运行信息 |
| POST | `/api/update/check` | 检查更新（启动/页面访问/后台定时/手动触发） |
| POST | `/api/update/apply` | 手动检查并应用更新（即使关闭自动应用也会暂存并重启本地服务） |
| GET | `/api/remote/status` | 远程协助状态（角色、会话、协助码、地址） |
| POST | `/api/remote/start` / `/api/remote/stop` / `/api/remote/heartbeat` | 被协助端开启/结束会话、页面心跳 |
| GET/POST | `/api/state` 等旧 `/api/tools/*` | 兼容保留的旧子服务管理接口 |

Host/Origin 仅接受回环地址；无 CORS；MAX_BODY 30MB（上传 Excel/截图）。

---

## MCP 桥

```bash
python -m app.mcp_server     # cwd = 仓库根目录；FIW2_URL 可覆盖 8790
```

工具：`workbench_state`、`list_tools`（13 原生工具）、`get_tool_spec`、`run_tool`、`provider_query`（只读数据源适配器）、`start_tool`/`stop_tool`（兼容旧子服务）、`list_scenarios`、`list_providers`、`inbox_add`、`inbox_list`、`update_check`。`run_tool` 返回结果会省略 base64 文件内容（本地已归档）。

---

## 测试与发布

```bash
python -m unittest discover -s tests -v       # 152 条：服务/更新/原生工具/数据源适配器/决策工作流
python scripts/audit_platform.py              # 跨平台静态审计
python scripts/smoke_server.py                # 跨平台服务烟测（临时 FIW2_HOME，原生 API 实跑）
python scripts/build_release.py               # dist/fiw2-v0.5.5.zip + SHA256SUMS.txt
gh release create v0.5.5 dist/fiw2-v0.5.5.zip dist/SHA256SUMS.txt dist/install-macos.command --title "v0.5.5" --notes-file CHANGELOG.md
$env:FIW2_GITCODE_TOKEN = "<Token>"; python scripts/publish_gitcode.py --version 0.5.5
```

## 文档

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — 分层、原生工具层、API、安全模型
- [docs/UPDATE.md](docs/UPDATE.md) — 自动更新设计（预下载、镜像、手动应用、日志）
- [docs/MIRRORS.md](docs/MIRRORS.md) — 更新镜像候选调研与配置
- [docs/REMOTE.md](docs/REMOTE.md) — 远程协助（客户端 / 主控端配对与安全）
- [docs/INSTALL_MACOS.md](docs/INSTALL_MACOS.md) — macOS 一键安装教程（覆盖安装、更新、卸载、排错）
- [docs/TERMINAL_API_RESEARCH.md](docs/TERMINAL_API_RESEARCH.md) — 金融终端 API/MCP 调研
- [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md) — Windows 实测 + macOS 清单
- [docs/ENV.md](docs/ENV.md) — 环境与离线部署（OCR 可选环境）
- [docs/WORKFLOWS.md](docs/WORKFLOWS.md) — 固收交易流程调研、可自动化环节、决策工作流设计与 API
- [docs/INSTALL_MACOS.md](docs/INSTALL_MACOS.md) — macOS 一键安装教程（AppleScript 本地应用、更新、卸载、排错）
- [docs/OCR.md](docs/OCR.md) — OCR 引擎说明（Apple Vision / RapidOCR）、切换方式与验证
- [docs/LOCAL_APPS.md](docs/LOCAL_APPS.md) — macOS 本地应用外壳方案对比（Swift / pywebview / AppleScript / Safari Web App）

## 许可

MIT
