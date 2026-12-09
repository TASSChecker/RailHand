@echo off
setlocal
cd /d "%~dp0"
py -3.10 -m pip install -r requirements.txt
py -3.10 -m PyInstaller --noconfirm --clean --onefile --windowed --name RailHand --add-data "assets;assets" railhand_overlay.py
if errorlevel 1 (
  echo Build failed. Check Python 3.10+ and dependencies.
  pause
  exit /b 1
)
echo EXE created: dist\RailHand.exe
pause
