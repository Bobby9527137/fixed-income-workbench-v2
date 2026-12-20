# macOS 一键安装教程（AppleScript 本地应用）

> 当前正式采用的本地应用方案：**AppleScript 启动器 `固收工作台.app`**。  
> 目标是尽量一次性装好：不用 App Store、不用开发者证书、不用 Xcode / Command Line Tools；双击应用图标即可检查和启动本地工作台，并在浏览器打开页面。

## 安装内容与前提

一键安装器会：

1. 检查 Python 3.10+；若没有，自动下载并安装官方 **Python 3.11.9**（仅此时需要输入一次 Mac 登录密码）；
2. 把工作台源码放到 `~/fixed-income-workbench-v2`（应用代码可替换，用户数据 `~/.fiw2` 保留）；
3. 在 `~/Applications/固收工作台.app` 生成带自定义图标的 AppleScript 启动器，并做 ad-hoc 签名；
4. 写入并加载 LaunchAgent `com.bobby.fixed-income-workbench`（登录后自动启动本地服务 `http://127.0.0.1:8790`）；
5. 启动服务、等待健康检查通过，然后打开应用。

需要：macOS（已在 Sonoma 14.8.9 实测；较新的 macOS 版本同样适用）、首次安装时能访问 GitHub / python.org（仅当缺少 Python 时需要后者）、稳定的本机可用 Python 3.10+。

## 方法一：终端一行命令（推荐，最省事）

打开 **终端**（访达 → 应用程序 → 实用工具 → 终端），粘贴下面命令并回车：

```bash
bash -c 'd=$(mktemp -d) && curl --http1.1 -fsSL --retry 5 --retry-all-errors https://github.com/Bobby9527137/fixed-income-workbench-v2/archive/refs/tags/v0.5.5.tar.gz -o "$d/src.tgz" && tar -xzf "$d/src.tgz" -C "$d" && bash "$d/fixed-income-workbench-v2-0.5.5/scripts/install_macos.sh"'
```

> 这条命令直接从 GitHub 的 tag 源码包下载并运行安装脚本，不依赖 `raw.githubusercontent.com`；已加上 `--http1.1` 与自动重试，避免部分网络下 `curl` 的 HTTP/2 framing 错误。若仍失败，可重新执行，或使用下方 Release 的 `install-macos.command` 安装器。

- 安装器会**完整覆盖旧版工作台程序目录**（无论之前安装的是哪个版本，不残留旧版 `app/`、脚本等文件）；用户数据、设置与导出产物在 `~/.fiw2` 中保留，不会被删除。
- 如果系统已有 Python 3.10+：全程无需管理员密码，等待出现“安装完成”即可，应用会自动打开。
- 如果系统没有 Python 3.10+：脚本会自动下载官方 `python-3.11.9-macos11.pkg`，终端会提示输入一次 Mac 登录密码（输入时屏幕不显示星号，属于正常现象），安装完 Python 后继续。
- 首次打开可能看到“终端想要访问互联网/下载文件”等系统提示，选择允许即可。

## 方法二：下载 GitHub Release 的安装器

