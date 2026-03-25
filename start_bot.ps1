# ============================================================
# NEXA Meta Agent — Watchdog de reinicio automático
# Singleton: solo una instancia puede correr a la vez.
# ============================================================

$BOT_DIR  = "C:\Users\Lourdes D Alarcon\nexa-meta-agent"
$LOG_FILE = "$BOT_DIR\bot_output.log"
$LOCK_FILE = "$BOT_DIR\watchdog_ps.lock"

# --- Singleton guard ---
if (Test-Path $LOCK_FILE) {
    $existingPid = Get-Content $LOCK_FILE -ErrorAction SilentlyContinue
    if ($existingPid) {
        $proc = Get-Process -Id $existingPid -ErrorAction SilentlyContinue
        if ($proc) {
            Add-Content -Path $LOG_FILE -Value "[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] [WATCHDOG] Ya corre otra instancia (PID $existingPid). Saliendo."
            exit 0
        }
    }
}
# Escribir PID propio en lock file
$PID | Out-File -FilePath $LOCK_FILE -Encoding ASCII

Add-Content -Path $LOG_FILE -Value "`n[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] [WATCHDOG] Iniciando watchdog (PID $PID)..."

try {
    while ($true) {
        Add-Content -Path $LOG_FILE -Value "[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] [WATCHDOG] Arrancando bot..."

        $proc = Start-Process `
            -FilePath "python" `
            -ArgumentList "main_local.py" `
            -WorkingDirectory $BOT_DIR `
            -RedirectStandardOutput "$BOT_DIR\bot_output_ps.log" `
            -RedirectStandardError "$BOT_DIR\bot_output_ps.log" `
            -PassThru `
            -NoNewWindow

        $proc.Id | Out-File -FilePath "$BOT_DIR\bot.pid" -Encoding ASCII
        Add-Content -Path $LOG_FILE -Value "[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] [WATCHDOG] Bot corriendo con PID $($proc.Id)"

        $proc.WaitForExit()

        $exitCode = $proc.ExitCode
        Add-Content -Path $LOG_FILE -Value "[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] [WATCHDOG] Bot terminó (código $exitCode)."

        if ($exitCode -eq 0) {
            Add-Content -Path $LOG_FILE -Value "[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] [WATCHDOG] Otra instancia activa. Esperando 20s..."
            Start-Sleep -Seconds 20
        } else {
            Add-Content -Path $LOG_FILE -Value "[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] [WATCHDOG] Reiniciando en 5s..."
            Start-Sleep -Seconds 5
        }
    }
} finally {
    Remove-Item $LOCK_FILE -ErrorAction SilentlyContinue
}
