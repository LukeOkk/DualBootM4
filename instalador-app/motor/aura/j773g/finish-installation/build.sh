#!/bin/bash
# Builds "Finish Installation.app" for the J773g stub: native arm64 launcher,
# localized display name (Recovery's Springboard needs it), ad-hoc signature.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out="${1:-$here/build}"
app="$out/Finish Installation.app"
rm -rf "$app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources/en.lproj"
xcrun clang -arch arm64 -mmacosx-version-min=13.0 -O2 -Wall -Wextra -Werror \
  -o "$app/Contents/MacOS/Finish Installation" "$here/launcher.c"
cat > "$app/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleExecutable</key><string>Finish Installation</string>
<key>CFBundleIdentifier</key><string>org.aurora.aura.j773g.finish-installation</string>
<key>CFBundleName</key><string>Finish Installation</string>
<key>CFBundleDisplayName</key><string>Finish Installation</string>
<key>CFBundleDevelopmentRegion</key><string>en</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>1.1</string>
<key>CFBundleVersion</key><string>2</string>
<key>LSMinimumSystemVersion</key><string>13.0</string>
<key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
printf '"CFBundleDisplayName" = "Finish Installation";\n"CFBundleName" = "Finish Installation";\n' \
  > "$app/Contents/Resources/en.lproj/InfoPlist.strings"
cat > "$app/Contents/Resources/step2.command" <<'CMD'
#!/bin/bash
# Runs the J773g 1TR kit in this Terminal window.
here=$(cd "${0%/*}" && pwd)
kit="$here/../../../aura-j773g/j773g-1tr.sh"
if /bin/bash "$kit" --check; then
    echo
    /bin/bash "$kit"
fi
echo
echo "Para repetir: bash $kit --check   |   bash $kit"
exec /bin/bash
CMD
chmod 755 "$app/Contents/Resources/step2.command"
printf '#!/bin/bash\nhere=$(cd "${0%%/*}" && pwd)\nexec /bin/bash "$here/../../../aura-j773g/j773g-1tr.sh" "$@"\n' \
  > "$app/Contents/Resources/step2.sh"
chmod 755 "$app/Contents/Resources/step2.sh"
plutil -lint "$app/Contents/Info.plist" "$app/Contents/Resources/en.lproj/InfoPlist.strings" >/dev/null
codesign --force --sign - "$app"
codesign --verify --deep --strict "$app"
echo "$app"
