#!/bin/bash
# Build a local macOS .app launcher for 固收工作台 V2.
#
# - Uses the built-in AppleScript applet compiler (osacompile): no Xcode, no App Store,
#   no Developer ID certificate. The app is ad-hoc signed for local use.
# - The app checks the local workbench health endpoint, tries the LaunchAgent
#   com.bobby.fixed-income-workbench, then falls back to starting start.py directly,
#   and finally opens the workbench URL in the default browser.
# - For a chrome-less standalone web app, use Safari 17+ "File > Add to Dock…".
#
# Usage:
#   scripts/make_local_mac_app.sh [--app "$HOME/Applications/固收工作台.app"] \
#       [--port 8790] [--workdir "$PWD"] [--python /path/to/python3] [--icon /path/to/1024.png]
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
VERSION="$(tr -d '[:space:]' < "${SCRIPT_DIR}/../VERSION" 2>/dev/null || echo 0.4.1)"
APP="${HOME}/Applications/固收工作台.app"
PORT="8790"
WORKDIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
ICON_PNG=""
PYBIN=""

while [ $# -gt 0 ]; do
  case "$1" in
    --app) APP="$2"; shift 2 ;;
    --port) PORT="$2"; shift 2 ;;
    --workdir) WORKDIR="$2"; shift 2 ;;
    --python) PYBIN="$2"; shift 2 ;;
    --icon) ICON_PNG="$2"; shift 2 ;;
    -h|--help)
      sed -n '1,20p' "$0"; exit 0 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done
if [ -z "$ICON_PNG" ] && [ -f "${SCRIPT_DIR}/assets/fiw2_app_icon.png" ]; then
  ICON_PNG="${SCRIPT_DIR}/assets/fiw2_app_icon.png"
fi
if [ -n "$PYBIN" ] && [ ! -x "$PYBIN" ]; then
  echo "--python is not executable: $PYBIN" >&2
  exit 1
fi

mkdir -p "$(dirname "$APP")"
APP_DIR="$(cd "$(dirname "$APP")" && pwd)"
APP="${APP_DIR}/$(basename "$APP")"
rm -rf "$APP"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

cat > "$TMP/launcher.applescript" <<'APPLESCRIPT'
on run
    try
        set launcher to POSIX path of (path to resource "start-workbench.sh")
        do shell script "/bin/bash " & quoted form of launcher
    end try
    open location "http://127.0.0.1:__PORT__/"
end run
APPLESCRIPT

cat > "$TMP/start-workbench.sh" <<'SHELL'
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
# Fallback when the LaunchAgent is unavailable: start the local stdlib server directly.
cd "__WORKDIR__" 2>/dev/null || exit 0
PY="__PYTHON__"
[ -x "$PY" ] || PY="/usr/local/bin/python3"
[ -x "$PY" ] || PY="/opt/homebrew/bin/python3"
[ -x "$PY" ] || PY="/Library/Frameworks/Python.framework/Versions/3.11/bin/python3.11"
[ -x "$PY" ] || PY="/usr/bin/python3"
nohup "$PY" start.py --port __PORT__ --no-browser >/tmp/fiw2-launcher.log 2>&1 &
exit 0
SHELL

sed -i '' -e "s|__PORT__|${PORT}|g" -e "s|__WORKDIR__|${WORKDIR}|g" -e "s|__PYTHON__|${PYBIN}|g" "$TMP/launcher.applescript" "$TMP/start-workbench.sh" 2>/dev/null || \
  { sed -i -e "s|__PORT__|${PORT}|g" -e "s|__WORKDIR__|${WORKDIR}|g" -e "s|__PYTHON__|${PYBIN}|g" "$TMP/launcher.applescript" "$TMP/start-workbench.sh"; }

/usr/bin/osacompile -o "$APP" "$TMP/launcher.applescript"
cp "$TMP/start-workbench.sh" "$APP/Contents/Resources/start-workbench.sh"
chmod +x "$APP/Contents/Resources/start-workbench.sh"

PLIST="$APP/Contents/Info.plist"
PB=/usr/libexec/PlistBuddy
set_key() {
  local key="$1" type="$2" value="$3"
  "$PB" -c "Set :${key} ${value}" "$PLIST" >/dev/null 2>&1 || "$PB" -c "Add :${key} ${type} ${value}" "$PLIST" >/dev/null
}
set_key CFBundleIdentifier string "com.bobby.fixed-income-workbench.launcher"
set_key CFBundleName string "固收工作台"
set_key CFBundleDisplayName string "固收工作台"
set_key CFBundleShortVersionString string "${VERSION}"
set_key CFBundleVersion string "${VERSION}"
set_key LSApplicationCategoryType string "public.app-category.finance"
set_key NSHighResolutionCapable bool true

if [ -n "$ICON_PNG" ] && [ -f "$ICON_PNG" ]; then
  ICONSET="$TMP/AppIcon.iconset"
  mkdir -p "$ICONSET"
  mk_icon() { /usr/bin/sips -z "$1" "$1" "$ICON_PNG" --out "$ICONSET/$2" >/dev/null; }
  mk_icon 16 icon_16x16.png
  mk_icon 32 icon_16x16@2x.png
  mk_icon 32 icon_32x32.png
  mk_icon 64 icon_32x32@2x.png
  mk_icon 128 icon_128x128.png
  mk_icon 256 icon_128x128@2x.png
  mk_icon 256 icon_256x256.png
  mk_icon 512 icon_256x256@2x.png
  mk_icon 512 icon_512x512.png
  mk_icon 1024 icon_512x512@2x.png
  /usr/bin/iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/AppIcon.icns"
  set_key CFBundleIconFile string "AppIcon"
fi
/usr/bin/xattr -dr com.apple.quarantine "$APP" 2>/dev/null || true
/usr/bin/codesign --force --deep --sign - "$APP" >/dev/null 2>&1 || true
echo "Created: $APP"
echo "Note: ad-hoc signed (no Developer ID). For this Mac only; App Store and notarization are not used."
