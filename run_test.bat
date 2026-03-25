@echo off
cd /d "C:\Users\Lourdes D Alarcon\nexa-meta-agent"
echo Running import test... >> debug_run.log
"C:\Users\Lourdes D Alarcon\AppData\Local\Programs\Python\Python311\python.exe" test_imports.py >> debug_run.log 2>&1
echo Done. Exit: %ERRORLEVEL% >> debug_run.log
