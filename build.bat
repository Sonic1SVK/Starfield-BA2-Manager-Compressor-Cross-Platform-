@echo off
python -m PyInstaller --noconfirm --onefile --windowed --icon="app_icon.ico" --add-data="app_icon.ico;." --add-data="app_icon.png;." --name "Starfield-BA2-Manager" --hidden-import "ba2_core" --hidden-import "bsa_core" --hidden-import "lz4.frame" --hidden-import "ba2_audio" --hidden-import "ba2_lang" --hidden-import "lz4.block" --hidden-import "texture2ddecoder" --hidden-import "ispc_texcomp" ba2_gui.py
if errorlevel 1 exit /b 1
if not exist "dist\Starfield-BA2-Manager.exe" exit /b 1
echo Build complete: dist\Starfield-BA2-Manager.exe
