#!/bin/bash
# 一键安装「固收工作台」本地 macOS 应用（AppleScript 启动器）— 无需 App Store / 开发者证书。
#
# 用法（任选其一）：
#   1) 在仓库目录内：bash scripts/install_macos.sh
#   2) 独立运行（自动从 GitHub 下载 v0.5.4 源码）：
#        bash -c "$(curl -fsSL https://raw.githubusercontent.com/Bobby9527137/fixed-income-workbench-v2/v0.5.4/scripts/install_macos.sh)"
# 环境变量：FIW2_TAG（默认 v0.5.4）、FIW2_PORT（默认 8790）、FIW2_INSTALL_DIR、FIW2_APP_PATH、FIW2_PYTHON。
set -euo pipefail

REPO="Bobby9527137/fixed-income-workbench-v2"
TAG="${FIW2_TAG:-v0.5.4}"
PORT="${FIW2_PORT:-8790}"
INSTALL_DIR="${FIW2_INSTALL_DIR:-$HOME/fixed-income-workbench-v2}"
APP="${FIW2_APP_PATH:-$HOME/Applications/固收工作台.app}"
LABEL="com.bobby.fixed-income-workbench"
PLIST="$HOME/Library/LaunchAgents/${LABEL}.plist"
TMP_SRC=""
TMP_STAGE=""
cleanup() { [ -n "$TMP_SRC" ] && rm -rf "$TMP_SRC"; [ -n "$TMP_STAGE" ] && rm -rf "$TMP_STAGE"; return 0; }
trap cleanup EXIT
say() { printf '\n==> %s\n' "$*"; }

if [ "$(uname -s)" != "Darwin" ]; then
  echo "这个安装脚本需要在 macOS 上运行。" >&2
  exit 1
fi

# 1) 定位源码：优先使用当前仓库；独立运行时下载对应 tag 的源码包
SCRIPT_DIR=""
if [ -n "${BASH_SOURCE[0]:-}" ]; then
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd || true)"
fi
SOURCE_DIR=""
if [ -n "$SCRIPT_DIR" ] && [ -f "${SCRIPT_DIR}/../start.py" ] && [ -f "${SCRIPT_DIR}/make_local_mac_app.sh" ]; then
  SOURCE_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
else
  say "从 GitHub 下载 ${REPO} ${TAG} 源码"
  TMP_SRC="$(mktemp -d)"
  curl --http1.1 -fsSL --retry 5 --retry-all-errors "https://github.com/${REPO}/archive/refs/tags/${TAG}.tar.gz" -o "$TMP_SRC/src.tar.gz"
  tar -xzf "$TMP_SRC/src.tar.gz" -C "$TMP_SRC"
  SRC_START="$(find "$TMP_SRC" -maxdepth 2 -name start.py -print -quit || true)"
  if [ -n "$SRC_START" ]; then
    SOURCE_DIR="$(dirname "$SRC_START")"
  fi
fi
if [ ! -f "$SOURCE_DIR/start.py" ] || [ ! -f "$SOURCE_DIR/scripts/make_local_mac_app.sh" ]; then
  echo "找不到工作台源码或 scripts/make_local_mac_app.sh。请确认使用的是 v0.5.4 及以上版本。" >&2
  exit 1
fi
echo "源码: $SOURCE_DIR"

# 2) 找可用的 Python 3.10+；没有时自动下载并安装官方 Python 3.11.9（需要一次管理员密码）
find_python() {
  local c
  for c in "${FIW2_PYTHON:-}" \
           "/Library/Frameworks/Python.framework/Versions/3.11/bin/python3.11" \
           "/Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12" \
           "/usr/local/bin/python3" "/opt/homebrew/bin/python3" \
           "$(command -v python3 2>/dev/null || true)" "/usr/bin/python3"; do
    [ -n "$c" ] && [ -x "$c" ] || continue
    if "$c" - <<'PY' >/dev/null 2>&1
import sys
raise SystemExit(0 if sys.version_info >= (3, 10) else 1)
PY
    then
      printf '%s\n' "$c"
      return 0
    fi
  done
  return 1
}
PYTHON="$(find_python || true)"
if [ -z "$PYTHON" ]; then
  say "未找到 Python 3.10+，下载并安装官方 Python 3.11.9（接下来需要输入一次管理员密码）"
  PKG="/tmp/fiw2-python-3.11.9.pkg"
  curl --http1.1 -fL --retry 5 --retry-all-errors "https://www.python.org/ftp/python/3.11.9/python-3.11.9-macos11.pkg" -o "$PKG"
  if [ -n "${FIW2_SUDO_PASSWORD:-}" ]; then
    printf '%s\n' "$FIW2_SUDO_PASSWORD" | sudo -S /usr/sbin/installer -pkg "$PKG" -target /
  else
    sudo /usr/sbin/installer -pkg "$PKG" -target /
  fi
  PYTHON="$(find_python || true)"
fi
if [ -z "$PYTHON" ]; then
  echo "Python 3.10+ 仍未就绪。请手动安装 https://www.python.org/downloads/macos/ 后重试。" >&2
  exit 1
fi
echo "Python: $PYTHON ($("$PYTHON" --version 2>&1))"

# 3) 停止旧服务并完整覆盖安装到固定目录（无论旧版本；用户数据 ~/.fiw2 与输出保留）
say "安装工作台到 $INSTALL_DIR（完整覆盖旧版程序代码；保留 ~/.fiw2 数据与输出）"
case "$INSTALL_DIR" in
  ""|"/"|"$HOME") echo "拒绝使用不安全的安装目录：$INSTALL_DIR" >&2; exit 1 ;;
