#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
APP_ID="io.github.Sonic1SVK.StarfieldBA2Manager"
BUILD_ROOT="$ROOT/build/flatpak"
REPO="$BUILD_ROOT/repo"
BUILD_DIR="$BUILD_ROOT/build"
OUTPUT="$ROOT/dist/Starfield-BA2-Manager-x86_64.flatpak"

flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
flatpak install --user -y --noninteractive flathub org.freedesktop.Platform//24.08 org.freedesktop.Sdk//24.08
mkdir -p "$ROOT/dist"
flatpak-builder --user --disable-rofiles-fuse --force-clean --repo="$REPO" "$BUILD_DIR" "$ROOT/packaging/io.github.Sonic1SVK.StarfieldBA2Manager.yml"
flatpak build-bundle "$REPO" "$OUTPUT" "$APP_ID" stable
echo "Flatpak bundle created: $OUTPUT"
