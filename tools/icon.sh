#!/bin/bash
# Puts the Awazey icon on the Desktop of a Mac. Run by the installer from the Awazey folder.
# The app is tools/window.swift, already built as icon/awazey-mac, because most Macs have no compiler.
HERE="$(cd "$(dirname "$0")/.." && pwd)"; DESK="${AWAZEY_DESKTOP:-$HOME/Desktop}"; APP="$DESK/Awazey.app"; ID=in.pratyushnath.awazey
info() { /usr/libexec/PlistBuddy -c "$2" "$1" 2>/dev/null; }
if [ -e "$APP" ] && [ "$(info "$APP/Contents/Info.plist" "Print CFBundleIdentifier")" != "$ID" ]; then
  echo "There is already another Awazey on your Desktop, so the icon was not added."; exit 1
fi
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT; new="$work/Awazey.app"
mkdir -p "$new/Contents/MacOS" "$new/Contents/Resources" "$DESK"
cat "$HERE/icon/awazey.icns" > "$new/Contents/Resources/awazey.icns"
cat > "$new/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>in.pratyushnath.awazey</string>
<key>CFBundleName</key><string>Awazey</string>
<key>CFBundleExecutable</key><string>Awazey</string>
<key>CFBundleIconFile</key><string>awazey</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>1.0</string>
<key>CFBundleVersion</key><string>1</string>
<key>LSMinimumSystemVersion</key><string>13.0</string>
<key>NSHighResolutionCapable</key><true/>
<key>NSHumanReadableCopyright</key><string>by Pratyush Nath</string>
<key>NSMicrophoneUsageDescription</key><string>Awazey uses the microphone when you record a voice to clone.</string>
<key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
</dict></plist>
PLIST
plutil -insert AwazeyFolder -string "$HERE" "$new/Contents/Info.plist"
cat "$HERE/icon/awazey-mac" > "$new/Contents/MacOS/Awazey" && chmod +x "$new/Contents/MacOS/Awazey" || { echo "The icon could not be made."; exit 1; }
codesign --force --sign - "$new" 2>/dev/null
rm -rf "$APP" && mv "$new" "$APP" && touch "$APP" || { echo "The icon could not be put on your Desktop."; exit 1; }
