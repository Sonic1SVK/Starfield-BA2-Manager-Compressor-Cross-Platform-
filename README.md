# Starfield BA2 Manager

A fast, cross-platform GUI & CLI utility for inspecting, extracting, repacking, creating, and previewing Bethesda **Starfield** `.ba2` archives (**GNRL** and **DX10** textures, zlib & LZ4 compression), built with Python and **PyQt6**.

## Features

- **Full BA2 Archive Support (`GNRL` & `DX10`):** Parse, extract, repack, and create Starfield `.ba2` archives (versions 1, 2, and 3 with uncompressed, zlib, or LZ4 payloads).
- **Game-Ready Path Handling:** Automatically writes Windows-style backslashes (`\`) inside `.ba2` name tables for Starfield and Creation Kit compatibility, while exporting `.zip` archives with standard forward slashes (`/`).
- **Built-in Wwise `.wem` Audio Preview:** Decode and play `.wem` (Vorbis / Opus), `.wav`, `.ogg`, `.mp3`, and `.flac` files directly from inside `.ba2` archives using `vgmstream-cli` or `ffmpeg`.
- **Integrated File Browser:** Browse local directories, drag & drop `.ba2` files, create folders, rename, cut, copy, and paste files directly before packing.
- **ZIP Export:** Export selected entries or entire archives directly to `.zip` (with an optional *"Also ZIP"* toggle during extraction).
- **Fast Search & Regex Filtering:** Filter thousands of entries instantly using plain text, wildcards (`*`, `?`), or regular expressions (`Regex`).
- **15 Languages Included:** Instant runtime UI translation across English, Slovak, Czech, Polish, German, French, Spanish, Portuguese, Italian, Russian, Ukrainian, Turkish, Chinese, Japanese, and Korean.

## Quick Start

See [INSTALL.md](INSTALL.md) for full setup instructions on Linux and Windows, or [BUILDING.md](BUILDING.md) to compile standalone executables with PyInstaller.

```bash
pip install -r requirements.txt
python3 ba2_gui.py
```

## Project Structure

| File | Description |
| :--- | :--- |
| `ba2_gui.py` | PyQt6 graphical user interface with async workers and audio preview |
| `ba2_core.py` | Binary BA2 parser, extractor, packer (`GNRL` / `DX10`), ZIP & archive diff engine |
| `ba2_audio.py` | Wwise `.wem` decoder wrapper (`vgmstream-cli` / `ffmpeg`) and native audio player |
| `ba2_lang.py` | Localization engine supporting 15 languages with automatic locale detection |
| `test_ba2_manager.py` | Automated unit & headless PyQt6 test suite |

## Automated Testing

```bash
QT_QPA_PLATFORM=offscreen python3 test_ba2_manager.py
```

## License

MIT License
