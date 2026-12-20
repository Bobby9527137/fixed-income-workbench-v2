# 自动更新设计（v2）

## 1. 目标

- **每次访问都能发现更新**：启动时后台检查 + 每次打开/刷新页面触发检查（服务端按间隔节流）+ 手动点击。
- **不打断使用**：下载与暂存都在后台；当前进程继续运行旧版本，下次启动自动切换。
- **可验证、可回滚**：SHA-256 校验、zip 路径穿越防护、暂存校验结构、应用前备份 `app/`、失败回滚。
- **不覆盖用户资产**：只替换 `app/` 与 `VERSION`；`tools.json`、启动器、`~/.fiw2/` 下的数据/设置/用户场景全部保留。
- **离线安全**：更新失败/断网/404 均不阻塞；只在 `enabled` 且可达时工作。
- **GitCode 备用源（v0.5.5）**：GitHub API 检查失败、GitHub 更新包下载失败或校验失败时，自动读取 GitCode 镜像 Release，并用其发行说明里的独立 SHA-256 标记校验源码归档。

## 2. Release 约定

| 项 | 约定 |
|---|---|
| 仓库 | `Bobby9527137/fixed-income-workbench-v2`（可在 `tools.json.update.repo` / 设置里改） |
| Tag | `vX.Y.Z`（可带预发布后缀，预发布排在正式版之前） |
| 更新包 | `fiw2-vX.Y.Z.zip`，内部结构：`app/**` + `VERSION`（可带一层顶层文件夹，打包器会自动兼容） |
| 校验 | `SHA256SUMS.txt`（`<sha256>  fiw2-vX.Y.Z.zip`）随 Release 一起上传；也支持单个 `*.sha256` 资产或 GitHub asset `digest` 字段 |
| 版本来源 | 包内 `VERSION` 必须与 tag 数字一致，否则暂存失败 |

生成：

```bash
python scripts/build_release.py
# -> dist/fiw2-v0.1.0.zip, dist/SHA256SUMS.txt

gh release create v0.1.0 dist/fiw2-v0.1.0.zip dist/SHA256SUMS.txt \
  --title "v0.1.0" --notes-file CHANGELOG.md
```

发布新版本前：更新 `VERSION`、在 `CHANGELOG.md` 记录、跑全套 tests、`build_release.py`、推送 tag/release。

## 3. 检查（`app/updater.py: check_update`）

- 入口：`updater.check_update(force=False, config=None, stage=None)`
  - `force=True`：忽略节流（设置页按钮 / 启动时 / CLI）；
  - `force=False`：若 `state.json.checkedAt` 距现在 < `checkIntervalMinutes`（默认 30）则直接返回缓存。
- 请求：`GET https://api.github.com/repos/<repo>/releases/latest`（`Accept: application/vnd.github+json`，可选 `FIW2_GITHUB_TOKEN` 用于私有库）。GitHub 请求失败时（网络错误、API 非 200、仓库不可用），改请求 `GET https://api.gitcode.com/api/v5/repos/<gitcodeRepo>/releases/latest`；GitCode 可用 `FIW2_GITCODE_TOKEN`（公开仓库不需要）。
- 解析：`tag_name` → `latest`；资产按 `tools.json.update.assetGlob`（默认 `fiw2-v*.zip`）匹配，兜底任意 `.zip`；校验值解析顺序：`SHA256SUMS.txt` / `*.sha256` 资产 → asset `digest`。
- 版本比较：`parse_version` 支持 `v` 前缀、两段/三段版本、预发布（`0.2.0-rc.1 < 0.2.0`）。
- 状态写入 `~/.fiw2/updates/state.json`：`checkedAt / latest / hasUpdate / assetUrl / sha256 / notes / htmlUrl / error / staged / stagedVersion / current`。
- 若 `hasUpdate` 且 `autoStage`（默认 true）：自动调用 `stage_update`（下载失败只写 `error`，不影响检查结果）。

## 4. 下载与暂存（`stage_update`）

