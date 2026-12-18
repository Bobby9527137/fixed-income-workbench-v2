# 金融终端 API / MCP 能力调研与接入预设

> 调研日期：2026-12-18 ｜ 目的：在拿到公司终端/账号前，先弄清楚“接上某个终端/接口后，工作台能多做什么”，并把接入点预留在 Provider 接口与本地 MCP 桥里。
>
> 说明：以下信息来自公开资料与 GitHub 项目（已尽量核对），具体套餐、权限、配额、是否允许本机程序访问，**以公司 IT/合规与终端厂商合同为准**。本工作台默认只读、本机存储、凭据不进日志/不入库。

---

## 1. 结论速览（macOS 优先视角）

| 数据源 | 接入形态 | macOS 可用性 | 对固收助理最有价值的产出 | 接入难度 | 建议 |
|---|---|---|---|---|---|
| 同花顺 iFinD HTTP API | 官方 HTTP（refresh token） | **好（跨平台）** | 行情、基础数据、EDB、公告、组合 | 中 | **macOS 首选** |
| 同花顺 iFinD 本地 SDK（iFinDPy） | Windows 本地 SDK | 差（Windows） | 与 HTTP 类似 | 中 | 有 Windows 终端时备用 |
| 万得 Wind（WindPy / Excel 插件） | Windows 本地 COM SDK | 差（Windows） | 全量债券/估值/EDB/发行/资讯 | 高（需终端+API 授权） | 有终端时作为“权威源” |
| 东方财富 Choice（EMQuantAPI） | 本地 SDK（Win/Linux/macOS） | 可用（需激活） | 行情、专题、EDB | 中 | 作为备选 |
| Tushare Pro | HTTP + Token | 好 | 债券基础/发行（部分需积分）、宏观 | 低 | 无终端时的研究补充 |
| AKShare | Python 开源库/HTTP | 好 | 公告、行情等公开数据 | 低 | 辅助核对，注意稳定性/条款 |
| 公开披露（交易所/中国货币网/中债） | 网页/公告 | 好 | 发行/上市公告、公开统计 | 中 | 需合规确认后只读采集 |
| 公司内部系统 | 内部 API（待定） | 待定 | 持仓、委托、成交、客户 | 高（审批） | 先只读、最小权限 |

**两条路线**：
1. **当前无账号**：手工输入 / Excel / 剪贴板收件箱 + 本地 13 个工具内核（已完成）。
2. **有终端之后**：实现对应的 `Provider`（只读）→ 场景包直接消费标准化数据 → 本地 MCP 暴露给 AI 助手。

---

## 2. 同花顺 iFinD

### 2.1 HTTP API（推荐先申请）

- 官方量化接口站：`https://quantapi.51ifind.com/`（帮助中心有部署/鉴权说明）。
- 鉴权：以 **refresh token** 换取 access token（社区 MCP 适配器使用环境变量 `ifind_api_refresh_token` / `IFIND_REFRESH_TOKEN`；凭据由用户自行注入，工具不代管）。
- 常见能力（函数/端点语义，具体名称以官方当前文档为准）：
  - `THS_BD`：基础数据/财务（**一次一个指标**，日期 `YYYYMMDD`）
  - `THS_DS`：日期序列（基本面/财务时间序列，**一次一个指标**，日期 `YYYY-MM-DD`）
  - `THS_HQ` / `THS_HF`：历史行情（日/周/月/年、分钟级）
  - `THS_RQ`：实时行情（最新 tick）
  - `THS_SS`：日内快照（盘口）
  - `THS_DateQuery` / `THS_DateOffset`：交易日查询/偏移
  - 宏观 EDB、公告分类、配额/错误码、PMS 组合管理（11 个操作，含写入操作，需明确确认）
- 官方还发布了「HTTP API Skill」包（`ifind-data-api`），社区适配器会随构建下载并校验 SHA-256。
- **社区 MCP**：`tellok/ifind-http-mcp`（stdio MCP 适配器）：
  - 主 HTTP 接口位于 `/api/v1/`；覆盖标的/板块/指标检索、公告分类、财务 PIT、配额、交易日等；
  - 普通鉴权用 refresh token 内存换 access token 并缓存；强制换发/写组合/提交反馈需用户确认；
  - 分页与不静默截断；支持 MCP `skills/list` / `resources/read`。
  - 这意味着：**如果公司允许，可以直接把 iFinD 官方 HTTP API 接进我们的 Provider；或者把它的 MCP 配到 DSH 里让 AI 调用。**

