@echo off
rem Opens Awazey and Nazarey together in one window. For when the icons on the Desktop are missing.
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo Run the installer first: Install on Windows.bat
  pause
  exit /b 1
)
set AWAZEY_APP=all
start "" ".venv\Scripts\pythonw.exe" "window.py"
