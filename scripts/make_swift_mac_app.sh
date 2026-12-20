#!/bin/bash
# Build a native Swift/AppKit + WKWebView macOS .app for 固收工作台 V2.
# Requires Xcode Command Line Tools (swiftc). No App Store, no Developer ID certificate;
# the resulting app is ad-hoc signed and intended for local use.
#
# Usage:
#   scripts/make_swift_mac_app.sh [--app "$HOME/Applications/固收工作台 Swift.app"] \
#       [--port 8790] [--workdir "$PWD"] [--icon /path/to/1024.png]
set -euo pipefail

APP="${HOME}/Applications/固收工作台 Swift.app"
PORT="8790"
WORKDIR="$(cd "$(dirname "$0")/.." && pwd)"
ICON_PNG=""
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
VERSION="$(tr -d '[:space:]' < "${SCRIPT_DIR}/../VERSION" 2>/dev/null || echo 0.5.0)"
SRC="$SCRIPT_DIR/macos_apps/WorkbenchApp.swift"

while [ $# -gt 0 ]; do
  case "$1" in
    --app) APP="$2"; shift 2 ;;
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
if ! command -v swiftc >/dev/null 2>&1; then
  echo "swiftc not found. Install Xcode Command Line Tools first: xcode-select --install" >&2
  exit 1
fi
if [ ! -f "$SRC" ]; then
  echo "missing Swift source: $SRC" >&2
  exit 1
fi
mkdir -p "$(dirname "$APP")"
APP_DIR="$(cd "$(dirname "$APP")" && pwd)"
APP="${APP_DIR}/$(basename "$APP")"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"

swiftc -O -framework Cocoa -framework WebKit -o "$APP/Contents/MacOS/WorkbenchApp" "$SRC"

cat > "$APP/Contents/Resources/start-workbench.sh" <<'SHELL'
#!/bin/bash
BASE="http://127.0.0.1:__PORT__"
curl -fsS -m 2 "$BASE/api/health" >/dev/null 2>&1 && exit 0
UID_NUM="$(id -u)"
LABEL="com.bobby.fixed-income-workbench"
launchctl kickstart -k "gui/${UID_NUM}/${LABEL}" >/dev/null 2>&1 || true
for _ in 1 2 3 4 5 6 7 8 9 10 11 12; do
  sleep 0.5
  curl -fsS -m 1 "$BASE/api/health" >/dev/null 2>&1 && exit 0
done
cd "__WORKDIR__" 2>/dev/null || exit 0
PY="/usr/local/bin/python3"
[ -x "$PY" ] || PY="/Library/Frameworks/Python.framework/Versions/3.11/bin/python3.11"
nohup "$PY" start.py --port __PORT__ --no-browser >/tmp/fiw2-launcher.log 2>&1 &
exit 0
SHELL
sed -i '' -e "s|__PORT__|${PORT}|g" -e "s|__WORKDIR__|${WORKDIR}|g" "$APP/Contents/Resources/start-workbench.sh" 2>/dev/null || \
  sed -i -e "s|__PORT__|${PORT}|g" -e "s|__WORKDIR__|${WORKDIR}|g" "$APP/Contents/Resources/start-workbench.sh"
chmod +x "$APP/Contents/Resources/start-workbench.sh"

cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleDevelopmentRegion</key><string>zh_CN</string>
  <key>CFBundleExecutable</key><string>WorkbenchApp</string>
  <key>CFBundleIdentifier</key><string>com.bobby.fixed-income-workbench.swift</string>
  <key>CFBundleInfoDictionaryVersion</key><string>6.0</string>
  <key>CFBundleName</key><string>固收工作台 Swift</string>
  <key>CFBundleDisplayName</key><string>固收工作台 Swift</string>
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
echo "Created: $APP (Swift WKWebView, ad-hoc signed)"
