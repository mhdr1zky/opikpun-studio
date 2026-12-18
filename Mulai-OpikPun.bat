@echo off
rem OpikPun Studio untuk Windows: klik dua kali berkas ini. Biarkan jendela ini terbuka selama bekerja.
cd /d "%~dp0"
where py >nul 2>nul && (py -3 opikpun.py & goto :eof)
where python >nul 2>nul && (python opikpun.py & goto :eof)
echo Python 3 belum ada. Pasang dari https://www.python.org/downloads/ (centang "Add python.exe to PATH"), lalu klik dua kali berkas ini lagi.
pause
