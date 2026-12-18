# AGENTS.md — 固收工作台 V2

本仓库是独立的新一代固收工作台。**先读 `README.md` 与 `docs/ARCHITECTURE.md`。**

## 硬约束

1. **不修改/不复制** 同级工具仓库（`../境内债制表工具`、`../bidbook_tool`、`../wacc-tool`、`../上市要素整理`、`../固收工具箱`、`../结算金额文本输出`）的业务代码；只通过 `tools.json` 以子进程调用它们。
2. **独立仓库**：与旧 `fixed-income-workbench`（v0.3.0）无代码继承关系；不要把旧仓库文件拷进来。
3. **macOS 优先，Windows 必须可用**：任何改动都要通过 tests + `scripts/audit_platform.py`；平台差异集中在 `manager.py`（进程组/杀进程）与 `envs.py`（bin 路径）。
4. **离线优先**：后端仅 Python 标准库；前端无 CDN、无网络字体、无构建步骤。除更新检查外不得发起外部网络请求。
5. **只绑 `127.0.0.1`**；Host/Origin 校验不可删；API 无 CORS。
6. **用户数据在 `~/.fiw2`**（`FIW2_HOME` 可覆盖），更新只替换 `app/` 与 `VERSION`，绝不覆盖 `tools.json` / 启动器 / 用户数据。
7. **更新必须校验 SHA-256、防 zip 路径穿越、应用前备份、失败回滚**；不要把 GitHub token 写入仓库或日志（只读环境变量 `FIW2_GITHUB_TOKEN`）。
8. 凭据只在环境变量/系统凭据中；日志、数据库、API 响应里不得出现密钥（收件箱内容仅在本地）。
9. 所有文件读写显式 `encoding="utf-8"`；子进程参数用 list，不用 shell。
10. 提交前跑：`python -m unittest discover -s tests -v`（必须 OK）；发布前 `python scripts/build_release.py` 并上传 `dist/fiw2-v<ver>.zip` + `dist/SHA256SUMS.txt`。

## 目录速查

- `app/server.py` — HTTP 路由（见 README API 表）
- `app/manager.py` — 工具启动/停止/健康检查/日志/最近产物
- `app/envs.py` — Python 环境解析（优先级见 README）
- `app/updater.py` — 检查/下载/校验/暂存/应用/回滚
- `app/mcp_server.py` — stdio MCP 桥
- `app/web/assets/app.js` + `style.css` — 单页前端与设计系统
- `app/scenarios/*.json` — 场景包；用户自定义放 `~/.fiw2/scenarios/*.json`（同 schema）
- `app/providers/registry.py` — 终端/数据源能力目录；`protocols.py` — 适配器接口
- `scripts/`、`tests/`、`docs/`

## 加一个场景包

在 `app/scenarios/`（随版本发布）或 `~/.fiw2/scenarios/`（个人、更新不覆盖）放一个 JSON：

```json
{"id":"unique-id","name":"场景名","tagline":"一句话","group":"一级发行","priority":"high",
 "tools":["bidbook"],"steps":[{"title":"步骤","tool":"bidbook","detail":"说明"}],"outputs":["产出"]}
```

`tool` 必须是 `tools.json` 中的 id；无需改代码即可出现在「场景工作流」页面。
