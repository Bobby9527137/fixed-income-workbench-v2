# Changelog

## v0.5.5 (2026-12-20)

**GitCode 备用更新源（GitHub 不可用时自动回退）**：

- **GitCode 备用仓库**：新增设置 `update.gitcodeRepo`（默认 `Keen-neeK/fixed-income-workbench-v2`，可在设置 → 自动更新中修改或留空禁用）。GitHub API 检查失败时，自动读取 GitCode 最新 Release；GitHub 更新包下载/校验失败时，`stage_update` 也会继续尝试 GitCode 的对应版本归档。
- **独立校验**：GitCode 源码归档与 GitHub 发布 zip 字节不同，不能复用 GitHub SHA-256。GitCode Release 发行说明中写入 `SHA256SUMS: <64位sha>  fiw2-vX.Y.Z.zip` 标记，工作台用该标记校验 GitCode 源码归档；缺少标记时拒绝使用，避免无校验更新。
- **新增发布脚本** `scripts/publish_gitcode.py`：下载 GitCode 对应 tag 的源码归档 → 校验归档结构（`app/main.py`、`VERSION`）→ 计算 SHA-256 → 创建/刷新 GitCode Release 并写入校验标记。后续发布流程：推送 tag 到 GitCode → 运行该脚本（需要 `FIW2_GITCODE_TOKEN`）。
- **凭据隔离**：下载镜像/GitCode 时使用无 GitHub Token 的请求头；GitHub Token 不会发送给第三方镜像或 GitCode。
- **测试**：新增 `tests/test_v055_features.py`（8 条：默认设置、校验标记解析、GitCode release 读取、缺少标记拒绝、GitHub API 失败回退、GitCode 错误信息、下载回退与解包、Token 隔离）；全套单测通过。
- 版本号、安装器默认 tag、文档更新到 `v0.5.5`。

## v0.5.4 (2026-12-20)

**自动更新提速 + 内置教程中心 + 远程协助 + 快速开始一键完整覆盖安装**：

- **自动更新提速**：
  - 服务运行期间后台按 `checkIntervalMinutes` 定时检查并预下载（提前校验/暂存，点击版本号时若已就绪可立即应用）；
  - 优先使用 GitHub Release API 返回的 `asset.digest` SHA-256，省去额外下载 `SHA256SUMS.txt` 的一次网络请求（没有 digest 时回退原校验文件）；
  - 重启助手延迟 1.6s → 0.8s，前端更新轮询 900ms → 450ms，后端版本健康检查 20s → 10s；
  - 新增 `update.mirror` 更新镜像地址（目录/文件/模板，支持 `{asset}`、`{name}`、`{version}`、`{tag}`）：先试镜像并校验同一 SHA-256，失败或不可用自动回退 GitHub；设置页可填写；
  - 修复/增强更新按钮：手动点击版本号或“检查更新”时即使关闭自动应用也会下载并应用更新（`POST /api/update/apply`）；设置页新增“立即更新”按钮；更新过程有明确提示与错误信息。
  - 镜像候选调研见 `docs/MIRRORS.md`（gh-proxy 公共代理、Cloudflare R2、Gitee/GitCode、GitLab/Codeberg、jsDelivr、自建静态/NAS 等）。
- **内置教程中心**：右上角新增「教程」按钮；每次检测到新版本更新后首次打开页面自动弹出教程（按版本记录已读）；覆盖：
  - 13 个原生工具的用途、操作步骤与“打开这个工具”入口；
  - 3 个决策工作流的用途与使用方法；
  - 本地接口列表、数据源 API/凭据/Tushare/iFinD/Wind/Choice/AKShare 环境变量与配置、如何找端口/API、curl 示例；
  - MCP 桥启动与客户端配置 JSON；
  - 远程协助、自动更新与镜像使用方法。
- **内置远程协助（客户端默认 / 主控端本地启用）**：
  - GitHub Release 默认是被协助端（客户端）；「远程协助」页可开启一次性 8 位协助码 + 地址（默认端口 8792，只监听可信局域网/Tailscale；客户端页面必须保持打开并心跳，45 秒无心跳会话失效，最长 30 分钟）；
  - 主控端仅在本地 `~/.fiw2/remote.json` 写入 `{"master": true}`（或 `FIW2_REMOTE_MASTER=1`）后出现「发起协助」面板；输入被协助端地址与协助码打开协助窗口；主控端不监听远程控制入口，客户端无法反向控制主控端；
  - 新增 `app/remote_assist.py`：配对码校验（常量时间比较）、HttpOnly cookie、反向代理到本机工作台（重写 Host/Origin，所有操作在被协助端本机执行）；远程标签页不能调用会话控制/心跳接口；
  - 使用说明 `docs/REMOTE.md`。
