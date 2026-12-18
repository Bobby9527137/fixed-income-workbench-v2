#!/bin/bash
# 固收工作台 V2 · macOS 启动器（macOS 优先）
set -e
cd "$(dirname "$0")"

PY=""
if [ -x "runtime/python/bin/python3" ]; then
  PY="runtime/python/bin/python3"
elif command -v python3 >/dev/null 2>&1; then
  PY="$(command -v python3)"
fi

if [ -z "$PY" ]; then
  echo "未找到 python3。请安装 Python 3.10 或更高版本后重试。"
  echo "（如果首次双击被系统拦截：右键此文件 → 打开 → 再点一次「打开」）"
  read -r -p "按回车键退出…" _
  exit 1
fi

exec "$PY" start.py "$@"
