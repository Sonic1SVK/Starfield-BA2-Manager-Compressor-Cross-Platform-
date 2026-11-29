# Starfield BA2 Manager

Cross-platform GUI & CLI utility for Starfield `.ba2` archives (`GNRL` and `DX10`, zlib & LZ4), built with Python and **PyQt6**.

![Starfield BA2 Manager Screenshot](screenshot.png)

## Downloads (Standalone v2.0.0)
Pre-built standalone packages are available on the **[Releases page](../../releases/latest)**:
- **Windows:** `Starfield-BA2-Manager-Windows-x64.zip` (includes bundled `vgmstream-cli.exe` for `.wem` audio).
- **Linux:** `Starfield-BA2-Manager-Linux-x64.tar.gz`.

## Key Features
- **BA2 Support:** Parse, extract, repack, and create archives (versions 1–3).
- **Audio Preview:** Decode and play `.wem`, `.wav`, `.ogg`, `.mp3`, and `.flac` files directly.
- **Multilingual:** 15 supported languages.

## Running from Source
See [INSTALL.md](INSTALL.md) for details:
```bash
gh repo clone Sonic1SVK/Starfield-BA2-Manager-Compressor-Cross-Platform-
cd Starfield-BA2-Manager-Compressor-Cross-Platform-
pip install -r requirements.txt
python3 ba2_gui.py
```

## License
MIT License — see [LICENSE](LICENSE) for details.
