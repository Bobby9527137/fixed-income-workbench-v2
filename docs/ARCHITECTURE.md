# 架构说明（固收工作台 V2.1 · 原生工具）

## 1. 分层

```
┌─────────────────────────────────────────────────────────────────────────┐
│ 表现层  app/web/（原生 SPA：index.html + style.css + app.js）            │
│         壳：侧栏/顶栏/命令面板/深色主题/更新提示                          │
│         原生工具页：统一表单 → 指标 → 结果表 → 文本输出 → 复制/下载         │
├─────────────────────────────────────────────────────────────────────────┤
│ 接口层  app/server.py（HTTP API /api/native/*） + app/mcp_server.py（MCP）│
├─────────────────────────────────────────────────────────────────────────┤
│ 原生工具层  app/native/（13 个工具全部在本仓库实现，纯 Python 标准库）      │
│   bondtable  bidbook  quoteline  settlement  trade  listing  bidstats    │
│   bondcalc   futures  repo       cashflow    portfolio  wacc             │
│   common.py  xlsx.py  import_table.py  ocr.py  ocr_helper.py  mapping    │
├─────────────────────────────────────────────────────────────────────────┤
│ 基础服务  storage.py（SQLite 收件箱/审计/产物） · updater.py · providers/  │
│           scenarios/ · paths.py · config.py · envs.py                     │
├─────────────────────────────────────────────────────────────────────────┤
│ 可选外部依赖  仅 OCR 需要额外解释器（RapidOCR+Pillow+numpy+OpenCV）        │
│               通过 subprocess + stdin/stdout JSON 调用 ocr_helper.py       │
└─────────────────────────────────────────────────────────────────────────┘
```

**与旧版的关系**：V2.1 之前的外壳通过子进程启动同级旧工具仓库并 iframe 内嵌；自 v0.2.0 起 13 个工具全部在 `app/native/` 原生重写，前台不再使用 iframe、不再启动旧子服务、运行期不依赖旧仓库。旧工具仓库保持原样，仅作行为基准参考。旧 `config.py / envs.py / manager.py / tools.json` 与 `/api/tools/*` 保留为兼容层（前台不再使用）。

## 2. 原生工具模块契约

每个 `app/native/<tool>.py` 提供：

- `SPEC`：`{id, name, en, desc, group, priority, icon, intro, submitLabel, sections:[{title, desc?, fields:[...]}], notes?, action?}`
- `defaults() -> dict`、`sample() -> dict`、`run(payload) -> result`

字段类型（前端统一渲染）：

| type | 说明 |
|---|---|
| `text` / `textarea` / `number` / `date` | 基础输入；`date` 用原生日期控件（YYYY-MM-DD） |
| `select` | `{options:[{value,label}], default}` |
| `bool` | 开关（复选框） |
| `table` | 可编辑表格行，`columns:[{key,label,type,aliases?}]`；`import:true` 时支持 Excel/CSV 导入；`default_rows` |
| `file` | 单文件（`.xlsx/.csv`）→ `{name, base64}` |
| `image` / `images` | 单张/多张图片 → `{name, base64}` / `[{...}]` |

结果格式（统一渲染）：

```json
{"ok": true, "metrics": [{"label","value","unit"}], "tables": [{"title","columns","rows","note","highlight_rows"}],
 "textBlocks": [{"title","text","copy"}], "text": "…", "warnings": ["…"], "outputs": [{"name","mime","base64"}], "saved": ["…"]}
```

失败时：`{"ok": false, "error": "中文错误信息"}`（HTTP 仍 200，由前端统一展示红色提示；参数读取异常/未知工具返回 400/404）。

注册表：`app/native/__init__.py` 的 `_MODULES` 顺序即“全部工具”页顺序；`list_tools()`、`get_tool_spec()`、`run_tool()`、`sample_tool()` 为统一入口。

### 工具实现要点

