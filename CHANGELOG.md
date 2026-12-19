# Changelog

## v0.3.0 (2026-12-19)

**数据源适配器 + 场景演练 + 跨平台 CI（macOS / Windows）**：

- **只读数据源适配器**（`app/providers/adapters.py`，均以环境变量提供凭据、绝不写入日志/数据库）：
  - `tushare`：Tushare Pro HTTP（`bond_basic` → 债券要素；`raw` 调用任意接口）—— 需 `TUSHARE_TOKEN`。
  - `ifind_http`：同花顺 iFinD HTTP（refresh token → access_token 缓存；`real_time_quotation` 快照、`raw` 调用官方函数）—— 需 `ifind_api_refresh_token` / `IFIND_API_REFRESH_TOKEN`。
  - `wind_sdk`：本机 WindPy（`wss` 债券要素/快照、`wsd` 历史收盘）—— 需 Windows + Wind 终端。
  - `choice_api`：本机 EmQuantAPI（`css` 债券要素/快照）—— 需 Choice 终端配套。
  - `akshare`：可选开源库（`bond_china_yield` 收益率曲线、`raw` 调用任意函数）。
- 新接口 `POST /api/providers/query`（`{provider, action, params}`）与 MCP 工具 `provider_query`；`/api/providers` 返回每个数据源的可调用动作清单。上游错误（错误码/网络/鉴权）以中文错误信息原样返回，不伪造数据。
- **场景工作流升级为「演练模式」**：点击场景「开始」后，自动按步骤用各工具内置示例填充并运行（每个工具只跑一次，步骤可重复引用同一工具），打开第一步并显示场景步骤条（当前/已完成/失败、重新演练、退出演练）。需要真实数据时可在工具中替换后重新提交。
- **GitHub Actions CI**（`.github/workflows/ci.yml`）：macOS 与 Windows 两个 runner 执行 103 条单测、平台审计、跨平台 `scripts/smoke_server.py`（临时 `FIW2_HOME`、启动真实服务、调用原生 API 跑 6 个工具）、macOS 启动器 `.command` 语法与 Python 探测、Windows 启动器检查。
- 新测试 `tests/test_providers.py`（24 条，注入假传输/假 SDK，不访问真实网络）：Tushare 字段映射与错误码、iFinD token 获取与错误码、Wind 要素/快照/历史、Choice 要素与错误、AKShare 曲线与 raw、注册表分发。
- 说明：适配器的真实联网调用仍取决于用户本机的终端/账号权限，本仓库测试无法覆盖真实账户返回格式；以 iFinD 为例，官方函数调用请通过 `raw` 按官方 HTTP 手册传 `function` 与 `body`。

## v0.2.0 (2026-12-19)

**13 个工具全部 V2 原生重写**（不再嵌套旧页面 / 不再启动旧子服务）：

- 新引擎 `app/native/`：债券计算器、回购/资金、现金流日历、组合风险、国债期货基差、投标/中标统计、交易要素提取、上市要素整理、结算金额文本输出、WACC 批量计算、境内债制表、投标簿记提取、报价要素生成——全部由本仓库 Python 标准库实现。
- 纯标准库 xlsx 读写层（`app/native/xlsx.py`）：读取上传的 .xlsx / .csv（sharedStrings、inlineStr、多表、日期序列号），生成带表头样式、边框、列宽、冻结首行、整行高亮的 .xlsx。
- 统一原生 UI：13 个工具共用表单/表格编辑/结果指标/结果表格/文本输出/一键复制/文件下载/示例与清空交互；支持浅色/深色，无 iframe。
- 结果自动归档到 `~/.fiw2/exports/` 并在「最近产物」中显示。
- 投标簿记 / 报价要素：截图 OCR 改为 V2 自带 OCR 桥（`app/native/ocr.py` + `ocr_helper.py`）：RapidOCR 文本框 + 内置表格重建（框线检测、跨列表头切分、表头别名映射）；无 OCR 环境时文本/表格路径照常可用。
- 新增 `/api/native/tools`、`/api/native/tool/<id>`、`/api/native/tool/<id>/run`、`/api/native/import`、`/api/native/tool/bidbook/ocr`。
- MCP 桥升级：`list_tools` 返回原生工具；新增 `get_tool_spec`、`run_tool`。
- 新测试 `tests/test_native.py`（56 条，含旧工具基准数值对照、OCR 表格重建、xlsx 往返、导入映射），全套 79 条单测通过。
- 可选 OCR 环境：`python scripts/setup_envs.py --env ocr`（requirements/ocr.txt）。
- 说明：旧工具仓库保持原样、不再被 V2 运行依赖；OCR 仅可能借用带有 RapidOCR 依赖的解释器（或设置 `FIW2_OCR_PYTHON`）。

## v0.1.0 (2026-12-18)

首个公开版本（新仓库 `fixed-income-workbench-v2`，与旧 `fixed-income-workbench` 分离）。

- 全新统一外壳：飞书/Apple 风格设计系统，浅色 + 深色主题，侧栏/顶栏/卡片/命令面板/Toast/响应式；无框架无 CDN。
- 保留 13 个既有工具内核（同级目录，子进程 + 健康检查 + 日志 + 最近产物），不复制源码。
- 本地收件箱（SQLite，`app/storage.py`，`/api/inbox`）与审计日志表。
- 声明式场景工作流（5 个内置场景包，支持 `~/.fiw2/scenarios` 用户包）。
- 数据源能力目录（Wind / iFinD / Choice / Tushare / AKShare / 公开披露 / 内部 API / MCP 桥）与 Provider 协议。
- 本地 MCP 桥（stdio，9 个工具）与 HTTP API。
- 自动更新：启动 + 页面访问 + 手动检查；SHA-256 校验；防路径穿越；暂存 + 下次启动原子应用 + 回滚备份；发布脚本 `scripts/build_release.py`。
- Python 环境解析（共享 env → 工具本地 venv → 旧环境兜底 → stdlib 回退）。
- 23 条 unittest；Windows 实测通过；macOS 静态审计 + 验收清单。
- 文档：README、ARCHITECTURE、UPDATE、TERMINAL_API_RESEARCH、ACCEPTANCE、ENV。
