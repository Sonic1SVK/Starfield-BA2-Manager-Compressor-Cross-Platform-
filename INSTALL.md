# Installation Guide
- **Option 1 (Recommended):** Download binaries from [Releases page](releases/latest).
- **Option 2 (Source):** Requires Python 3.11+, PyQt6, lz4, texture2ddecoder, and ispc_texcomp.

On Linux, the AppImage can be run after making it executable:
```bash
chmod +x Starfield-BA2-Manager-x86_64.AppImage
./Starfield-BA2-Manager-x86_64.AppImage
```

Install the Flatpak bundle with:
```bash
flatpak install --user ./Starfield-BA2-Manager-x86_64.flatpak
```

```bash
git clone https://github.com
cd Starfield-BA2-Manager-Compressor-Cross-Platform-
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 ba2_gui.py
```
