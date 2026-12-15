# Building Starfield BA2 Studio v2.4.0

## Windows
```bat
pip install pyinstaller -r requirements.txt
build.bat
```
Output: `dist\Starfield-BA2-Manager.exe` (with embedded `app_icon.ico` & `app_icon.png`).

## Linux / AppImage / DEB
```bash
pip install pyinstaller -r requirements.txt
bash build.sh
bash build_appimage.sh
bash build_deb.sh
```
