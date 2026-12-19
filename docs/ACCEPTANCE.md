# 验收记录

> 仓库：`Bobby9527137/fixed-income-workbench-v2` ｜ 平台：macOS 为优先目标，Windows 全流程实测（当前工作机为 Windows）。

## v0.3.0（2026-12-19）— 数据源适配器 · 场景演练 · 跨平台 CI

### 自动化与 CI

- **GitHub Actions CI（run 50415185058，main 分支）全部成功**：
  - `macos-latest · Python 3.11`：✓ 103 条单测、平台审计、`scripts/smoke_server.py`（临时 FIW2_HOME 启动真实服务、13 个原生工具、运行 6 个工具）、macOS 启动器检查（`bash -n 启动工作台.command` 与 `PATH` 注入后 `./启动工作台.command --version`）。
  - `windows-latest · Python 3.11`：✓ 同上（103 条单测、审计、服务烟测、启动器检查）。
  - 首次 CI（run 50414848558）macOS 成功、Windows 失败：`scripts/audit_platform.py` 在 cp1252 控制台打印中文导致 `UnicodeEncodeError`。修复：`scripts/{audit_platform,build_release,check_update,setup_envs,smoke_server}.py` 启动时把 stdout/stderr 重配为 UTF-8（`errors="replace"`），并在 ci.yml 顶层设 `PYTHONIOENCODING: utf-8`；重跑全绿。
- 本地 Windows：Python 3.14 与 3.11 均 `Ran 103 tests … OK`；`audit_platform.py` PASSED；`smoke_server.py` SMOKE OK。
- 新测试：`tests/test_providers.py` 24 条（假传输/假 SDK，无真实网络）：Tushare 字段映射/错误码/缺 token/raw、iFinD token 交换与 access_token 头/raw/上游错误码/缺 refresh_token、WindPy 要素/快照/历史/ErrorCode、Choice 要素/快照/错误、AKShare 收益率曲线/raw/未知函数、注册表分发与不支持来源的失败结果。
- 浏览器实测（Playwright/Chrome，1480×960，服务 v0.3.0）：首页场景卡「开始」→ 自动完成 3/3 步（bidbook 两步共用同一工具仅运行一次、bidstats），打开第一步显示结果与场景步骤条；步骤可点击切换；「退出演练」后步骤条消失；控制台 0 错误。截图：`tmp/fiw2-native-shots/scenario-rehearsal.png`、`scenario-step2.png`、`data.png`。
- `/api/providers`：5 个适配器暴露 `queryable=true` 与 `actions`；当前本机无凭据时状态：`tushare`/`ifind_http`=needs_auth，`wind_sdk`/`choice_api`/`akshare`=not_installed。
- `/api/providers/query` 实测错误路径：`manual` → 「没有可调用的适配器」；`tushare` 缺 token → 「未配置 TUSHARE_TOKEN」；`ifind_http` 不支持的动作 → 列出可用动作。返回结构 `{ok:false, error}`，未伪造数据。

### 本轮仍未验证 / 后续

1. 数据源适配器的**真实联网调用**（Tushare 账户、iFinD refresh token、Wind/Choice 终端、akshare 安装）未在本机执行——无账号/终端。代码路径已用假传输/假 SDK 锁定；真实调用需用户在本机配好环境变量后，通过设置/API/MCP 验证返回字段。
2. macOS 的**人工 UI 走查**仍建议在 Mac 上按 §4 清单点一遍（CI 已覆盖 macOS 运行时、单测、服务烟测与 `.command` 启动器 `--version`，但未在 macOS 上跑浏览器 UI）。
3. 旧 `.xls` 不支持；场景演练使用内置示例，不代表真实取数或跨工具数据换算。

---

## v0.2.0（2026-12-19）

> 平台：macOS 为优先目标，Windows 全流程实测（当前工作机为 Windows）；macOS 真机清单见 §4。

## 1. v0.2.0 变更要点

- 13 个工具全部在 `app/native/` **原生重写**（统一表单/表格/结果/复制/导出交互），前台不再嵌套旧页面、不再启动旧子服务、运行期不依赖旧工具仓库。
- 新 xlsx 读写层（纯标准库）、表格导入（表头别名映射）、结果指标卡/结果表/文本块/下载组件、产物自动归档。
- bidbook / quoteline 截图 OCR 改为仓库自带 OCR 桥（RapidOCR 文本框 + 内置表格重建/跨列表头切分）。
- MCP 桥新增 `get_tool_spec` / `run_tool`，`list_tools` 返回原生工具。

## 2. Windows 实测

### 2.1 自动化

| 项 | 结果 |
|---|---|
| `python -m unittest discover -s tests`（3.14） | **Ran 79 tests … OK** |
| `py -3.11 -m unittest discover -s tests` | **Ran 79 tests … OK** |
| `python scripts/audit_platform.py` | **PASSED**（新增加 `app/native` 13 工具注册表检查；legacy 目录缺失不再视为问题） |
| `python scripts/build_release.py` | 生成 `dist/fiw2-v0.2.0.zip` + `SHA256SUMS.txt` |

覆盖：既有 23 条（配置/环境/更新/服务/MCP/发布） + 新 56 条 `tests/test_native.py`：与旧工具基准一致的数值（债券定价、YTM 往返、久期、DV01、持有期、回购、现金流、组合 DV01、期货 IRR、投标统计、交易提取、WACC 多路径/异常行跳过）、结算金额 6 条对照与样例逐字、上市要素样例逐字与乱序排版、境内债制表清洗（日期序列号/时间补零/期限/评级合成/排序/标黄/播报文本）、投标簿记匹配/待定/范围上限/黑名单/时点、报价要素字段与拼装/OCR 字段提取（合成框）、OCR 表格重建（含跨列表头框切分）、xlsx 往返/CSV/导入映射（别名与位置回退）、文件重命名/表字段空行忽略。

