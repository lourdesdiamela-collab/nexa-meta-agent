@echo off
chcp 65001 > nul
set PYTHONUTF8=1
cd /d "%~dp0"
echo Corriendo tests...
echo.
"%LOCALAPPDATA%\Programs\Python\Python311\python.exe" -m pytest tests/ -v
pause
