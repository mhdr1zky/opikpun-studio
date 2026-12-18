#!/bin/bash
# OpikPun Studio untuk Mac: klik dua kali berkas ini. Biarkan jendela Terminal ini terbuka selama bekerja.
cd "$(dirname "$0")"
PY="$(command -v python3)"
if [ -z "$PY" ]; then echo "Python 3 belum ada. Pasang dari https://www.python.org/downloads/ lalu klik dua kali berkas ini lagi."; read -r -p "Tekan Enter untuk menutup."; exit 1; fi
exec "$PY" opikpun.py