- **settlementtext**：`Decimal` 精确计算；只抓「买入总额」后紧邻数字；≥1亿 4 位小数亿元、<1亿 2 位小数万元；有效数字不足 5 位自动补位。
- **listing**：NFKC 归一化 → token 特征分类 → 锚点（出给/卖给/→）买卖双方 → 联系人识别 → 交叉校验（请求对象/机构不一致提示）→ 固定模版渲染。
- **bondcalc**：`coupon_schedule`、`accrued_interest`、`dirty_price`、`ytm_from_clean`（二分 200 次）、`risk_metrics`（数值微分）、`carry_roll`；与旧工具箱同口径。
- **futures / repo / cashflow / portfolio / bidstats / trade**：沿用已确认口径（与旧工具箱数值对照一致），日期/数值由 `common.py` 统一解析，空行跳过并给提示。
- **wacc**：逐行独立 `compute_one`（支持 `E+D` / `D/E` / 混合推算、`Re` 优先、CAPM、三种 pct_mode、Tc∈[0,1] 校验）；`run` 逐行捕获异常，输出成功表 + 跳过表 + 原因 + xlsx/csv。
- **bondtable**：映射配置 `bondtable_mapping.json`（地方债 35→11、信用债 52→11）；自动定位表头行（前 10 行命中数最多）；同名工作表/文件识别债种（含别名 地方政府债→地方债、商金债→信用债）；清洗函数 date/time/deadline/period/rating/first_nonempty/keep_text；发行量保留原精度；地方债按发行日稳定升序（空最后）、关键词整行标黄不置顶；播报文本 `make_local_text`（同日同地区合并、4 位小数、期限升序去重）与 `make_credit_text`（每券一行、金额去尾零）。
- **bidbook**：文本行解析（时间前缀/区间/期限/规模/评级/簿记安排/简称）、简称归一化与强过滤（年份/品种/期数不一致记 0 分）、模糊匹配（difflib SequenceMatcher + 子串加分）、一对一分配、边际数据窗口解析（标签优先、范围取上限、日期不误判、黑名单拒绝整段簿记文本）、离群提示、时点判断（17:30/17:40/17:50/18:00）、固定文案（缺项写「待定」并附来源说明）。
- **quoteline**：交易行文本各字段提取（期限/代码/简称/公募私募/OFR 价格/带量/评级/中债估值/票面，注意不读中证估值与日期）、OCR 字段提取（标签→下方或右侧取值、标题行定位）、合并优先级（文本优先：term/code/name/price/volume；截图优先：offering/rating/cbt/coupon）、固定报价行拼装与冲突提醒。

## 3. Excel/CSV 层（`app/native/xlsx.py`）

- 读 `xlsx`：`zipfile + ElementTree`，支持 sharedStrings、inlineStr、布尔、数值、多表、稀疏单元格；公式单元格读取缓存值 `<v>`；不解析样式/合并单元格（老 .xls 不支持，会给出转为 .xlsx 的中文提示）。
- 写 `xlsx`：`zipfile` 手工生成 OOXML，7 个 cellXfs 样式（表头加粗填色居中、正文边框、黄色高亮行、0.00 数字格式等）；冻结首行；列宽估算（CJK 按 2 宽）；`number_format: "0.00"` 列写数值；字符串 inlineStr。
- CSV：`utf-8-sig/utf-8/gb18030/latin-1` 解码尝试；数值自动识别。
- 日期：读入的 Excel 日期序列号在 common.parse_date_any 中按 1899-12-30 纪元转换；bondtable 的日期函数直接处理序列号/字符串。
- 导入映射（`import_table.py`）：前 15 行内按别名匹配找最佳表头行；逐行转类型（number/date/text）；找不到表头则按列顺序导入并提示核对；缺失列提示。

## 4. OCR 桥（可选）

- `app/native/ocr.py`（标准库侧）：选择带依赖的 Python：`FIW2_OCR_PYTHON` → `<FIW2_HOME>/runtime/envs/ocr/{Scripts/python.exe,bin/python3}` → 旧 bidbook_tool `.venv*`（仅开发便利）→ `sys.executable`；`--check` 探测并缓存。
- `app/native/ocr_helper.py`（在 OCR 解释器中运行）：Pillow 打开图片 → 可选顶部裁剪/反色/自动对比/缩放 → RapidOCR 得文本框 → OpenCV 阈值 + 形态学检测表格横竖线（`grid: {rows, cols, bbox}`）。
- `bidbook.ocr_table`：一图多张 → OCR → `table_rows_from_ocr`（框线切格/按文字聚类回退；跨列 OCR 表头框按字符位置比例切分到列；表头别名模糊匹配；数据行取债券代码/简称/边际利率/全场倍数/边际倍数，缺失列用行内数值列从右往左兜底）；输出可编辑表格行。
- `quoteline.ocr_quote_fields`：仅顶部 32% 裁剪；首遍缺失关键字段时做一次反色+自动对比度（宽度<1400 放大 2 倍）补充；字段由标签/标题行提取。
- 未安装 OCR 时：接口返回 OCR 不可用标记；UI 显示提示；bidbook 仍可手填截图表格数据或只用文本，quoteline 仍可用交易行文本。

## 5. 数据与服务

