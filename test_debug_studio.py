import io
import logging
import pathlib
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import opikpun as app
import debug_studio as debug


class DebugStudio(unittest.TestCase):
    def test_log_dan_terminal(self):
        terminal = io.StringIO()
        logger = logging.Logger("uji")
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(terminal), \
                patch.multiple(debug, logger=logger, aktif=False, rahasia=set(), berkas_kunci=()), \
                patch.object(sys, "excepthook"), patch.object(threading, "excepthook"), \
                patch.dict(app.KERJA, jalan="sewa"):
            root = pathlib.Path(folder)
            debug.mulai(root, "token-uji-123", [])
            try:
                p = app.Proyek(root)
                p.log("Pod 321 disewa", jenis="uang", persen=5)
                p.log("Memasang model", jenis="gpu", persen=14)
                p.log("Gagal token-uji-123 https://contoh.test/?q=privat", jenis="galat", persen=14)
                debug.catat("PANTAU GPU", "Pod 321 | pemasang AKTIF")
                for isi in (terminal.getvalue(), (root / "log.txt").read_text(encoding="utf-8")):
                    for tanda in ("UANG", "Pod 321 disewa", "14%", "Memasang model", "GALAT", "PANTAU GPU"):
                        self.assertIn(tanda, isi)
                    for rahasia in ("token-uji-123", "privat"):
                        self.assertNotIn(rahasia, isi)
            finally:
                for handler in logger.handlers:
                    handler.close()
