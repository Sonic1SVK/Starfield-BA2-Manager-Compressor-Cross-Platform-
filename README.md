# Starfield BA2 Studio (v2.4.0)

Cross-platform **BA2 archive manager, extractor, repacker, and compressor** built with Python & PyQt6 for **Starfield**, **Fallout 4**, and **Fallout 76**.

## Key Features
- **Full BA2 Support (`GNRL` & `DX10`):** Read, extract, repack, compare, and create BA2 archives across versions **v1, v2, v3, v7, and v8** (including **DX10 v3 LZ4** and **zlib** compression levels `0–9`).
- **Automatic `.wem` Audio Protection:** Adding `.wem` files to an existing `.ba2` or modifying any archive containing Wwise `.wem` audio automatically forces **Compression Level 0 (No Compression)** so game voice and sound files always play reliably.
- **BA2 v2/v3 LZ4 & Raw Fallback:** Automatic fallback decompression handles mixed zlib/LZ4 and uncompressed blocks seamlessly.
- **Built-in DDS Texture & Audio Preview:**
  - Live DDS preview (`BC1–BC7`, `RGBA8`, `BGRA8`, `R8`) with mip-0 re-encoding test and header inspection.
  - Built-in `.wem` / `.wav` / `.ogg` playback powered by `vgmstream-cli`.
- **Customizable Quick Access & File Browser:**
  - One-click shortcuts to *Desktop*, *Documents*, *Downloads*, and *Home* below the drive tree, plus custom user-defined folders (`+ Add folder…` & *Settings -> Manage Custom Quick Access…*).
  - Drag-and-drop files or folders directly into open `.ba2` archives.
- **Archive Comparison & System Integration:**
  - Side-by-side `.ba2` diff tool (*File -> Compare two .ba2 archives…*) listing new, removed, and modified entries.
  - One-click `.ba2` file association (*Settings -> Associate .ba2 files with Starfield BA2 Studio*) on Windows and Linux.
  - Built-in GitHub update checker (*Help -> Check for Updates…*).
- **15 Languages:** English, Slovak, Czech, Polish, German, French, Spanish, Portuguese, Italian, Russian, Ukrainian, Turkish, Chinese, Japanese, and Korean.

## Installation & Usage
1. Download the latest prebuilt binary for **Windows (x64)** or **Linux (x64 / AppImage)** from [GitHub Releases](https://github.com).
2. Or run from source:
   ```bash
   pip install -r requirements.txt
   python ba2_gui.py
   ```

## License
See `LICENSE` for details.