1. 下载到 `updates/downloads/<ver>-<asset>.part`（上限 200MB，流式写入）。
2. 计算 SHA-256 与期望值比对；不符 → 删除并报错。
3. 解压到 `updates/staged/<ver>/`：
   - 逐个成员校验 `resolve()` 必须位于目标目录内（拒绝 `../`、绝对路径、符号链接类穿越）；
   - 兼容“顶层单文件夹”布局；
   - 要求 `app/main.py` 存在；若含 `VERSION` 必须与版本一致。
4. 写 `updates/pending.json`（version / asset / sha256 / stagedAt）；状态置 `staged=true, stagedVersion`。
5. 幂等：同一版本已存在有效暂存目录时直接写 pending 返回。

## 5. 应用（`start.py` → `apply_pending_update`）

调用时机：**每次启动、导入 `app` 之前**（`start.py` 使用标准库与旧 `app.updater`，随后清理 `sys.modules['app*']`，确保加载的是新代码）。

1. 读取 `pending.json`；若版本不高于当前 `VERSION` → 删除 pending，返回 `None`。
2. 校验暂存目录存在 `app/main.py`。
3. 备份当前 `app/` 到 `updates/backups/app-<oldver>-<timestamp>/`（忽略 `__pycache__`）。
4. 删除当前 `app/` → 复制暂存 `app/` → 原子写入新 `VERSION`（临时文件 + `os.replace`）。
5. 任一步异常：用备份恢复 `app/`；重新抛出/记录，不阻断启动（`start.py` 捕获后继续用旧版本）。
6. 成功：删除 pending；`state.json` 记录 `applied / appliedAt / current` 并清除 `restarting`。

回滚：若新版本启动失败，可从 `updates/backups/` 手动恢复（文档化）；自动回滚覆盖应用阶段的失败，不覆盖“启动后运行期崩溃”（后续可加入启动健康看门狗：若首次启动失败自动回退并记录）。

## 6. 触发点（“每次访问就能更新”）与自动应用

| 时机 | 行为 |
|---|---|
| `start.py` 启动 | 应用暂存更新；`run_server` 启动后台线程 `updater.start_background_check()`（若 `checkOnLaunch`，`force=True`，自动暂存）；同时启动后台轮询线程 `fiw2-update-poller`（v0.5.4，按 `checkIntervalMinutes` 定时预检查/预下载） |
| 每次页面加载完成 | 前端调用 `POST /api/update/check {force:false}`；服务端按 `checkIntervalMinutes` 节流；若发现更新且可暂存则自动下载；若 `autoApply` 开启则自动应用并重启本地服务 |
| 设置页「检查更新」/ 顶栏/侧栏更新胶囊 | `force:true` 立即检查；UI 手动触发时即使关闭自动应用也会调用 `POST /api/update/apply` 下载/应用；页面提示“自动应用中”，轮询 `/api/health` 直到新版本就绪后自动刷新页面 |
| 设置页「立即更新」按钮 | 调用 `POST /api/update/apply`（`stage=True` 强制暂存 + `apply_staged_and_restart`） |
| CLI | `python scripts/check_update.py [--json|--apply]` |

### 自动应用 + 重启本地服务（v0.5.1 起，默认开启）

- 设置项 `update.autoApply` 默认 `true`：下载并校验 SHA-256、写入 `pending.json` 后，`updater._schedule_auto_restart()` 会启动一个脱离服务进程组的后台小助手（延迟约 0.8 秒，先让 HTTP 响应返回）。
- **macOS（LaunchAgent 已加载）**：助手执行 `launchctl kickstart -k gui/<uid>/com.bobby.fixed-income-workbench`；LaunchAgent 以 `start.py` 启动新进程，`start.py` 在导入 app 前调用 `apply_pending_update()` 替换 `app/` 与 `VERSION`（保留备份），服务恢复后即新版本。
- **Windows/Linux/无 LaunchAgent**：助手先在子进程内调用 `apply_pending_update(root)`，再结束旧服务 PID，最后用同一 Python 启动 `start.py --port <port> --no-browser`（端口取 `FIW2_PORT`，默认 8790）。
- 全程**不需要重启电脑**，也不需要手动退出 Python/App：旧服务被平滑替换，页面顶部/侧栏显示“正在自动更新…”，前端每约 450ms 轮询 `/api/health` 检测到新版本后自动刷新；另有每 10 秒一次的前端健康版本监测，后台预下载触发的更新完成后也会自动刷新。
- 关闭 `autoApply`（设置 → 自动更新 → 自动应用并重启服务）时，后台检查只暂存（下次启动生效）；但**手动点击版本号 / “检查更新” / “立即更新”仍会下载并应用**。

