@echo off
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo Please run setup.bat first.
  pause
  exit /b
)

powershell -NoProfile -Command "Start-Process -FilePath '%~dp0.venv\Scripts\python.exe' -ArgumentList '-m','uvicorn','app:app','--host','127.0.0.1','--port','8000' -WorkingDirectory '%~dp0' -WindowStyle Hidden | Out-Null"

echo PixelLift is running in the background at http://127.0.0.1:8000
ping -n 3 127.0.0.1 >nul
start "" http://127.0.0.1:8000
