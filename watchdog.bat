@echo off
set LOCKFILE=C:\Users\Lourdes D Alarcon\nexa-meta-agent\watchdog.lock

if exist "%LOCKFILE%" (
    echo [%date% %time%] Watchdog ya corriendo - saliendo. >> "C:\Users\Lourdes D Alarcon\nexa-meta-agent\watchdog.log"
    exit /b 0
)
echo %TIME% > "%LOCKFILE%"

:loop
echo [%date% %time%] Iniciando bot... >> "C:\Users\Lourdes D Alarcon\nexa-meta-agent\watchdog.log"
cd /d "C:\Users\Lourdes D Alarcon\nexa-meta-agent"
python main_local.py >> "C:\Users\Lourdes D Alarcon\nexa-meta-agent\bot_output.log" 2>&1
set EXIT_CODE=%ERRORLEVEL%

echo [%date% %time%] Bot terminado (codigo %EXIT_CODE%). >> "C:\Users\Lourdes D Alarcon\nexa-meta-agent\watchdog.log"

if %EXIT_CODE%==0 (
    echo [%date% %time%] Otra instancia activa - esperando 15s... >> "C:\Users\Lourdes D Alarcon\nexa-meta-agent\watchdog.log"
    timeout /t 15 /nobreak >nul
) else (
    echo [%date% %time%] Bot crasheo - reiniciando en 5s... >> "C:\Users\Lourdes D Alarcon\nexa-meta-agent\watchdog.log"
    timeout /t 5 /nobreak >nul
)
goto loop
