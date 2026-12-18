# Changelog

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
