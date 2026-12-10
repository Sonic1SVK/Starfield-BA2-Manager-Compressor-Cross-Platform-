# Building Standalone Executables (PyInstaller)

You can package **Starfield BA2 Manager** into a standalone executable that requires no Python installation on the target machine.

## Install PyInstaller

```bash
pip install pyinstaller
```

## Build on Linux

Run the included build script:

```bash
chmod +x build.sh
./build.sh
```

The compiled binary will be output to `dist/Starfield-BA2-Manager`.

## Build on Windows

Run `build.bat` from Command Prompt or PowerShell:

```bat
build.bat
```

The compiled executable will be output to `dist\Starfield-BA2-Manager.exe`.

## Build Linux AppImage

Install the Linux dependencies and PyInstaller, then build the executable:

```bash
pip install -r requirements.txt pyinstaller
./build.sh
```

Install `appimagetool`, then create the AppImage:

```bash
APPIMAGETOOL=/path/to/appimagetool ./build_appimage.sh
```

The output is `dist/Starfield-BA2-Manager-x86_64.AppImage`. If `vgmstream-cli`
and its shared libraries are in `dist/`, they are included for audio preview.

## Build Linux Flatpak

Install `flatpak` and `flatpak-builder`, add Flathub, then run:

```bash
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
./build_flatpak.sh
```

The output is `dist/Starfield-BA2-Manager-x86_64.flatpak`; the script installs
the KDE runtime and SDK required by the manifest.

> **Tip:** To bundle `.wem` audio support into your release archive, place `vgmstream-cli` (and its `.dll` files on Windows) inside the `dist/` folder next to the compiled executable before zipping it for distribution.