- **快速开始一键覆盖安装**：安装器无论旧版本（包括从已安装目录内直接运行），都先把新源码完整复制到临时目录，再整体替换 `~/fixed-income-workbench-v2`；不会残留旧版程序文件；`~/.fiw2` 中的用户数据、导出产物和设置保留不变。安装日志明确提示覆盖范围。
- 修复更新后状态残留：应用成功后更新状态会重新计算 `hasUpdate`，不再残留“发现 vX”提示；非 macOS LaunchAgent 回退路径修正 `apply_pending_update` 接受字符串路径并使用实际监听端口 `FIW2_PORT`，避免自定义端口更新后服务跑到默认端口。
- 新增 `tests/test_v054_features.py`（8 条：镜像 URL 模板、asset digest 优先、手动应用重启、字符串根目录应用与 hasUpdate 重算、远程配对/proxy/cookie/Origin 重写、心跳过期、主控端本地启用），全套 **144 条**单测通过。
- 版本号、安装器默认 tag、文档更新到 `v0.5.4`。

## v0.5.3 (2026-12-20)

**自动更新测试版本**：

- 从 `v0.5.2` 递增版本号到 `v0.5.3`，用于验证另一台 Mac 上的自动更新服务：点击版本号/检查更新后应自动下载校验、通过 LaunchAgent 重启本地服务、页面自动刷新到 v0.5.3，无需重启电脑。
- 功能与 v0.5.2 一致（含 `autoApply` 默认开启、自动重启日志）；本版本主要作为更新目标，无额外业务改动。
- 单元测试 136 条通过；安装器/一行命令默认 tag 更新到 `v0.5.3`。

## v0.5.2 (2026-12-20)

**自动更新可观察性增强（用于手动验证自动更新服务）**：

- `~/.fiw2/updates/auto_restart.log` 现在记录完整流程：调度（mode/old_pid/port）、助手启动、`launchctl kickstart` 返回码、应用结果、停止旧 PID、启动新服务 PID 等时间戳日志，便于手动验证自动更新是否生效。
- 自动应用流程保持不变：`autoApply` 默认开启，macOS 通过 LaunchAgent `kickstart -k` 重启本地服务，`start.py` 应用暂存更新；页面自动刷新，无需重启电脑。
- 版本号更新到 `v0.5.2`（作为手动验证用的新 Release）；单元测试 136 条通过；安装器默认 tag 更新到 `v0.5.2`。

## v0.5.1 (2026-12-20)

**自动更新全自动化：无需重启电脑、无需手动退出/重启工作台**：

- 新增 `update.autoApply` 设置（默认 **开启**）：发现新版后自动下载、校验 SHA-256、暂存，并立即启动后台重启助手：
  - macOS LaunchAgent 已加载时：助手延迟约 1.6 秒执行 `launchctl kickstart -k gui/<uid>/com.bobby.fixed-income-workbench`；新的 `start.py` 进程在导入 app 前应用暂存更新（保留旧版备份与回滚），服务即刻切换为新版本；
  - Windows/Linux/无 LaunchAgent：助手先应用暂存更新，再结束旧服务 PID 并重新启动 `start.py`。
- 前端：设置页新增「自动应用并重启服务」开关；更新胶囊/侧栏/顶部 Banner 在自动更新时显示“正在自动更新…”/“正在自动应用并重启本地服务（无需重启电脑）…”；点击版本号或页面访问触发更新后，前端轮询 `/api/health`，检测到新版本后自动刷新页面；另有每 20 秒健康版本监测，后台更新完成后自动刷新。
- 关闭 `autoApply` 时保持旧行为：只暂存，下次启动/重开生效；原“待重启”文案保留给该模式。
- 更新 `docs/UPDATE.md`（机制、日志 `~/.fiw2/updates/auto_restart.log`、`FIW2_NO_AUTO_RESTART=1` 测试开关）；新增 `tests/test_auto_update.py`（5 条），全套 **136 条**单测通过。
- 安装器与安装教程默认 tag 更新到 `v0.5.1`；下载命令加 `--http1.1` 与自动重试，规避部分网络下 `curl` 的 HTTP/2 framing 错误（Sonoma 实测）。