### 更新提速与镜像（v0.5.4）

- 后台轮询预下载：工作台持续运行时每 `checkIntervalMinutes` 分钟检查一次并提前暂存；点击更新时无需再等下载。
- 校验请求优化：`_resolve_expected_sha256` 优先使用 GitHub Release API 的 `asset.digest`（`sha256:...`），仅在缺失时回退下载 `SHA256SUMS.txt`/`.sha256`，少一次网络往返。
- 镜像：`update.mirror` 可为目录 URL、固定 zip URL 或包含 `{asset}` / `{name}` / `{version}` / `{tag}` 的模板；`stage_update` 先试镜像，SHA-256 必须与 GitHub 提供的期望值一致，否则自动回退 GitHub 原始资产地址。镜像地址在设置页填写（必须是 http/https，≤500 字符）。
- 日志 `~/.fiw2/updates/auto_restart.log` 记录调度、助手启动、`launchctl kickstart` 返回码等。
- 镜像候选调研见 [MIRRORS.md](MIRRORS.md)。

### GitCode 备用更新（v0.5.5）

- 设置：`tools.json.update.gitcodeRepo` / 设置页「GitCode 备用仓库」，默认 `Keen-neeK/fixed-income-workbench-v2`；留空可禁用。
- **检查回退**：GitHub API 失败（断网、超时、HTTP 错误、仓库不存在、GitHub staging 失败）时，`check_update` 读取 GitCode 的 `releases/latest`；若最新版本低于 GitHub 已发现版本（例如镜像尚未同步），视为备用源不可用并报错，不会降级更新。
- **下载回退**：`stage_update` 依次尝试：静态镜像（`update.mirror`）→ 主更新包（通常 GitHub）→ GitCode 对应 tag 的源码归档。
- **校验标记**：GitCode 源码归档与 GitHub `fiw2-vX.Y.Z.zip` 字节不同，使用 GitCode Release 发行说明中的独立标记：
  ```text
  SHA256SUMS: <64位sha256>  fiw2-vX.Y.Z.zip
  ```
  工作台下载归档后按该标记校验；缺标记/GitCode Release 不可用时拒绝使用并回退报错，不进行无校验安装。GitCode 归档允许包含仓库额外文件，但必须有 `app/main.py` 和 `VERSION`（与版本号一致）。
- **发布镜像**：把源码与 tag 推到 GitCode 后执行：
  ```powershell
  $env:FIW2_GITCODE_TOKEN = "<GitCode 访问令牌>"
  python scripts/publish_gitcode.py --version 0.5.5
  # 只检查与计算哈希、不创建 Release：
  python scripts/publish_gitcode.py --version 0.5.5 --dry-run
  ```
  脚本会读取 GitCode 对应 tag 的源码归档、验证 `app/main.py`/`VERSION`、计算 SHA-256，并创建 Release（发行说明中写入上述标记）。GitCode Release 地址：`https://gitcode.com/<gitcodeRepo>/releases/tag/v<version>`。
- **凭据隔离**：下载静态镜像或 GitCode 归档时发送不含 `Authorization` 的普通请求头；`FIW2_GITHUB_TOKEN` 只发给 GitHub；`FIW2_GITCODE_TOKEN` 只用于 GitCode API。
- **状态**：`state.json` 会写入 `source: "gitcode"`、`fallbackReason`（如 `GitHub 更新失败: ...`）、`sha256`、`assetUrl`；更新成功后 `pending.json` 的 `source` 为 `gitcode`。
- 日志：`~/.fiw2/updates/auto_restart.log`；测试时可设 `FIW2_NO_AUTO_RESTART=1` 禁止自动重启。

