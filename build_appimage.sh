#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
APPIMAGETOOL="${APPIMAGETOOL:-appimagetool}"
APPDIR="$ROOT/build/appimage/AppDir"
OUTPUT="$ROOT/dist/Starfield-BA2-Manager-x86_64.AppImage"

if ! command -v "$APPIMAGETOOL" >/dev/null 2>&1 && [[ ! -x "$APPIMAGETOOL" ]]; then
  echo "appimagetool is required (or set APPIMAGETOOL to its path)." >&2
  exit 1
fi
if [[ ! -x "$ROOT/dist/Starfield-BA2-Manager" ]]; then
  echo "Run build.sh first; dist/Starfield-BA2-Manager is missing." >&2
  exit 1
fi

rm -rf "$APPDIR"
mkdir -p \
  "$APPDIR/usr/bin" \
  "$APPDIR/usr/lib" \
  "$APPDIR/usr/share/applications" \
  "$APPDIR/usr/share/icons/hicolor/256x256/apps"

install -Dm755 "$ROOT/dist/Starfield-BA2-Manager" "$APPDIR/usr/bin/starfield-ba2-manager"
install -Dm755 "$ROOT/packaging/AppRun" "$APPDIR/AppRun"
sed 's/^Exec=starfield-ba2-manager /Exec=AppRun /' \
  "$ROOT/packaging/io.github.Sonic1SVK.StarfieldBA2Manager.desktop" \
  > "$APPDIR/io.github.Sonic1SVK.StarfieldBA2Manager.desktop"
install -Dm644 "$APPDIR/io.github.Sonic1SVK.StarfieldBA2Manager.desktop" \
  "$APPDIR/usr/share/applications/io.github.Sonic1SVK.StarfieldBA2Manager.desktop"
install -Dm644 "$ROOT/packaging/io.github.Sonic1SVK.StarfieldBA2Manager.png" \
  "$APPDIR/io.github.Sonic1SVK.StarfieldBA2Manager.png"
install -Dm644 "$ROOT/packaging/io.github.Sonic1SVK.StarfieldBA2Manager.png" \
  "$APPDIR/usr/share/icons/hicolor/256x256/apps/io.github.Sonic1SVK.StarfieldBA2Manager.png"

if [[ -x "$ROOT/dist/vgmstream-cli" ]]; then
  install -Dm755 "$ROOT/dist/vgmstream-cli" "$APPDIR/usr/bin/vgmstream-cli"
fi
find "$ROOT/dist" -maxdepth 1 -type f -name 'lib*.so*' \
  -exec cp -a -t "$APPDIR/usr/lib" -- {} +

mkdir -p "$ROOT/dist"
ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 \
  "$APPIMAGETOOL" "$APPDIR" "$OUTPUT"
echo "AppImage created: $OUTPUT"