### 2.2 真实服务与原生工具链路（`http://127.0.0.1:8790`，v0.2.0）

- `GET /api/health` → `{"ok":true,"version":"0.2.0","platform":"windows"}`；`/api/state` nativeTools=13；`/api/native/tools` 13 个。
- 通过浏览器（Playwright/Chrome，1480×960）实测：
  - 首页、全部工具（13 张原生卡片）、设置、深色主题：控制台 0 错误；截图见 `tmp/fiw2-native-shots/`（home / tools / bondcalc / bondtable / wacc / bidbook-ocr / bidbook-result / quoteline / settings / bondcalc-dark）。
  - **债券计算器**：点「示例」自动运行 → 结果指标卡：净价 101.7595、全价 101.8828、应计 0.1233、到期收益率 2.3000%、修正久期 8.7316、未来现金流 10 行；下载按钮可用；结果与旧工具箱基准一致。
  - **境内债制表**：点「示例」（生成含地方债/信用债两表的 xlsx）→ 2 张标准表（11 列）、2 段待发行播报（地方债/商金债）、4 个输出文件（xlsx×2 + txt×2）。
  - **WACC**：示例 5 行 → 成功 4 / 跳过 1（缺 Rd），结果表 16 列，指标卡含平均/最低/最高 WACC。
  - **投标簿记提取（真实 OCR）**：上传旧测试样图 `bidbook_tool/tests/sample_table.png` → 点「识别截图并提取表格」→ 识别 4 行（26武清经开MTN007/008/009、26天津城投CP001），表格可编辑（20 个单元格输入）；填入 4 行债券文本 → 生成 4 行文案，首行：`【1.3-2.3】26武清经开MTN007，2Y，1.5亿，AA+；目前边际1.81%，全场倍数1.77倍，边际倍数2.00倍`，与旧样图期望一致。  
    - 实测发现并修复：OCR 把两个窄列表头识别成一个跨列文字框，导致「全场倍数」列错位（取成 10.00）；修复为按跨列文字框的字符水平位置切分匹配表头，重测全对（1.81 / 1.77 / 2.00；1.87 / 1.55 / 1.40；1.95 / 2.30 / 3.10；2.15 / 1.20 / 1.00）。
  - **报价要素生成（真实 OCR）**：交易行文本 + `quoteline/sample.png`（该样图仅有标题条）→ 输出 `3D 012681631.IB 26济南城建SCP004 公募 --/1.80* --/3000w --/-- 昨日中债 -- 票面 -- 3000w`，截图提供代码/简称/公募，交易行提供期限/价格/带量，符合优先级规则。
- 服务端 OCR 可用性：`/api/native/tool/bidbook` 返回 `ocr.available=true`（本机借用已装 RapidOCR 的旧 `.venv-lite` 解释器；新机器用 `scripts/setup_envs.py --env ocr` 或 `FIW2_OCR_PYTHON`）。

### 2.3 自动更新

- v0.1.0 时的真实 Release 检查/下载/SHA-256 校验/暂存已验证；v0.2.0 发布后 `POST /api/update/check` 应返回 `latest=0.2.0, hasUpdate=false, error=null`。
- 应用/回滚路径由单测覆盖（`test_apply_pending_update_end_to_end` / `test_apply_pending_ignores_older_version` / `test_safe_extract_rejects_traversal`）。

## 3. 已知问题 / 后续

1. **macOS 真机运行**尚未在 Mac 上执行（当前工作机为 Windows）——见 §4 清单。
2. 旧 `.xls` 不支持（提示另存为 `.xlsx`）；xlsx 读取不解析样式/合并单元格。
3. 截图 OCR 依赖 RapidOCR 模型；无框线表格走文字聚类回退，需要人工在可编辑表格里核对。
4. WACC 的 Excel 批量导入按「表头别名 + 行转表格」处理，不自动重建旧工具里的多表头/多工作表映射 UI；导入后可在表格里调整。
5. 场景工作流仍为引导式（打开对应原生工具），未实现自动填充/串联执行。
6. 终端数据源（Wind/iFinD/Choice/Tushare/AKShare）仍只有协议与能力目录，未实现真实适配器。

## 4. macOS 验收清单（需在 Mac 上执行）

```bash
cd fixed-income-workbench-v2
chmod +x 启动工作台.command
xattr -dr com.apple.quarantine . 2>/dev/null || true

python3 scripts/audit_platform.py          # 期望 PASSED（原生工具 13 个）
python3 -m unittest discover -s tests -v   # 期望 OK（79 条）

./启动工作台.command --no-browser          # 打开 http://127.0.0.1:8790
# 首页 / 全部工具 / 深色 / 命令面板 / 设置
# 任选 3 个工具点「示例」：bondcalc、bondtable、wacc —— 检查指标卡/表格/播报/下载

# 可选 OCR（截图识别）：
python3 scripts/setup_envs.py --env ocr     # 建议 Python 3.11/3.12
# 重启工作台 → 设置页确认「RapidOCR 可用」→ bidbook 上传样图 → 识别 → 生成（应得 4 行）
```

静态审核结论（`audit_platform.py` 通过）：`.command` LF+`#!/bin/bash`+python3；`.bat` 纯 ASCII；`app/` 无硬编码盘符；平台守卫存在；前端离线无外链；原生注册表 13 个工具。macOS 还需人工确认：Gatekeeper 首启、系统 Python 版本、OCR 依赖在 arm64 上可安装（requirements/ocr.txt 钉版来自旧 macOS 环境）、中文路径下 exports 归档。
