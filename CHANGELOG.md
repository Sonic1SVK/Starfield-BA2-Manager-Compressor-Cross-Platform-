# Changelog

All notable changes to **Starfield BA2 Manager** will be documented in this file.

## Unreleased

### Added
- **Add files to the open BA2** – right-click files/folders in the file browser ("Add to open BA2…") or drag them onto the archive contents. Existing files with the same path are replaced; the archive is rewritten via a temp file so the original stays intact on error. Compression state of the archive is preserved.
- **Inline DDS preview** – clicking a `.dds` in the file browser (or in the archive contents) shows a thumbnail with size / mip / DXGI info.

### Fixed
- **Windows crash on "Open in file manager"** (the code called `xdg-open`). Now uses Explorer on Windows and `QDesktopServices` elsewhere.
- Unhandled exceptions in GUI slots no longer abort the whole application; they are shown in a dialog.

## - 2026-12-11

### Added
- **Folder Tree View & Navigation** in the archive browser
- **Flatpak Packaging & Metadata Composer** (`build_flatpak.sh` and desktop integration files)
- **Expanded Linux Binary Support** (built on Ubuntu 22.04 with native desktop packages)

### Changed & Fixed
- **DX10 Source Format Preservation** when inspecting and testing repository archives
- **Localized Browser Labels** across supported languages
- **Directory Browsing Fixes** and **UTF-8 Encoding** for cross-platform GUI test logs

## - 2026-11-30

### Added
- **Configurable Compression Levels (0–9)**
- **DX10 Format Version Selector (v2 / v3)**
- **Automatic Audio Protection (`.wem` / `.wav`)**
- **Bundled `vgmstream-cli` on Windows & Linux**
- **Native Linux Desktop Packages & KDE Integration**

## - 2026-11-29

### Added
- **PyQt6 Graphical Interface (`ba2_gui.py`)**
- **BA2 Core Engine (`ba2_core.py`)**
- **Wwise `.wem` Audio Preview (`ba2_audio.py`)**
- **Integrated File Browser Context Menu**
- **Multi-Language Support (`ba2_lang.py`)**
- **Automated Test Suite (`test_ba2_manager.py`)**
