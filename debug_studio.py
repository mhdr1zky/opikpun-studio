"""Diagnostik lokal opsional untuk OpikPun Studio."""
import logging
import logging.handlers
import os
import pathlib
import re
import sys
import threading
import time
import traceback

logger = logging.getLogger("opikpun.debug")
aktif = False
rahasia = set()
berkas_kunci = ()


def samarkan(teks):
    # Kunci bisa diganti saat Studio berjalan.
    for f in berkas_kunci:
        try:
            if f.is_file() and f.stat().st_size < 8192:
                rahasia.add(f.read_text(encoding="utf-8").strip())
        except (OSError, UnicodeError):
            pass
    for nilai in sorted(rahasia.copy(), key=len, reverse=True):
        if nilai:
            teks = teks.replace(nilai, "[rahasia]")
    teks = re.sub(r"(?i)(https?://[^\s?]+)\?[^\s]*", r"\1?[disamarkan]", teks)
    teks = re.sub(r"""(?i)(\b(?:authorization|cookie|x-token|[\w-]*(?:api[_-]?key|token|password|secret)|kunci|t)["']?\s*[:=]\s*)[^\r\n]+""",
                  r"\1[rahasia]", teks)
    teks = re.sub(r"(?i)\b(?:bearer\s+|sk[-_])[a-z0-9._~-]+", "[rahasia]", teks)
    return teks.replace(str(pathlib.Path.home()), "~").replace("\r", "")[:16000]


def catat(sumber, pesan="", error=None):
    if not aktif:
        return
    try:
        detail = str(pesan)
        if error is not None:
            detail += "\n" + "".join(traceback.format_exception(error))
        aman = samarkan(detail).rstrip()
        logger.info("%s | %s", sumber, aman)
        if sumber in {"MULAI TUGAS", "AKHIR TUGAS", "GPU", "PANTAU GPU", "UANG",
                      "PERINGATAN", "GALAT", "HTTP 500", "BROWSER", "TIMEOUT", "SERVER"}:
            ringkas = " ".join(aman.split())[:320]
            print(f"[{time.strftime('%H:%M:%S')}] {sumber} | {ringkas}", flush=True)
    except Exception:
        print("Gagal mencatat diagnostik Studio.", file=sys.stderr)


def mulai(folder, token, kunci):
    global aktif, berkas_kunci
    tujuan = folder / "log.txt"
    handler = logging.handlers.RotatingFileHandler(
        tujuan, maxBytes=5 * 1024 * 1024, backupCount=1, encoding="utf-8", errors="replace")
    handler.setFormatter(logging.Formatter("%(asctime)s | %(process)d | %(threadName)s | %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    rahasia.add(token)
    berkas_kunci = tuple(kunci)
    aktif = True
    utama, pekerja = sys.excepthook, threading.excepthook

    def galat_utama(tipe, nilai, tb):
        if tipe is not KeyboardInterrupt:
            catat("PROGRAM", error=nilai)
        utama(tipe, nilai, tb)

    def galat_thread(args):
        if args.exc_type is not SystemExit:
            catat("THREAD", error=args.exc_value)
        pekerja(args)

    sys.excepthook, threading.excepthook = galat_utama, galat_thread
    catat("MULAI DEBUG", f"Python {sys.version.split()[0]} | {sys.platform} | {os.name}")
    print(f"Mode debug aktif. Log di {tujuan}", flush=True)
