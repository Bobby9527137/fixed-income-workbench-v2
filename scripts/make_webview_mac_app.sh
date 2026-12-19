#!/bin/bash
# Build a native-window macOS .app for 固收工作台 V2 using pywebview (WKWebView + PyObjC).
# Local use only: no App Store, no Developer ID certificate; ad-hoc signed.
#
# Prerequisites on macOS (Python 3.11/3.12):
#   python3 -m venv ~/.fiw2/runtime/envs/desktop
#   ~/.fiw2/runtime/envs/desktop/bin/pip install pywebview==5.4 pyobjc-core \
#       pyobjc-framework-Cocoa pyobjc-framework-WebKit pyobjc-framework-Quartz
#
# Usage:
#   scripts/make_webview_mac_app.sh --venv "$HOME/.fiw2/runtime/envs/desktop" \
#       [--app "$HOME/Applications/固收工作台 WebView.app"] [--port 8790] \
#       [--workdir "$PWD"] [--icon /path/to/1024.png]
set -euo pipefail

APP="${HOME}/Applications/固收工作台 WebView.app"
VENV=""
PORT="8790"
WORKDIR="$(cd "$(dirname "$0")/.." && pwd)"
ICON_PNG=""
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
VERSION="$(tr -d '[:space:]' < "${SCRIPT_DIR}/../VERSION" 2>/dev/null || echo 0.4.1)"

while [ $# -gt 0 ]; do
  case "$1" in
    --app) APP="$2"; shift 2 ;;
    --venv) VENV="$2"; shift 2 ;;
    --port) PORT="$2"; shift 2 ;;
    --workdir) WORKDIR="$2"; shift 2 ;;
    --icon) ICON_PNG="$2"; shift 2 ;;
    -h|--help) sed -n '1,18p' "$0"; exit 0 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done
if [ -z "$ICON_PNG" ] && [ -f "${SCRIPT_DIR}/assets/fiw2_app_icon.png" ]; then
  ICON_PNG="${SCRIPT_DIR}/assets/fiw2_app_icon.png"
fi
if [ -z "$VENV" ] || [ ! -x "$VENV/bin/python" ]; then
  echo "--venv must point to a Python venv with pywebview installed (missing $VENV/bin/python)" >&2
  exit 1
fi
mkdir -p "$(dirname "$APP")"
APP_DIR="$(cd "$(dirname "$APP")" && pwd)"
APP="${APP_DIR}/$(basename "$APP")"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"

cp "$SCRIPT_DIR/macos_apps/webview_app.py" "$APP/Contents/Resources/webview_app.py"
chmod +x "$APP/Contents/Resources/webview_app.py"

cat > "$APP/Contents/MacOS/launcher" <<EOF
#!/bin/bash
export FIW2_DIR="${WORKDIR}"
export FIW2_PORT="${PORT}"
export FIW2_URL="http://127.0.0.1:${PORT}/"
exec "${VENV}/bin/python" "${APP}/Contents/Resources/webview_app.py"
EOF
chmod +x "$APP/Contents/MacOS/launcher"

cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleDevelopmentRegion</key><string>zh_CN</string>
  <key>CFBundleExecutable</key><string>launcher</string>
  <key>CFBundleIdentifier</key><string>com.bobby.fixed-income-workbench.webview</string>
  <key>CFBundleInfoDictionaryVersion</key><string>6.0</string>
  <key>CFBundleName</key><string>固收工作台 WebView</string>
  <key>CFBundleDisplayName</key><string>固收工作台 WebView</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>0.4.0</string>
  <key>CFBundleVersion</key><string>0.4.0</string>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
  <key>LSApplicationCategoryType</key><string>public.app-category.finance</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>CFBundleIconFile</key><string>AppIcon</string>
</dict>
</plist>
PLIST
PB=/usr/libexec/PlistBuddy
"$PB" -c "Set :CFBundleShortVersionString ${VERSION}" "$APP/Contents/Info.plist" >/dev/null 2>&1 || true
"$PB" -c "Set :CFBundleVersion ${VERSION}" "$APP/Contents/Info.plist" >/dev/null 2>&1 || true

if [ -n "$ICON_PNG" ] && [ -f "$ICON_PNG" ]; then
  TMP="$(mktemp -d)"
  ICONSET="$TMP/AppIcon.iconset"; mkdir -p "$ICONSET"
  mk_icon() { /usr/bin/sips -z "$1" "$1" "$ICON_PNG" --out "$ICONSET/$2" >/dev/null; }
  mk_icon 16 icon_16x16.png; mk_icon 32 icon_16x16@2x.png
  mk_icon 32 icon_32x32.png; mk_icon 64 icon_32x32@2x.png
  mk_icon 128 icon_128x128.png; mk_icon 256 icon_128x128@2x.png
  mk_icon 256 icon_256x256.png; mk_icon 512 icon_256x256@2x.png
  mk_icon 512 icon_512x512.png; mk_icon 1024 icon_512x512@2x.png
  /usr/bin/iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/AppIcon.icns"
  rm -rf "$TMP"
fi
/usr/bin/xattr -dr com.apple.quarantine "$APP" 2>/dev/null || true
/usr/bin/codesign --force --deep --sign - "$APP" >/dev/null 2>&1 || true
echo "Created: $APP"
echo "Runtime: ${VENV}/bin/python (pywebview WKWebView window; ad-hoc signed)"
