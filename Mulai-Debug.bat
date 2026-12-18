@echo off
setlocal
title OpikPun Studio - Debug
cd /d "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "runtime=py -3"
py -3 -c "import sys; sys.exit(sys.version_info < (3,10))" >nul 2>&1
if not errorlevel 1 goto siap
set "runtime=python"
python -c "import sys; sys.exit(sys.version_info < (3,10))" >nul 2>&1
if not errorlevel 1 goto siap
echo Python 3.10 atau lebih baru tidak ditemukan. Periksa instalasi Python dan PATH.
goto gagal

:siap
echo Memeriksa OpikPun Studio...
%runtime% -c "import pathlib,sys; print(sys.version.split()[0]); [compile(pathlib.Path(f).read_bytes(),f,'exec') for f in ('opikpun.py','debug_studio.py','profil.py')]"
if errorlevel 1 goto gagal
if /i "%~1"=="--cek" exit /b 0
echo Biarkan jendela ini terbuka. Tunggu sampai GPU dimatikan sebelum menutup Studio.
%runtime% -u opikpun.py --debug
if not errorlevel 1 exit /b 0
:gagal
echo [%date% %time%] GAGAL PELUNCUR DEBUG - periksa pesan di terminal. >> "log.txt"
echo Studio gagal dimulai atau berhenti karena kesalahan. Lihat pesan di atas dan log.txt.
if /i not "%~1"=="--cek" pause
exit /b 1
