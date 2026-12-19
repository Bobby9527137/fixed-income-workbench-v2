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
- **本地数据**：SQLite 收件箱/审计、结果自动归档到 `~/.fiw2/exports/`、最近产物、场景工作流（5 个内置场景包 + 用户自定义场景；「开始」进入演练模式：自动用各工具内置示例填好并跑完每一步，显示步骤条与结果，可随时退出或重跑）。
- **数据源**：5 个只读适配器已实现（`app/providers/adapters.py`）——Tushare Pro HTTP、同花顺 iFinD HTTP、WindPy（本机终端）、Eastmoney Choice EmQuantAPI（本机终端）、AKShare；凭据只从环境变量读取。通过 `POST /api/providers/query` 或 MCP 的 `provider_query` 调用（`bond_info` / `snapshot` / `history` / `yield_curve` / `raw`，各适配器可用动作见 `/api/providers`）。真实联网调用需要本机已有对应账号/终端权限；未配置时返回明确中文错误。
- **MCP 桥**：`python -m app.mcp_server`（stdio），可列出/读取/运行 13 个原生工具，并可调用数据源查询；供 DSH 等 MCP 客户端调用。
- **自动更新**：启动 + 页面访问（节流）+ 手动检查 GitHub Releases → 下载 → SHA-256 校验 → 暂存 → 下次启动原子应用（备份 + 回滚）。
- **可选 OCR**：投标簿记 / 报价要素的截图识别使用仓库自带的 OCR 桥（RapidOCR 文本框 + 内置表格重建）；OCR 环境可选安装，未安装时文本/表格路径照常可用。

> 旧工具仓库（`../境内债制表工具`、`../bidbook_tool` 等）保持原样、仅作参考；V2 运行不再需要它们。旧版 `tools.json` + `app/manager.py` 子服务能力仅作兼容保留，前台不再使用。

---

## 快速开始

### macOS（优先平台）

1. 双击 `启动工作台.command`（首次可能被 Gatekeeper 拦截：右键 → 打开 → 再点「打开」）。
2. 浏览器打开 `http://127.0.0.1:8790/`。
3. 可选：安装 OCR 环境（用于截图识别）：
   ```bash
   python3 scripts/setup_envs.py --env ocr    # 建议 Python 3.11 / 3.12
   ```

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
│   ├── scenarios/           # 场景工作流 JSON
│   └── web/                 # 原生 SPA：index.html / assets/app.js / assets/style.css
├── scripts/                 # build_release / check_update / setup_envs / audit_platform
├── tests/                   # 103 条 unittest（test_workbench.py + test_native.py + test_providers.py）
├── .github/workflows/ci.yml # macOS + Windows CI（测试/审计/服务烟测/启动器检查）
├── requirements/            # ocr.txt（可选）+ 旧环境依赖（兼容保留）
└── docs/                    # ARCHITECTURE / UPDATE / TERMINAL_API_RESEARCH / ACCEPTANCE / ENV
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
| GET | `/api/scenarios`, `/api/providers`, `/api/files/recent` | 场景 / 数据源（含可调用动作清单）/ 最近产物 |
| POST | `/api/providers/query` | 只读数据源查询：`{provider, action, params}`（需本机凭据/SDK） |
| GET/POST/DELETE | `/api/inbox` | 本地收件箱 |
| GET/POST | `/api/settings` | 更新设置与运行信息（含 OCR 状态） |
| POST | `/api/update/check` | 检查更新（启动/页面访问/手动触发） |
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
python -m unittest discover -s tests -v       # 103 条：服务/更新/原生工具/数据源适配器
python scripts/audit_platform.py              # 跨平台静态审计
python scripts/smoke_server.py                # 跨平台服务烟测（临时 FIW2_HOME，原生 API 实跑）
python scripts/build_release.py               # dist/fiw2-v0.3.0.zip + SHA256SUMS.txt
gh release create v0.3.0 dist/fiw2-v0.3.0.zip dist/SHA256SUMS.txt --title "v0.3.0" --notes-file CHANGELOG.md
```

## 文档

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — 分层、原生工具层、API、安全模型
- [docs/UPDATE.md](docs/UPDATE.md) — 自动更新设计
- [docs/TERMINAL_API_RESEARCH.md](docs/TERMINAL_API_RESEARCH.md) — 金融终端 API/MCP 调研
- [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md) — Windows 实测 + macOS 清单
- [docs/ENV.md](docs/ENV.md) — 环境与离线部署（OCR 可选环境）

## 许可

MIT
