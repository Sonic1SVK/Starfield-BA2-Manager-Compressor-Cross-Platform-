#!/usr/bin/env bash
set -e

VERSION=$(python3 -c 'import re; print(re.search(r"APP_VERSION\\s*=\\s*\"([^"]+)\"", open("ba2_gui.py", encoding="utf-8").read()).group(1))')
PKG_NAME="starfield-ba2-manager"
ARCH="amd64"
BUILD_DIR="build/deb_${PKG_NAME}_${VERSION}_${ARCH}"

rm -rf "$BUILD_DIR"
mkdir -p "$BUILD_DIR/DEBIAN"
mkdir -p "$BUILD_DIR/usr/bin"
mkdir -p "$BUILD_DIR/usr/share/applications"
mkdir -p "$BUILD_DIR/usr/share/icons/hicolor/256x256/apps"
mkdir -p "$BUILD_DIR/usr/share/mime/packages"

cat <<EOF > "$BUILD_DIR/DEBIAN/control"
Package: ${PKG_NAME}
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: ${ARCH}
Maintainer: Sonic1SVK
Description: Starfield BA2 Manager and Compressor (Cross-Platform GUI & CLI)
EOF

cp dist/Starfield-BA2-Manager "$BUILD_DIR/usr/bin/starfield-ba2-manager"
chmod 755 "$BUILD_DIR/usr/bin/starfield-ba2-manager"

if [ -f dist/vgmstream-cli ]; then
  cp dist/vgmstream-cli "$BUILD_DIR/usr/bin/vgmstream-cli"
  chmod 755 "$BUILD_DIR/usr/bin/vgmstream-cli"
fi

cp packaging/io.github.Sonic1SVK.StarfieldBA2Manager.desktop "$BUILD_DIR/usr/share/applications/"
sed -i 's|Exec=.*|Exec=/usr/bin/starfield-ba2-manager %F|' "$BUILD_DIR/usr/share/applications/io.github.Sonic1SVK.StarfieldBA2Manager.desktop"
cp packaging/io.github.Sonic1SVK.StarfieldBA2Manager.png "$BUILD_DIR/usr/share/icons/hicolor/256x256/apps/"
cp packaging/starfield-ba2-manager-mime.xml "$BUILD_DIR/usr/share/mime/packages/"

dpkg-deb --build --root-owner-group "$BUILD_DIR" "dist/${PKG_NAME}_${VERSION}_${ARCH}.deb"
echo "DEB build complete: dist/${PKG_NAME}_${VERSION}_${ARCH}.deb"