- SQLite（`~/.fiw2/data/workbench.db`）：`meta / inbox / audit_log / instruments / artifacts`。
- 产物：每次成功运行生成的 `outputs` 由 server 写入 `~/.fiw2/exports/<时间戳>_<文件名>` 并登记 artifacts；`/api/files/recent` 返回 artifacts（无则回退旧最近产物）。
- 场景工作流：`app/scenarios/*.json`（5 个内置）与 `~/.fiw2/scenarios/*.json`。前台「开始」进入**演练模式**：按步骤去重各工具，对每个工具用 `sample()` 填充表单并调用原生运行 API，把结果暂存在前端状态；工具页顶部显示场景步骤条（当前/已完成/失败、重新演练、退出演练）。真实任务时在工具内替换数据重新提交即可；场景步骤到步骤之间不做自动数据换算。
- 数据源适配器（`app/providers/adapters.py`，只读、显式动作）：`TushareAdapter`（Tushare Pro HTTP，`TUSHARE_TOKEN`）、`IFindHTTPAdapter`（refresh token 换 access_token 并缓存，`raw` 透传官方函数，`snapshot` 调 `real_time_quotation`）、`WindAdapter`（本机 WindPy，`wss/wsd`）、`ChoiceAdapter`（本机 EmQuantAPI，`css`）、`AkShareAdapter`（可选 akshare 库，`bond_china_yield` / `raw`）。统一入口 `query_provider(provider, action, params) -> ProviderResult`；`POST /api/providers/query` 与 MCP `provider_query` 暴露，所有错误以 `{ok:false, error}` 返回。`/api/providers` 的 `queryable`/`actions` 说明每个来源可调用的动作。凭据只从环境变量读取、不落盘；测试注入假传输/假 SDK。
- 自动更新：`app/updater.py` + `start.py`；只替换 `app/` 与 `VERSION`，不覆盖 `tools.json`、启动器、用户数据与 `~/.fiw2/scenarios`。详见 `docs/UPDATE.md`。

## 6. 安全模型

- 仅绑 `127.0.0.1`；Host 必须回环；写请求校验 Origin（若存在）；无 CORS；静态资源防目录穿越。
- 上传文件只做内存解析，不执行其中的宏/公式；`.xls` 拒绝并提示另存为 `.xlsx`；zip 仅在更新时处理并防穿越。
- 工具运行均为本地纯函数/本地文件读写，除更新检查外无网络请求。
- 凭据只经环境变量读取，不写日志/数据库/代码。

## 7. 前端

- hash 路由：`#/home`、`#/tools`、`#/tool/<id>`、`#/scenarios`、`#/data`、`#/settings`。
- 原生工具页：`renderNativeWorkspace()` → 异步加载 spec → `renderNativeForm()`（schema 渲染 + 表格编辑/导入/文件/图片）→ `runNativeTool()` → `renderNativeResult()`（指标卡/提示/文本块/结果表/下载）。
- 表格行内编辑直接写 `S.forms[toolId]`；添加/删除行、导入、图片选择后局部重绘表单；结果独立渲染。
- 设计令牌与深色主题同 v0.1；新增原生工具组件样式（`.native-layout/.field-grid/.edit-table/.metric-grid/.result-table/.output-block` 等）。
- 轮询 `/api/state` 每 60 秒只刷新更新提示；页面加载时按设置触发更新检查（服务端节流）。

## 8. 已知限制

1. `.xls`（旧二进制）不支持，需另存为 `.xlsx`；`.xlsx` 读取忽略单元格样式与合并单元格（表头/数据为常规行）。
2. 截图 OCR 的精度取决于截屏质量与 RapidOCR；无框线表格走文字聚类回退，需人工核对表格行。
3. bidbook 的简称匹配用 difflib 代替 rapidfuzz（算法近似，阈值语义一致）；极端 OCR 错字可能需要手动在表格/文本里修正。
4. WACC 的 Excel 导入采用“表头别名 + 行列映射到统一表格”的方式（先在 UI 显示可编辑行），不自动推断复杂多行标题结构之外的表头逻辑；可在表格中直接修改。
5. 数据源适配器的真实联网行为需用户本机的终端/账号验证（本仓库测试使用假传输/假 SDK）。例如 Tushare 的 `bond_basic` 字段映射、iFinD 官方函数入参需按账户实际返回核对；iFinD `raw` 可直接传官方 HTTP 手册中的 `function` 与 `body`。WindPy/EmQuantAPI 仅支持 Windows 本机已安装终端；AKShare 需自行安装并联网。
6. 场景演练使用各工具内置示例自动填充/运行，不代表真实业务流程的自动取数或跨工具数据换算。

## 9. 跨平台验证与 CI

- GitHub Actions（`.github/workflows/ci.yml`）：`macos-latest` 与 `windows-latest`、Python 3.11 上执行：103 条单测、`scripts/audit_platform.py`、`scripts/smoke_server.py`（临时 `FIW2_HOME`、禁用更新检查、启动真实服务、校验原生工具数并运行 6 个原生工具）。macOS 额外执行 `.command` 的 `bash -n` 与 `./启动工作台.command --version`（用 setup-python 的 python3 覆盖 PATH）；Windows 额外检查 `.bat` 存在与 `start.py --version`。
