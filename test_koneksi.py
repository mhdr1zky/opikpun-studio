import io, json, pathlib, tempfile, unittest
from unittest.mock import Mock, patch
import opikpun as app


class KoneksiTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = app.Proyek(pathlib.Path(tmp.name))
        self.p.tulis(dict(tahap="rakit", klip=[dict(video="k.mp4")]))
        (self.p.d / "k.mp4").write_bytes(b"video")

    def test_rating(self):
        for laju, nilai in [(1,1),(2,2),(4.99,2),(5,3),(10,4),(25,5)]:
            self.p.ubah(lambda d: d.pop("koneksi", None))
            app.catat_koneksi(self.p, laju, 8)
            d = self.p.baca()
            self.assertEqual(d["koneksi"]["nilai"], nilai)
            self.assertEqual(app.pilihan_drive(d), "klip" if laju < 5 else None)
        app.catat_koneksi(self.p, 5, 2)
        self.assertEqual(self.p.baca()["koneksi"]["mbps"], 24)

    def test_tolak(self):
        app.catat_koneksi(self.p, 1, 8)
        h = Mock(path="/api/drive")
        for id_, kode in [("lama",409), (self.p.baca()["koneksi"]["id"],200)]:
            body = json.dumps(dict(id=id_, jenis="klip", unggah=False)).encode()
            h.headers = {"Content-Length":len(body)}
            h.rfile = io.BytesIO(body)
            with patch.object(app, "proyek", return_value=self.p), patch.object(app, "jalan") as run:
                app.H._post(h)
                run.assert_not_called()
            self.assertEqual(h.kirim.call_args.args[0], kode)
        self.assertEqual(self.p.baca()["koneksi"]["klip"]["status"], "tolak")

    def test_drive_gagal_sebelum_sewa(self):
        self.p.ubah(lambda d: d.update(tahap="siap-sewa"))
        with patch.object(app, "proyek", return_value=self.p), patch.object(app, "sewa_dan_render") as sewa, \
             patch.object(app, "cek_drive", return_value="rclone"), patch.object(app, "jalan", return_value=(1, "")), \
             patch.object(app.shutil, "disk_usage", return_value=Mock(free=10**10)):
            app.jalankan_tugas("sewa", {"maks": 0.5, "drive": True})
            sewa.assert_not_called()
            self.assertIn("Belum ada yang disewa", self.p.baca()["galat"])
            self.assertEqual(self.p.baca()["tahap"], "siap-sewa")

    def test_salin_sesuai_pilihan(self):
        app.catat_koneksi(self.p, 30, 8)
        with patch.dict(app.KERJA, batal=False), patch.object(app, "unggah_drive", return_value="ok") as upload:
            app.salin_otomatis(self.p, "klip")
            upload.assert_not_called()
            self.p.ubah(lambda d: d["koneksi"].update(drive=True))
            for jenis in ("klip", "klip", "final"):
                app.salin_otomatis(self.p, jenis)
            self.assertEqual([c.args[1] for c in upload.call_args_list], ["klip", "final"])

    def test_drive(self):
        app.catat_koneksi(self.p, 1, 8)
        with patch.object(app.shutil, "which", return_value="rclone"), patch.object(app, "jalan") as run:
            run.side_effect = [(0,"gdrive: drive"), (0,""), (0,"gdrive: local")]
            app.unggah_drive(self.p, "klip")
            self.assertEqual(run.call_args.args[0][1], "copyto")
            self.assertTrue((self.p.d / "k.mp4").exists())
            with self.assertRaises(RuntimeError):
                app.unggah_drive(self.p, "klip")