## v0.5.0 (2026-12-20)

**OCR 多引擎落实：Apple Vision 系统自带 + 开源 RapidOCR，可自动/手动选择、可选安装**：

- **新增 Apple Vision 引擎（macOS 自带，免安装）**：`app/native/ocr_vision.js`（JXA + CoreImage + Vision），通过系统 `/usr/bin/osascript -l JavaScript` 调用 `VNRecognizeTextRequest`（accurate 模式、中英文识别），支持裁剪顶部、缩放、反色、自动对比度等预处理；无需 Python OCR 包、无需 Xcode/CLT、无需联网下载模型。
- **保留并完善 RapidOCR 开源引擎**：RapidOCR（Apache-2.0，开源 PaddleOCR PP-OCR 模型的 ONNX Runtime 版）继续通过可选环境 `scripts/setup_envs.py --env ocr` 安装；`ocr_helper.py` 新增 `grid_only` 表格框线检测模式。
- **引擎自动选择 + 手动可选**：默认 `auto`（macOS 优先 Apple Vision，不可用时回退 RapidOCR；其他平台使用 RapidOCR）；可在 **设置 → OCR 截图识别** 切换 `自动 / Apple Vision / RapidOCR`，或设置环境变量 `FIW2_OCR_ENGINE`（优先级最高）；设置持久化到 `~/.fiw2/settings.json` 的 `ocr.engine`。
- **设置 API / UI 与结果可视化**：`GET /api/settings` 和工具规格的 `ocr` 字段返回 `configured / engine / engines[] / options[] / available / error`；`POST /api/settings` 支持 `{ocr:{engine}}` 校验并保存（auto/vision/rapidocr）；设置页新增 OCR 引擎下拉框、各引擎可用状态与安装提示；投标簿记/报价要素结果返回实际使用的引擎名称与 id。
- **表格识别**：Apple Vision 路径下若检测到可选 RapidOCR 环境，会借用其 OpenCV 做表格框线检测（提高重建准确度）；未安装时按文字坐标聚类重建并提示核对，核心识别仍可用。
- **OCR 全程可选**：没有可用 OCR 引擎时，13 个原生工具、决策工作流及文本/表格路径照常工作；截图识别按钮报明确提示。
- 新增 `tests/test_ocr_engines.py`（10 条：注册表/选择优先级/设置 API/校验/Vision 辅助脚本打包/无框线表格重建），全套 **131 条**单测通过。
- 更新一键安装器（默认 tag `v0.5.0`）与安装教程；Sonoma 实测：`auto` 解析为 Apple Vision，合成表格识别 12 个文本框、表格 4×5 网格、重建 2 行且无警告；强制 RapidOCR 也重建 2 行；`--crop/invert/scale` 预处理路径验证通过。

## v0.4.1 (2026-12-19)

**默认本地应用定为 AppleScript 启动器 + 一键安装器 + 安装教程**：

- 按实际使用体验选定 **AppleScript 启动器 `固收工作台.app`** 为正式本地应用方案（无需 Xcode/CLT、构建最简单、双击即用）；Swift 原生窗口与 pywebview 外壳保留作技术备选对比。
- 新增 `scripts/install_macos.sh` 一键安装器：优先使用本地仓库或自动下载 `v0.4.1` 源码 → 查找 Python 3.10+（缺失时自动下载并安装官方 Python 3.11.9，仅此时需要一次管理员密码）→ 部署到 `~/fixed-income-workbench-v2`（保留用户数据 `~/.fiw2`）→ 生成带内置图标的 `~/Applications/固收工作台.app`（ad-hoc 签名）→ 写入并启动 LaunchAgent `com.bobby.fixed-income-workbench`（登录自启）→ 等待 `/api/health` 通过后打开应用；支持 `FIW2_PORT` / `FIW2_INSTALL_DIR` / `FIW2_APP_PATH` / `FIW2_PYTHON` / `FIW2_TAG` 覆盖。
- 新增根目录 `安装固收工作台.command` 与安装教程 `docs/INSTALL_MACOS.md`（一行终端命令、Release 安装器、源码安装、更新、卸载、常见问题）。Release 新增独立资产 `install-macos.command`（下载 tag 源码包并执行安装器）；终端一行安装命令也使用 GitHub tag 源码包，避开部分网络对 `raw.githubusercontent.com` 的连接重置。
- `scripts/make_local_mac_app.sh` 支持 `--python` 指定解释器、默认使用仓库内置图标 `scripts/assets/fiw2_app_icon.png`，应用版本从 `VERSION` 读取；Swift/pywebview 构建脚本同步从 `VERSION` 读取版本。
- 本机 Sonoma 已使用一键安装器完成 v0.4.1 重装与验证（121 条单测 + 13 工具 + 3 工作流 + OCR）。

