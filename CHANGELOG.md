# Changelog

## [v2.6.2] - 2026-12-18
### Added & Improved
- **Audio Player Bar & Playlist Navigation (`⏮` / `⏭` / `Esc`):** Dedicated bottom audio bar with track counter (`[1/N]`), previous/next track skipping, automatic multi-selection queue playback, `Esc` shortcut, and right-click *Play* / *Stop* actions.
- **File Browser Audio & Texture Preview / Conversion:** Double-click or right-click `.wem` / `.wav` / `.ogg` files directly in the left file browser to play, browse folder siblings, or batch-export `.wem` to `.wav`; preview `.dds` and `.png`/`.jpg`/`.webp`/`.bmp` files inline or full-screen and batch-convert **DDS ↔ PNG** (`BC1`–`BC7`).
- **Compact 2-Column Quick Access Grid:** Rearranged Quick Access into a clean 2-column button grid with one-click *Auto-Detect Games…* (`🎮`) so the file browser tree gets maximum vertical space.

## [v2.6.1] - 2026-12-18
### Added
- **Batch Export WEM Audio as WAV (`Export WEM as WAV…`):** Right-click selected `.wem` audio entries in any `.ba2` or `.bsa` archive to decode via `vgmstream-cli` and export directly to `.wav` preserving folder structure (localized across all 15 languages).

## [v2.6.0] - 2026-12-18
### Added
- **Auto-Detect Installed Games (`Auto-Detect Games…`):** Automatically scans Windows Registry (`HKLM`/`HKCU`) and Steam/GOG `libraryfolders.vdf` on Windows and Linux for installed Bethesda game `Data` directories (*Starfield*, *Fallout 4/76*, *Skyrim LE/SE/AE*, *Oblivion*, *Fallout 3/NV*) and adds them to Quick Access.
- **Smart Multi-Term & Wildcard Search Filter:** Archive entry filter now supports `|` OR groups, space-separated AND tokens, and `*` / `?` wildcards.
- **Batch Export DDS Textures as PNG:** Right-click selected `.dds` entries in any `.ba2` or `.bsa` archive to decode and export mip-0 images directly to `.png` preserving folder structure.
- **Silent Startup Update Check & Sound Notifications:** Automatically checks GitHub Releases in the background on startup and plays native OS completion/error sounds (toggleable in *Settings*).
- **Startup Preflight Check & Packaging Fixes:** Displays a native OS error dialog and writes `startup_error.log` if required runtime modules are missing, derives `.deb` package version dynamically from `APP_VERSION`, and restores `build_flatpak.sh`.

## [v2.5.1] - 2026-12-17
### Fixed
- **`.bsa` Extraction & Archive API Alignment:** Aligned `BSAArchive.extract(entries, out_dir, progress=None)` signature with `BA2Archive.extract` and added `BSAArchive.read_entry(f, entry)` so DDS preview, audio playback, and ZIP export work properly on `.bsa` archives.
- **`.bsa` Path Traversal Protection:** Routed extracted `.bsa` paths through `BA2Archive._safe_join` to prevent writing files outside the destination directory.
- **`.bsa` Backslash Normalization & Diff Accuracy:** Normalized backslash folder paths in `.bsa` entries on parse (`meshes\...` -> `meshes/...`) and updated `compare_archives()` to compare decompressed payloads so identical compressed/uncompressed `.bsa` entries are not flagged as changed.
- **Truncated Archive & DXGI Validation:** Added strict bounds checks across `.bsa` (`v103/v104/v105`) and `.ba2` parsing/reading to raise `BA2Error` on truncated headers or payloads, fixed `DXGI 88 (BGRX)` detection, and rejected unsupported DXGI formats before packing.
- **Archive Comparison & File Dialogs:** Updated side-by-side archive comparison, file open dialogs, and drag-and-drop handlers to support `.bsa` files via `BSAArchive`.
- **CI/CD Automated Release Tagging & Test Suite:** Fixed GitHub Actions release workflow to derive the release tag automatically from `APP_VERSION` / Git tags, and added automated unit, path-traversal, truncation, and headless GUI tests (`test_ba2_manager.py` & `test_gui_auto.py`) for Windows and Linux.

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
