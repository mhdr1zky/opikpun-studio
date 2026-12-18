import pathlib
import tempfile
import unittest
from unittest.mock import Mock, patch

import opikpun as app


class PasangGPU(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Mock(d=pathlib.Path(tmp.name))
        for nama in ("ssh_pod", "hapus_pod", "sewa_nyala", "vast", "jalan",
                     "rapikan_izin_ssh", "siapkan_bahan_kirim", "unggah_paralel",
                     "port_bebas", "buka_terowongan", "tunggu_node", "render_semua"):
            m = patch.object(app, nama)
            setattr(self, nama, m.start())
            self.addCleanup(m.stop)
        self.sewa_nyala.return_value = (123, 0, "NYALA")
        self.vast.return_value = self.jalan.return_value = (0, "")
        self.siapkan_bahan_kirim.return_value = {}
        k = patch.dict(app.KERJA, batal=False)
        k.start()
        self.addCleanup(k.stop)

    def test_sintaks(self):
        log = "/root/pasang-pod.sh: line 35: syntax error near unexpected token"
        self.ssh_pod.side_effect = [(0, ""), (0, f"===BERHENTI\n{log}\n===DISK\n700"), (0, log)]
        with self.assertRaisesRegex(RuntimeError, "baris 35"):
            app.sewa_dan_render(self.p, 1)
        self.assertEqual(next(self.p.d.glob("pasang-*.log")).read_text(), log)
        self.hapus_pod.assert_called_once_with(self.p, 123, 0)
        self.render_semua.assert_not_called()

    def test_hilang_tanpa_log(self):
        self.ssh_pod.side_effect = [(0, ""), (0, "===BERHENTI\n===DISK\n700"), (1, "")]
        with self.assertRaisesRegex(RuntimeError, "tidak mengirim tanda selesai"):
            app.sewa_dan_render(self.p, 1)

    @patch("opikpun.time.sleep")
    def test_putus(self, tidur):
        self.ssh_pod.return_value = (255, "timeout")
        with self.assertRaisesRegex(RuntimeError, "3 percobaan"):
            app.pantau_pemasang(self.p)
        self.assertEqual(self.ssh_pod.call_count, 3)

    @patch("opikpun.time.sleep")
    def test_pulih_dan_selesai(self, tidur):
        self.ssh_pod.side_effect = [
            (0, ""), (255, "timeout"), (0, "===AKTIF\nunduh\n===DISK\n1000\nbanner"),
            (0, "===BERHENTI\nPASANG-SELESAI\n===DISK\n2000"), (0, ""), (0, "")]
        app.sewa_dan_render(self.p, 1)
        cmd = self.ssh_pod.call_args_list[0].args[1]
        self.assertIn(r"s/\r$//", cmd)
        self.assertLess(cmd.index("bash -n"), cmd.index("exec bash"))
        self.render_semua.assert_called_once()

    def test_gagal_mulai(self):
        self.ssh_pod.return_value = (255, "timeout")
        with self.assertRaisesRegex(RuntimeError, "dimulai"):
            app.sewa_dan_render(self.p, 1)
        self.hapus_pod.assert_called_once()
