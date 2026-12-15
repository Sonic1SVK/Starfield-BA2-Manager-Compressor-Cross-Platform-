# Changelog

## [v2.5.0] - 2026-12-15
### Added
- **Skyrim & Bethesda `.bsa` Archive Support (`v103 / v104 / v105`):** Added `bsa_core.py` to open, browse, preview DDS/audio files, and extract `.bsa` archives for **Skyrim LE (zlib)**, **Skyrim SE/AE/VR (LZ4)**, **Oblivion**, **Fallout 3**, and **Fallout: New Vegas**.

## [v2.4.0] - 2026-12-15
### Added
- **Help Menu (`About` & `Check for Updates`):** Displays current build (`v2.4.0`), repository link, and checks GitHub Releases API for newer versions.
- **`.ba2` File Association:** One-click registration in *Settings* for Windows (`HKCU`) and Linux (`.desktop` / `xdg-mime`).
- **Customizable Quick Access Panel:** Localized shortcuts (*Desktop*, *Documents*, *Downloads*, *Home*) plus user-defined custom folders (`+ Add folder…` & *Manage Custom Quick Access…*) toggleable in *Settings*.
- **Archive Comparison (`Compare two .ba2 archives…`):** Added side-by-side diff viewer in the *File* menu.
- **Custom Application Icon:** Added bespoke Constellation/Starfield BA2 Studio icon (`app_icon.ico` / `app_icon.png`).

### Fixed
- **Automatic Zero-Compression for `.wem` Archives:** Adding `.wem` files to an existing `.ba2` (or modifying any archive containing `.wem` files alongside `.ffxanim`) automatically enforces compression level `0` (`None`).
- **BA2 v2/GNRL Decompression Fallback:** Added fallback to `lz4.block` and uncompressed payloads (`packed == size`) when `zlib.decompress` encounters non-zlib blocks (`Error -3`).
- **Full Localization Cleanup:** Unified application title (`Starfield BA2 Studio`) and translated context menus, *Settings*, *Help*, and column headers across all 15 supported languages.
