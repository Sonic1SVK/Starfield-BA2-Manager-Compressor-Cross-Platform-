#!/usr/bin/env bash
set -e
pyinstaller --noconfirm --onefile --windowed \
  --name "Starfield-BA2-Manager" \
  --hidden-import "ba2_core" \
  --hidden-import "ba2_audio" \
  --hidden-import "ba2_lang" \
  --hidden-import "lz4.block" \
  ba2_gui.py
echo "Build complete: dist/Starfield-BA2-Manager"
