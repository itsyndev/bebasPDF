#!/usr/bin/env bash
# Buat file .dmg dari BebasPDF.app (jalankan di macOS setelah pyinstaller).
set -euo pipefail
cd "$(dirname "$0")/../.."
VERSION=$(python3 -c "import bebaspdf; print(bebaspdf.__version__)")
ARCH=$(uname -m)
APP=dist/BebasPDF.app
[ -d "$APP" ] || { echo "dist/BebasPDF.app tidak ada, jalankan pyinstaller dulu"; exit 1; }
# Tanda tangan ad-hoc: wajib di Apple Silicon agar aplikasi mau berjalan.
codesign --force --deep --sign - "$APP"
STAGE=build/dmg
rm -rf "$STAGE" && mkdir -p "$STAGE" release
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
hdiutil create -volname "BebasPDF" -srcfolder "$STAGE" -ov -format UDZO \
  "release/BebasPDF-${VERSION}-macos-${ARCH}.dmg"
ls -lh release/
