# macOS 本地应用方案对比（无 App Store / 无开发者证书）

> 目标：把固收工作台 V2 做成本机“应用”一样双击可用，**不上传 App Store、不购买/申请 Apple Developer 证书**。  
> 共同前提：工作台本体仍是本地 Python 3.11 服务 `http://127.0.0.1:8790`（纯标准库），由 LaunchAgent `com.bobby.fixed-income-workbench` 在登录后自启；所有 `.app` 都只是本地外壳/入口，数据留在本机 `~/.fiw2`。

## 已制作并实测的方案

| 方案 | 构建脚本 / 形态 | 构建依赖 | 运行时依赖 | 体验特点 | 结论 |
|---|---|---|---|---|---|
| **Swift 原生窗口（推荐）** | `scripts/make_swift_mac_app.sh` + `scripts/macos_apps/WorkbenchApp.swift`；真 Mach-O AppKit + WKWebView `.app` | Xcode Command Line Tools（`xcode-select --install`，免费） | 仅需本机已安装的工作台 + Python 服务；无额外 GUI Python 包 | 独立原生窗口（标题“固收工作台”，1440×920）、自定义图标、菜单栏（编辑/退出）、无浏览器地址栏/标签页；启动先检查服务并尝试拉起 LaunchAgent，失败回退直启 `start.py` | **日常使用最合适、最像原生应用** |
| **pywebview（Python + WKWebView）** | `scripts/make_webview_mac_app.sh` + `scripts/macos_apps/webview_app.py`；`.app` 外壳启动 Python，内部用 pywebview 5.4 + PyObjC 13.1 | 无需 Xcode/CLT；但需 Python venv 安装 `pywebview==5.4`、`pyobjc-framework-Cocoa/WebKit/Quartz/security`、`pyobjc-core`、`bottle`、`proxy_tools`、`typing_extensions`（本机用离线 wheelhouse 约 2 MB 安装） | 需要 `~/.fiw2/runtime/envs/desktop` venv | 原生 WKWebView 窗口（实测窗口 1440×920，已加载 v0.4.0 页面）；Python 层可跨平台复用，但启动链更长、Dock/菜单身份更偏 Python，依赖更多 | 适合以后要做跨平台 Python 桌面壳时保留 |
| **AppleScript 启动器** | `scripts/make_local_mac_app.sh`；用系统自带 `osacompile` 生成 AppleScript applet `.app` | 无（macOS 自带 `osacompile`） | 本机工作台 + 默认浏览器 | 双击后检查/拉起本地服务并打开默认浏览器（Safari 标签页/窗口），带自定义图标；构建最简单、体积最小，但没有独立无地址栏的原生窗口 | 快速部署、临时入口的好选择 |
| **Safari“添加到程序坞”** | 无需构建；Safari 17+ 打开工作台页面 → **文件 → 添加到程序坞…（Add to Dock）** | 无 | 本机工作台服务 + Safari | 生成无地址栏的独立 Web App 图标（Safari Web App 技术），零打包零证书；与 Swift 窗口相比菜单/窗口归 Safari 管理 | 完全不想编译时的最省事方案 |

### 关于签名与分发

- 三个 `.app` 均由脚本做 **ad-hoc 签名**：`codesign --force --deep --sign - "<App>.app"`；验证结果 `Signature=adhoc`、`TeamIdentifier=not set`，不使用也不依赖 Apple Developer ID。
- **本机自用**：系统不要求开发者证书/公证/App Store 审核；从本机磁盘双击即可启动。
- **发给别人的 Mac**：经网络下载的 ad-hoc 应用会触发 Gatekeeper，对方需右键“打开”或执行 `xattr -dr com.apple.quarantine "<App>.app"`。要免提示公开分发，才需要 Developer ID 证书 + 公证；上架 App Store 需要 Apple Developer Program 与审核。
- 目前三个 `.app` 都是本地外壳（依赖已部署的工作台目录与 Python）；若要做成“拖到任意 Mac 即可运行”的完全自包含包，需要再把 Python 运行时/venv（或 Swift 内嵌本地服务）一起打包；本轮未做该重型打包，优先比较外壳体验。

## 构建与使用命令

### 1) Swift 原生窗口（推荐）

```bash
# 一次性：安装免费的 Command Line Tools（不需要 Xcode.app、不需要开发者账号）
xcode-select --install

bash scripts/make_swift_mac_app.sh \
  --app "$HOME/Applications/固收工作台 Swift.app" \
  --port 8790 --workdir "$HOME/fixed-income-workbench-v2" \
  [--icon /path/to/1024.png]

open "$HOME/Applications/固收工作台 Swift.app"
```

- 源文件：`scripts/macos_apps/WorkbenchApp.swift`（AppKit + WebKit；`runServerHelper()` 调用内嵌 `start-workbench.sh` 检查健康/`launchctl kickstart`/回退直启 `start.py`；`buildMenu()` 提供复制/粘贴/全选/退出；`FIW2_URL` 环境变量可覆盖加载地址）。
- 构建只在编译时用 `swiftc -framework Cocoa -framework WebKit`，运行时不依赖 Python GUI 库。
- 编译警告仅为 `Selector(("..."))` 可改用 `#selector` 的建议，不影响运行。

