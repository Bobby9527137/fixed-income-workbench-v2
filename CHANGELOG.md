# Changelog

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
