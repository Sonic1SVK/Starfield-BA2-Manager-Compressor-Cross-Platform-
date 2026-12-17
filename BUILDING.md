# Building Standalone Executables

You can package **Starfield BA2 Studio** into a standalone executable that requires no Python installation on the target machine.

## Build on Windows (Nuitka)

Install dependencies including Nuitka and run `build.bat` from Command Prompt or PowerShell:

```bat
pip install -r requirements.txt nuitka ordered-set zstandard
build.bat
```

The compiled executable will be output to `dist\Starfield-BA2-Manager.exe`.

## Build on Linux (PyInstaller)

Install dependencies and run the included build script:

```bash
pip install -r requirements.txt pyinstaller
chmod +x build.sh
./build.sh
```

The compiled binary will be output to `dist/Starfield-BA2-Manager`.

## Build Linux AppImage, DEB & Flatpak

After building the Linux binary with `./build.sh`:

```bash
APPIMAGETOOL=/path/to/appimagetool ./build_appimage.sh
./build_deb.sh
./build_flatpak.sh
```

The outputs are placed in `dist/` (`Starfield-BA2-Manager-x86_64.AppImage`, `.deb`, and `.flatpak`). If `vgmstream-cli` and its shared libraries are in `dist/`, they are included for audio preview.

> **Tip:** To bundle `.wem` audio support into your release archive, place `vgmstream-cli` (and its `.dll` files on Windows) inside the `dist/` folder next to the compiled executable before zipping it for distribution.
## Running Automated Tests

Run the unit, path-traversal, truncation, and headless GUI test suites locally:

```bash
QT_QPA_PLATFORM=offscreen python3 test_ba2_manager.py
QT_QPA_PLATFORM=offscreen python3 test_gui_auto.py
```