前端展示：
- 顶栏胶囊：`已是最新 vX` / `发现 vX` / `更新 vX 自动应用中…`（未开启自动应用时显示 `更新 vX 待重启`）/ `检查异常`（点击触发检查）。
- 侧栏底栏：同样状态，可点击。
- 页面顶部 Banner：自动应用时显示“正在自动应用并重启本地服务（无需重启电脑）…”；未开启自动应用时显示暂存提示与“如何生效？”说明。
- 设置页：完整开关（总开关/启动检查/页面访问检查/自动下载并校验/自动应用并重启服务/间隔分钟）、状态、检查按钮、Releases 链接。

## 7. 设置（`~/.fiw2/settings.json`）

```json
{
  "update": {
    "enabled": true,
    "repo": "Bobby9527137/fixed-income-workbench-v2",
    "gitcodeRepo": "Keen-neeK/fixed-income-workbench-v2",
    "checkOnLaunch": true,
    "checkOnVisit": true,
    "autoStage": true,
    "autoApply": true,
    "mirror": "",
    "checkIntervalMinutes": 30
  }
}
```

默认值来自 `tools.json.update`；`POST /api/settings` 仅接受白名单字段并做类型/范围校验（`repo` 必须 `owner/name`，间隔 5–1440）。

## 8. 安全与限制

- 公开仓库无需凭据；私有库设置环境变量 `FIW2_GITHUB_TOKEN`（细粒度只读 token 即可）；token 不落盘、不进日志。
- API 限流（未认证 60 次/小时/IP）由节流 + 缓存前缀避免频繁消耗；失败只记录错误文本。
- 主源为 GitHub Releases + zip；GitCode 备用源使用其 Release 对应的源码归档 zip（含 `app/main.py` 与 `VERSION`，独立 SHA-256 标记校验）；离线环境可手动放置 `pending.json` + `staged/` 或使用 `scripts/check_update.py`。
- 用户若修改了 `app/` 内文件，更新会覆盖（规范：个人定制放 `~/.fiw2/scenarios`、`tools.json`、设置；不要改 `app/`）。
- macOS 与 Windows 共用同一套 Python 更新逻辑；启动器分别处理（`.command` / `.bat`）；Windows 上替换 `app/` 发生在服务未启动时，不涉及锁定文件问题。

## 9. 验证

- 单元测试：`tests/test_workbench.py` 覆盖版本比较、校验和解析、资产选择、路径穿越拒绝、暂存后应用、旧版本忽略、备份生成；`tests/test_auto_update.py` 覆盖 `autoApply` 默认开启、检查更新后调度自动重启、关闭 `autoApply` 不重启、`FIW2_NO_AUTO_RESTART` 开关、应用后清除 `restarting`；`tests/test_v054_features.py` 覆盖镜像 URL 模板、asset digest 优先、手动应用重启、远程协助配对/proxy/cookie/Origin 重写、心跳过期、主控端本地启用。
- 手工：`scripts/build_release.py` 生成资产；Release 发布后通过 `/api/update/check` 检查到 `latest`；`stage_update` 下载+校验；`apply_pending_update` 应用并保留备份。
- 真实更新演练：在一台运行新代码但 `VERSION` 较旧的 macOS（Sonoma）实例上打开工作台/点击版本号检查更新 → 自动下载校验 → LaunchAgent 自动重启本地服务 → 页面无需重启电脑自动刷新到新版本；检查 `/api/health` 的 `version` 与 `~/.fiw2/updates/auto_restart.log`。
- Windows/Linux 回退路径通过单元测试与 `_RESTART_HELPER` 进程模式覆盖；正式发布前建议在目标系统再跑一次手工演练。
