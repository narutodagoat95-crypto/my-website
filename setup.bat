@echo off
cd /d "%~dp0"
echo Setting up PixelLift...

if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv
)
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cpu

echo.
echo Checking the bundled AI engine...
.venv\Scripts\python.exe -c "from upscaler import upscaler; upscaler.wait_until_ready(); print(upscaler.status())"

echo.
echo Setup complete. Run run.bat to start the app.
pause
