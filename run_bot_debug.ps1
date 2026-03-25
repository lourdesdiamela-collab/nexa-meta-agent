Remove-Item 'C:\Users\Lourdes D Alarcon\nexa-meta-agent\debug_run.log' -ErrorAction SilentlyContinue
Remove-Item 'C:\Users\Lourdes D Alarcon\nexa-meta-agent\debug_run_err.log' -ErrorAction SilentlyContinue

$p = Start-Process python -ArgumentList 'main_local.py' `
    -WorkingDirectory 'C:\Users\Lourdes D Alarcon\nexa-meta-agent' `
    -RedirectStandardOutput 'C:\Users\Lourdes D Alarcon\nexa-meta-agent\debug_run.log' `
    -RedirectStandardError 'C:\Users\Lourdes D Alarcon\nexa-meta-agent\debug_run_err.log' `
    -PassThru -NoNewWindow

Start-Sleep 15

if (-not $p.HasExited) {
    $p.Kill()
    Write-Host "Process killed after 15s (still running = likely OK)"
} else {
    Write-Host "Process exited with code: $($p.ExitCode)"
}
