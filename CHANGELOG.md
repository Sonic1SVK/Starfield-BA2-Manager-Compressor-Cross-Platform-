# Changelog

All notable changes to **Starfield BA2 Manager** will be documented in this file.

## - 2026-11-29

### Added
- **PyQt6 Graphical Interface (`ba2_gui.py`):** Full native desktop UI with asynchronous background workers (`QThread`) for non-blocking extraction, repacking, archive creation, and ZIP packaging.
- **BA2 Core Engine (`ba2_core.py`):** Support for `BTDX` v1, v2, and v3 archives (`GNRL` general files and `DX10` DDS texture chunks) with uncompressed, zlib, and LZ4 decompression/compression.
- **Wwise `.wem` Audio Preview (`ba2_audio.py`):** Direct in-archive audio playback via `vgmstream-cli` (with `ffmpeg` fallback) and native OS audio backends (`ffplay`, `paplay`, `pw-play`, `aplay`, `afplay`, `winsound`).
- **Integrated File Browser Context Menu:** Create directories, rename, cut, copy, and paste files directly within the built-in file tree.
- **Multi-Language Support (`ba2_lang.py`):** Instant switching between 15 languages with automatic system locale detection.
- **Automated Test Suite (`test_ba2_manager.py`):** End-to-end verification covering SHA-256 extraction integrity, GNRL/DX10 archive creation, path separator enforcement, `.wem` decoding, and headless GUI checks.
