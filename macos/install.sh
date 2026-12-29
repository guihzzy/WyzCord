#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# wyzcord installer for macOS (../install.sh runs this on a Mac). It never touches Discord's own app
# or your keychain's trust settings.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
. launchers/environment.sh
install_options "$@"

# macOS won't load a library that is "quarantined" (from a browser download) into Phoenix
xattr -dr com.apple.quarantine "$ROOT" 2>/dev/null || true

if [ "$PREPARED" = 0 ]; then
    echo "wyzcord: setting up Python"
    if ! own_python; then
        PY=""
        for p in python3.14 python3.13 python3.12 python3; do
            if command -v "$p" >/dev/null && "$p" -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2>/dev/null; then
                PY=$p; break
            fi
        done
        [ -n "$PY" ] || { echo "wyzcord: install Python 3.12 or newer first (python.org or 'brew install python')" >&2; exit 1; }
        rm -rf python
        setup_environment "$PY" "$PREPARE"
    fi

    if [ ! -f macos/wyzcord_mac.dylib ]; then
        echo "wyzcord: building the hook library"
        command -v cc >/dev/null || { echo "wyzcord: install Xcode's command line tools first: xcode-select --install" >&2; exit 1; }
        make -s -C macos
    fi
    chmod +x macos/wyzcord
fi
if [ -n "$PREPARE" ]; then exit 0; fi

BIN=$HOME/.local/bin
mkdir -p "$BIN"
ln -sf "$ROOT/macos/wyzcord" "$BIN/wyzcord"

# for Launchpad and Spotlight
APP=$HOME/Applications/wyzcord.app
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cat > "$APP/Contents/MacOS/wyzcord" <<EOF
#!/bin/bash
exec "$ROOT/macos/wyzcord" >>"\$HOME/.local/share/wyzcord/launcher.log" 2>&1
EOF
chmod +x "$APP/Contents/MacOS/wyzcord"
cat > "$APP/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key><string>wyzcord</string>
    <key>CFBundleDisplayName</key><string>wyzcord</string>
    <key>CFBundleIdentifier</key><string>dev.wyzcord.launcher</string>
    <key>CFBundleExecutable</key><string>wyzcord</string>
    <key>CFBundleIconFile</key><string>wyzcord</string>
    <key>CFBundlePackageType</key><string>APPL</string>
    <key>CFBundleVersion</key><string>$(cat VERSION)</string>
    <key>CFBundleShortVersionString</key><string>$(cat VERSION)</string>
    <key>LSUIElement</key><true/>
    <key>NSAppleEventsUsageDescription</key><string>Music Activity asks Music and Spotify which song is playing.</string>
</dict>
</plist>
EOF
ICONSET=$(mktemp -d)/wyzcord.iconset
mkdir -p "$ICONSET"
for s in 16 32 128 256; do
    sips -z $s $s assets/icon-256.png --out "$ICONSET/icon_${s}x${s}.png" >/dev/null 2>&1 || true
done
iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/wyzcord.icns" 2>/dev/null || true
rm -rf "$(dirname "$ICONSET")"
mkdir -p "$HOME/.local/share/wyzcord"

echo "wyzcord: installed. Open 'wyzcord' from Launchpad or Spotlight, or run 'wyzcord'."
echo "        The first start prepares wyzcord's copy of Phoenix; sign in to Discord there once."
case ":$PATH:" in *":$BIN:"*) ;; *) echo "wyzcord: add $BIN to your PATH to run it by name";; esac
