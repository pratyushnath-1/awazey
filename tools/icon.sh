#!/bin/bash
# Puts the icons of Awazey and Nazarey on the Desktop of a Mac, or only the one named behind it. Run by the installer from the Awazey folder.
# Both are tools/window.swift, already built as icon/awazey-mac, because most Macs have no compiler.
HERE="$(cd "$(dirname "$0")/.." && pwd)"; DESK="${AWAZEY_DESKTOP:-$HOME/Desktop}"; DATA="${AWAZEY_DATA:-$HERE/data}"
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT; failed=0
info() { /usr/libexec/PlistBuddy -c "$2" "$1" 2>/dev/null; }

make_icon() { # name, part
  local name="$1" part="$2" id app="$DESK/$1.app" new="$work/$1.app"
  id="in.pratyushnath.$(echo "$name" | tr A-Z a-z)"
  if [ -e "$app" ] && [ "$(info "$app/Contents/Info.plist" "Print CFBundleIdentifier")" != "$id" ]; then
    echo "There is already another $name on your Desktop, so its icon was not added."; return 1
  fi
  mkdir -p "$new/Contents/MacOS" "$new/Contents/Resources" "$DESK"
  cat "$HERE/icon/$(echo "$name" | tr A-Z a-z).icns" > "$new/Contents/Resources/app.icns"
  cat > "$new/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>$id</string>
<key>CFBundleName</key><string>$name</string>
<key>CFBundleExecutable</key><string>$name</string>
<key>CFBundleIconFile</key><string>app</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>2.0</string>
<key>CFBundleVersion</key><string>2</string>
<key>LSMinimumSystemVersion</key><string>13.0</string>
<key>NSHighResolutionCapable</key><true/>
<key>NSHumanReadableCopyright</key><string>by Pratyush Nath</string>
<key>NSMicrophoneUsageDescription</key><string>$name uses the microphone when you record a voice to clone.</string>
<key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
<key>AwazeyPart</key><string>$part</string>
</dict></plist>
PLIST
  plutil -insert AwazeyFolder -string "$HERE" "$new/Contents/Info.plist"
  cat "$HERE/icon/awazey-mac" > "$new/Contents/MacOS/$name" && chmod +x "$new/Contents/MacOS/$name" || { echo "The icon of $name could not be made."; return 1; }
  codesign --force --sign - "$new" 2>/dev/null
  rm -rf "$app" && mv "$new" "$app" && touch "$app" || { echo "The icon of $name could not be put on your Desktop."; return 1; }
}

for name in ${1:-Awazey Nazarey}; do
  [ "$name" = Nazarey ] && part=pictures || part=voice
  make_icon "$name" "$part" || failed=1
done
[ "$failed" = 0 ] && mkdir -p "$DATA" && touch "$DATA/two-icons" # window.py looks for this
exit $failed