### 2.2 本地 SDK（iFinDPy）

- 随 iFinD 桌面终端安装的 Python 接口（`THS_iFinDLogin` 等）；典型约束：一次一个指标、日期格式不同、需要终端登录态。
- Windows 专属，macOS 不适合作为主路线。
- 相关社区资料：`georgegaohong-maker/ifind-local-sdk-skill`（记录了一些官方文档没写的参数坑）。

### 2.3 接上之后能做什么（我们的预设）

| 工作台能力 | 说明 |
|---|---|
| 债券基础信息 | 代码/简称/发行人/期限/票面/评级/到期日 |
| 估值与收益率曲线 | 中债/中证估值、到期/即期/曲线点位 → 组合风险/持有期情景 |
| 行情与成交 | 现券/回购/期货实时或历史 → 报价参考、日终估值 |
| 发行与公告 | 待发行、招标结果、上市公告 → 一级投标/待发行播报（自动预填） |
| 组合管理 | 组合持仓/盈亏（只读优先；写操作必须人工确认） |
| 宏观 EDB | 资金面、利率、通胀等 → 晨报/复盘 |

---

## 3. 万得 Wind

- 数据覆盖：股票、债券、基金、宏观、行业、ESG、资讯等；固收常用的有债券估值、收益率曲线、发行承销、公告、EDB。
- 接入形态：
  - **WindPy**：Python 量化接口（WSD/WSQ/WSS/WSET/EDB 等），依赖本机 Wind 终端；**Windows COM 组件，非跨平台**。
  - **Wind Excel 插件**：在 Excel 中取数（人工/半自动）。
  - 其它企业级数据接口/API（需商务合同与终端授权）。
- **权限**：需要 Wind 金融终端账号并开通对应 API 权限；账号/权限由公司管理，**个人工具不保存、不共享账号**。
- **社区 MCP**：`QmQsun/Wind-MCP`（MIT）：
  - 23 个 tools + 1 个 resource，覆盖市场数据、基本面、宏观、筛选、预测、组合管理、日期工具；
  - 官方 README 明确 **Windows only（WindPy 是 Windows COM-based）**；
  - 可作为“若公司在 Windows 上给 Wind 权限”时的现成参考实现（或直接配到 DSH）。
- macOS 现实：WindPy 不可用；如果公司只有 Windows Wind 终端，可让工作台跑在 Mac 上、通过**导出的 Excel/CSV**或另一台 Windows 的桥接服务间接获取数据。

### 接入后的预设

| 场景 | Wind 数据用途 |
|---|---|
| 一级投标/簿记 | 发行计划、招标结果、承销统计、待发行列表 |
| 二级报价/成交 | 现券行情/成交、估值、资金价格 |
| 日终持仓/风险 | 估值、久期、DV01、曲线、评级 |
| 晨报/复盘 | 收益率曲线变动、资金面、宏观日历、公告摘要 |

---

## 4. 东方财富 Choice

- **EMQuantAPI**：Choice 终端配套的量化数据接口；官方下载地址 `http://quantapi.eastmoney.com/`。
- 平台：Windows / Linux / **macOS**（64 位，需 gtk+3.0 环境用于激活工具）；需绑定手机号并激活，且需 Choice 终端/量化接口授权。
- 能力：快照（css）、序列（csd）、专题统计（ctr）、宏观（cec）、资讯等（以套餐权限为准）。
- 未查到成熟的官方 MCP；可用 Python 适配器包进我们的 Provider，再由本地 MCP 暴露。
- 参考：`linxinloningg/EMQuantAPI`（安装激活与调用范例）。

---

## 5. 无终端时的公开/免费来源

| 来源 | 说明 | 注意 |
|---|---|---|
| Tushare Pro | 社区金融 API；债券基础/发行（部分接口有积分门槛）、日线、宏观；社区有 FinanceMCP 等 MCP 实现 | 需 Token；核对数据来源与版权 |
| AKShare | 开源公开数据聚合库（有 `aktools` 等 HTTP/MCP 封装） | 依赖上游网页稳定性；**采集前确认网站条款与公司合规** |
| 交易所公告 | 上交所/深交所/北交所 债券发行/上市公告 | 公开信息，仍建议先经合规确认只读采集 |
| 中国货币网 CFETS | 银行间公告、公开统计 | 同上 |
| 中债估值中心 | 中债估值/收益率曲线公开部分 | 多数深度数据需授权 |

> 原则：只做合法、被允许的访问；不绕过付费墙、不爬取终端界面、不共享账号。