到 [Releases 页面](https://github.com/Bobby9527137/fixed-income-workbench-v2/releases) 下载 `install-macos.command`：

1. 双击 `install-macos.command`；若系统提示“无法打开，因为来自身份不明的开发者”，请 **右键 → 打开 → 打开**，或在终端执行：
   ```bash
   curl --http1.1 -fsSL --retry 5 --retry-all-errors -o ~/Downloads/install-macos.command https://github.com/Bobby9527137/fixed-income-workbench-v2/releases/download/v0.5.5/install-macos.command
   bash ~/Downloads/install-macos.command
   ```
2. 等待“安装完成”，应用自动打开。

## 方法三：从仓库源码安装

```bash
git clone https://github.com/Bobby9527137/fixed-income-workbench-v2.git
cd fixed-income-workbench-v2
bash scripts/install_macos.sh
```

或下载 Release 的 Source code 压缩包，解压进入目录后：

- 双击 `安装固收工作台.command`（若被拦截：右键 → 打开）；或
- 终端执行 `bash 安装固收工作台.command`。

## 安装完成后怎么用

1. 打开 **访达 → 个人文件夹（Go → Home）→ Applications**，可以看到 **固收工作台.app**；把它拖到程序坞即可固定。
2. 每次双击 `固收工作台.app`：它会检查本地服务是否在运行 → 尝试 `launchctl kickstart` 启动 LaunchAgent → 必要时直接执行 `start.py`，然后打开工作台页面。
3. 数据目录：`~/.fiw2`（本机保存，不上传）；服务地址：`http://127.0.0.1:8790/`。
4. 登录后服务由 LaunchAgent 自动启动；日志在：
   - `~/Library/Logs/fixed-income-workbench.log`
   - `~/Library/Logs/fixed-income-workbench.err.log`

### 可选：OCR 环境（截图识别）

核心 13 个工具与决策工作流都不依赖 OCR。**macOS 自带 Apple Vision 引擎免安装即用**，默认“自动”模式会优先选择它；如需开源 RapidOCR 引擎（离线/跨平台，可在「设置 → OCR 截图识别」切换），在终端执行（安装器已准备好 Python 的环境下）：

```bash
cd ~/fixed-income-workbench-v2
python3 scripts/setup_envs.py --env ocr
```

## 更新版本

重复运行方法一的一行命令即可（或 `cd ~/fixed-income-workbench-v2 && git pull && bash scripts/install_macos.sh`）：会替换工作台代码并重新生成/加载应用与 LaunchAgent，`~/.fiw2` 里的数据保留。

## 卸载

```bash
launchctl bootout gui/$(id -u)/com.bobby.fixed-income-workbench 2>/dev/null || true
rm -f ~/Library/LaunchAgents/com.bobby.fixed-income-workbench.plist
rm -rf ~/Applications/固收工作台.app ~/fixed-income-workbench-v2
# 可选：删除本机数据（不可恢复）
# rm -rf ~/.fiw2
```

## 常见问题

- **提示无法打开应用 / “来自身份不明的开发者”**：应用是本机由脚本生成的 ad-hoc 签名版本，首次请右键 → 打开；若从网络下载了 `.command` 同样处理。仍被拦截时可执行：
  ```bash
  xattr -dr com.apple.quarantine ~/Applications/固收工作台.app
  ```
- **安装后页面没有打开**：先检查本地服务是否就绪：
  ```bash
  curl -s http://127.0.0.1:8790/api/health
  ```
  正常应返回 `{"ok": true, "name": "固收工作台", "version": "0.5.1", ...}`。若没有，查看 `~/Library/Logs/fixed-income-workbench.err.log` 或手动执行：
  ```bash
  launchctl kickstart -k gui/$(id -u)/com.bobby.fixed-income-workbench
  ```
- **8790 端口被占用**：安装后可在终端重装并换端口，例如：
  ```bash
  FIW2_PORT=8791 bash ~/fixed-income-workbench-v2/scripts/install_macos.sh
  ```
- **Python 下载慢/失败**：可手动从 <https://www.python.org/downloads/macos/> 安装 Python 3.11 或 3.12，然后重新运行安装命令；安装器会跳过自动下载。
- **工作台目录位置**：默认 `~/fixed-income-workbench-v2`；可用 `FIW2_INSTALL_DIR=/自定义路径` 覆盖。应用路径可由 `FIW2_APP_PATH` 覆盖。
- **为什么不用开发者证书？** 本机自用不需要证书、公证或 App Store；脚本用系统 `osacompile` 生成 AppleScript 应用并做 ad-hoc 签名（`codesign --force --deep --sign -`）。只有公开分发给其他 Mac 且希望免提示双击时，才需要 Developer ID + 公证。
- **与其他本地外壳的关系**：当前唯一支持 AppleScript 启动器（配置最省事、不需要编译工具链）。Swift、pywebview 外壳已归档到 `archive/macos-shells/`，不再作为默认入口；旧的本机 `固收工作台 Swift.app` / `固收工作台 WebView.app` 可直接删除。
