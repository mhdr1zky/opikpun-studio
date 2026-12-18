@echo off
setlocal
cd /d "%~dp0" || exit /b 1
call stop.bat /silent
if errorlevel 1 (
    echo Restart dibatalkan karena Studio gagal dihentikan.
    pause
    exit /b 1
)
echo Memulai kembali OpikPun Studio...
call Mulai-OpikPun.bat
exit /b %errorlevel%
