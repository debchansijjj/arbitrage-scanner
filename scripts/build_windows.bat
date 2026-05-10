@echo off
REM Build a standalone Windows .exe for the GUI.
REM Usage:  scripts\build_windows.bat
REM Requires:  pip install pyinstaller

setlocal
set ROOT=%~dp0..

cd /d "%ROOT%"

pip install pyinstaller >nul
pyinstaller --noconfirm --clean --name ArbitrageScanner ^
  --windowed ^
  --add-data ".env.example;." ^
  src\arbitrage_scanner\main.py

echo Build artefact: dist\ArbitrageScanner\ArbitrageScanner.exe
endlocal