### 2) pywebview + WKWebView

```bash
# 建独立 venv（如环境已安装 pywebview 5.4 及 PyObjC 13.1 系可跳过）
python3 -m venv "$HOME/.fiw2/runtime/envs/desktop"
"$HOME/.fiw2/runtime/envs/desktop/bin/pip" install \
  "pywebview==5.4" pyobjc-core pyobjc-framework-Cocoa pyobjc-framework-WebKit \
  pyobjc-framework-Quartz pyobjc-framework-security bottle proxy_tools typing_extensions

bash scripts/make_webview_mac_app.sh \
  --venv "$HOME/.fiw2/runtime/envs/desktop" \
  --app "$HOME/Applications/固收工作台 WebView.app" \
  --port 8790 --workdir "$HOME/fixed-income-workbench-v2" [--icon /path/to/1024.png]

open "$HOME/Applications/固收工作台 WebView.app"
```

- 源文件：`scripts/macos_apps/webview_app.py`：检查 `/api/health` → `launchctl kickstart` → 失败回退直启；`webview.create_window("固收工作台", url, 1440×920, min_size=1100×700)` + `webview.start(gui="cocoa", private_mode=False, storage_path=...)`。
- 实测环境：`~/.fiw2/runtime/envs/desktop`（Python 3.11.9，pywebview 5.4，PyObjC 13.1，离线 wheelhouse 安装）；进程运行、窗口 1440×920 创建成功并加载工作台页面。

### 3) AppleScript 启动器

```bash
bash scripts/make_local_mac_app.sh \
  --app "$HOME/Applications/固收工作台.app" \
  --port 8790 --workdir "$HOME/fixed-income-workbench-v2" [--icon /path/to/1024.png]
```

- 使用 `osacompile`、`sips`、`iconutil`、`codesign` 系统命令；不需要 Xcode/CLT。生成的 `.app` 包含 `launcher.applescript` 编译脚本与 `start-workbench.sh` 资源，自动检查 8790 健康、尝试 LaunchAgent、回退启动 `start.py`，最后 `open location "http://127.0.0.1:8790/"`。
- 这是最早落地的版本，已有 `/Users/mac/Applications/固收工作台.app`。

### 4) Safari 添加到程序坞

在 Sonoma 自带 Safari 17.6 中打开 `http://127.0.0.1:8790/` → 菜单 **文件 → 添加到程序坞…** → 名称填“固收工作台” → 添加；从启动台/程序坞打开得到独立无地址栏窗口。无需构建、无需任何证书。

## 本机 Sonoma 实测记录（2026-12-19）

- 系统：macOS Sonoma 14.8.9（Build 23J631），Safari 17.6。
- 已安装 Xcode Command Line Tools 15.3（`/Library/Developer/CommandLineTools`，`Apple Swift version 5.10`，x86_64-apple-darwin23.6.0）。
- 已生成的应用（均位于 `/Users/mac/Applications/`）：
  - `固收工作台.app`（AppleScript 启动器；`CFBundleIdentifier=com.bobby.fixed-income-workbench.launcher`，ad-hoc，已启动验证）；
  - `固收工作台 WebView.app`（pywebview WKWebView；`...webview`，ad-hoc；进程 1285 运行，窗口 1440×920 已创建并加载页面）；
  - `固收工作台 Swift.app`（Swift 原生 WKWebView；`...swift`，ad-hoc；进程 1460 运行，窗口 `固收工作台 Swift` 1440×948 置前，实际渲染工作台 v0.4.0 概览页与侧栏）。
- 截图证据：`macos-vm/screenshots/variant-swift.png`（Swift 原生窗口实拍）；工作台页面实拍 `macos-vm/screenshots/sonoma-workflows.png`。验证脚本/报告见 `macos-vm/` 的 `verify_workbench.py`、`verification-sonoma.json`、`verification-ocr-sonoma.json`。
- 全部 `.app` 仅在本机自用陈列；没有提交到 App Store，也不需要开发者证书。仓库改动与 GitHub Release 见仓库 `CHANGELOG.md` 与 Releases 页。

## 选型建议

- **沿用 Swift 方案**：原生窗口体验最好、代码量小（约 90 行 Swift）、不引入额外运行时依赖，后续还可以在同一个 Swift App 里加版本检查/更新提示、托盘图标、快捷键等。
- 若想零编译零依赖，用 **Safari 添加到程序坞**；若想构建脚本尽量通用（不装 CLT），保留 **AppleScript 启动器**；若以后需要 Windows/Linux 统一 Python 桌面壳，再考虑 **pywebview**（也可转向 Tauri/Electron，但本轮未实际构建，依赖更重）。
