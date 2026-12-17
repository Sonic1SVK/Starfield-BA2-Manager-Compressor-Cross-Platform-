# Installation Guide
- **Option 1 (Recommended):** Download binaries from the [Releases page](https://github.com).
- **Option 2 (Source):** Requires Python 3.11+, PyQt6, lz4, texture2ddecoder, and ispc_texcomp.

### Linux Packages
- **AppImage:**
  ```bash
  chmod +x Starfield-BA2-Manager-x86_64.AppImage
  ./Starfield-BA2-Manager-x86_64.AppImage
  ```
- **Debian / Ubuntu (`.deb`):**
  ```bash
  sudo apt install ./starfield-ba2-manager_*_amd64.deb
  ```
- **Flatpak (`.flatpak`):**
  ```bash
  flatpak install --user Starfield-BA2-Manager-x86_64.flatpak
  ```

### Run from Source
```bash
git clone https://github.com
cd Starfield-BA2-Manager-Compressor-Cross-Platform-
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 ba2_gui.py
```
