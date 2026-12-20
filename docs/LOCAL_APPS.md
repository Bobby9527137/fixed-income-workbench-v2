# macOS 本地应用（当前唯一支持：AppleScript 启动器）

当前正式并唯一维护的本地应用是 **AppleScript 启动器 `固收工作台.app`**：用系统自带 `osacompile` 生成，双击后检查/拉起本地服务并打开默认浏览器（Safari），无需 Xcode/CLT、无需 App Store、无需开发者证书。

```bash
bash scripts/make_local_mac_app.sh \
  --app "$HOME/Applications/固收工作台.app" \
  --port 8790 --workdir "$HOME/fixed-income-workbench-v2"
```

- 一键安装：`bash scripts/install_macos.sh`（会生成应用、配置 LaunchAgent 并打开页面）。
- 安装/更新/卸载/排错：[INSTALL_MACOS.md](INSTALL_MACOS.md)。
- 应用只负责启动服务与打开浏览器；工作台更新由 `app/updater.py` 完成（GitHub 主源 + GitCode 备用源）。

## 已归档的其他外壳

原先试做过的 **Swift 原生 WKWebView** 与 **pywebview + WKWebView** 外壳已归档到：

```text
archive/macos-shells/scripts/make_swift_mac_app.sh
archive/macos-shells/scripts/make_webview_mac_app.sh
archive/macos-shells/macos_apps/WorkbenchApp.swift
archive/macos-shells/macos_apps/webview_app.py
archive/macos-shells/docs/LOCAL_APPS.md   # 原方案对比与实测记录
```

归档内容只作历史记录，不再作为默认安装入口，也不再在 README 快速开始中提供构建命令。`固收工作台 Swift.app` / `固收工作台 WebView.app` 如仍存在于本机 `~/Applications`，属于旧版本残留，可直接删除；它们不是 `固收工作台.app`，也未被安装器创建或更新。
