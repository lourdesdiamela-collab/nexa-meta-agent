# 1. Kill ALL instances
Write-Host "Killing all wscript and python..."
Stop-Process -Name wscript -Force -ErrorAction SilentlyContinue
Stop-Process -Name python -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 3

# Double-check nothing survived
Get-Process wscript -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Get-Process python -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 2

# 2. Delete the stale lockfile so watchdog can start fresh
$lock = "C:\Users\Lourdes D Alarcon\nexa-meta-agent\watchdog.lock"
if (Test-Path $lock) {
    Remove-Item $lock -Force
    Write-Host "Deleted stale watchdog.lock"
}

# 3. Wait 45s for Telegram to release the old polling session
Write-Host "Waiting 45s for Telegram session to expire..."
Start-Sleep -Seconds 45

# 4. Start ONE watchdog
Write-Host "Starting watchdog..."
Start-Process wscript -ArgumentList '"C:\Users\Lourdes D Alarcon\nexa-meta-agent\launch_hidden.vbs"'
Start-Sleep -Seconds 20

# 5. Check status
$procs = Get-Process python -ErrorAction SilentlyContinue
$wscripts = Get-Process wscript -ErrorAction SilentlyContinue
$lockExists = Test-Path $lock

$status = @"
python.exe count: $(if ($procs) { $procs.Count } else { 0 })
wscript.exe count: $(if ($wscripts) { $wscripts.Count } else { 0 })
lockfile exists: $lockExists
"@
$status | Tee-Object -FilePath "C:\Users\Lourdes D Alarcon\nexa-meta-agent\restart_status.log"
