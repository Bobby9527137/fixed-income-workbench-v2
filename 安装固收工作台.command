#!/bin/bash
# 双击安装（如果 macOS 提示未验证，请右键 → 打开；或在终端运行 bash scripts/install_macos.sh）
set -e
cd "$(dirname "$0")"
exec bash scripts/install_macos.sh "$@"
