@echo off
chcp 65001 > nul
set PYTHONUTF8=1
set PYTHONPATH=%~dp0
cd /d "%~dp0"
echo.
echo  NEXA Meta Ads Agent
echo  -------------------
"%LOCALAPPDATA%\Programs\Python\Python311\python.exe" main_local.py
pause
