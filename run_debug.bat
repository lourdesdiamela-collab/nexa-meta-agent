@echo off
cd /d "C:\Users\Lourdes D Alarcon\nexa-meta-agent"
echo Starting python... >> debug_run.log
"C:\Users\Lourdes D Alarcon\AppData\Local\Programs\Python\Python311\python.exe" main_local.py >> debug_run.log 2>&1
echo Exit code: %ERRORLEVEL% >> debug_run.log