## v0.4.0 (2026-12-19)

**决策工作流 + 组合复核 + OCR 环境补齐**：

- **新增决策工作流引擎**（`app/workflows/`，纯标准库规则层 + 原生工具编排），不再只是“把工具按钮串起来”：输入端口 → 自动调用原生工具 → 预置指标卡 → 明示规则核对 → 交易前结论 → 可复制摘要与下一步。
  - `bond_decision` **单券交易决策**：输入债券条款、报价（收益率或净价）、方向、门槛收益率/基准收益率/最低利差、目标久期、资金成本、持有期；自动计算净价/全价/应计、YTM、修正久期、凸性、DV01、票息与资金成本、盈亏平衡变动，追加 -50/-25/0/+25/+50bp 情景；按收益率门槛、持有期收益、久期匹配、基准利差输出“买入关注 / 暂缓观察 / 回避 / 减持卖出复核 / 继续持有观察”。
  - `quote_settlement` **单券报价与结算**：收益率与净价双向换算、应计利息、全价/净价勾稽、结算金额（面额×全价÷100）、未来现金流表与可复制交易要素。
  - `portfolio_review` **持仓风险与调仓复核**：调用组合风险快照计算加权久期、总 DV01、利率情景与评级/行业分布，按目标久期、单券集中度上限、非 AAA 上限输出组合与个券复核提示（减持超限、增配拉长久期、降低低评级敞口等）。
- **新 HTTP API**：`GET /api/workflows`、`GET /api/workflows/{id}`、`POST /api/workflows/{id}/run`；工作流规格含 `ports`（输入/输出端口与 API）与 `research`（依据与来源），可被内部系统或后续数据源适配器直接调用。
- **前端改造**：侧栏“场景工作流”升级为“决策工作流”；流程卡片显示输入/输出端口，表单由后端 spec 动态生成（持仓表支持手工增删与 Excel/CSV 导入）；结果面板显示规则结论、指标卡、核对清单、情景/明细表、可复制摘要、执行链与下一步工具入口；旧版引导式演练折叠保留在页面底部。
- **OCR 补齐**：明确引擎为 **RapidOCR 1.4.4（ONNX Runtime + OpenCV + Pillow，含表格重建）**，非 Apple Vision/Tesseract；`requirements/ocr.txt` 中的依赖在 macOS Sonoma + Python 3.11.9 venv 完成离线 wheelhouse 安装并通过 `ocr_helper.py --check`。截图识别端到端验证见验收记录。
- 清理未使用的旧“tool iframe”样式；`tests/test_workflows.py` 新增 18 条测试，全套 **121 条**单测通过。
- 新增 `scripts/make_local_mac_app.sh`：用系统自带 `osacompile` 生成带自定义图标的本地 macOS `.app` 启动器（ad-hoc 签名，无 App Store、无 Developer ID 证书），自动检查/拉起本地服务并打开工作台；仅本机自用可直接双击。
- 新增另外两种本地应用外壳并实际试做：**Swift 原生 AppKit + WKWebView**（`scripts/make_swift_mac_app.sh` + `scripts/macos_apps/WorkbenchApp.swift`；在 Sonoma 安装 Xcode CLT 15.3 / Swift 5.10 后编译运行，独立原生窗口、自定义菜单与图标）和 **Python pywebview + WKWebView**（`scripts/make_webview_mac_app.sh` + `macos_apps/webview_app.py`；使用 pywebview 5.4 + PyObjC 13.1 离线 wheelhouse，成功创建 1440×920 窗口并加载工作台）。三种外壳与 Safari 添加到程序坞对比见 `docs/LOCAL_APPS.md`，推荐沿用 Swift 原生窗口。
- 文档新增 `docs/WORKFLOWS.md`（固收交易流程/规则调研、可自动化环节、三个工作流设计与公式、API 调用方式、限制与来源）；工作流仅作交易前规则化辅助，不自动下单，不替代信用研究/实时行情/授权限额。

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
