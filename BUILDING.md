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

> **Tip:** To bundle `.wem` audio support into your release archive, place `vgmstream-cli` (and its `.dll` files on Windows) inside the `dist/` folder next to the compiled executable before zipping it for distribution.
