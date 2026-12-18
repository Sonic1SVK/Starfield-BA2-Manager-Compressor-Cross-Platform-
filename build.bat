@echo off
if exist "dist" rmdir /s /q "dist"
if exist "build" rmdir /s /q "build"
python -m nuitka --standalone --assume-yes-for-downloads --windows-console-mode=disable --enable-plugin=pyqt6 --include-module=ba2_core --include-module=bsa_core --include-module=ba2_audio --include-module=ba2_lang --include-module=lz4.block --include-module=lz4.frame --include-module=texture2ddecoder --include-module=ispc_texcomp --include-data-files=app_icon.ico=app_icon.ico --include-data-files=app_icon.png=app_icon.png --windows-icon-from-ico=app_icon.ico --output-dir=build --output-filename=Starfield-BA2-Manager.exe ba2_gui.py
if errorlevel 1 exit /b 1
mkdir "dist"
xcopy /e /i /y "build\ba2_gui.dist\*" "dist\"
if exist "vgmstream-cli.exe" copy /y "vgmstream-cli.exe" "dist"
if exist "*.dll" copy /y "*.dll" "dist"
if not exist "dist\Starfield-BA2-Manager.exe" exit /b 1
echo Nuitka build complete: dist\Starfield-BA2-Manager.exe
