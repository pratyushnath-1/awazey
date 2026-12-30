@echo off
rem Opens Awazey in its own window, like the icon on the Desktop does.
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo Run the installer first: Install on Windows.bat
  pause
  exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" "window.py"
