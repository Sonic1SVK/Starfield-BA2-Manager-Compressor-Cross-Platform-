# Starfield BA2 Manager

Cross-platform GUI & CLI utility for Bethesda `.ba2` archives (`GNRL` and `DX10`, zlib & LZ4), built with Python and **PyQt6**.

![Starfield BA2 Manager Screenshot](GUI.png)

## Downloads (Standalone v2.0.0)
Pre-built standalone packages are available on the **[Releases page](../../releases/latest)**:
- **Windows:** `Starfield-BA2-Manager-Windows-x64.zip` (includes bundled `vgmstream-cli.exe` for `.wem` audio).
- **Linux:** `Starfield-BA2-Manager-Linux-x64.tar.gz`.
- **Linux AppImage:** `Starfield-BA2-Manager-x86_64.AppImage`.
- **Linux Flatpak:** `Starfield-BA2-Manager-x86_64.flatpak` (install with `flatpak install --user ./Starfield-BA2-Manager-x86_64.flatpak`).

## Key Features
- **BA2 Support:** Parse, extract, repack, and create archives for Fallout 4/76 (v1), Fallout 4 Next-Gen (v8), and Starfield (v2/v3).
- **DDS tools:** Preview BC-compressed textures, inspect DDS/BA2 header and mip-size consistency, compare stored sizes across archives, and encode/export a first-mip BC1/3/4/5/6H/7 test texture.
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