esac
UID_NUM="$(id -u)"
launchctl bootout "gui/${UID_NUM}/${LABEL}" >/dev/null 2>&1 || true
pkill -f "${INSTALL_DIR}/start.py" >/dev/null 2>&1 || true
sleep 0.5
SRC_REAL="$(cd "$SOURCE_DIR" && pwd -P)"
DST_REAL=""
[ -d "$INSTALL_DIR" ] && DST_REAL="$(cd "$INSTALL_DIR" && pwd -P)"
TMP_STAGE="${INSTALL_DIR}.installing.$$"
rm -rf "$TMP_STAGE"
mkdir -p "$TMP_STAGE"
if [ "$SRC_REAL" = "$DST_REAL" ]; then
  # 从已安装目录内直接重跑安装器时，也先从当前源码复制到临时目录再整体替换，保证不留旧版本残余文件。
  tar -C "$SOURCE_DIR" --exclude='.git' --exclude='dist' --exclude='.github' --exclude='__pycache__' --exclude='*.pyc' -cf - . | tar -xf - -C "$TMP_STAGE"
else
  cp -R "${SOURCE_DIR}/." "$TMP_STAGE/"
  rm -rf "$TMP_STAGE/.git" "$TMP_STAGE/dist" "$TMP_STAGE/.github" 2>/dev/null || true
  find "$TMP_STAGE" -name '__pycache__' -type d -prune -exec rm -rf {} + 2>/dev/null || true
fi
rm -rf "$INSTALL_DIR"
mv "$TMP_STAGE" "$INSTALL_DIR"
TMP_STAGE=""
chmod +x "$INSTALL_DIR/start.py" "$INSTALL_DIR/scripts/make_local_mac_app.sh" 2>/dev/null || true

# 4) 生成 / 更新 AppleScript 本地应用（带回退启动与自定义图标）
say "构建本地应用：$APP"
mkdir -p "$(dirname "$APP")" "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"
# make_local_mac_app.sh 会自动使用仓库内置图标 scripts/assets/fiw2_app_icon.png
bash "$INSTALL_DIR/scripts/make_local_mac_app.sh" --app "$APP" --port "$PORT" --workdir "$INSTALL_DIR" --python "$PYTHON"

# 5) 写入 LaunchAgent（登录自动启动本地服务）
say "配置 LaunchAgent（登录后自动启动本地服务）"
rm -f "$PLIST"
"$PYTHON" - "$PLIST" "$INSTALL_DIR" "$PORT" "$PYTHON" "$LABEL" \
  "$HOME/Library/Logs/fixed-income-workbench.log" "$HOME/Library/Logs/fixed-income-workbench.err.log" <<'PY'
import plistlib
import sys

plist_path, workdir, port, python_exe, label, out_log, err_log = sys.argv[1:8]
data = {
    "Label": label,
    "ProgramArguments": [python_exe, f"{workdir}/start.py", "--port", port, "--no-browser"],
    "WorkingDirectory": workdir,
    "EnvironmentVariables": {"PYTHONUNBUFFERED": "1", "SSL_CERT_FILE": "/etc/ssl/cert.pem"},
    "RunAtLoad": True,
    "KeepAlive": True,
    "ThrottleInterval": 5,
    "StandardOutPath": out_log,
    "StandardErrorPath": err_log,
}
with open(plist_path, "wb") as fh:
    plistlib.dump(data, fh)
PY
launchctl enable "gui/${UID_NUM}/${LABEL}" >/dev/null 2>&1 || true
launchctl bootstrap "gui/${UID_NUM}" "$PLIST" >/dev/null 2>&1 || launchctl load -w "$PLIST" >/dev/null 2>&1 || true
launchctl kickstart -k "gui/${UID_NUM}/${LABEL}" >/dev/null 2>&1 || true

say "等待本地服务就绪 http://127.0.0.1:${PORT}/api/health"
HEALTH="http://127.0.0.1:${PORT}/api/health"
READY=0
for _ in $(seq 1 40); do
  if curl -fsS -m 2 "$HEALTH" >/dev/null 2>&1; then
    READY=1
    break
  fi
  sleep 0.5
done
if [ "$READY" != "1" ]; then
  echo "本地服务启动超时。请查看日志：" >&2
  echo "  $HOME/Library/Logs/fixed-income-workbench.log" >&2
  echo "  $HOME/Library/Logs/fixed-income-workbench.err.log" >&2
  exit 1
fi

# 6) 注册并打开应用
LSREG="/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister"
[ -x "$LSREG" ] && "$LSREG" -f "$APP" >/dev/null 2>&1 || true
say "安装完成"
printf '应用        : %s\n' "$APP"
printf '工作台目录  : %s\n' "$INSTALL_DIR"
printf '本机地址    : http://127.0.0.1:%s/\n' "$PORT"
printf '用户数据    : %s\n' "$HOME/.fiw2"
printf '自动启动    : %s\n' "$LABEL"
printf '健康检查    : '
curl -fsS -m 3 "$HEALTH" || true
printf '\n\n稍后请到 Finder → 个人文件夹 → Applications（或启动台）打开“固收工作台”，可拖到程序坞。\n'
open "$APP" >/dev/null 2>&1 || true
