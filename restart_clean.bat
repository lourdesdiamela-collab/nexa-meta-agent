@echo off
echo ================================================
echo  NEXA Meta Agent - Reinicio limpio
echo ================================================
echo.
echo Deteniendo instancias anteriores...
taskkill /F /IM python.exe /T >nul 2>&1
taskkill /F /IM powershell.exe /T >nul 2>&1
timeout /t 3 /nobreak >nul

echo Limpiando archivos de bloqueo...
del "C:\Users\Lourdes D Alarcon\nexa-meta-agent\watchdog.lock" 2>nul

echo Iniciando bot...
wscript "C:\Users\Lourdes D Alarcon\nexa-meta-agent\launch_hidden.vbs"

echo.
echo Bot iniciado en segundo plano.
echo Revisa bot_output.log para ver el estado.
pause
