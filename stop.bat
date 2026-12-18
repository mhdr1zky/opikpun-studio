@echo off
rem Menghentikan OpikPun Studio yang sedang berjalan di Windows.
setlocal
echo Mencari proses OpikPun Studio...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference = 'Stop'; $procs = Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^(python|pythonw|py)\.exe$' -and $_.CommandLine -match 'opikpun\.py' }; if (-not $procs) { Write-Host 'OpikPun Studio tidak sedang berjalan.'; exit 0 }; foreach ($p in $procs) { Write-Host ('Menghentikan PID ' + $p.ProcessId + ' (' + $p.Name + ')...'); & taskkill /PID $p.ProcessId /T /F | Out-Null }; if (Get-Process -Id $procs.ProcessId -ErrorAction SilentlyContinue) { Write-Host 'Masih ada proses OpikPun Studio yang berjalan.'; exit 1 }; Write-Host 'OpikPun Studio sudah dihentikan.'"
set "status=%errorlevel%"
if /i not "%~1"=="/silent" pause
exit /b %status%
