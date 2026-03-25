Set WShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

' Kill existing python and watchdog cmd instances
WShell.Run "taskkill /F /IM python.exe /T", 0, True
WShell.Run "wmic process where ""name='cmd.exe' and commandline like '%watchdog%'"" delete", 0, True

' Remove lock file so new watchdog can start
lockFile = "C:\Users\Lourdes D Alarcon\nexa-meta-agent\watchdog.lock"
If fso.FileExists(lockFile) Then fso.DeleteFile lockFile

WScript.Sleep 3000
WShell.Run "cmd /c ""C:\Users\Lourdes D Alarcon\nexa-meta-agent\watchdog.bat""", 0, False
