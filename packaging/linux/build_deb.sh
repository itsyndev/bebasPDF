#!/usr/bin/env bash
# Buat paket .deb (Ubuntu/Debian/Mint) dan .tar.gz dari hasil PyInstaller.
# Pakai: bash packaging/linux/build_deb.sh   (jalankan setelah pyinstaller)
set -euo pipefail
cd "$(dirname "$0")/../.."
VERSION=$(python3 -c "import bebaspdf; print(bebaspdf.__version__)")
ARCH=$(dpkg --print-architecture 2>/dev/null || echo amd64)
SRC=dist/BebasPDF
[ -d "$SRC" ] || { echo "Jalankan pyinstaller dulu (dist/BebasPDF tidak ada)"; exit 1; }

PKG=build/deb/bebaspdf_${VERSION}_${ARCH}
rm -rf "$PKG"
mkdir -p "$PKG/DEBIAN" "$PKG/opt" "$PKG/usr/bin" "$PKG/usr/share/applications" \
         "$PKG/usr/share/icons/hicolor/512x512/apps"
cp -r "$SRC" "$PKG/opt/bebaspdf"
ln -s /opt/bebaspdf/BebasPDF "$PKG/usr/bin/bebaspdf"
cp packaging/linux/bebaspdf.desktop "$PKG/usr/share/applications/"
cp bebaspdf/resources/icon.png "$PKG/usr/share/icons/hicolor/512x512/apps/bebaspdf.png"
SIZE=$(du -sk "$PKG" | cut -f1)
cat > "$PKG/DEBIAN/control" <<CTL
Package: bebaspdf
Version: ${VERSION}
Section: office
Priority: optional
Architecture: ${ARCH}
Installed-Size: ${SIZE}
Depends: libegl1, libgl1, libxkbcommon-x11-0, libxcb-cursor0, libxcb-icccm4, libxcb-keysyms1, libxcb-shape0, libfontconfig1, libdbus-1-3
Recommends: libreoffice-writer, libreoffice-calc, libreoffice-impress
Maintainer: BebasPDF <noreply@example.com>
Homepage: https://www.libreoffice.org/
Description: Penampil, editor, dan konverter PDF gratis
 BebasPDF bisa membuka, mengedit, menggabung, memecah, dan mengonversi PDF
 ke/dari Word, Excel, PowerPoint, dan gambar. LibreOffice dibutuhkan untuk
 konversi dokumen Office ke PDF.
CTL
cat > "$PKG/DEBIAN/postinst" <<'POST'
#!/bin/sh
command -v update-desktop-database >/dev/null && update-desktop-database -q || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q /usr/share/icons/hicolor || true
POST
chmod 755 "$PKG/DEBIAN/postinst"
mkdir -p release
dpkg-deb --root-owner-group --build "$PKG" "release/bebaspdf_${VERSION}_${ARCH}.deb"
tar -C dist -czf "release/BebasPDF-${VERSION}-linux-${ARCH}.tar.gz" BebasPDF
ls -lh release/