---

## 6. 公司内部系统（预留）

常见可对接系统（具体以公司实际为准）：交易/OMS、持仓/估值、资金/回购、CRM/对手方、内部数据平台、OA/邮件/企业微信。  
接入方式（优先级从高到低）：
1. 公司正式开放的只读 HTTP/消息 API（OAuth/Token/内网证书）；
2. 公司数据平台导出的文件（Excel/CSV/定时落盘）；
3. 屏幕/剪贴板辅助（仅在合规允许且无 API 时使用）。

预设：
- 只读、最小权限、审计日志；
- 凭据只保存在本机受保护存储（环境变量/系统凭据），**绝不写进代码库或 prompt**；
- 所有外部数据落盘前标记来源与时间，方便复核。

---

## 7. 社区 MCP 参考清单（GitHub 实测可搜到）

| 项目 | 形态 | 备注 |
|---|---|---|
| `QmQsun/Wind-MCP` | WindPy MCP | Windows only；23 tools + 1 resource |
| `tellok/ifind-http-mcp` | iFinD HTTP API MCP | stdio；refresh token；含官方 Skill 资源 |
| `eitazhou10/opencode-for-financial-services-cn` | 插件合集 | 63 个 A 股 Skills + 4 个数据服务器（AkShare/iFind/Wind/财经新闻） |
| `aktools` / `akshare_mcp_server` | AKShare HTTP/MCP | 公开数据；稳定性看上游 |
| `FinanceMCP` / `stock-mcp` | Tushare/Binance 等 | 股票/基金/债券/宏观等（视实现） |

我们的定位：**不依赖某个第三方 MCP 才能用**；工作台自带本地 MCP 桥（`python -m app.mcp_server`），外部终端 MCP 可作为“数据源”接入（在 DSH 里注册，或由 Provider 适配其 API）。

---

## 8. 关键问题清单（向公司 IT/合规/带教确认）

1. 公司实际使用哪套终端：Wind / iFinD / Choice / 内部平台？是否已给实习生/助理开通？
2. 是否允许个人编写的本地工具（只读）调用终端 API/本地 SDK？需要走什么审批？
3. 是否允许把数据临时落到本机？保存期限、脱敏、销毁要求？
4. 交易/持仓/客户数据能否进入个人电脑？是否只允许公司设备/内部网络？
5. 是否需要给工作台做内网部署/代码审计/签名？可否申请一个内网只读 API？
6. 量化接口的套餐/配额/并发限制（iFinD 配额、Wind API 权限）？
7. 账号凭据由谁持有、如何轮换、是否禁止写入任何本地文件？

> 回复记录到 `docs/ACCESS_CHECKLIST.md` 或本文件附录。

---

## 9. 已预留的接入点（本仓库）

- `app/providers/protocols.py`：`BondInfoProvider` / `MarketDataProvider` / `IssuanceProvider` / `PositionProvider` / `NewsProvider` 接口与数据模型。
- `app/providers/registry.py`：能力目录与状态探测（环境变量/模块/平台），前端「数据与接口」页直接展示。
- `app/providers/`：后续每接一个终端新增一个适配器（如 `wind.py`、`ifind_http.py`、`choice.py`），在 registry 注册即可；场景包和 UI 无需改动。
- `app/mcp_server.py`：本地 MCP 桥，已暴露 workbench_state / list_tools / start_tool / stop_tool / list_scenarios / list_providers / inbox_add / inbox_list / update_check；后续可加 `market_data_query` 等数据工具。
- `app/scenarios/*.json`：声明式场景包（工具步骤 + 产出物），周一拿到真实任务后直接加 JSON 即可。

---

## 10. 参考链接

- 万得官网：https://www.wind.com.cn/portal/zh/Home/index.html
- Wind MCP（社区）：https://github.com/QmQsun/Wind-MCP
- 同花顺 iFinD 量化接口：https://quantapi.51ifind.com/
- iFinD HTTP API MCP（社区）：https://github.com/tellok/ifind-http-mcp
- iFinD 本地 SDK skill 资料（社区）：https://github.com/georgegaohong-maker/ifind-local-sdk-skill
- Choice 量化接口：https://quantapi.eastmoney.com/
- EMQuantAPI 调用范例（社区）：https://github.com/linxinloningg/EMQuantAPI
- Tushare：https://tushare.pro/ ；AKShare：https://akshare.akfamily.xyz/
- GitHub 检索关键词：`wind mcp`、`ifind mcp`、`emquantapi`、`akshare mcp`
