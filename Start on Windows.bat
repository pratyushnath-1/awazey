@echo off
rem Opens Awazey. Close this window to stop it.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run the installer first: Install on Windows.bat
  pause
  exit /b 1
)
set PYTHONUTF8=1
echo Awazey is starting. Keep this window open while you use it.
start "" /min powershell -NoProfile -Command "foreach ($i in 1..90) { Start-Sleep 1; try { Invoke-WebRequest -UseBasicParsing http://localhost:7860/ | Out-Null; Start-Process http://localhost:7860; break } catch {} }"
".venv\Scripts\python.exe" server.py
pause
