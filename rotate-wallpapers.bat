@echo off
cd /d "%~dp0"

:: Use the virtual environment's Python if it exists
if exist ".venv\Scripts\python.exe" (
    .venv\Scripts\python.exe rotate_wallpapers.py
) else (
    python rotate_wallpapers.py
)

echo Wallpaper rotator stopped.
pause