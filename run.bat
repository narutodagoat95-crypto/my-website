@echo off
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment...
  python -m venv .venv
  .venv\Scripts\python.exe -m pip install --upgrade pip
  .venv\Scripts\python.exe -m pip install -r requirements.txt
  .venv\Scripts\python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cpu
)

echo.
echo   PixelLift is starting at http://127.0.0.1:8000
echo   Press Ctrl+C to stop.
echo.

ping -n 3 127.0.0.1 >nul
start "" http://127.0.0.1:8000

.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
pause
