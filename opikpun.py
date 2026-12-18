#!/usr/bin/env python3
"""OpikPun Studio: jembatan lokal antara tampilan studio di browser dan agen AI pembeli (codex exec).

Jalankan:  python3 opikpun.py            (membuka browser ke http://127.0.0.1:<port>/?t=<token>)
           python3 opikpun.py --tanpa-browser --port 8710 --token-ke berkas.txt

Pembagian kerja:
 - Codex menjalankan tiap tugas kreatif dengan konteks berkas proyek dalam sandbox workspace-write.
- Pekerjaan GPU yang berbayar (cari, sewa, pasang mesin, render, hapus pod) = dijalankan jembatan ini sendiri dengan alat
  resep (vast.py, kirim.py, jaga-pod.py), BUKAN oleh agen. Agen dilarang menyentuh vast.py, ssh, dan berkas kunci.
- Tahap dinyatakan selesai dari BERKAS yang ada di disk (pemeriksa di bawah), bukan dari kata agen.
- Keadaan proyek: ~/OpikPun/<proyek>/proyek.json. Tampilan hanya membaca berkas itu lewat API.

Keamanan: hanya mendengar 127.0.0.1; tiap panggilan API wajib membawa token acak sesi ini; header Host diperiksa.
Tanpa dependensi di luar pustaka standar Python 3.10+.
"""
import argparse, http.server, json, os, pathlib, re, secrets, shlex, shutil, signal, socket, socketserver, subprocess, sys
import concurrent.futures, threading, time, urllib.error, urllib.parse, urllib.request, uuid, webbrowser
import debug_studio as debug

APP = pathlib.Path(__file__).resolve().parent
UI = APP / "ui"
PAKET = APP / "paket"                       # isi ZIP resep pembeli (BACA-DULU.txt, 2-drama/, skills/ ...)
# ZIP v2.7.0 membungkus isinya dalam satu folder (paket/Paket-...-v2.7.0/skills, .../2-drama ...): kalau paket/ cuma berisi
# satu folder Paket-* yang punya skills/, folder itulah paketnya (perbaikan lynk-riset 16 Des: tanpa ini gambar.sh tidak tersalin)
if not (PAKET / "skills").exists():
    _dalam = [x for x in PAKET.glob("Paket-*") if (x / "skills").is_dir()] if PAKET.exists() else []
    if len(_dalam) == 1: PAKET = _dalam[0]
    elif (APP.parent / "skills").is_dir():               # ZIP Lynk v2.7.0: OpikPun-Studio/ ikut di dalam paket, resep ada di folder induknya
        PAKET = APP.parent
HOME = pathlib.Path.home()
DATA = HOME / "OpikPun"
TOKEN = secrets.token_urlsafe(24)
KUNCI = {"vast": HOME / ".vast_api_key", "el": HOME / ".elevenlabs_key"}
if __name__ == "__main__" and "--debug" in sys.argv:
    debug.mulai(APP, TOKEN, [*KUNCI.values(), HOME / ".config/vastai/vast_api_key"])
LIPSYNC = HOME / ".local/share/lipsync"
PY_BIBIR = LIPSYNC / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
ALAT_APP = APP / "alat-app"                # alat milik aplikasi (bukan bagian resep), disalin ke alat/ tiap proyek
PORT = {"n": 0}
BIBIR_MIN = 0.40
MACET_AGEN = 25 * 60        # agen tanpa keluaran selama ini dianggap macet
MAKS_PASANG = 60 * 60       # pasang mesin di pod
MAKS_RENDER = 20 * 60       # satu klip


# ---------------------------------------------------------------- utilitas

def sekarang(): return time.strftime("%Y-%m-%d %H:%M:%S")


def jalan(cmd, cwd=None, timeout=600, env=None):
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=env, stdin=subprocess.DEVNULL)
        if debug.aktif and r.returncode:
            debug.catat("ALAT", f"{os.path.basename(str(cmd[0]))} kode={r.returncode}\n{(r.stderr or '')[-2000:]}")
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired as e:
        debug.catat("TIMEOUT", f"{os.path.basename(str(cmd[0]))} batas={timeout} detik")
        return 124, f"WAKTU HABIS {timeout} dtk: {' '.join(map(str, cmd))[:200]}\n{(e.stdout or b'')[-800:] if isinstance(e.stdout, bytes) else (e.stdout or '')[-800:]}"


def ada(prog): return shutil.which(prog) is not None


def rapikan_izin_ssh():
    """Di Windows, OpenSSH menolak ~/.ssh/config atau id_ed25519 jika masih ada izin warisan atau OWNER RIGHTS (S-1-3-4)."""
    if os.name != "nt":
        return
    ssh_dir = HOME / ".ssh"
    if not ssh_dir.exists():
        return
    ps = (
        "$ErrorActionPreference='SilentlyContinue';"
        "$me=[Security.Principal.WindowsIdentity]::GetCurrent().User;"
        "$sys=New-Object Security.Principal.SecurityIdentifier 'S-1-5-18';"
        "$adm=New-Object Security.Principal.SecurityIdentifier 'S-1-5-32-544';"
        "$dir=$env:OPK_SSH_DIR;"
        "$dacl=New-Object Security.AccessControl.DirectorySecurity;"
        "$dacl.SetAccessRuleProtection($true,$false);"
        "$inh=[Security.AccessControl.InheritanceFlags]'ContainerInherit,ObjectInherit';"
        "$prop=[Security.AccessControl.PropagationFlags]::None;"
        "$dacl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule($me,'FullControl',$inh,$prop,'Allow')));"
        "$dacl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule($sys,'FullControl',$inh,$prop,'Allow')));"
        "$dacl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule($adm,'FullControl',$inh,$prop,'Allow')));"
        "[IO.Directory]::SetAccessControl($dir,$dacl);"
        "foreach($n in @('config','id_ed25519')){"
        "$p=Join-Path $dir $n;"
        "if(Test-Path -LiteralPath $p){"
        "$acl=New-Object Security.AccessControl.FileSecurity;"
        "$acl.SetAccessRuleProtection($true,$false);"
        "$acl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule($me,'FullControl','Allow')));"
        "$acl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule($sys,'FullControl','Allow')));"
        "[IO.File]::SetAccessControl($p,$acl)"
        "}}"
    )
    env = {**os.environ, "OPK_SSH_DIR": str(ssh_dir)}
    jalan(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], timeout=30, env=env)


def durasi(p):
    try:
        return float(jalan(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)], timeout=60)[1].strip().splitlines()[0])
    except Exception:
        return 0.0


def port_bebas():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); n = s.getsockname()[1]; s.close(); return n


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower())[:40].strip("-") or "proyek"


# ---------------------------------------------------------------- proyek

class Proyek:
    def __init__(self, d: pathlib.Path):
        self.d = d; self.f = d / "proyek.json"; self.lock = threading.RLock()

    def baca(self):
        with self.lock:
            return json.loads(self.f.read_text(encoding="utf-8"))

    def tulis(self, data):
        with self.lock:
            tmp = self.f.with_suffix(".tmp"); tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8"); tmp.replace(self.f)

    def ubah(self, fn):
        with self.lock:
            d = self.baca(); fn(d); self.tulis(d); return d

    def log(self, teks, cmd=None, jenis="info", proses=None, persen=None):
        pr = proses if proses is not None else KERJA.get("jalan")
        if persen is None and pr:
            try:
                persen = hitung_progres(self, self.baca())
            except Exception:
                persen = KERJA.get("persen")
        baris = {"t": sekarang(), "m": str(teks), "cmd": cmd, "jenis": jenis}
        if pr:
            baris["proses"] = pr
        if isinstance(persen, (int, float)):
            baris["persen"] = int(persen)
            KERJA["persen"] = int(persen)
        if debug.aktif and (jenis in ("peringatan", "selesai", "galat", "gpu", "uang") or pr in ("sewa", "hapus")):
            progres = f" | {baris['persen']}%" if "persen" in baris else ""
            debug.catat(jenis.upper(), f"{self.d.name} | {pr or '-'}{progres} | {teks}")
        with self.lock:
            with open(self.d / "log.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(baris, ensure_ascii=False) + "\n")

    def baca_log(self, dari=0):
        p = self.d / "log.jsonl"
        if not p.exists(): return []
        return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()[dari:] if x.strip()]


AKTIF = {"proyek": None}
KERJA = {"jalan": None, "proc": None, "batal": False, "persen": None, "sedang": None, "unduh": {}}   # satu tugas sekali
_UNDUH_LOCK = threading.Lock()
GPU = {"tunnel": None, "jaga": None}


def proyek():
    if AKTIF["proyek"] is None:
        t = DATA / ".terakhir"
        if t.exists() and (DATA / t.read_text().strip() / "proyek.json").exists():
            AKTIF["proyek"] = Proyek(DATA / t.read_text().strip())
    return AKTIF["proyek"]


RESEP_ADA = ("drama", "dracin", "ugc", "nara")
NAMA_BERKAS = {"nara": "UGC-NARA"}          # resep yang nama berkasnya tidak sama dengan id-nya      # resep yang sudah disambungkan ke aplikasi (yang lain menyusul)


def _calon_resep(nama):
    """<folder mesin>/<n>-<nama>/<NAMA>-AI.md; folder mesin TriPRISM diutamakan (keputusan user 14 Des), lalu versi cepat"""
    b = NAMA_BERKAS.get(nama, nama.upper())
    c = list(PAKET.glob(f"*/*{nama}/{b}-AI.md")) + list(PAKET.glob(f"*{nama}/{b}-AI.md"))
    urut = lambda f: (0 if "triprism" in str(f).lower() else 1 if "cepat" in str(f).lower() else 2, str(f))
    return sorted(set(c), key=urut)


def resep_md(nama="drama"):
    c = _calon_resep(nama)
    if not c: raise RuntimeError(f"Resep {nama} tidak ada di paket ({PAKET}). Paket yang kamu beli mungkin tidak memuatnya.")
    return c[0]


def resep_dimiliki():
    return [n for n in RESEP_ADA if _calon_resep(n)]


def mesin_resep(md):
    """nama mesin dari kepala resep (paket v2.7.0 tidak lagi memakai folder per mesin)"""
    try: kepala = md.read_text(encoding="utf-8", errors="ignore")
    except Exception: kepala = ""
    if "MESIN TELA, GPU MURAH" in kepala: return "Tela (GPU murah)"
    for nama in ("TriPRISM", "PRISM", "pi-H3"):
        if nama in kepala or nama.lower() in str(md).lower(): return nama
    return "H3"


def bongkar(md: pathlib.Path, ke: pathlib.Path):
    """pembongkar lampiran §17 resep"""
    t = md.read_text(encoding="utf-8")
    for jalur, isi in re.findall(r"^<<<BERKAS (\S+)>>>\n(.*?)^<<<AKHIR>>>$", t, flags=re.S | re.M):
        p = (ke / jalur).resolve()
        if not str(p).startswith(str(ke.resolve())): continue          # lampiran tidak boleh menulis ke luar folder
        p.parent.mkdir(parents=True, exist_ok=True); p.write_text(isi, encoding="utf-8")
    for d in ("tokoh", "acuan", "suara", "prompt", "mentah", "pasca", "rakit", "final", "cek"):
        (ke / d).mkdir(exist_ok=True)
    for f in (ke / "alat").glob("*"):
        if f.suffix in (".sh", ".py"): f.chmod(0o755)
    perkuat_vast(ke / "alat" / "vast.py")


def perkuat_vast(jalur_vast: pathlib.Path):
    """Pasang lapisan anti-gagal (vast_aman.py: gzip, retry IncompleteRead/jaringan, cache template, cegah sewa ganda)
    ke alat/vast.py proyek tanpa mengubah konstanta resep."""
    try:
        p = pathlib.Path(jalur_vast)
        if not p.is_file():
            return
        src = ALAT_APP / "vast_aman.py"
        if src.is_file():
            dst = p.parent / "vast_aman.py"
            if not dst.exists() or dst.read_bytes() != src.read_bytes():
                shutil.copy2(src, dst)
        t = p.read_text(encoding="utf-8")
        if "# OPIKPUN-ANTI-GAGAL-V1" in t:
            return
        hook = (
            "\n# OPIKPUN-ANTI-GAGAL-V1\n"
            "try:\n"
            "    import vast_aman as _opk_va; _opk_va.pasang(globals())\n"
            "except Exception:\n"
            "    pass\n\n"
        )
        tanda = 'if __name__ == "__main__":'
        if tanda in t:
            t = t.replace(tanda, hook + tanda, 1)
        else:
            t = t + hook
        p.write_text(t, encoding="utf-8")
    except Exception:
        pass


def pastikan_alat(d: pathlib.Path):
    """alat pembuat gambar dan audio lokal ditaruh DI DALAM proyek: di mode dontAsk agen tidak boleh menjalankan skrip di luar folder kerja"""
    for sumber in (PAKET / "skills" / "gambar-codex" / "alat", ALAT_APP):
        if sumber.exists():
            for pola in ("*.sh", "*.py"):
                for f in sumber.glob(pola):
                    shutil.copy(f, d / "alat" / f.name); (d / "alat" / f.name).chmod(0o755)
    perkuat_vast(d / "alat" / "vast.py")
    # Python alat dipanggil lewat tautan relatif di proyek: aturan izin agen tidak bisa mencocokkan jalur yang berspasi
    # (terukur 14 Des: "/Volumes/ADATA SE880/.../python" selalu ditolak; di Windows rumah pengguna juga sering berspasi)
    # pembungkus, bukan symlink: venv dikenali dari letak berkas python yang dipanggil, symlink membuatnya kehilangan cv2
    tautan = d / "alat" / "py-alat"
    if PY_BIBIR.exists():
        if tautan.is_symlink(): tautan.unlink()
        tautan.write_text("#!/bin/sh\nexec " + shlex.quote(str(PY_BIBIR.as_posix())) + ' "$@"\n'); tautan.chmod(0o755)
    for nama in ("gambar-codex", "nano-banana"):
        sk = PAKET / "skills" / nama / "SKILL.md"
        if sk.exists(): shutil.copy(sk, d / "alat" / f"SKILL-{nama}.md")


UNGGAH = DATA / ".unggah"


def unduh_font(d: pathlib.Path, resep, p=None):
    """font yang dipakai alat rakit resep (resep menyuruh curl; agen tidak boleh curl, jadi aplikasi yang mengunduh)"""
    for folder, daftar in PRF.PROFIL[resep]["font"].items():
        (d / folder).mkdir(exist_ok=True)
        for nama, url in daftar.items():
            f = d / folder / nama
            if f.exists() and f.stat().st_size > 10000: continue
            try:
                urllib.request.urlretrieve(url, f)
            except Exception as e:
                if p: p.log(f"Font {nama} gagal diunduh ({e}); tulisan bisa tampil kotak.", None, "peringatan")


def daftar_proyek():
    """Daftar proyek di DATA untuk dipilih sebagai episode induk."""
    if not DATA.exists():
        return []
    hasil = []
    for sub in sorted(DATA.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        if not sub.is_dir() or sub.name.startswith("."):
            continue
        pf = sub / "proyek.json"
        if not pf.is_file():
            continue
        try:
            d = json.loads(pf.read_text(encoding="utf-8"))
        except Exception:
            continue
        tokoh = [t.get("nama") or t.get("id") for t in (d.get("tokoh") or []) if t.get("nama") or t.get("id")]
        hasil.append({
            "nama": sub.name,
            "judul": d.get("judul") or "",
            "ide": d.get("ide") or "",
            "resep": d.get("resep") or "drama",
            "tahap": d.get("tahap") or "naskah",
            "episode_ke": int(d.get("episode_ke") or 1),
            "induk": d.get("induk") or "",
            "dibuat": d.get("dibuat") or "",
            "subtitle_bahasa": d.get("subtitle_bahasa") or "auto",
            "tokoh": tokoh,
            "ada_suara": (sub / "suara.json").is_file() or bool(d.get("pilihan_suara")),
            "ada_gambar": (sub / "gambar.json").is_file(),
            "masukan": d.get("masukan") or {},
        })
    return hasil


def _salin_aset_induk(d_induk: pathlib.Path, d_baru: pathlib.Path, rel_path: str):
    """Salin satu berkas acuan dari proyek induk ke folder induk/ proyek baru secara aman."""
    if not rel_path or not isinstance(rel_path, str):
        return None
    sumber = (d_induk / rel_path).resolve()
    try:
        sumber.relative_to(d_induk.resolve())
    except ValueError:
        return None
    if not sumber.is_file():
        return None
    rel_bersih = pathlib.PurePosixPath(rel_path.replace("\\", "/"))
    if rel_bersih.is_absolute() or ".." in rel_bersih.parts:
        return None
    tujuan = d_baru / "induk" / pathlib.Path(*rel_bersih.parts)
    tujuan.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(sumber, tujuan)
    return str(tujuan.relative_to(d_baru)).replace("\\", "/")


def _siapkan_induk(d_baru: pathlib.Path, induk_nama: str, resep: str, masukan: dict, isian: dict):
    """Wariskan tokoh, suara, tema, masukan, dan acuan gambar dari episode sebelumnya."""
    d_induk = (DATA / induk_nama).resolve()
    if not d_induk.is_dir() or not (d_induk / "proyek.json").is_file():
        return None
    try:
        di = json.loads((d_induk / "proyek.json").read_text(encoding="utf-8"))
    except Exception:
        return None

    masukan_induk = di.get("masukan") or {}
    for m in PRF.PROFIL[resep]["masukan"]:
        k = m["k"]
        if m.get("berkas"):
            if k not in masukan and isinstance(masukan_induk.get(k), str):
                sumber = (d_induk / masukan_induk[k]).resolve()
                if sumber.is_file() and str(sumber).startswith(str(d_induk) + os.sep):
                    tujuan = d_baru / "masukan" / f"{k}-{sumber.name.split('-', 1)[-1]}"
                    shutil.copy2(sumber, tujuan)
                    isian[k] = str(tujuan.relative_to(d_baru))
        elif not isian.get(k) and isinstance(masukan_induk.get(k), str):
            isian[k] = masukan_induk[k]

    rencana = {}
    if (d_induk / "rencana.json").is_file():
        try:
            rencana = json.loads((d_induk / "rencana.json").read_text(encoding="utf-8"))
        except Exception:
            rencana = {}

    suara_j = {}
    if (d_induk / "suara.json").is_file():
        try:
            suara_j = json.loads((d_induk / "suara.json").read_text(encoding="utf-8"))
        except Exception:
            suara_j = {}

    gambar_j = {}
    if (d_induk / "gambar.json").is_file():
        try:
            gambar_j = json.loads((d_induk / "gambar.json").read_text(encoding="utf-8"))
        except Exception:
            gambar_j = {}

    pilihan_suara = {}
    for k, v in (suara_j.get("voice") or {}).items():
        if re.fullmatch(r"[A-Za-z0-9._:-]{2,80}", str(v)):
            pilihan_suara[str(k)] = str(v)
    for k, v in (di.get("pilihan_suara") or {}).items():
        if re.fullmatch(r"[A-Za-z0-9._:-]{2,80}", str(v)):
            pilihan_suara[str(k)] = str(v)

    gambar_salin = {"tokoh": {}, "plat": {}, "lain": {}}
    for k, path_rel in (gambar_j.get("tokoh") or {}).items():
        disalin = _salin_aset_induk(d_induk, d_baru, path_rel)
        if disalin:
            gambar_salin["tokoh"][k] = disalin
    for k, path_rel in (gambar_j.get("plat") or {}).items():
        if isinstance(path_rel, list):
            lst = [x for x in (_salin_aset_induk(d_induk, d_baru, p_) for p_ in path_rel) if x]
            if lst:
                gambar_salin["plat"][k] = lst
        else:
            disalin = _salin_aset_induk(d_induk, d_baru, path_rel)
            if disalin:
                gambar_salin["plat"][k] = disalin
    for k, path_rel in (gambar_j.get("lain") or {}).items():
        disalin = _salin_aset_induk(d_induk, d_baru, path_rel)
        if disalin:
            gambar_salin["lain"][k] = disalin

    ep_induk = int(di.get("episode_ke") or 1)
    ep_baru = ep_induk + 1
    konteks = {
        "episode_induk": ep_induk,
        "episode_baru": ep_baru,
        "nama_induk": induk_nama,
        "judul_induk": di.get("judul") or (di.get("ide") or "")[:80],
        "ide_induk": di.get("ide") or "",
        "resep": di.get("resep") or resep,
        "subtitle_bahasa": di.get("subtitle_bahasa") or "auto",
        "tokoh": rencana.get("tokoh") or di.get("tokoh") or [],
        "beat_induk": rencana.get("beat") or di.get("beat") or [],
        "ringkasan_dialog": [{"s": x.get("s"), "x": x.get("x")} for x in (rencana.get("dialog") or [])[:24]],
        "suara": {"voice": pilihan_suara, "nama_suara": suara_j.get("nama_suara") or {}},
        "gambar": gambar_salin,
    }
    (d_baru / "induk-konteks.json").write_text(json.dumps(konteks, indent=1, ensure_ascii=False), encoding="utf-8")
    return {"episode_ke": ep_baru, "pilihan_suara": pilihan_suara, "judul_induk": konteks["judul_induk"]}


def proyek_baru(ide, otak, resep="drama", masukan=None, isian=None, induk=None):
    DATA.mkdir(exist_ok=True)
    dasar = (isian or {}).get("produk") or (resep == "nara" and "ootd " + ((isian or {}).get("tempat1") or "")) or ide   # uji Mac: nama Nara diambil dari ide gaya yang diklik
    nama = slug(" ".join(dasar.split()[:5])) + "-" + time.strftime("%m%d-%H%M")
    d = DATA / nama; d.mkdir(parents=True)
    md = resep_md(resep); shutil.copy(md, d / md.name)
    if (md.parent / "contoh").exists(): shutil.copytree(md.parent / "contoh", d / "contoh")
    else:                                                # resep TriPRISM v2.6.4: contoh dipakai bersama dengan versi cepat (CONTOH-ADA-DI-VERSI-CEPAT.txt)
        c = sorted(PAKET.glob(f"*cepat*/*{resep}/contoh"))
        if c: shutil.copytree(c[0], d / "contoh")
    bongkar(d / md.name, d)
    (d / "masukan").mkdir(exist_ok=True)
    isian = dict(isian or {})
    masukan = dict(masukan or {})
    for k, f in masukan.items():                        # foto produk dsb. dari pemilik (sudah diunggah ke folder sementara)
        tujuan = d / "masukan" / f"{k}-{pathlib.Path(f).name.split('-', 1)[-1]}"     # nama asli bisa sama (baju.jpg dua kali)
        shutil.move(str(f), tujuan); isian[k] = str(tujuan.relative_to(d))
    info_induk = _siapkan_induk(d, induk, resep, masukan, isian) if induk else None
    pastikan_alat(d)
    p = Proyek(d)
    unduh_font(d, resep, p)
    data_proyek = {"nama": nama, "judul": "", "resep": resep, "berkas_resep": md.name, "ide": ide, "otak": otak, "dibuat": sekarang(), "masukan": isian,
                   "subtitle_bahasa": "auto",
                   "tahap": "naskah", "episode_ke": info_induk["episode_ke"] if info_induk else 1,
                   "tokoh": [], "dialog": [], "klip": [], "gpu": {"st": "mati"}, "biaya": {}, "final": None, "galat": None}
    if info_induk:
        data_proyek["induk"] = induk
        if info_induk["pilihan_suara"]:
            data_proyek["pilihan_suara"] = info_induk["pilihan_suara"]
    p.tulis(data_proyek)
    (DATA / ".terakhir").write_text(nama)
    AKTIF["proyek"] = p
    p.log(f"Proyek dibuat dari resep {md.parent.parent.name}/{md.parent.name}/{md.name}. Lampiran dibongkar ke alat/ dan templat/.")
    if info_induk:
        p.log(f"Episode {info_induk['episode_ke']} melanjutkan '{info_induk['judul_induk']}' ({induk}): tokoh, suara, tema, dan acuan gambar disalin ke induk/.")
    return p


def alat_dir():
    p = proyek()
    if p: return p.d / "alat"
    tmp = DATA / ".alat"
    if not (tmp / "alat" / "vast.py").exists():
        DATA.mkdir(exist_ok=True); bongkar(resep_md((resep_dimiliki() or ["drama"])[0]), tmp)
    return tmp / "alat"


# ---------------------------------------------------------------- persiapan

KET = {}
EL_SISA = {"n": None}                                    # sisa kredit ElevenLabs terakhir terbaca (None = belum tahu)


def filter_ffmpeg():
    """ffmpeg Homebrew bawaan tidak punya ass/subtitles/drawtext (uji Mac 16 Des): rakit resep gagal di langkah teks"""
    if not ada("ffmpeg"): return set()
    o = jalan(["ffmpeg", "-hide_banner", "-filters"], timeout=30)[1]
    return {x.split()[1] for x in o.splitlines() if len(x.split()) > 2}
LOGIN = {}

def cari_codex():
    if os.name == "nt":
        lokal = APP / ".studio-cli/node_modules/@openai/codex-win32-x64/vendor/x86_64-pc-windows-msvc/bin/codex.exe"
        if lokal.is_file():
            return str(lokal)
    exe = shutil.which("codex")
    if not exe and os.name == "nt":
        rc, folder = jalan(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                            "(Get-AppxPackage OpenAI.Codex).InstallLocation"], timeout=15)
        if rc == 0 and folder.strip():
            path = pathlib.Path(folder.strip()) / "app/resources/codex.exe"
            if path.is_file(): exe = str(path)
    return exe

def cari_agy():
    exe = shutil.which("agy")
    if not exe and os.name == "nt":
        lokal = HOME / "AppData/Local/agy/bin/agy.exe"
        if lokal.is_file():
            exe = str(lokal)
    return exe

AGY = cari_agy()
OTAK_SAH = ("antigravity", "codex")
SUBTITLE_OPSI = {
    "auto": ("Ikuti resep (bawaan)", "Ikuti bahasa subtitle bawaan resep (Drama/UGC: bahasa Indonesia; Dracin: Mandarin + terjemahan Indonesia)."),
    "id": ("Indonesia", "Buat auto subtitle bahasa Indonesia (terjemahkan dialog secara alami ke bahasa Indonesia jika dialog berbahasa lain)."),
    "en": ("Inggris (English)", "Buat auto subtitle bahasa Inggris / English (terjemahkan dialog secara alami ke bahasa Inggris)."),
    "dual-id": ("Dual (Dialog + Indonesia)", "Buat auto subtitle dua bahasa: baris atas teks dialog asli, baris bawah terjemahan bahasa Indonesia."),
    "dual-en": ("Dual (Dialog + Inggris)", "Buat auto subtitle dua bahasa: baris atas teks dialog asli, baris bawah terjemahan bahasa Inggris."),
    "ms": ("Melayu", "Buat auto subtitle bahasa Melayu (terjemahkan dialog secara alami ke bahasa Melayu)."),
    "ja": ("Jepang (日本語)", "Buat auto subtitle bahasa Jepang (terjemahkan dialog secara alami ke bahasa Jepang)."),
    "ko": ("Korea (한국어)", "Buat auto subtitle bahasa Korea (terjemahkan dialog secara alami ke bahasa Korea)."),
    "zh": ("Mandarin (中文)", "Buat auto subtitle bahasa Mandarin / 中文 (terjemahkan dialog secara alami ke aksara Mandarin)."),
    "ar": ("Arab (العربية)", "Buat auto subtitle bahasa Arab (terjemahkan dialog secara alami ke bahasa Arab)."),
    "off": ("Tanpa subtitle", "JANGAN menempelkan subtitle pada video akhir final/episode.mp4 (lewati langkah subtitle)."),
}
SUBTITLE_SAH = tuple(SUBTITLE_OPSI.keys())

def otak_bawaan():
    return "antigravity" if (AGY or cari_agy()) else "codex"

CODEX = cari_codex()


def comfy_local_ok():
    try:
        urllib.request.urlopen("http://127.0.0.1:8188/system_stats", timeout=2).read()
        return True
    except Exception:
        return False


ASET_SFX = DATA / "aset-sfx"
PIPER_DIR = DATA / "suara-lokal" / "piper"


def _ada_edge_tts():
    if ada("edge-tts"):
        return True
    edge_venv = LIPSYNC / ("Scripts/edge-tts.exe" if os.name == "nt" else "bin/edge-tts")
    if edge_venv.is_file():
        return True
    try:
        import importlib.util
        if importlib.util.find_spec("edge_tts") is not None:
            return True
    except Exception:
        pass
    return False


def _ada_piper():
    exe = shutil.which("piper") or (str(PIPER_DIR / ("piper.exe" if os.name == "nt" else "piper")) if (PIPER_DIR / ("piper.exe" if os.name == "nt" else "piper")).is_file() else None)
    if not exe:
        return False
    return PIPER_DIR.is_dir() and any(PIPER_DIR.rglob("*.onnx"))


def suara_lokal_status():
    mesin = []
    if _ada_piper():
        mesin.append("Piper Offline")
    edge_ok = _ada_edge_tts()
    if edge_ok:
        mesin.append("Edge Neural")
    if os.name == "nt":
        mesin.append("Windows SAPI Offline")
    elif sys.platform == "darwin" and ada("say"):
        mesin.append("macOS Say Offline")
    if ada("espeak-ng") or ada("espeak"):
        mesin.append("eSpeak Offline")
    ffmpeg_ok = ada("ffmpeg") and ada("ffprobe")
    sfx_aset = sum(1 for f in ASET_SFX.rglob("*") if f.is_file() and f.suffix.lower() in {".wav", ".mp3", ".ogg", ".flac", ".m4a"}) if ASET_SFX.is_dir() else 0
    ok = bool(ffmpeg_ok and (mesin or (ALAT_APP / "suara-lokal.py").is_file()))
    ket = f"Dialog: {', '.join(mesin) or 'Sintesis lokal'}. Efek suara: Generator lokal offline" + (f" + {sfx_aset} aset SFX milikmu" if sfx_aset else "") + "."
    return {"ok": ok, "mesin": mesin, "edge_ok": edge_ok, "piper_ok": _ada_piper(), "sfx_aset": sfx_aset, "folder_aset": str(ASET_SFX), "ket": ket}


def pasang_suara_lokal():
    """Pasang edge-tts (suara neural Indonesia/Mandarin gratis tanpa API key) dan siapkan folder ~/OpikPun/aset-sfx."""
    hasil = []
    ASET_SFX.mkdir(parents=True, exist_ok=True)
    (ASET_SFX / "musik").mkdir(exist_ok=True)
    baca = ASET_SFX / "BACA.txt"
    if not baca.exists():
        baca.write_text(
            "Taruh berkas efek suara milikmu (.wav, .mp3, .ogg, .flac) di folder ini.\n"
            "Beri nama berkas sesuai suaranya, mis. hujan-gerimis.mp3, langkah-kaki.wav, ketuk-pintu.wav.\n"
            "Untuk musik latar lokal, taruh di subfolder musik/.\n",
            encoding="utf-8",
        )
    hasil.append("Folder aset SFX lokal siap di ~/OpikPun/aset-sfx")
    if _ada_edge_tts():
        hasil.append("Edge Neural TTS sudah terpasang")
        return True, ". ".join(hasil) + "."
    py_target = str(PY_BIBIR) if PY_BIBIR.is_file() else sys.executable
    cmd = [py_target, "-m", "pip", "install", "-q", "edge-tts"]
    if py_target == sys.executable:
        cmd.append("--user")
    rc, o = jalan(cmd, timeout=300)
    if rc == 0:
        hasil.append("Suara neural gratis (edge-tts) berhasil dipasang")
        return True, ". ".join(hasil) + "."
    hasil.append("Gagal memasang edge-tts (" + o.strip()[-200:] + "), tetap bisa pakai TTS offline bawaan komputer")
    return False, ". ".join(hasil) + "."


def status_persiapan():
    agy_bin = AGY or cari_agy()
    comfy_ok = comfy_local_ok()
    suara_lokal = suara_lokal_status()
    s = {"python": {"ok": sys.version_info >= (3, 10), "ket": f"Python {sys.version.split()[0]}"},
         "ffmpeg": {"ok": ada("ffmpeg") and ada("ffprobe")},
         "ssh": {"ok": (HOME / ".ssh/id_ed25519").exists() and ada("ssh")},
         "lipsync": {"ok": PY_BIBIR.is_file() and (LIPSYNC / ".terpasang").exists() and (LIPSYNC / "model/face_landmarker.task").exists()},
         "antigravity": {"terpasang": bool(agy_bin), "masuk": bool(agy_bin)},
         "comfy_local": {"ok": comfy_ok},
         "suara_lokal": suara_lokal,
         "codex": {"terpasang": bool(CODEX), "masuk": False}}
    fl = filter_ffmpeg()
    s["ffmpeg"]["teks"] = {"ass", "subtitles", "drawtext"} <= fl
    if s["ffmpeg"]["ok"] and not s["ffmpeg"]["teks"]:
        s["ffmpeg"]["ok"] = False
        s["ffmpeg"]["ket"] = ("ffmpeg-mu tidak bisa menulis teks/subtitle (tanpa libass/drawtext). " +
            ("Di Mac pasang ffmpeg lengkap: brew uninstall ffmpeg, lalu brew tap homebrew-ffmpeg/ffmpeg dan brew install homebrew-ffmpeg/ffmpeg/ffmpeg."
             if sys.platform == "darwin" else "Pasang ffmpeg yang memuat libass dan libfreetype."))
    if CODEX:
        rc, info = jalan([CODEX, "login", "status"], timeout=30)
        s["codex"]["masuk"] = rc == 0 and "Logged in" in info
    for k, f in KUNCI.items():
        s["kunci_" + k] = {"ok": f.exists() and f.stat().st_size > 12, "ket": KET.get(k, "")}
    if EL_SISA["n"] is not None and EL_SISA["n"] <= 0: s["kunci_el"]["ok"] = False    # kredit habis: jangan tampil hijau
    s["gambar"] = ([x for x, ok in (("antigravity", s["antigravity"]["masuk"]), ("codex", s["codex"]["masuk"]), ("comfy_local", comfy_ok)) if ok])
    s["suara"] = ([x for x, ok in (("lokal", suara_lokal["ok"]), ("elevenlabs", s["kunci_el"]["ok"])) if ok])
    try: s["resep"] = [{"id": n, "nama": PRF.PROFIL[n]["nama"], "ket": PRF.PROFIL[n]["ket"], "masukan": PRF.PROFIL[n]["masukan"], "tanpa_dialog": bool(PRF.PROFIL[n].get("tanpa_dialog")),
                        "mesin": mesin_resep(resep_md(n))} for n in resep_dimiliki()]
    except Exception: s["resep"] = []
    gsh = (PAKET / "skills" / "gambar-codex" / "alat" / "gambar.sh").exists()
    s["paket"] = {"ok": bool(s["resep"]) and gsh, "ket": "" if s["resep"] and gsh else
                  ("Isi ZIP resep belum ada di folder paket/ aplikasi." if not s["resep"] else "Folder skills/gambar-codex dari ZIP resep tidak ketemu di paket/.")}
    s["siap"] = all([s["python"]["ok"], s["ffmpeg"]["ok"], s["ssh"]["ok"], s["lipsync"]["ok"], (s["antigravity"]["masuk"] or s["codex"]["masuk"]), s["paket"]["ok"],
                     s["kunci_vast"]["ok"], (s["kunci_el"]["ok"] or suara_lokal["ok"])])
    return s


def siapkan_bahan():
    hasil = []
    if not (HOME / ".ssh/id_ed25519").exists():
        (HOME / ".ssh").mkdir(mode=0o700, exist_ok=True)
        rc, o = jalan(["ssh-keygen", "-t", "ed25519", "-N", "", "-f", str(HOME / ".ssh/id_ed25519"), "-C", "opikpun-studio"], timeout=60)
        hasil.append("Kunci SSH dibuat" if rc == 0 else "GAGAL membuat kunci SSH: " + o[-200:])
    rapikan_izin_ssh()
    if not PY_BIBIR.exists():
        rc, o = jalan([sys.executable, "-m", "venv", str(LIPSYNC)], timeout=300)
        if rc: hasil.append("GAGAL menyiapkan pengukur bibir: " + o[-300:])
    if PY_BIBIR.exists() and not (LIPSYNC / ".terpasang").exists():
        cek = [str(PY_BIBIR), "-c", "import cv2, numpy; from mediapipe.tasks.python.vision import FaceLandmarker"]
        rc, o = jalan(cek, timeout=120)
        if rc:
            rc, o = jalan([str(PY_BIBIR), "-m", "pip", "install", "-q", "mediapipe", "opencv-python-headless", "numpy"], timeout=1800)
            if rc == 0: rc, o = jalan(cek, timeout=120)
        if rc == 0: (LIPSYNC / ".terpasang").write_text(sekarang())
        hasil.append("Pengukur bibir dipasang" if rc == 0 else "GAGAL memasang pengukur bibir: " + o[-300:])
    m = LIPSYNC / "model/face_landmarker.task"
    if not m.exists():
        m.parent.mkdir(parents=True, exist_ok=True)
        try:
            urllib.request.urlretrieve("https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task", m)
            hasil.append("Model wajah diunduh")
        except Exception as e:
            hasil.append(f"GAGAL mengunduh model wajah: {e}")
    if not ada("ffmpeg"): hasil.append("ffmpeg belum ada, dan pemasang otomatisnya belum dibuat untuk sistem ini")
    ASET_SFX.mkdir(parents=True, exist_ok=True)
    (ASET_SFX / "musik").mkdir(exist_ok=True)
    return hasil


def mulai_login(nama):
    """Masuk ke Codex dengan kode perangkat."""
    lama = LOGIN.get(nama)
    if lama and lama["proc"].poll() is None: return lama
    proc = subprocess.Popen([CODEX, "login", "--device-auth"], stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=HOME)
    L = {"proc": proc, "keluaran": "", "url": None, "kode": None}
    LOGIN[nama] = L

    def baca():
        while True:
            try:
                b = proc.stdout.read1(4096)
            except OSError:
                break
            if not b: break
            L["keluaran"] += b.decode("utf-8", "replace")
            bersih = re.sub(r"\x1b\][^\x07\x1b]*(\x07|\x1b\\)|\x1b\[[0-9;?]*[a-zA-Z]", "", L["keluaran"])
            u = re.findall(r"https://[^\s\x1b\x07]+", bersih)
            if u: L["url"] = u[-1]
            k = re.search(r"\b([A-Z0-9]{4}-[A-Z0-9]{4,6})\b", bersih)
            if k: L["kode"] = k.group(1)
    threading.Thread(target=baca, daemon=True).start()
    for _ in range(60):
        if L["kode"] or proc.poll() is not None: break
        time.sleep(0.25)
    return L



def simpan_kunci(jenis, isi):
    isi = (isi.strip().split() or [""])[0]      # yang ditempel bisa membawa baris atau spasi lain; kunci = kata pertama
    if len(isi) < 12: return False, "Kunci ini terlalu pendek, sepertinya belum tersalin utuh. Salin ulang dari halaman Keys."
    f = KUNCI[jenis]; lama = f.read_text() if f.exists() else None
    f.write_text(isi + "\n"); f.chmod(0o600)

    def batal(pesan):
        if lama is None: f.unlink(missing_ok=True)
        else: f.write_text(lama)
        return False, pesan
    if jenis == "vast":
        alat = alat_dir()
        rc, o = _jalan_vast(str(alat / "vast.py"), "cek", timeout=90)
        if "KUNCI OK" not in o:
            return batal("vast.ai menolak kunci ini. Pastikan yang disalin dari tab API Keys, bukan SSH Keys.")
        if not (HOME / ".ssh/id_ed25519").exists(): siapkan_bahan()
        rc2, o2 = _jalan_vast(str(alat / "vast.py"), "kunci-ssh", timeout=90)
        KET["vast"] = "Kunci benar. " + ("Kunci SSH laptop terdaftar." if rc2 == 0 else "Kunci SSH belum terdaftar: " + o2.strip()[-120:])
        return True, KET["vast"]
    try:
        req = urllib.request.Request("https://api.elevenlabs.io/v1/user/subscription", headers={"xi-api-key": isi})
        d = json.loads(urllib.request.urlopen(req, timeout=30).read())
        sisa = d.get("character_limit", 0) - d.get("character_count", 0)
        KET["el"] = f"Kunci benar. Paket {d.get('tier', '?')}, sisa {sisa:,} kredit.".replace(",", ".")
        EL_SISA["n"] = sisa
        if sisa <= 0: KET["el"] = f"Kunci benar, tapi kredit ElevenLabs HABIS (paket {d.get('tier', '?')}). Isi kredit dulu, suara dan musik tidak bisa dibuat."
        return True, KET["el"]
    except urllib.error.HTTPError as e:
        badan = e.read().decode(errors="ignore")[:400]
        if e.code == 401 and "missing_permissions" not in badan: return batal("ElevenLabs menolak kunci ini. Buat ulang di Developers, API Keys.")
        KET["el"] = f"Kunci tersimpan. Sisa kredit belum bisa dibaca (HTTP {e.code}; kunci tanpa izin baca akun tetap bisa dipakai)."
        return True, KET["el"]
    except Exception as e:
        KET["el"] = f"Kunci tersimpan, tapi ElevenLabs belum bisa dihubungi ({e})."
        return True, KET["el"]


# ---------------------------------------------------------------- agen (codex exec)

ATURAN_AGEN = """Kamu adalah agen di balik OpikPun Studio (aplikasi editor film di laptop pemilik). Pemilik TIDAK bisa ditanya
di tengah tugas: semua keputusan yang biasanya kamu tanyakan sudah dijawab di bawah ini atau lewat tombol yang ia tekan.
Kerjakan HANYA tugas yang diberikan, lalu berhenti dan tulis ringkasan satu paragraf.

Keputusan tetap pemilik:
- Versi resep: yang ada di folder ini, sudah dipilih (jangan tanyakan versi lain). Bahasa dialog: sesuai resep (bawaan Indonesia). Rasio 9:16.
- Izin berbayar untuk tugas ini sudah diberikan lewat tombol di aplikasi (ElevenLabs untuk tugas suara, Codex untuk gambar).
- GPU, vast.ai, pod, ComfyUI, render: BUKAN tugasmu. Aplikasi yang menyewa, merender, dan menghapus pod. Jangan menjalankan
  alat/vast.py, alat/jaga-pod.py, alat/pasang-pod.sh, alat/kirim.py, alat/kirim-fr.py, alat/pasca.py, ssh, atau scp.
- Kunci ElevenLabs tersedia sebagai variabel lingkungan ELEVENLABS_API_KEY (alat resep membacanya sendiri). Jangan membuka
  berkas kunci, jangan mencetak atau menulis isi kunci ke mana pun.
- Bekerja hanya di dalam folder proyek ini (perintah yang menyentuh berkas di luar folder ini ditolak). Pakai jalur relatif.
- Satu perintah Bash = satu program (tanpa `cd`, tanpa `&&`, tanpa `;`, tanpa loop `for`/`while`): pagar izin menolak perintah
  gabungan. Untuk pekerjaan berulang atas banyak berkas, tulis skrip Python kecil di cek/ lalu jalankan `python3 cek/<nama>.py`.
- Hasil antara (versi kerja, folder -kerja, uji) disimpan di rakit/, BUKAN di final/. final/ hanya berisi video siap unggah,
  caption.txt, info.txt, dan berkas yang diminta kontrak.
- Prompt H3 ditulis tangan dengan Write/Edit, kalimat per kalimat, tanpa skrip generator. Nol kata negatif (no/not/never/
  without/nothing/nobody ...) di seluruh prompt H3 kecuali di dalam <d>...</d>.
- Tanpa menghapus berkas. Versi baru = nama berkas baru.
- Kalau sebuah perintah DITOLAK, jangan mencari jalan memutar; pakai alat yang diizinkan atau laporkan.
- Alat resep yang butuh numpy/cv2 (mis. alat/finishing.py, alat/cek-bibir.py) dijalankan dengan Python alat:
  "{py}" alat/<nama>.py (di PowerShell gunakan operator & sebelum jalur Python).
- Kalau sesuatu gagal dan kamu tidak bisa memperbaikinya, awali ringkasan dengan "GAGAL:" dan sebabnya.
""".replace("{py}", str(PY_BIBIR.as_posix()))

import profil as PRF
TUGAS = {
    "naskah": {"cek": lambda p: cek_naskah(p)},
    "audisi": {"cek": lambda p: cek_audisi(p)},
    "suara": {"cek": lambda p: cek_suara(p)},
    "gambar": {"cek": lambda p: cek_gambar(p)},
    "prompt": {"cek": lambda p: cek_prompt(p)},
    "rakit": {"cek": lambda p: cek_rakit(p)},
}
TEKS_AUDISI = """Pilih calon suara ElevenLabs untuk tiap tokoh rencana.json (kolom "suara" dan bahasa dialognya), sesuai cara resep {md}
(alat resep untuk mencari suara kalau ada; kalau tidak, API ElevenLabs lewat python3 + urllib dengan kunci os.environ["ELEVENLABS_API_KEY"],
jangan dicetak). Untuk dialog tokoh JANGAN pakai suara narator/berita/iklan (label use_case narrative_story, informative_educational,
advertisement); utamakan characters_animation, conversational, entertainment_tv. Narator boleh suara narasi.
Untuk tiap tokoh: 3 calon. Unduh contoh suara masing-masing (preview_url resmi, gratis) ke suara/audisi/<id tokoh>-<voice_id>.mp3;
kalau tidak ada contoh gratis, buat satu kalimat tokoh itu dengan alat suara resep (berbayar kecil, sudah diizinkan).
Tulis suara/audisi.json: {{"<id tokoh>": [{{"voice_id": "...", "nama": "...", "ket": "gaya singkat bahasa Indonesia", "contoh": "suara/audisi/...mp3"}}]}}.
Jangan membuat take dialog lengkap di tugas ini."""


def teks_tugas(p, jenis):
    d = p.baca(); pr = PRF.PROFIL[d.get("resep", "drama")]
    if jenis == "audisi": dasar = TEKS_AUDISI
    else: dasar = pr[jenis] + PRF.KONTRAK.get(jenis, "")
    masukan = "\n".join(f"- {m['label']}: {d.get('masukan', {}).get(m['k'], '(tidak diisi)')}" for m in pr["masukan"]) or "-"
    pilih = d.get("pilihan_suara") or {}
    if pilih:
        suara_pilihan = ("Suara sudah DIPILIH pemilik (pakai persis ini, jangan mencari lagi): "
                         + ", ".join(f"tokoh {k} = voice_id {v}" for k, v in pilih.items()) + ".")
    else:
        suara_pilihan = ("Pilih sendiri satu voice_id ElevenLabs per tokoh yang cocok dengan kolom \"suara\" rencana.json (API ElevenLabs lewat python3 "
                         "+ urllib, kunci os.environ[\"ELEVENLABS_API_KEY\"], jangan dicetak); untuk dialog hindari suara narator/berita/iklan.")
    otak = d.get("otak") or otak_bawaan()
    cara_key = d.get("gambar_lewat") if (jenis == "gambar" and d.get("gambar_lewat") in CARA_GAMBAR) else otak
    teks = dasar.format(ide=d.get("ide", ""), md=d.get("berkas_resep", "resep .md"), masukan=masukan, suara_pilihan=suara_pilihan,
                        cara=CARA_GAMBAR.get(cara_key, CARA_GAMBAR["antigravity"]))
    if jenis == "rakit" and not pr.get("tanpa_dialog"):
        sb = d.get("subtitle_bahasa") if d.get("subtitle_bahasa") in SUBTITLE_OPSI else "auto"
        label_sb, aturan_sb = SUBTITLE_OPSI[sb]
        if sb == "off":
            teks += f"\n\nPENGATURAN SUBTITLE PEMILIK ({label_sb}):\n- {aturan_sb}"
        else:
            teks += (
                f"\n\nPENGATURAN SUBTITLE PEMILIK ({label_sb}):\n"
                f"- {aturan_sb}\n"
                "- Wajib buat berkas subtitle (.ass atau .srt) di folder rakit/ berdasarkan waktu dialog (suara/jam-induk.json atau suara.json) "
                "dan tempelkan (burn-in) ke final/episode.mp4 dengan ffmpeg agar terbaca jelas di area dada/bawah tanpa menutup wajah."
            )
    konteks_file = p.d / "induk-konteks.json"
    if d.get("induk") and konteks_file.is_file():
        try:
            kx = json.loads(konteks_file.read_text(encoding="utf-8"))
        except Exception:
            kx = None
        if kx:
            ep_ke = kx.get("episode_baru") or d.get("episode_ke") or 2
            judul_lalu = kx.get("judul_induk") or kx.get("nama_induk") or "Episode sebelumnya"
            if jenis == "naskah":
                tokoh_txt = "\n".join(
                    f"  - {t.get('id')}: {t.get('nama')} | ket: {t.get('ket', '')} | ket_en: {t.get('ket_en', '')} | suara: {t.get('suara', '')}"
                    for t in (kx.get("tokoh") or [])
                ) or "  (lihat induk-konteks.json)"
                beat_txt = "\n".join(f"  - {b}" for b in (kx.get("beat_induk") or [])) or "  -"
                teks += (
                    f"\n\nATURAN EPISODE LANJUTAN (Episode {ep_ke}, melanjutkan '{judul_lalu}' — WAJIB KONSISTEN):\n"
                    "- Baca berkas `induk-konteks.json` di folder proyek ini untuk detail tokoh, beat, dan dialog episode sebelumnya.\n"
                    "- PERTAHANKAN id, nama, ciri fisik/rambut/baju (`ket` & `ket_en`), dan karakter suara (`suara`) tokoh yang kembali PERSIS SAMA agar konsisten antar-episode. "
                    "Jika cerita butuh tokoh baru, beri id baru yang belum dipakai.\n"
                    "- Pertahankan tema, dunia cerita, gaya bahasa, dan atmosfer yang sama dengan episode sebelumnya; sambungkan alur cerita secara alami dari ending episode lalu.\n"
                    f"Tokoh episode sebelumnya:\n{tokoh_txt}\n"
                    f"Beat episode sebelumnya:\n{beat_txt}"
                )
            elif jenis == "suara":
                nama_s = (kx.get("suara") or {}).get("nama_suara") or {}
                suara_txt = ", ".join(f"{k}={v}" + (f" ({nama_s[k]})" if nama_s.get(k) else "") for k, v in ((kx.get("suara") or {}).get("voice") or {}).items())
                teks += (
                    f"\n\nATURAN KONSISTENSI AUDIO (Episode {ep_ke}, melanjutkan '{judul_lalu}'):\n"
                    "- Untuk tokoh yang sama dengan episode sebelumnya, WAJIB pakai `voice_id` yang sama persis"
                    + (f" ({suara_txt})" if suara_txt else "")
                    + ".\n- Jaga gaya musik latar dan nuansa efek suara tetap konsisten dengan tema episode sebelumnya."
                )
            elif jenis == "gambar":
                gbr = kx.get("gambar") or {}
                acuan_tokoh = ", ".join(f"{k}: {v}" for k, v in (gbr.get("tokoh") or {}).items())
                acuan_lain = ", ".join(f"{k}: {v}" for k, v in (gbr.get("lain") or {}).items())
                teks += (
                    f"\n\nATURAN KONSISTENSI KARAKTER & TEMA GAMBAR (Episode {ep_ke}, melanjutkan '{judul_lalu}'):\n"
                    "- Foto wajah, busana, dan acuan lokasi dari episode sebelumnya sudah disalin ke folder `induk/` (daftar lengkap di `induk-konteks.json`).\n"
                    + (f"- Acuan wajah tokoh episode lalu: {acuan_tokoh}.\n" if acuan_tokoh else "")
                    + (f"- Acuan busana/produk/lain episode lalu: {acuan_lain}.\n" if acuan_lain else "")
                    + "- Untuk tokoh yang sama, JANGAN membuat wajah baru dari nol: salin/gunakan foto wajah di `induk/` sebagai acuan utama (atau langsung salin ke `tokoh/<ID>-wajah.png` setelah memeriksa kesesuaiannya dengan Read). "
                    "Jika lokasi sama dengan episode lalu, gunakan plat di `induk/` sebagai referensi gaya dan arsitektur agar konsisten."
                )
            elif jenis == "prompt":
                teks += (
                    f"\n\nATURAN KONSISTENSI VISUAL PROMPT (Episode {ep_ke}, melanjutkan '{judul_lalu}'):\n"
                    "- Jaga konsistensi `identity reference`, ciri fisik/pakaian tokoh, pencahayaan, dan palet warna sesuai `induk-konteks.json` dan episode sebelumnya."
                )
    return teks


CARA_GAMBAR = {
    "antigravity": """Buat gambar langsung memakai alat bawaan `generate_image` (sertakan path gambar acuan yang diminta pada `ImagePaths` jika ada).
JANGAN memanggil `alat/gambar-agy.sh`, `agy` lewat terminal, atau Codex lain untuk membuat gambar.
Simpan hasil PNG sesuai nama dan ukuran dalam kontrak proyek (ubah ukuran/format dengan Python/Pillow bila perlu).
Jika kuota habis, laporkan GAGAL: usage_limit_reached.""",
    "comfy_local": """Buat gambar menggunakan ComfyUI lokal yang sedang berjalan di http://127.0.0.1:8188 (API /prompt, /history, /view).
Periksa dulu model yang tersedia lewat http://127.0.0.1:8188/object_info (misalnya UnetLoaderGGUF seperti flux-2-klein-4b-Q6_K.gguf + flux2-vae.safetensors + qwen_3_4b.safetensors atau qwen-image-edit-nsfw-abliterated-q4_k.gguf untuk edit/acuan wajah), kirim workflow via Python urllib, tunggu selesai, lalu simpan hasil PNG ke nama dan ukuran dalam kontrak proyek.
Jika ComfyUI lokal tidak merespons atau gagal, laporkan GAGAL: comfy_local_failed.""",
    "codex": """Buat gambar langsung dengan alat image_gen bawaan Codex, satu per satu.
Gunakan foto acuan yang diminta dan simpan hasil PNG sesuai nama dan ukuran dalam kontrak proyek.
Jangan memanggil Codex lain atau menjalankan gambar.sh. Jika kuota habis, laporkan GAGAL: usage_limit_reached.""",
}

CARA_SUARA = {
    "elevenlabs": "",
    "lokal": """MODE SUARA LOKAL (TANPA ElevenLabs — JANGAN memanggil ElevenLabs API atau alat/suara.py / alat/efek.py / alat/musik.py):
- Gunakan alat lokal yang sudah tersedia di folder proyek:
  1. `python alat/suara-lokal.py daftar` untuk melihat daftar voice_id lokal.
  2. `python alat/suara-lokal.py buat --rencana rencana.json --resep <resep> [--pilihan suara/pilihan.json] [--efek suara/efek.json]` untuk membuat dialog, trek per tokoh, jam-induk.json, kunci-penuh.wav, dan mencampur efek suara ke suara/audio-episode.wav serta menulis suara.json.
  3. Untuk mengubah efek suara saja: edit `suara/efek.json` (daftar objek `{id, prompt, mulai, durasi, volume}`), lalu jalankan `python alat/efek-lokal.py buat suara/efek.json suara/efek` dan `python alat/efek-lokal.py rakit suara/efek.json suara/dialog-semua.wav suara/audio-episode.wav --folder suara/efek`.
  4. Untuk musik latar lokal (UGC Nara / Dracin): `python alat/efek-lokal.py musik --gaya "<gaya>" --durasi 20 --keluar musik/<video>.mp3`.""",
}


def jalankan_suara_lokal(p: Proyek, jenis: str, data: dict):
    """Jalankan pembuatan audisi, dialog, efek suara, atau musik secara lokal langsung tanpa memanggil ElevenLabs/LLM."""
    d = p.baca()
    pr = profil(p)
    resep = d.get("resep", "drama")
    mesin = str(data.get("mesin") or "auto")
    if mesin not in ("auto", "piper", "edge", "sapi", "say", "espeak"):
        mesin = "auto"
    p.log(f"Agen mulai (Lokal): {jenis}", None, "agen")

    if jenis == "audisi":
        p.log(f"Membuat sampel calon suara lokal (mesin={mesin})...", "python alat/suara-lokal.py audisi --rencana rencana.json", "progres", proses="audisi", persen=20)
        rc, o = jalan([sys.executable, "alat/suara-lokal.py", "audisi", "--rencana", "rencana.json", "--mesin", mesin], cwd=p.d, timeout=300)
        if rc != 0:
            return False, "GAGAL: " + (o.strip()[-400:] or "audisi suara lokal gagal")
        p.log(o.strip().splitlines()[-1][:240] if o.strip() else "Audisi lokal selesai.", None, "agen")
        return cek_audisi(p)

    # jenis == "suara"
    if pr.get("tanpa_dialog"):
        vid = sorted({k.get("grup") or k["id"] for k in (d.get("klip") or [])})
        (p.d / "musik").mkdir(exist_ok=True)
        musik_map = {}
        ide = d.get("ide") or "ceria santai"
        for idx, v in enumerate(vid):
            kl_v = next((k for k in d["klip"] if (k.get("grup") or k["id"]) == v), {})
            gaya = f"{ide} {kl_v.get('lokasi', '')}".strip() or "ceria santai"
            out_m = f"musik/{v}.mp3"
            pct = 15 + int(70 * idx / max(1, len(vid)))
            p.log(f"Membuat musik latar lokal untuk video {v}...", f"python alat/efek-lokal.py musik --gaya \"{gaya[:40]}\" --durasi 20 --keluar {out_m}", "progres", proses="suara", persen=pct)
            rc, o = jalan([sys.executable, "alat/efek-lokal.py", "musik", "--gaya", gaya, "--durasi", "20", "--keluar", out_m, "--seed", str(101 + idx * 31)], cwd=p.d, timeout=180)
            if rc != 0:
                return False, "GAGAL: " + (o.strip()[-400:] or f"musik lokal {v} gagal")
            musik_map[v] = out_m
        sj = {"mode": "lokal", "musik": musik_map, "episode": musik_map[vid[0]], "jam": []}
        (p.d / "suara.json").write_text(json.dumps(sj, indent=2, ensure_ascii=False), encoding="utf-8")
        return cek_suara(p)

    cmd = [sys.executable, "alat/suara-lokal.py", "buat", "--rencana", "rencana.json", "--resep", resep, "--mesin", mesin]
    pilih = d.get("pilihan_suara") or {}
    if pilih:
        pilihan_f = p.d / "suara" / "pilihan.json"
        pilihan_f.parent.mkdir(exist_ok=True)
        pilihan_f.write_text(json.dumps(pilih, indent=2, ensure_ascii=False), encoding="utf-8")
        cmd += ["--pilihan", "suara/pilihan.json"]

    p.log(f"Membuat suara dialog dan efek suara lokal (mesin={mesin})...", "python alat/suara-lokal.py buat --rencana rencana.json", "progres", proses="suara", persen=25)
    rc, o = jalan(cmd, cwd=p.d, timeout=600)
    if rc != 0:
        return False, "GAGAL: " + (o.strip()[-500:] or "pembuatan suara lokal gagal")
    p.log(o.strip().splitlines()[-1][:240] if o.strip() else "Suara dialog dan efek lokal selesai.", None, "agen")
    return cek_suara(p)


def env_agen(jenis):
    e = dict(os.environ)
    if os.name == "nt":
        # CLI mandiri tidak memakai layanan runtime milik sesi Codex Desktop.
        for nama in ("CODEX_WINDOWS_REGISTERED_CORE", "CODEX_WINDOWS_SANDBOX_PACKAGE_FAMILY",
                     "CODEX_APP_RUNTIME_CLI_PATH"):
            e.pop(nama, None)
    e.pop("ELEVENLABS_API_KEY", None)
    if jenis in ("audisi", "suara") and KUNCI["el"].is_file():
        e["ELEVENLABS_API_KEY"] = KUNCI["el"].read_text().strip()
    return e


def _pendek_path(val, root: pathlib.Path):
    s = str(val or "").strip()
    if not s:
        return ""
    try:
        r = str(root.resolve())
        if s.lower().startswith(r.lower()):
            s = s[len(r):].lstrip("\\/")
    except Exception:
        pass
    return s.replace("\\", "/")


def _ringkas_step_agy(su: dict, root: pathlib.Path):
    """Ambil rincian alat/berkas/perintah dari event step_update Antigravity."""
    if not isinstance(su, dict):
        return "", None
    kandidat_cmd = []
    kandidat_path = []
    kandidat_ket = []

    def telusur(obj, kedalaman=0):
        if kedalaman > 4 or obj is None:
            return
        if isinstance(obj, dict):
            for k, v in obj.items():
                kl = str(k).lower()
                if isinstance(v, (str, int, float)) and str(v).strip():
                    sv = str(v).strip()
                    if kl in ("command_line", "commandline", "command", "cmd"):
                        kandidat_cmd.append(sv)
                    elif kl in ("target_file", "file_path", "absolute_path", "path", "directory_path", "search_path", "cwd"):
                        kandidat_path.append(_pendek_path(sv, root))
                    elif kl in ("tool_summary", "description", "summary", "query", "prompt", "tool_name"):
                        kandidat_ket.append(sv)
                elif isinstance(v, (dict, list)):
                    telusur(v, kedalaman + 1)
        elif isinstance(obj, list):
            for x in obj[:6]:
                telusur(x, kedalaman + 1)

    telusur(su)
    # Jangan tampilkan nama internal alat (run_command, read_file, dll) sebagai rincian utama
    alat_internal = {"run_command", "read_file", "write_file", "edit_file", "list_dir", "view_file",
                     "write_to_file", "replace_file_content", "multi_replace_file_content",
                     "grep_search", "find_by_name", "command_status", "send_command_input"}
    kandidat_ket = [x for x in kandidat_ket if x.lower() not in alat_internal]
    cmd_str = kandidat_cmd[0] if kandidat_cmd else (kandidat_path[0] if kandidat_path else None)
    detail = ""
    if kandidat_ket:
        detail = kandidat_ket[0]
    elif kandidat_cmd:
        detail = kandidat_cmd[0]
    elif kandidat_path:
        detail = kandidat_path[0]
    if detail and len(detail) > 120:
        detail = detail[:117] + "..."
    if cmd_str and len(cmd_str) > 220:
        cmd_str = cmd_str[:217] + "..."
    return detail, cmd_str


def _ringkas_item_codex(item: dict, root: pathlib.Path):
    """Ambil rincian perintah atau berkas yang diubah dari event Codex."""
    tp = item.get("type", "")
    if tp == "command_execution":
        c = str(item.get("command") or "").strip()
        return (c[:120] + "..." if len(c) > 120 else c), (c[:220] if c else None)
    if tp == "file_change":
        ch = item.get("changes") or []
        paths = [_pendek_path(x.get("path") or x, root) for x in ch[:4] if x]
        s = ", ".join(x for x in paths if x)
        if len(ch) > 4:
            s += f" (+{len(ch) - 4} lagi)"
        return s, (s[:220] if s else None)
    if tp == "image_generation":
        pr = str(item.get("prompt") or item.get("result") or "").strip()
        return (pr[:120] + "..." if len(pr) > 120 else pr), None
    return "", None


def catat_progres(p: Proyek, paksa=False):
    """Catat log progres yang jelas (sedang buat apa & berapa persen) hanya saat ada perubahan berarti."""
    k = KERJA.get("jalan")
    if not k:
        return
    try:
        d = p.baca()
        pct = hitung_progres(p, d)
        ket = ringkas_sedang(p, d)
    except Exception:
        return
    if not ket or pct is None:
        return
    kunci = (ket, pct)
    if not paksa and KERJA.get("_akhir_prog") == kunci:
        return
    KERJA["_akhir_prog"] = kunci
    KERJA["persen"] = pct
    KERJA["sedang"] = ket
    p.log(ket, None, "progres", proses=k, persen=pct)


def jalankan_agen(p: Proyek, jenis, teks=None):
    """Satu proses agen (Antigravity / Codex) per tugas. Berkas proyek menyimpan konteks antar tahap."""
    otak = p.baca().get("otak") or otak_bawaan()
    t = TUGAS[jenis]
    teks = teks or teks_tugas(p, jenis)
    prompt = ATURAN_AGEN + "\nBaca berkas proyek yang relevan untuk konteks.\n" + teks
    if os.name == "nt":
        prompt += "\nLingkungan Windows PowerShell. Gunakan python sebagai pengganti python3."
    if otak == "antigravity":
        agy_bin = AGY or cari_agy()
        if not agy_bin:
            return False, "GAGAL: Antigravity CLI (agy) belum terpasang. Ganti otak ke Codex atau pasang agy."
        cmd = [agy_bin, "-p", prompt, "--output-format", "stream-json",
               "--dangerously-skip-permissions", "--print-timeout", "600s"]
        stdin_teks = None
        label_agen = "Antigravity"
    else:
        if not CODEX:
            return False, "GAGAL: Codex belum terpasang. Ganti otak ke Antigravity."
        cmd = [CODEX, "exec", "--skip-git-repo-check", "--ephemeral", "--json",
               "--sandbox", "workspace-write", "--ignore-user-config"]
        if os.name == "nt":
            cmd.extend(["-c", 'windows.sandbox="unelevated"'])
        cmd.append("-")
        stdin_teks = prompt
        label_agen = "Codex"
    mulai = time.time()
    p.log(f"Agen mulai ({label_agen}): {jenis}", None, "agen")
    proc = subprocess.Popen(cmd, cwd=p.d, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace",
                            stdin=subprocess.PIPE if stdin_teks is not None else subprocess.DEVNULL,
                            bufsize=1, env=env_agen(jenis), start_new_session=os.name != "nt")
    KERJA["proc"] = proc
    terakhir = {"t": time.time()}; macet = {"ya": False}

    def penjaga():
        while proc.poll() is None:
            if time.time() - terakhir["t"] > MACET_AGEN:
                macet["ya"] = True
                try: os.killpg(proc.pid, signal.SIGTERM)
                except (OSError, AttributeError): proc.terminate()
                return
            time.sleep(15)
    threading.Thread(target=penjaga, daemon=True).start()
    if stdin_teks is not None:
        try:
            proc.stdin.write(stdin_teks)
            proc.stdin.close()
        except BrokenPipeError:
            pass
    akhir = galat = ""
    selesai = otak == "antigravity"
    langkah = 0
    with open(p.d / f"agen-{jenis}.jsonl", "a", encoding="utf-8") as raw:
        t_gbr = 0
        t_prog = 0
        catat_progres(p, paksa=True)
        for baris in proc.stdout:
            terakhir["t"] = time.time()
            if jenis == "gambar" and time.time() - t_gbr > 6:          # gambar yang sudah jadi langsung tampil, satu per satu
                t_gbr = time.time(); catat_gambar_sebagian(p)
            if time.time() - t_prog > 4:
                t_prog = time.time(); catat_progres(p)
            try:
                ev = json.loads(baris)
            except Exception:
                if otak == "antigravity" and baris.strip():
                    akhir = baris.strip()
                continue
            tp = ev.get("type")
            if otak == "antigravity":
                ev_name = ev.get("event") or tp
                if ev_name == "step_update":
                    su = ev.get("step_update") or {}
                    st_type = su.get("step_type", "")
                    if st_type == "agent_response" and su.get("state") == "DONE":
                        langkah += 1
                    elif st_type not in ("", "user_input", "agent_response") and su.get("state") == "ACTIVE":
                        langkah += 1
                        detail, cmd_det = _ringkas_step_agy(su, p.d)
                        if detail or cmd_det:
                            msg = f"Antigravity: {st_type}" + (f": {detail}" if detail else "")
                            p.log(msg, cmd_det, "alat")
                        catat_progres(p)
                elif ev_name == "result":
                    selesai = True
                    res = ev.get("result") or {}
                    if isinstance(res, dict):
                        resp = res.get("response") or ""
                        if isinstance(resp, str) and resp.strip():
                            akhir = resp.strip(); p.log(akhir[:500], None, "agen-teks")
                        if res.get("status") not in (None, "SUCCESS"):
                            galat = str(res.get("error") or akhir or f"Antigravity gagal ({res.get('status')})")
                elif ev_name == "error":
                    galat = (ev.get("error") or {}).get("message") if isinstance(ev.get("error"), dict) else (ev.get("message") or str(ev.get("error") or "Antigravity gagal"))
                raw.write(json.dumps({"event": ev_name}) + "\n")
                raw.flush()
                continue
            if tp == "item.started":
                item = ev.get("item", {})
                if item.get("type") in ("command_execution", "file_change", "image_generation"):
                    detail, cmd_det = _ringkas_item_codex(item, p.d)
                    if detail or cmd_det:
                        msg = f"Codex: {item['type']}" + (f": {detail}" if detail else "")
                        p.log(msg, cmd_det, "alat")
                    catat_progres(p)
            elif tp == "item.completed":
                item = ev.get("item", {})
                langkah += 1
                if item.get("type") == "agent_message":
                    akhir = item.get("text", "").strip()
                    p.log(akhir[:500], None, "agen-teks")
                elif item.get("type") in ("command_execution", "file_change", "image_generation"):
                    detail, cmd_det = _ringkas_item_codex(item, p.d)
                    rc_it = item.get("exit_code")
                    if item.get("type") == "command_execution" and rc_it not in (None, 0):
                        p.log(f"Codex: command_execution gagal (kode {rc_it})" + (f": {detail}" if detail else ""), cmd_det, "peringatan")
                    elif item.get("type") != "command_execution" or not detail:
                        msg = f"Codex: {item['type']}" + (f": {detail}" if detail else "")
                        p.log(msg, cmd_det, "alat")
                    catat_progres(p)
            elif tp == "turn.completed":
                selesai = True
            elif tp in ("error", "turn.failed"):
                galat = (ev.get("error") or {}).get("message") or ev.get("message") or "Codex gagal"
            raw.write(json.dumps({"type": tp, "item": (ev.get("item") or {}).get("type")}) + "\n")
            raw.flush()
    proc.wait(); KERJA["proc"] = None
    if macet["ya"]: return False, f"agen tidak bersuara {MACET_AGEN // 60} menit, dihentikan"
    if KERJA["batal"]: return False, "dibatalkan pemilik"
    dtk = round(time.time() - mulai)
    p.log(f"{label_agen} selesai ({jenis}) dalam {dtk} dtk", None, "agen")
    p.ubah(lambda x: x.setdefault("pakai_agen", []).append({"tugas": jenis, "otak": otak, "giliran": langkah, "dtk": dtk, "setara_usd": None}))
    if proc.returncode or not selesai or galat:
        debug.catat("AGEN", f"{label_agen} | {jenis} | kode={proc.returncode} | {galat}")
        if otak == "codex" and re.search(r"authenticate|unauthorized|token.*expired|not logged in|run .?codex login|401", galat, re.I):
            return False, "GAGAL: sesi Codex habis."
        return False, "GAGAL: " + (galat[:600] or f"{label_agen} berhenti tanpa hasil (kode {proc.returncode}).")
    if akhir.upper().startswith("GAGAL"): return False, akhir[:600]
    ok, pesan = t["cek"](p)
    return ok, (pesan if not ok else akhir[:600])


# ---------------------------------------------------------------- pemeriksa hasil (dari berkas, bukan dari kata agen)

def _json(p, nama):
    f = p.d / nama
    if not f.exists(): raise ValueError(f"{nama} belum ada")
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ValueError(f"{nama} bukan JSON yang sah: {e}")


WARNA = ["var(--a)", "var(--b)", "#1a8a6a", "#a8641c", "#7a4bb5", "#4b6b8a"]


def profil(p): return PRF.PROFIL[p.baca().get("resep", "drama")]


def cek_naskah(p):
    try:
        r = _json(p, "rencana.json")
        ids = [t["id"] for t in r["tokoh"]]
        assert 1 <= len(ids) <= 8 and len(set(ids)) == len(ids), "tokoh harus 1 sampai 8 dengan id berbeda"
        kids = [k["id"] for k in r["klip"]]
        km_ = profil(p).get("klip_maks", 20)
        assert 1 <= len(kids) <= km_ and len(set(kids)) == len(kids), f"klip harus 1 sampai {km_} dengan id berbeda"
        if profil(p).get("tanpa_dialog"): assert not r["dialog"], "resep ini tanpa dialog: \"dialog\" harus []"
        assert all(re.fullmatch(r"[A-Za-z0-9_-]{1,20}", k) for k in kids), "id klip hanya huruf/angka (dipakai sebagai nama berkas)"
        assert all(x["s"] in ids and str(x["x"]).strip() for x in r["dialog"]), "tiap dialog harus punya penutur (id tokoh) dan kalimat"
        dipakai = [i for k in r["klip"] for s in k["shots"] for i in s["d"]]
        assert len(dipakai) == len(set(dipakai)) and dipakai == sorted(dipakai), "indeks dialog dipakai paling banyak sekali dan urut sesuai klip"
        assert all(0 <= i < len(r["dialog"]) for i in dipakai), "ada indeks dialog di luar daftar"
        narator = {t["id"] for t in r["tokoh"] if t.get("narator")}
        lepas = [i for i in range(len(r["dialog"])) if i not in dipakai and r["dialog"][i]["s"] not in narator]
        assert not lepas, f"kalimat {lepas} tidak masuk shot mana pun dan penuturnya bukan narator"
    except (AssertionError, KeyError, TypeError, ValueError) as e:
        return False, f"rencana.json tidak lolos: {e}"

    def isi(d):
        d["judul"] = r.get("judul", ""); d["beat"] = r.get("beat", [])
        d["tokoh"] = [{"id": t["id"], "nama": t["nama"], "ket": t.get("ket", ""), "suara": t.get("suara", ""), "narator": bool(t.get("narator")),
                       "warna": WARNA[i % len(WARNA)]} for i, t in enumerate(r["tokoh"])]
        d["dialog"] = [{"s": x["s"], "x": x["x"], "arti": x.get("arti", ""), "tag": x.get("tag", ""), "t": None, "e": None} for x in r["dialog"]]
        d["klip"] = [{"id": k["id"], "nama": k.get("nama", k["id"]), "jenis": k.get("jenis", ""), "ket": k.get("ket", ""), "lokasi": k.get("lokasi", ""),
                      "shots": [{"cam": s.get("cam", ""), "d": s["d"]} for s in k["shots"]], "grup": k.get("video", ""), "st": "belum", "seed": None, "bibir": None, "plat": None} for k in r["klip"]]
        d["tahap"] = "suara"
    p.ubah(isi)
    return True, "rencana lolos"


def cek_audisi(p):
    try:
        a = _json(p, "suara/audisi.json")
    except ValueError as e:
        return False, str(e)
    d = p.baca(); kurang = []
    for t in d["tokoh"]:
        calon = [c for c in a.get(t["id"], []) if c.get("voice_id") and c.get("contoh") and (p.d / c["contoh"]).exists()]
        if not calon: kurang.append(t["nama"])
    if kurang: return False, "calon suara (dengan contoh yang bisa didengar) belum ada untuk: " + ", ".join(kurang)
    p.ubah(lambda x: x.update(audisi=a))
    return True, "calon suara siap"


def cek_suara(p):
    try:
        sj = _json(p, "suara.json")
    except ValueError:
        sj = {}
    d = p.baca(); jam = sj.get("jam")
    if profil(p).get("tanpa_dialog"):                    # UGC Nara: musik per video, tanpa dialog
        vid = sorted({k.get("grup") or k["id"] for k in d["klip"]}); mu = sj.get("musik") or {}
        kurang = [v for v in vid if not mu.get(v) or not (p.d / mu[v]).exists() or (p.d / mu[v]).stat().st_size < 1000]
        if kurang: return False, f"suara.json \"musik\" belum ada untuk video {kurang}"
        ep = sj.get("episode") or mu[vid[0]]
        p.ubah(lambda x: x.update(durasi=round(durasi(p.d / ep), 2), suara={**sj, "episode": ep}, tahap="gambar"))
        return True, "musik lolos"
    if not jam and (p.d / "suara/jam-induk.json").exists():           # resep Drama: jam diambil dari jam-induk
        try: jam = [[j["mulai"], j["selesai"]] for j in json.loads((p.d / "suara/jam-induk.json").read_text())]
        except Exception: jam = None
    if not jam or len(jam) != len(d["dialog"]):
        return False, f"suara.json \"jam\" harus berisi {len(d['dialog'])} pasang [mulai, selesai] (satu per kalimat, urutan sama); yang ada {len(jam or [])}"
    ep = sj.get("episode") or ("suara/audio-episode.wav" if (p.d / "suara/audio-episode.wav").exists() else None)
    if not ep or not (p.d / ep).exists() or (p.d / ep).stat().st_size < 1000: return False, "suara.json \"episode\" (suara untuk didengar pemilik) belum ada"
    for tid in {x["s"] for x in d["dialog"]} - {t["id"] for t in d["tokoh"] if t.get("narator")}:
        f = (sj.get("trek") or {}).get(tid)
        if not f or not (p.d / f).exists(): return False, f"suara.json \"trek\" untuk tokoh {tid} belum ada atau berkasnya tidak ada"
    da = durasi(p.d / ep)

    def isi(x):
        for i, (a, b) in enumerate(jam):
            x["dialog"][i]["t"] = float(a); x["dialog"][i]["e"] = float(b)
        x["durasi"] = round(da, 2); x["suara"] = {**sj, "episode": ep}; x["tahap"] = "gambar"
    p.ubah(isi)
    return True, "suara lolos"


def _ada_gambar(p, f): return bool(f) and (p.d / f).exists() and (p.d / f).stat().st_size > 20000


def cek_gambar(p):
    try:
        g = _json(p, "gambar.json")
    except ValueError as e:
        return False, str(e)
    d = p.baca(); kurang = []
    for t in d["tokoh"]:
        if t.get("narator"): continue
        if not _ada_gambar(p, (g.get("tokoh") or {}).get(t["id"])): kurang.append("wajah " + t["nama"])
    for k in d["klip"]:
        pl = (g.get("plat") or {}).get(k["id"]); pl = pl if isinstance(pl, list) else [pl]
        if not pl or not all(_ada_gambar(p, f) for f in pl): kurang.append("plat " + k["id"])
    if kurang: return False, "gambar belum lengkap: " + ", ".join(kurang)

    def isi(x):
        for t in x["tokoh"]: t["wajah"] = (g.get("tokoh") or {}).get(t["id"])
        for k in x["klip"]:
            pl = g["plat"][k["id"]]; k["plat"] = pl[0] if isinstance(pl, list) else pl; k["plat_semua"] = pl if isinstance(pl, list) else [pl]
        x["gambar_lain"] = g.get("lain") or {}
        x["tahap"] = "prompt"
    p.ubah(isi)
    return True, "gambar lolos"


def gerbang_resep(p):
    """modul alat/kirim.py resep: daftar node wajib, kata terlarang, bagian wajib (beda tiap mesin, jadi diambil dari resepnya)"""
    import importlib.util
    spec = importlib.util.spec_from_file_location("kirim_gerbang", p.d / "alat" / "kirim.py")
    km = importlib.util.module_from_spec(spec); spec.loader.exec_module(km)
    return km


def cek_prompt(p):
    try:
        R = _json(p, "render.json")
    except ValueError as e:
        return False, str(e)
    d = p.baca(); pr = profil(p); m = []
    try:
        km = gerbang_resep(p)
    except Exception as e:
        return False, f"alat/kirim.py resep tidak bisa dibaca: {e}"
    try:
        if [r["klip"] for r in R] != [k["id"] for k in d["klip"]]: m.append(f"render.json harus berisi {[k['id'] for k in d['klip']]} berurutan")
        ids = {t["id"] for t in d["tokoh"]}; akhir = 0.0
        for i, r in enumerate(R):
            k = r["klip"]; pf = p.d / r["prompt"]
            if not pf.exists(): m.append(f"{k}: {r['prompt']} belum ada"); continue
            teks = pf.read_text(encoding="utf-8")
            if hasattr(km, "cek_negatif"):
                try:
                    km.cek_negatif(teks)                          # gerbang kata terlarang milik resep itu sendiri
                except SystemExit as e:
                    m.append(f"{k}: {str(e.code)[:200]}")
            elif hasattr(km, "NEGATIF"):                          # mesin Tela: pola kata terlarang tanpa fungsi pemeriksa
                neg = sorted({x.group(0).lower() for x in km.NEGATIF.finditer(re.sub(r"<d>.*?</d>", " ", teks, flags=re.S))})
                if neg: m.append(f"{k}: prompt memuat kata negatif {neg}; tulis dalam bentuk positif")
            kt = (p.d / "alat/kirim.py").read_text()
            if 'startswith("r34l1sm")' in kt and not pr.get("tanpa_dialog") and not teks.lstrip().startswith("r34l1sm"):
                m.append(f"{k}: baris pertama prompt harus r34l1sm (pemicu LoRA realism, alat render menolaknya)")
            for b in getattr(km, "BAGIAN", ()):
                if b not in teks: m.append(f"{k}: bagian {b} belum ada di prompt (alat render menolaknya)")
            gambar = {int(x) for x in re.findall(r"<Picture (\d+)>", teks)}
            if gambar and max(gambar) > len(r["ref"]): m.append(f"{k}: prompt menyebut Picture {max(gambar)} tapi ref cuma {len(r['ref'])}")
            for j in range(1, len(r["ref"]) + 1):
                if j not in gambar: m.append(f"{k}: ref ke-{j} ({r['ref'][j - 1]}) tidak disebut sebagai <Picture {j}> di prompt")
            n = int(r["frame"])
            if (n - 5) % 17 or not 22 <= n <= pr["frame_maks"]: m.append(f"{k}: {n} frame bukan 17k+5 (paling banyak {pr['frame_maks']})")
            ku = p.d / r["kunci"] if r.get("kunci") else None
            if ku is None:
                if not pr.get("tanpa_dialog"): m.append(f"{k}: \"kunci\" kosong")
            elif not ku.exists(): m.append(f"{k}: {r['kunci']} belum ada")
            elif abs(durasi(ku) - n / 24) > 0.06: m.append(f"{k}: trek kunci {durasi(ku):.2f} dtk, harus {n / 24:.2f} dtk")
            if not 0.2 <= float(r.get("mp", 0.6)) <= pr.get("mp_maks", 1.5): m.append(f"{k}: mp harus 0,2 sampai {pr.get('mp_maks', 1.5)}")
            if not 1 <= len(r["ref"]) <= 9: m.append(f"{k}: ref harus 1 sampai 9 gambar")
            for f in r["ref"]:
                if not (p.d / f).exists(): m.append(f"{k}: acuan {f} tidak ada")
            for t in r.get("penutur") or []:
                if t not in ids: m.append(f"{k}: penutur {t} bukan id tokoh")
            bb = r.get("bibir") or {}
            if bb and not (p.d / bb.get("wav", "")).exists(): m.append(f"{k}: trek ukur bibir {bb.get('wav')} tidak ada")
            if pr["kontinu"]:                                     # Drama: klip menutup satu trek episode tanpa celah
                mulai = float(r["mulai"])
                if i == 0 and mulai > 0.05: m.append(f"{k} harus mulai di detik 0")
                if mulai > akhir + 0.05: m.append(f"{k}: ada celah {mulai - akhir:.2f} dtk sesudah klip sebelumnya")
                akhir = mulai + n / 24
                for j in [j for s in d["klip"][i]["shots"] for j in s["d"]]:
                    x = d["dialog"][j]
                    if x["t"] is not None and (x["t"] < mulai - 0.02 or x["e"] > akhir + 0.02):
                        m.append(f"{k}: kalimat \"{x['x'][:30]}\" ({x['t']:.2f}-{x['e']:.2f}) di luar jendela klip {mulai:.2f}-{akhir:.2f}")
        if pr["kontinu"] and d.get("durasi") and akhir < d["durasi"] - 0.1:
            m.append(f"klip terakhir berakhir di {akhir:.2f} dtk, trek episode {d['durasi']:.2f} dtk (harus menutup sampai akhir)")
    except (KeyError, TypeError, ValueError) as e:
        m.append(f"bentuk render.json salah: {e!r}")
    if m: return False, "; ".join(m[:12])

    def isi(x):
        t0 = 0.0
        for k, r in zip(x["klip"], R):
            mulai = float(r.get("mulai", t0)); t0 = mulai + r["frame"] / 24
            k.update(mulai=mulai, selesai=round(t0, 3), frame=int(r["frame"]), mp=float(r.get("mp", 0.6)),
                     seed=int(r.get("seed", 7841)), ref=r["ref"], penutur=r.get("penutur") or [])
            if k.get("st") != "jadi": k["st"] = "siap"
        x["tahap"] = "siap-sewa"
    p.ubah(isi)
    return True, "prompt lolos cek di laptop"


def cek_rakit(p):
    f = p.d / "final" / "episode.mp4"
    if not f.exists(): return False, "final/episode.mp4 belum ada (salin versi kirim ke nama itu)"
    rc, o = jalan(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(f)], timeout=60)
    jenis = set(o.split())
    if not {"video", "audio"} <= jenis: return False, f"final/episode.mp4 harus punya video dan audio (yang ada: {sorted(jenis)})"
    dur, d = durasi(f), p.baca()
    if dur < 3: return False, f"final/episode.mp4 cuma {dur:.1f} dtk"
    if profil(p)["kontinu"] and d.get("durasi") and abs(dur - d["durasi"]) > 1.5: return False, f"final/episode.mp4 {dur:.1f} dtk, trek episode {d['durasi']:.1f} dtk"
    vid = sorted({k.get("grup") for k in d["klip"] if k.get("grup")})
    if vid:                                              # beberapa video dalam satu proyek (UGC Nara): final/<video>.mp4 tiap video
        kurang = [v for v in vid if not (p.d / "final" / f"{v}.mp4").exists() or durasi(p.d / "final" / f"{v}.mp4") < 3]
        if kurang: return False, f"video {kurang} belum ada di final/<video>.mp4"
    sb = d.get("subtitle_bahasa", "auto")
    if not profil(p).get("tanpa_dialog") and sb != "off":
        sub_ada = [x for ext in ("*.ass", "*.srt") for x in p.d.rglob(ext)
                   if not any(part in ("templat", "contoh") for part in x.relative_to(p.d).parts) and x.stat().st_size > 10]
        if not sub_ada:
            return False, f"berkas subtitle (.ass/.srt) belum dibuat untuk pilihan '{SUBTITLE_OPSI.get(sb, ('auto',))[0]}'; buat subtitle di rakit/ dan tempelkan ke final/episode.mp4"
    p.ubah(lambda x: x.update(final="final/episode.mp4", final_semua=[f"final/{v}.mp4" for v in vid], tahap="ekspor", durasi_final=round(dur, 2)))
    return True, "video jadi"


# ---------------------------------------------------------------- GPU (dijalankan jembatan, bukan agen)

VAST_GALAT_SEMENTARA = (
    "IncompleteRead", "RemoteDisconnected", "BadStatusLine", "HTTPException",
    "ConnectionResetError", "ConnectionAbortedError", "ConnectionRefusedError", "BrokenPipeError",
    "URLError", "TimeoutError", "timed out", "WAKTU HABIS",
    "SSLError", "EOF occurred in violation of protocol", "JSONDecodeError", "BadGzipFile",
    "GAGAL tersambung ke vast.ai",
    "HTTP Error 429", "HTTP Error 500", "HTTP Error 502", "HTTP Error 503", "HTTP Error 504",
    "HTTP Error 520", "HTTP Error 522", "HTTP Error 524",
)


def _galat_vast_sementara(o):
    return any(k in o for k in VAST_GALAT_SEMENTARA)


def _jalan_vast(script, *a, cwd=None, timeout=600):
    target = (pathlib.Path(cwd) / script) if (cwd and not pathlib.Path(script).is_absolute()) else pathlib.Path(script)
    perkuat_vast(target)
    rc, o = 1, ""
    for i in range(4):
        rc, o = jalan([sys.executable, script, *a], cwd=cwd, timeout=timeout)
        if rc == 0 or "DISEWA:" in o or not _galat_vast_sementara(o):
            return rc, o
        if i < 3:
            time.sleep(3 * (i + 1))
    return rc, o


def vast(p, *a, timeout=600):
    return _jalan_vast("alat/vast.py", *a, cwd=p.d, timeout=timeout)


def ssh_pod(p, perintah, timeout=90):
    return jalan(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=20", "pod", perintah], cwd=p.d, timeout=timeout)


def cari_penawaran(p):
    rc, o = vast(p, "cari", *(["--maks", f"{OPK_MAKS:.3f}"] if OPK_MAKS else []), timeout=120)
    if OPK_GPU:                                          # baris pertama dengan GPU pilihan pemilik dijadikan "paling hemat"
        bar = next((x for x in o.splitlines() if re.match(r"\s*\d+\s+" + re.escape(OPK_GPU) + r"\b", x)), None)
        if bar:
            m0 = re.match(r"\s*(\d+)\s+.+?\s+(\d+\.\d{3})\s+.*?\$\s+([0-9.]+)\s+\d+GB", bar)
            if m0: o += f"\nPaling hemat: tawaran {m0.group(1)}, ${m0.group(2)}/jam, perkiraan total ${m0.group(3)}."
    semua = list(re.finditer(r"Paling hemat: tawaran (\d+), \$(\d+(?:\.\d+)?)/jam, perkiraan total \$(\d+(?:\.\d+)?)", o))
    m = semua[-1] if semua else None                     # yang terakhir = pilihan GPU pemilik kalau ada
    if not m: return None, o.strip()[-600:]
    b = next((x for x in o.splitlines() if x.startswith(m.group(1))), "")
    # nama GPU bisa berisi spasi ("RTX 3060", "RTX 5060 Ti"): kolom dibaca dengan pola, bukan split
    bb = re.match(r"\s*\d+\s+(.+?)\s+\d+\.\d{3}\s+(\d+Mb)\b.*?(\d+GB)\s+\d+\s+(.*)$", b)
    bt = re.search(r"^MAKS_JAM\s*=\s*([0-9.]+)", (p.d / "alat/vast.py").read_text(), re.M) if (p.d / "alat/vast.py").exists() else None
    return {"tawaran": m.group(1), "per_jam": float(m.group(2)), "total": float(m.group(3)), "gpu": (bb.group(1).strip() if bb else "") or "GPU",
            "internet": bb.group(2) if bb else "", "ram": bb.group(3) if bb else "", "lokasi": bb.group(4).strip() if bb else "",
            "batas": float(bt.group(1)) if bt else None, "baris": b}, None


def buka_terowongan(p, port):
    """ssh -L ke ComfyUI pod di port lokal yang bebas, lalu BUKTIKAN ujungnya pod kita (penanda unik lewat ssh, dibaca lewat terowongan).
    Tanpa bukti ini, port yang kebetulan dipakai terowongan lain akan mengirim render ke pod orang."""
    lama = GPU.get("tunnel")
    if lama and lama.poll() is None: lama.terminate()
    GPU["tunnel"] = subprocess.Popen(["ssh", "-N", "-o", "ExitOnForwardFailure=yes", "-o", "ServerAliveInterval=30", "-L", f"{port}:localhost:18188", "pod"],
                                     cwd=p.d, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    tanda = "opikpun-" + uuid.uuid4().hex[:12]
    ssh_pod(p, f"mkdir -p /workspace/ComfyUI/output && echo {tanda} > /workspace/ComfyUI/output/{tanda}.txt")
    url = f"http://127.0.0.1:{port}"
    for _ in range(60):
        if GPU["tunnel"].poll() is not None: raise RuntimeError("terowongan SSH ke pod gagal dibuka")
        try:
            isi = urllib.request.urlopen(f"{url}/view?filename={tanda}.txt&type=output", timeout=15).read().decode().strip()
            if isi == tanda:
                p.ubah(lambda x: x["gpu"].update(comfy_url=url))
                return url
            raise RuntimeError("terowongan mengarah ke ComfyUI lain, bukan pod kita")
        except urllib.error.URLError:
            time.sleep(5)
        except Exception as e:
            if "pod kita" in str(e): raise
            time.sleep(5)
    raise RuntimeError("ComfyUI di pod tidak menjawab lewat terowongan sesudah 5 menit")


def tunggu_node(p, url):
    """sesudah pasang-pod me-restart ComfyUI: tunggu sampai SEMUA node wajib resep terbaca (daftar dari alat/kirim.py resep,
    karena tiap mesin beda: pi-H3 butuh piFlow+Molmo, TriPRISM butuh CLIPLoader Qwen + MiniMaxH3ReferenceToVideo)"""
    try: wajib = tuple(gerbang_resep(p).WAJIB_NODE)
    except Exception: wajib = ("VHS_VideoCombine",)
    kurang = wajib
    for _ in range(72):
        try:
            # per node (/object_info/<nama>, beberapa KB), bukan /object_info utuh (3 MB = 4 mnt di pod lambat, terukur 17 Des)
            kurang = [n for n in wajib if n not in json.loads(urllib.request.urlopen(
                url + "/object_info/" + urllib.parse.quote(n), timeout=60).read())]
            if not kurang: return
        except Exception:
            pastikan_terowongan(p)
        time.sleep(10)
    raise RuntimeError("node resep belum terbaca di ComfyUI sesudah 12 menit: " + ", ".join(kurang))


# Pilihan pemilik (opsional, lewat variabel lingkungan saat menyalakan Studio): GPU tertentu dan batas $/jam sendiri.
#   OPK_GPU="RTX 4080"  OPK_MAKS=0.15   (uji 17 Des: pemilik minta Tela di 4080, sampai $0,15/jam)
OPK_GPU = os.environ.get("OPK_GPU", "").strip()
OPK_MAKS = float(os.environ.get("OPK_MAKS") or 0) or None


def daftar_tawaran(p, maks):
    """id tawaran dari `vast.py cari` (sudah urut termurah total), yang harganya <= maks (dan GPU-nya OPK_GPU kalau diisi)"""
    rc, o = vast(p, "cari", *(["--maks", f"{maks:.3f}"] if OPK_MAKS else []), timeout=120)
    hasil = {}
    for x in o.splitlines():
        m = re.match(r"\s*(\d+)\s+(.+?)\s+(\d+\.\d{3})\s+\d+Mb", x)          # nama GPU bisa berisi spasi
        if m and float(m.group(3)) <= maks and (not OPK_GPU or m.group(2).strip().startswith(OPK_GPU)):
            info = {"tawaran": m[1], "model": m[2].strip(), "tarif_tawaran": float(m[3])}
            detail = re.search(r"(\d+)Mb\b.*?(\d+)GB\s+\d+\s+(.*)$", x)
            if detail:
                info.update(internet=detail[1], ram=detail[2], lokasi=detail[3].strip())
            hasil[m[1]] = info
    return hasil


def sewa_nyala(p, maks, port, coba_maks=3):
    bt = re.search(r"^MAKS_JAM\s*=\s*([0-9.]+)", (p.d / "alat/vast.py").read_text(), re.M)
    batas = OPK_MAKS or (float(bt.group(1)) if bt else None)             # batas $/jam resep (Tela 0,13) atau pilihan pemilik
    if batas and maks > batas: maks = batas
    """sewa + tunggu nyala. Pod yang tidak nyala dalam 12 menit (terukur 15 Des: pod 65867317 macet 'created' 20 menit) dihapus,
    lalu tawaran BERIKUTNYA (mesin lain) dicoba, paling banyak coba_maks kali."""
    dicoba = []
    for coba in range(coba_maks):
        calon = []
        for _cari in range(3):
            tawaran = daftar_tawaran(p, maks)
            calon = [x for x in tawaran if x not in dicoba]
            if calon:
                break
            time.sleep(3)
        if not calon: raise RuntimeError(f"Tidak ada GPU lain di bawah ${maks:.2f}/jam sekarang. Belum ada yang disewa.")
        rc, o = vast(p, "sewa", *calon[:3], "--ya", "--maks", f"{maks:.3f}", timeout=300)
        m = re.search(r"DISEWA: id_pod (\d+) \(tawaran (\d+)", o)
        if not m:
            if coba < coba_maks - 1:
                if not _galat_vast_sementara(o):
                    dicoba.extend(calon[:3])
                p.log(f"Percobaan sewa {coba + 1}/{coba_maks} gagal, mencoba lagi: " + o.strip()[-200:], None, "peringatan")
                time.sleep(4)
                continue
            raise RuntimeError("sewa gagal (belum ada yang disewa): " + o.strip()[-400:])
        pid = int(m.group(1)); dicoba.append(m.group(2)); mulai = time.time()
        mesin = tawaran.get(m[2], {"tawaran": m[2]})
        p.ubah(lambda x: x.update(gpu={"st": "siap", "id": pid, "maks": maks, "mulai": mulai, "tahap": "menunggu pod nyala", "port": port, "mesin": mesin}))
        p.log(f"Pod {pid} disewa (tawaran {m.group(2)}, paling mahal ${maks:.3f}/jam). Tagihan mulai jalan.", f"python3 alat/vast.py sewa {m.group(2)} --ya", "uang")
        # penjaga berdiri sendiri: kalau aplikasi mati, pod tetap dihapus sesudah antrean kosong 60 menit (pasang mesin tidak dianggap nganggur)
        jg = subprocess.Popen([sys.executable, "alat/jaga-pod.py", str(pid), "--diam", "60", "--url", f"http://127.0.0.1:{port}"], cwd=p.d,
                              stdout=open(p.d / "jaga-pod.log", "a"), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
        GPU["jaga"] = jg; (p.d / "jaga-pod.pid").write_text(str(jg.pid))
        p.log("Penjaga pod jalan: pod dihapus otomatis kalau menganggur 60 menit.", f"python3 alat/jaga-pod.py {pid} --diam 60")
        rc, o = vast(p, "tunggu", str(pid), timeout=720)
        nyala = next((x for x in o.splitlines() if x.startswith("NYALA")), None)
        if nyala:
            rapikan_izin_ssh()
            return pid, mulai, nyala
        p.log(f"Pod {pid} tidak nyala dalam 12 menit (masalah di penyedia GPU). Dihapus, lalu coba mesin lain.", None, "peringatan")
        hapus_pod(p, pid, mulai)
    raise RuntimeError(f"{coba_maks} pod berturut-turut tidak mau nyala. Semua sudah dihapus. Coba lagi beberapa menit lagi.")


def mulai_pemasang(p):
    # Normalisasi salinan di pod saja. PID tetap sama saat exec mengganti shell.
    skrip = r"""echo $$ > /root/pasang.pid || exit 1
sed -i 's/\r$//' /root/pasang-pod.sh &&
bash -n /root/pasang-pod.sh &&
exec bash /root/pasang-pod.sh"""
    cmd = ("rm -f /root/pasang.pid || exit 1; "
           f"setsid nohup bash -c {shlex.quote(skrip)} > /root/pasang.log 2>&1 < /dev/null &")
    # Baca spesifikasi sambil pemasang berjalan. Kegagalan kueri tidak menggagalkan pemasangan.
    cmd += """
timeout 4 nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits 2>/dev/null | sed 's/^/VRAM=/'
grep -m1 '^model name' /proc/cpuinfo 2>/dev/null | cut -d: -f2 | sed 's/^/CPU=/'
true"""
    rc, spesifikasi = ssh_pod(p, cmd)
    debug.catat("GPU", f"Menjalankan pemasang model | kode SSH={rc}")
    if rc:
        raise RuntimeError("Tidak dapat memastikan pemasang model dimulai di server GPU. Periksa koneksi SSH.")
    vram = re.findall(r"^VRAM=(\d{1,7})\s*$", spesifikasi, re.M)
    cpu = re.search(r"^CPU= *(.{1,120})", spesifikasi, re.M)
    if vram or cpu:
        p.ubah(lambda x: x["gpu"].setdefault("mesin", {}).update(
            vram=[round(int(v) / 1024, 1) for v in vram], cpu=cpu[1].strip() if cpu else ""))


def pantau_pemasang(p):
    cmd = """test -s /root/pasang.pid || sleep 1
if kill -0 "$(cat /root/pasang.pid 2>/dev/null)" 2>/dev/null; then
echo ===AKTIF; else echo ===BERHENTI; fi
tail -n 8 /root/pasang.log 2>/dev/null
echo ===DISK; df --output=used /workspace 2>/dev/null | tail -1"""
    for i in range(3):
        if KERJA["batal"]: raise RuntimeError("dibatalkan pemilik")
        rc, hasil = ssh_pod(p, cmd, timeout=30)
        atas, pemisah, bawah = hasil.partition("===DISK")
        status = re.search(r"^===(AKTIF|BERHENTI)$", atas, re.M)
        if not rc and pemisah and status:
            disk = bawah.strip().splitlines()
            return status[1], atas[status.end():].strip(), disk[0] if disk else ""
        debug.catat("PANTAU GPU", f"Status tidak terbaca | percobaan {i+1}/3 | kode SSH={rc}")
        if i == 0:
            p.log("Status pemasangan di server GPU belum terbaca. Mencoba menyambung lagi.", None, "peringatan")
        if i < 2: time.sleep(5)
    raise RuntimeError("Status pemasangan model di server GPU tidak terbaca setelah 3 percobaan. Periksa koneksi SSH.")


def sewa_dan_render(p: Proyek, maks, lanjut=False):
    if lanjut:
        g = p.baca().get("gpu") or {}
        pid = g["id"]; mulai = g.get("mulai") or time.time(); port = g.get("port") or port_bebas()
        p.log(f"Melanjutkan syuting di pod {pid} yang masih menyala.", None, "gpu")
        p.ubah(lambda x: x["gpu"].update(port=port, tahap="menyambung ke ComfyUI", ket=""))
        peta = siapkan_bahan_kirim(p); unggah = {}
        selesai_normal = False
        try:
            url = buka_terowongan(p, port)
            tunggu_node(p, url)
            rc, ada = ssh_pod(p, f"ls {POD_COMFY}/input")
            kurang = [n for _, n in peta.values() if n not in ada.split()]
            if kurang:
                p.log(f"Bahan di pod belum lengkap ({len(kurang)} kurang), diunggah lagi.", None, "peringatan")
                unggah_paralel(p, {k: v for k, v in peta.items() if v[1] in kurang} or peta)
            p.ubah(lambda x: (x["gpu"].update(st="nyala", tahap="merender"), x.update(tahap="render")))
            render_semua(p, url, peta)
            selesai_normal = True
        except RuntimeError as e:
            if not KERJA["batal"]:
                p.log(f"Syuting terhenti. {str(e)[:400]}", None, "galat")
            raise
        finally:
            if selesai_normal or KERJA["batal"]:
                hapus_pod(p, pid, mulai)
            else:
                p.ubah(lambda x: x["gpu"].update(st="nyala", tahap="galat"))
                p.log(f"Terjadi galat; pod {pid} dibiarkan menyala agar bisa diperbaiki sambil jalan. Matikan manual dari Studio jika sudah selesai.", None, "peringatan")
        return
    rc, o = vast(p, "daftar")
    p.log("Pod di akun sebelum sewa: " + " | ".join(x for x in o.splitlines() if x.strip())[:300], "python3 alat/vast.py daftar")
    port = port_bebas()
    pid, mulai, nyala = sewa_nyala(p, maks, port)
    selesai_normal = False
    try:
        hj = re.search(r"\(\$([0-9.]+)/jam\)", nyala)
        model = re.search(r"^NYALA:\s*(.+?)\s+\(\$", nyala)
        def catat_mesin(x):
            g = x["gpu"]
            info = g.setdefault("mesin", {})
            if model: info["model"] = model[1]
            if hj: info["tarif"] = float(hj[1])
            g.update(per_jam=info.get("tarif", info.get("tarif_tawaran", g.get("maks", maks))), tahap="memasang mesin")
        p.ubah(catat_mesin)
        p.log(nyala[:200], f"python3 alat/vast.py tunggu {pid}")
        rapikan_izin_ssh()
        rc, o = 1, ""
        for _scp in range(3):
            rc, o = jalan(["scp", "-o", "BatchMode=yes", "-o", "ConnectTimeout=20", "alat/pasang-pod.sh", "pod:/root/"], cwd=p.d, timeout=300)
            if rc == 0:
                break
            rapikan_izin_ssh()
            time.sleep(5)
        if rc: raise RuntimeError("menyalin pasang-pod.sh ke pod gagal: " + o.strip()[-300:])
        mulai_pemasang(p)
        p.log("Memasang mesin dan model resep di pod.", "bash /root/pasang-pod.sh")
        # bahan (acuan + suara tiap adegan) diunggah SELAGI mesin dipasang, bukan sesudahnya
        peta = siapkan_bahan_kirim(p); unggah = {}

        def unggah_latar():
            try: unggah_paralel(p, peta); unggah["ok"] = True
            except Exception as e: unggah["galat"] = str(e)
        t_unggah = threading.Thread(target=unggah_latar, daemon=True); t_unggah.start()
        t0 = time.time(); ekor_lama = ""; tanda_lama = ""; t_ubah = time.time(); coba_pasang = {}
        while True:
            if KERJA["batal"]: raise RuntimeError("dibatalkan pemilik")
            # tanda hidup = baris log terakhir ATAU isi disk yang bertambah (unduhan model besar tidak menulis log tiap menit)
            status, o, disk = pantau_pemasang(p)
            ekor = o.splitlines()[-1] if o else ekor_lama
            tanda = ekor + "|" + disk.strip()[:-5]           # 5 digit terakhir (KB) dibuang: perubahan < ±100 MB diabaikan
            if tanda != tanda_lama: tanda_lama = tanda; t_ubah = time.time()
            if debug.aktif:
                ruang = f"{int(disk)/1048576:.2f} GiB" if disk.isdigit() else "tidak terbaca"
                debug.catat("PANTAU GPU", f"Pod {pid} | pemasang {status} | durasi {time.time()-t0:.0f} dtk | "
                            f"disk terpakai {ruang} | tanpa perubahan {time.time()-t_ubah:.0f} dtk")
            if ekor != ekor_lama:
                ekor_lama = ekor; p.ubah(lambda x: x["gpu"].update(ket=ekor[:140]))
                KERJA["sedang"] = "Pasang mesin pod: " + ekor[:110]
                p.log("Pasang mesin pod: " + ekor[:140], None, "gpu")
            gagal = "PASANG-SELESAI-DENGAN-GAGAL" in o
            if not gagal and "PASANG-SELESAI" in o.splitlines(): break
            if gagal or status == "BERHENTI":
                # log lengkap disimpan sebelum pod dihapus (uji Tela 17 Des: sebab gagal hilang bersama pod)
                rc_log, semua = ssh_pod(p, "cat /root/pasang.log", timeout=20)
                if rc_log or not semua.strip(): semua = o
                arsip = p.d / f"pasang-pod-{int(time.time())}.log"
                debug.catat("GALAT", f"Pod {pid} | pemasangan gagal | arsip {arsip.name}\n{semua[-2500:]}")
                try:
                    arsip.write_text(semua, encoding="utf-8")
                except OSError as e:
                    debug.catat("PERINGATAN", "Arsip log pemasangan gagal disimpan", e)
                sintaks = re.search(r"pasang-pod\.sh: line (\d+): .*syntax error", semua)
                if sintaks:
                    raise RuntimeError(f"Pemasangan model di server GPU gagal. Ada kesalahan sintaks di pasang-pod.sh baris {sintaks[1]}. Perbaiki skrip sebelum menyewa lagi.")
                baris = [x for x in semua.splitlines() if x.startswith("GAGAL")]
                jaringan = "Could not resolve host" in semua or "Temporary failure in name resolution" in semua
                if (jaringan or any("aria2c" in x for x in baris)) and not coba_pasang.get("ulang"):
                    # pod baru: apt sering masih dikunci proses bawaan vast, dan DNS kadang belum siap (uji Tela 17 Des: github.com
                    # "Could not resolve host" di menit ke-4). Tunggu, lalu jalankan pemasang sekali lagi (bagian yang sudah ada dilewati).
                    coba_pasang["ulang"] = True
                    p.log("Pasang mesin: " + ("jaringan pod belum bisa membuka github.com" if jaringan else "apt di pod masih terkunci") +
                          ". Tunggu 90 detik lalu ulang sekali.", None, "peringatan")
                    time.sleep(90)
                    mulai_pemasang(p)
                    t_ubah = time.time(); time.sleep(20); continue
                detail = " | ".join(baris[:4]) or o[-300:] or "Pemasang tidak mengirim tanda selesai."
                raise RuntimeError("Pemasangan model di server GPU berhenti sebelum selesai. " + detail[:400])
            if time.time() - t0 > MAKS_PASANG: raise RuntimeError("pasang mesin lebih dari 60 menit")
            if time.time() - t_ubah > 20 * 60: raise RuntimeError("pasang mesin tidak bergerak 20 menit: log dan isi disk pod tidak berubah")
            time.sleep(20)
        _, o = ssh_pod(p, "grep -E 'node resep|PERINGATAN' /root/pasang.log | tail -4")
        menit_pasang = round((time.time() - t0) / 60, 1)
        p.log(f"Mesin terpasang dalam {menit_pasang} menit. " + " | ".join(o.strip().splitlines())[:300])
        p.ubah(lambda x: (x["biaya"].update(pasang_menit=menit_pasang), x["gpu"].update(tahap="menyambung ke ComfyUI", ket="")))
        url = buka_terowongan(p, port)
        tunggu_node(p, url)
        t_unggah.join(timeout=900)
        rc, ada = ssh_pod(p, f"ls {POD_COMFY}/input")
        kurang = [n for _, n in peta.values() if n not in ada.split()]
        if unggah.get("galat") or kurang:               # pemasang bisa saja menyentuh folder input: unggah lagi yang belum ada
            p.log(f"Bahan di pod belum lengkap ({len(kurang)} kurang), diunggah lagi.", None, "peringatan")
            unggah_paralel(p, {k: v for k, v in peta.items() if v[1] in kurang} or peta)
        p.ubah(lambda x: (x["gpu"].update(st="nyala", tahap="merender"), x.update(tahap="render")))
        render_semua(p, url, peta)
        selesai_normal = True
    except RuntimeError as e:
        if not KERJA["batal"]:
            p.log(f"Syuting terhenti. {str(e)[:400]}", None, "galat")
        raise
    finally:
        if selesai_normal or KERJA["batal"]:
            hapus_pod(p, pid, mulai)
        else:
            p.ubah(lambda x: x["gpu"].update(st="nyala", tahap="galat"))
            p.log(f"Terjadi galat; pod {pid} dibiarkan menyala agar bisa diperbaiki sambil jalan. Matikan manual dari Studio jika sudah selesai.", None, "peringatan")


# ---- jalur kirim/unduh (14 Des): terukur 10 Des, tiap adegan ±540 dtk padahal kerja GPU-nya 109-161 dtk; sisanya unggah
# acuan PNG dan unduh video lewat SATU terowongan SSH (satu sambungan TCP ke pod yang jauh = lambat). Sekarang:
#   1. acuan diunggah sebagai JPEG berkualitas tinggi, paralel lewat scp, SELAGI pod memasang mesin (waktu yang tadinya menganggur);
#   2. graf tetap dibuat oleh alat/kirim.py resep (mode --kering), hanya fungsi unggahnya diganti nama berkas yang sudah di pod;
#   3. semua adegan masuk antrean ComfyUI sekaligus, jadi GPU tidak menunggu unduhan;
#   4. video diunduh lewat beberapa sambungan SSH paralel (potongan byte), dicek md5 dan jumlah frame.
POD_COMFY = "/workspace/ComfyUI"
PARALEL = 6
KIRIM_LOCK = threading.Lock()


def pastikan_terowongan(p):
    """Buka ulang terowongan SSH ke pod jika proses ssh -L terputus."""
    tn = GPU.get("tunnel")
    if tn is None or tn.poll() is not None:
        port = p.baca().get("gpu", {}).get("port")
        if port:
            p.log("Terowongan ke pod putus, dibuka lagi.", None, "peringatan")
            return buka_terowongan(p, port)
    return None


def api_pod(url, jalur, data=None, timeout=60, ulang=5, p=None):
    err = None
    for i in range(ulang):
        try:
            req = urllib.request.Request(url + jalur, data=None if data is None else json.dumps(data).encode(),
                                         headers={} if data is None else {"Content-Type": "application/json"})
            return json.loads(urllib.request.urlopen(req, timeout=timeout).read() or b"{}")
        except urllib.error.HTTPError as e:
            if e.code == 400: raise RuntimeError("ComfyUI menolak graf: " + e.read().decode()[:600])
            err = e
        except Exception as e:
            err = e
            if p is not None:
                try: pastikan_terowongan(p)
                except Exception: pass
        time.sleep(4 * (i + 1))
    raise RuntimeError(f"ComfyUI tidak menjawab {jalur}: {err}")


def siapkan_bahan_kirim(p):
    """peta: jalur lokal (resolve) -> (berkas yang diunggah, nama di folder input pod)"""
    R = json.loads((p.d / "render.json").read_text()); kel = p.d / "kirim-bahan"; kel.mkdir(exist_ok=True)
    peta, tanda = {}, uuid.uuid4().hex[:6]
    for r in R:
        for f in r["ref"]:
            src = (p.d / f).resolve()
            if str(src) in peta: continue
            jpg = kel / (f.replace("/", "-").rsplit(".", 1)[0] + ".jpg")
            if not jpg.exists() or jpg.stat().st_mtime < src.stat().st_mtime:
                kecil = ["-vf", "scale='if(gt(iw*ih,817152),trunc(iw*sqrt(817152/(iw*ih))/2)*2,iw)':-2"] \
                    if "def kecilkan" in (p.d / "alat/kirim.py").read_text() else []      # mesin Tela: acuan <= 672x1216 (VRAM GPU murah)
                rc, o = jalan(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(src), *kecil, "-frames:v", "1", "-q:v", "2", str(jpg)], timeout=120)
                if rc or not jpg.exists(): jpg = src                                # gagal ubah = kirim PNG aslinya
            peta[str(src)] = (jpg, f"opk-{tanda}-{jpg.name}")
        if r.get("kunci"): src = (p.d / r["kunci"]).resolve(); peta[str(src)] = (src, f"opk-{tanda}-{src.name}")
    return peta


def unggah_paralel(p, peta):
    ssh_pod(p, f"mkdir -p {POD_COMFY}/input")
    semua = list(peta.values()); hasil = {}; t0 = time.time()

    def satu(f, nama):
        for _ in range(3):
            rc, o = jalan(["scp", "-q", "-o", "BatchMode=yes", str(f), f"pod:{POD_COMFY}/input/{nama}"], cwd=p.d, timeout=600)
            if rc == 0: hasil[nama] = True; return
            time.sleep(5)
        hasil[nama] = o.strip()[-200:]
    th = []
    for f, nama in semua:
        while sum(t.is_alive() for t in th) >= PARALEL: time.sleep(0.2)
        t = threading.Thread(target=satu, args=(f, nama)); t.start(); th.append(t)
    for t in th: t.join()
    gagal = {k: v for k, v in hasil.items() if v is not True}
    if gagal: raise RuntimeError("unggah bahan ke pod gagal: " + json.dumps(gagal)[:400])
    mb = sum(f.stat().st_size for f, _ in semua) / 1e6; dtk = max(0.1, time.time() - t0)
    p.log(f"{len(semua)} bahan ({mb:.1f} MB) terunggah ke pod dalam {dtk:.0f} dtk ({mb / dtk:.2f} MB/dtk, {PARALEL} sambungan).", None, "gpu")


INFO_POD = {}


def graf_klip(p, r, seed, url, peta, prefix):
    """graf dibuat persis oleh alat/kirim.py resep (semua gerbangnya ikut jalan), lewat --kering"""
    import importlib.util
    with KIRIM_LOCK:
        spec = importlib.util.spec_from_file_location("kirim_resep", p.d / "alat" / "kirim.py")
        km = importlib.util.module_from_spec(spec); spec.loader.exec_module(km)
        km.unggah = lambda _u, jalur: peta[str(pathlib.Path(jalur).resolve())][1]
        if hasattr(km, "api"):                           # /object_info (bermegabita) cukup diambil sekali per sewa: uji Tela 17 Des,
            asli = km.api                                # tiap klip butuh 4-5 mnt untuk masuk antrean di pod berinternet lambat
            def api_simpan(url, jalur, *a, **kw):
                if jalur != "/object_info": return asli(url, jalur, *a, **kw)
                if (url, jalur) not in INFO_POD:
                    # 3,1 MB lewat terowongan = 243 dtk di pod lambat (terukur 17 Des); gzip di pod lewat ssh jadi beberapa detik
                    for _coba in range(3):
                        rc, o = ssh_pod(p, "curl -s http://127.0.0.1:18188/object_info | gzip -c | base64 -w0", timeout=180)
                        if rc == 0 and o.strip():
                            try:
                                import base64, gzip
                                INFO_POD[(url, jalur)] = json.loads(gzip.decompress(base64.b64decode(o.strip().splitlines()[-1])))
                                break
                            except Exception:
                                pass
                        time.sleep(3)
                    if (url, jalur) not in INFO_POD:
                        pastikan_terowongan(p)
                        INFO_POD[(url, jalur)] = asli(url, jalur, *a, **kw)
                return INFO_POD[(url, jalur)]
            km.api = api_simpan
        keluar = p.d / "kirim-bahan" / f"graf-{r['klip']}-{seed}.json"
        argv = ["kirim.py", "--prompt", str(p.d / r["prompt"])] + (["--kunci", str(p.d / r["kunci"])] if r.get("kunci") else []) + [
                "--keluar", str(p.d / "mentah" / f"{r['klip']}.mp4"),
                "--mp", str(r.get("mp", 0.6)), "--seed", str(seed), "--url", url, "--prefix", prefix, "--kering", str(keluar)]
        km_teks = (p.d / "alat" / "kirim.py").read_text()
        if "--realism" in km_teks: argv += ["--realism", str(r.get("realism", 0.5))]
        if "--frame" in km_teks and not r.get("kunci"): argv += ["--frame", str(int(r["frame"]))]   # tanpa kunci: panjang dari --frame
        for f in r["ref"]: argv += ["--ref", str(p.d / f)]
        lama = sys.argv; sys.argv = argv
        try:
            km.main()
            raise RuntimeError("alat kirim.py tidak menulis graf")
        except SystemExit as e:
            if not str(e.code or "").startswith("KERING"): raise RuntimeError(f"{r['klip']}: {e.code}")
        finally:
            sys.argv = lama
    g = json.loads(keluar.read_text())
    nama = lambda f: peta[str((p.d / f).resolve())][1]
    for nid, n in g.items():                             # mesin Tela: --kering menulis "?" alih-alih memanggil unggah()
        for kunci_in, v in n.get("inputs", {}).items():
            m = re.search(r"ref_image_(\d+)$", kunci_in)
            if m and isinstance(v, list) and g.get(v[0], {}).get("class_type") == "LoadImage" and g[v[0]]["inputs"].get("image") == "?":
                g[v[0]]["inputs"]["image"] = nama(r["ref"][int(m.group(1))])
        if n.get("class_type") == "LoadAudio" and n["inputs"].get("audio") == "?" and r.get("kunci"):
            n["inputs"]["audio"] = nama(r["kunci"])
    sisa = [nid for nid, n in g.items() if "?" in (n.get("inputs", {}).get("image"), n.get("inputs", {}).get("audio"))]
    if sisa: raise RuntimeError(f"{r['klip']}: graf masih punya berkas kosong di node {sisa}")
    return g


def berkas_keluaran(h):
    """video hasil job: node "46" (resep TriPRISM/PRISM) atau node mana pun yang menyimpan .mp4 (mesin Tela: SaveVideo "8")"""
    out = h.get("outputs", {})
    for nid in ["46"] + [x for x in out if x != "46"]:
        for kk in ("gifs", "videos", "images"):
            for f in out.get(nid, {}).get(kk, []) or []:
                if isinstance(f, dict) and str(f.get("filename", "")).endswith((".mp4", ".webm", ".mov")): return f
    return None


def unduh_paralel(p, jalur_pod, lokal: pathlib.Path, host="pod", label=None):
    q = shlex.quote(jalur_pod)
    # hanya stdout yang dibaca, dengan penanda: sambutan SSH vast ("Welcome to vast.ai ... Have fun!") datang lewat stderr
    # dan dulu ikut terbaca sebagai ukuran berkas (terukur 14 Des, sewa 65821715 gagal di unduhan pertama)
    m = None; r = None
    for _c in range(3):
        r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=20", host, f"echo OPK-UKURAN $(stat -c %s {q}) $(md5sum {q} | cut -d' ' -f1)"],
                           capture_output=True, text=True, cwd=p.d, timeout=120, stdin=subprocess.DEVNULL)
        m = re.search(r"OPK-UKURAN (\d+) ([0-9a-f]{32})", r.stdout or "")
        if m: break
        time.sleep(3)
    if not m: raise RuntimeError("berkas hasil tidak terbaca di pod: " + ((r.stdout or "") + (r.stderr or "")).strip()[-200:])
    ukuran = int(m.group(1)); md5_pod = m.group(2)
    n = max(1, min(PARALEL, ukuran // (2 * 1024 * 1024) + 1)); bagian = -(-ukuran // n)
    potong = [(i, i * bagian, min(bagian, ukuran - i * bagian)) for i in range(n) if i * bagian < ukuran]
    sementara = lokal.with_name(lokal.name + ".unduh"); sementara.mkdir(exist_ok=True); t0 = time.monotonic(); ok = {}
    meta_f = sementara / ".meta.json"
    meta_sama = False
    if meta_f.exists():
        try:
            lama = json.loads(meta_f.read_text())
            meta_sama = lama.get("md5") == md5_pod and lama.get("ukuran") == ukuran and lama.get("n") == len(potong)
        except Exception:
            pass
    if not meta_sama:
        for old in sementara.iterdir():
            if old.is_file(): old.unlink(missing_ok=True)
        meta_f.write_text(json.dumps({"md5": md5_pod, "ukuran": ukuran, "n": len(potong)}))
    kunci = label or lokal.name

    def set_status(**kw):
        with _UNDUH_LOCK:
            KERJA["unduh"][kunci] = {"label": kunci, "file": lokal.name, "ukuran": ukuran, "samb_total": len(potong), **kw}

    def satu(i, a, panjang):
        f = sementara / f"{i:02d}"
        for coba in range(6):
            if KERJA["batal"]: break
            sudah = f.stat().st_size if f.exists() else 0
            if sudah > panjang:
                f.unlink(missing_ok=True); sudah = 0
            if sudah == panjang:
                ok[i] = True; return
            sisa = panjang - sudah
            with open(f, "ab" if sudah > 0 else "wb") as h:
                rc = subprocess.run(
                    ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=20",
                     "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3",
                     host, f"tail -c +{a + sudah + 1} {q} | head -c {sisa}"],
                    stdout=h, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, cwd=p.d, timeout=900,
                ).returncode
            if rc == 0 and f.exists() and f.stat().st_size == panjang:
                ok[i] = True; return
            time.sleep(min(15, 3 * (coba + 1)))
        ok[i] = False

    set_status(status="mengunduh", terunduh=0, persen=0, mbps=0.0, mb_dtk=0.0, samb_aktif=len(potong), sisa_dtk=None)
    try:
        th = [threading.Thread(target=satu, args=x) for x in potong]
        for t in th: t.start()
        while any(t.is_alive() for t in th):
            time.sleep(0.5)
            terunduh = 0
            for i, _, panjang in potong:
                if ok.get(i):
                    terunduh += panjang
                else:
                    try:
                        terunduh += min(panjang, (sementara / f"{i:02d}").stat().st_size)
                    except OSError:
                        pass
            dtk_jln = max(time.monotonic() - t0, 0.001)
            laju_b = terunduh / dtk_jln
            sisa_dtk = round((ukuran - terunduh) / laju_b) if terunduh > 0 and dtk_jln >= 1.0 and laju_b > 0 else None
            set_status(
                status="mengunduh",
                terunduh=terunduh,
                persen=min(99, round(100 * terunduh / max(1, ukuran))),
                mbps=round(laju_b * 8 / 1e6, 2),
                mb_dtk=round(laju_b / 1e6, 2),
                samb_aktif=sum(1 for t in th if t.is_alive()),
                sisa_dtk=sisa_dtk,
            )
        for t in th: t.join()
        detik = max(time.monotonic() - t0, 0.001)
        if not all(ok.get(i) for i, _, _ in potong): raise RuntimeError("unduhan potongan gagal")
        set_status(status="memeriksa", terunduh=ukuran, persen=100, mbps=round(ukuran * 8 / 1e6 / detik, 2),
                   mb_dtk=round(ukuran / 1e6 / detik, 2), samb_aktif=0, sisa_dtk=0)
        import hashlib
        hs = hashlib.md5()
        with open(lokal.with_name(lokal.name + ".baru"), "wb") as h:
            for i, _, _ in potong:
                b = (sementara / f"{i:02d}").read_bytes(); hs.update(b); h.write(b)
        if hs.hexdigest() != md5_pod: raise RuntimeError("unduhan rusak (md5 tidak sama dengan berkas di pod)")
        lokal.with_name(lokal.name + ".baru").replace(lokal)
        for i, _, _ in potong: (sementara / f"{i:02d}").unlink(missing_ok=True)
        meta_f.unlink(missing_ok=True)
        sementara.rmdir()
    finally:
        with _UNDUH_LOCK:
            KERJA["unduh"].pop(kunci, None)
    return ukuran / 1e6, detik, len(potong)


def catat_koneksi(p, mb, detik):
    def tambah(d):
        u = d.setdefault("koneksi", {"id": uuid.uuid4().hex, "mb": 0, "detik": 0})
        u["mb"] += mb
        u["detik"] += detik
        laju = u["mb"] * 8 / u["detik"]
        nilai = 1 + sum(laju >= batas for batas in (2, 5, 10, 25))
        u.update(mbps=round(laju, 2), nilai=nilai,
                 rating=["Sangat lambat", "Lambat", "Cukup", "Cepat", "Sangat cepat"][nilai - 1])
    p.ubah(tambah)


def pilihan_drive(d):
    u = d.get("koneksi")
    if not u or (u.get("nilai", 5) > 2 and not u.get("drive")): return None
    if d["tahap"] == "rakit": return "klip"
    if d["tahap"] in ("ekspor", "selesai") and d.get("final"): return "final"


def cek_drive():
    alat = shutil.which("rclone")
    if not alat:
        raise RuntimeError("Pasang rclone, jalankan rclone config untuk Google Drive bernama gdrive, lalu buka ulang Studio.")
    rc, daftar = jalan([alat, "listremotes", "--long"], timeout=20)
    if rc or not re.search(r"(?m)^\s*gdrive:?[ \t]+drive(?:\s|$)", daftar):
        raise RuntimeError("Jalankan rclone config dan buat koneksi Google Drive bernama gdrive.")
    return alat


def unggah_drive(p, jenis):
    d = p.baca()
    alat = cek_drive()
    sumber = [d["final"]] if jenis == "final" else [k.get("video60") or k["video"] for k in d["klip"]]
    folder = f"OpikPun/{slug(p.d.name)}-{d['koneksi']['id'][:10]}/{jenis}"
    for i, nama in enumerate(sumber, 1):
        f = (p.d / nama).resolve()
        if not f.is_relative_to(p.d.resolve()) or f.suffix.lower() != ".mp4" or not f.is_file():
            raise RuntimeError("Video proyek tidak ditemukan. Periksa hasil render.")
        KERJA["sedang"] = f"Mengunggah video {i} dari {len(sumber)}"
        rc, _ = jalan([alat, "copyto", str(f), f"gdrive:{folder}/{f.name}", "--checksum"], timeout=7200)
        if rc: raise RuntimeError("Unggahan belum selesai. Periksa koneksi, login gdrive dan ruang Google Drive.")
    return f"Tersimpan di Google Drive · {folder}"


def proses_drive(p, jenis, otomatis=False):
    try:
        try:
            pesan = unggah_drive(p, jenis)
            status = "selesai"
        except Exception as e:
            pesan = str(e) if isinstance(e, RuntimeError) else "Gagal mengunggah video. Periksa rclone dan koneksi."
            status = "gagal"
        p.ubah(lambda d: d["koneksi"].update({jenis: {"status": status, "pesan": pesan}}))
        p.log(pesan)
    finally:
        if not otomatis: KERJA.update(jalan=None, sedang=None)


def salin_otomatis(p, jenis):
    u = p.baca().get("koneksi", {})
    if u.get("drive") and jenis not in u and not KERJA["batal"]:
        KERJA.update(jalan="drive", sedang="Memeriksa Google Drive")
        proses_drive(p, jenis, otomatis=True)


def tunggu_job(p, url, pid, batas):
    """menunggu satu job ComfyUI selesai; terowongan yang putus dibuka lagi"""
    while True:
        if KERJA["batal"]: raise RuntimeError("dibatalkan pemilik")
        if time.time() > batas: raise RuntimeError(f"job {pid} tidak selesai dalam batas waktunya (macet)")
        try:
            h = api_pod(url, f"/history/{pid}", timeout=30, ulang=2).get(pid)
        except RuntimeError:
            tn = GPU.get("tunnel")
            if tn is None or tn.poll() is not None:
                p.log("Terowongan ke pod putus, dibuka lagi.", None, "peringatan"); buka_terowongan(p, p.baca()["gpu"]["port"])
            time.sleep(5); continue
        if h:
            st = h.get("status", {})
            if st.get("status_str") == "error": raise RuntimeError("render galat di pod: " + json.dumps(st.get("messages", []))[-600:])
            if st.get("completed"): return h
        time.sleep(5)


def ukur_bibir(p, d, r, video):
    """korelasi bukaan mulut dengan suara. Satu penutur: trek dia. Dua penutur (multishot): trek dialog gabungan."""
    if not r.get("penutur") or not PY_BIBIR.exists(): return None
    if not (p.d / "alat/cek-bibir.py").exists():
        p.log(f"{r['klip']}: resep ini tidak membawa alat ukur bibir (alat/cek-bibir.py), bibir tidak diukur dan tidak di-retake.", None, "peringatan")
        return None
    bb = r.get("bibir") or {}
    if bb.get("wav"):
        wav = bb["wav"]; r = {**r, "mulai": float(bb.get("mulai", 0))}
    else:
        trek = (d.get("suara") or {}).get("trek") or {}
        wav = trek.get(r["penutur"][0]) if len(r["penutur"]) == 1 else "suara/dialog-induk.wav"
        if not wav or not (p.d / wav).exists(): wav = "suara/dialog-induk.wav"
    if not (p.d / wav).exists(): return None
    # cek-bibir.py resep menghitung NaN untuk SEMUA frame kalau jendela klip melewati ujung trek suara (klip terakhir biasanya
    # begitu): terukur 14 Des, K3 "bibir 0,00/0,17" padahal mulutnya bergerak. Trek diberi hening di ujung supaya cukup panjang.
    pad = p.d / "cek" / f"{r['klip']}-trek-ukur.wav"
    jalan(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", wav, "-af", f"apad=whole_dur={float(r['mulai']) + r['frame'] / 24 + 2:.3f}", str(pad)], cwd=p.d, timeout=120)
    if pad.exists(): wav = str(pad.relative_to(p.d))
    rc, o = jalan([str(PY_BIBIR.as_posix()), "alat/cek-bibir.py", str(video), wav, str(r["mulai"]), f"cek/{r['klip']}-bibir.png"], cwd=p.d, timeout=900)
    (p.d / "cek" / f"{r['klip']}-bibir.json").write_text(o)
    m = re.search(r'"korelasi_terbaik": (-?[0-9.]+)', o)
    return float(m.group(1)) if m else None


def cuplikan(p, k, video, n):
    """satu gambar kecil per shot untuk kartu storyboard"""
    hasil = []; dur = durasi(video)
    for i in range(max(1, n)):
        f = p.d / "cek" / f"{k}-s{i + 1}.jpg"
        jalan(["ffmpeg", "-v", "error", "-y", "-ss", f"{dur * (i + 0.5) / max(1, n):.2f}", "-i", str(video), "-frames:v", "1", "-vf", "scale=240:-2", str(f)], timeout=60)
        if f.exists(): hasil.append(f"cek/{f.name}")
    return hasil


def render_semua(p, url, peta):
    R = json.loads((p.d / "render.json").read_text()); d = p.baca(); antre = []

    def kirim_ke_pod(j):
        r = j["r"]; prefix = f"opikpun/{r['klip']}-s{j['seed']}-{uuid.uuid4().hex[:4]}"
        pastikan_terowongan(p)
        g = graf_klip(p, r, j["seed"], url, peta, prefix)
        pastikan_terowongan(p)
        j["pid"] = api_pod(url, "/prompt", {"prompt": g, "client_id": "opikpun-" + uuid.uuid4().hex[:8]}, p=p).get("prompt_id")
        if not j["pid"]: raise RuntimeError(f"{r['klip']}: ComfyUI tidak memberi prompt_id")
        p.log(f"Render {r['klip']} (seed {j['seed']}) masuk antrean", f"POST /prompt {j['pid']}", "gpu")

    for r in R:
        kk = next(x for x in d["klip"] if x["id"] == r["klip"])
        if kk.get("st") == "jadi" and kk.get("video") and (p.d / kk["video"]).exists(): continue      # sudah jadi di sewa sebelumnya
        antre.append({"r": r, "seed": int(r.get("seed", 7841)), "coba": 0})
    for j in antre: kirim_ke_pod(j)                      # semua langsung ke antrean: GPU tidak pernah menunggu unduhan
    pakai_pasca = PRF.PROFIL[d.get("resep", "drama")]["pasca"]
    pasca_jalan, siap_pasca = {}, []                     # klip -> Future
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=2) if pakai_pasca else None
    i, t_akhir = 0, time.time()
    while i < len(antre):
        j = antre[i]; r = j["r"]; k = r["klip"]; kk = next(x for x in d["klip"] if x["id"] == k)
        p.ubah(lambda x: [y.update(st="jalan", seed=j["seed"]) for y in x["klip"] if y["id"] == k])
        KERJA["sedang"] = f"Merender klip {k} ({i + 1}/{len(antre)})"
        p.log(f"Menunggu render {k} ({i + 1}/{len(antre)}) di pod GPU", None, "gpu")
        h = tunggu_job(p, url, j["pid"], t_akhir + MAKS_RENDER + int(r["frame"]) * 8)
        f = berkas_keluaran(h)
        if not f: raise RuntimeError(f"{k}: job selesai tanpa berkas video")
        ms = {m[0]: m[1].get("timestamp", 0) for m in h.get("status", {}).get("messages", [])}
        awal, akhir = ms.get("execution_start"), ms.get("execution_success")
        dtk_gpu = round((akhir - awal) / 1000, 1) if awal and akhir and akhir >= awal else None
        keluar = p.d / "mentah" / f"{k}.mp4"
        if keluar.exists():                              # versi lama disimpan dengan nama seed-nya, tidak ditimpa
            seed_lama = (json.loads(keluar.with_suffix(".json").read_text()).get("seed") if keluar.with_suffix(".json").exists() else "lama")
            keluar.replace(keluar.with_name(f"{k}-seed{seed_lama}.mp4"))
            if keluar.with_suffix(".json").exists(): keluar.with_suffix(".json").replace(keluar.with_name(f"{k}-seed{seed_lama}.json"))
        jalur_pod = f"{POD_COMFY}/output/{f.get('subfolder', '')}/{f['filename']}".replace("//", "/")
        KERJA["sedang"] = f"Mengunduh hasil {k} ({i + 1}/{len(antre)})"
        p.log(f"Mengunduh hasil {k} dari pod GPU", None, "gpu")
        mb, dtk_unduh, n_samb = unduh_paralel(p, jalur_pod, keluar, label=f"{k} ({i + 1}/{len(antre)})")
        catat_koneksi(p, mb, dtk_unduh)
        dtk_unduh = round(dtk_unduh, 1)
        rc, paket = jalan(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries", "stream=nb_read_packets",
                           "-of", "csv=p=0", str(keluar)], timeout=120)
        if paket.strip() != str(r["frame"]): raise RuntimeError(f"{k}: video {paket.strip()} frame, harus {r['frame']}")
        keluar.with_suffix(".json").write_text(json.dumps({"prompt_id": j["pid"], "seed": j["seed"], "frame_n": r["frame"], "ref": r["ref"], "kunci": r["kunci"],
            "prompt": r["prompt"], "di_pod": jalur_pod.replace(POD_COMFY + "/", ""), "detik_gpu": dtk_gpu, "unduh_mb": round(mb, 1), "unduh_dtk": dtk_unduh}, indent=1))
        dtk = round(time.time() - t_akhir, 1); t_akhir = time.time()
        KERJA["sedang"] = f"Mengukur sinkronisasi bibir {k}"
        bibir = ukur_bibir(p, d, r, keluar)
        berdialog = bool(r.get("penutur"))
        bisa_ukur = berdialog and PY_BIBIR.exists() and (p.d / "alat/cek-bibir.py").exists()
        # klip berdialog yang GAGAL diukur (NaN, wajah tak terbaca) TIDAK dianggap lolos: uji Mac 16 Des, Dracin g03 retake
        # tercatat "tanpa dialog" lalu menggantikan take 0,21 tanpa pernah diukur
        lolos = (bibir >= BIBIR_MIN) if bibir is not None else not bisa_ukur
        ket_b = f", bibir {bibir:.2f}" if bibir is not None else (", bibir tidak terukur" if bisa_ukur else ", tanpa dialog" if not berdialog else ", bibir tidak diukur (alat ukur tidak ada)")
        lama = j.get("lama")                             # retake: bandingkan dengan take sebelumnya, simpan yang lebih baik
        if lama and lama.get("bibir") is not None and (bibir is None or bibir < lama["bibir"]):
            f_lama = keluar.with_name(f"{k}-seed{lama['seed']}.mp4")
            if f_lama.exists():
                keluar.replace(keluar.with_name(f"{k}-seed{j['seed']}.mp4"))
                if keluar.with_suffix(".json").exists(): keluar.with_suffix(".json").replace(keluar.with_name(f"{k}-seed{j['seed']}.json"))
                f_lama.replace(keluar)
                if f_lama.with_suffix(".json").exists(): f_lama.with_suffix(".json").replace(keluar.with_suffix(".json"))
                p.log(f"{k}: retake (seed {j['seed']}{ket_b}) lebih buruk dari take pertama (bibir {lama['bibir']:.2f}); take pertama yang dipakai, retake disimpan sebagai {k}-seed{j['seed']}.mp4", None, "gpu")
                bibir, ket_b = lama["bibir"], f", bibir {lama['bibir']:.2f} (take pertama)"
                lolos = bibir >= BIBIR_MIN
        gbr = cuplikan(p, k, keluar, len(kk["shots"]))
        p.log(f"{k} jadi dalam {dtk} dtk ({dtk_gpu} dtk GPU; unduh {mb:.1f} MB dalam {dtk_unduh} dtk, {mb / max(dtk_unduh, 0.1):.2f} MB/dtk, {n_samb} sambungan)"
              + ket_b + ("" if lolos else f" (di bawah {BIBIR_MIN})"), None, "gpu")
        ulang = not lolos and j["coba"] == 0
        p.ubah(lambda x: [y.update(st="gagal" if ulang else "jadi", bibir=bibir, dtk=dtk, dtk_gpu=dtk_gpu, video=f"mentah/{k}.mp4", cuplikan=gbr, retake=j["coba"])
                          for y in x["klip"] if y["id"] == k])
        if ulang:                                        # satu retake otomatis selagi GPU nyala, di ujung antrean
            jb = {"r": r, "seed": j["seed"] + 17, "coba": 1, "lama": {"seed": j["seed"], "bibir": bibir}}; kirim_ke_pod(jb); antre.append(jb)
            p.log(f"{k}: retake otomatis dengan seed {jb['seed']} selagi GPU nyala", None, "gpu")
        elif pakai_pasca:
            siap_pasca.append(r)
        i += 1
    if pakai_pasca:
        # dimulai SESUDAH antrean render habis: pasca.py memberi tiap job 1800 dtk sejak dikirim, dan job RIFE yang dikirim saat
        # render lain masih antre bisa menunggu lebih lama dari itu (banyak klip). Dua klip berjalan bersamaan.
        for r in siap_pasca: pasca_jalan[r["klip"]] = pool.submit(pasca_klip, p, r, url)
        KERJA["sedang"] = f"Menghaluskan 60 fps ({len(siap_pasca)} klip)"
        p.log(f"Memulai penghalusan 60 fps untuk {len(siap_pasca)} klip", None, "gpu")
        p.ubah(lambda x: x["gpu"].update(tahap="menghaluskan 60 fps", ket=", ".join(k for k, f in pasca_jalan.items() if not f.done())))
        try:
            for k, f in pasca_jalan.items(): f.result()   # galat pertama dilempar; pod tetap dihapus di finally pemanggil
        finally:
            pool.shutdown(wait=False, cancel_futures=True)


def pasca_klip(p, r, url):
    """60 fps (RIFE) satu klip di pod. Satu job per klip (--rife-potong >= frame): pod sewaan RAM-nya >= 96 GB, jadi tidak perlu
    dipotong 50 frame seperti di pod bersama. Terukur 15 Des (UGC, 158 frame): dipotong 4 job = 352-451 dtk per klip, berurutan."""
    k = r["klip"]; tujuan = p.d / "pasca" / f"{k}-60.mp4"; (p.d / "pasca").mkdir(exist_ok=True)
    if tujuan.exists(): tujuan.replace(tujuan.with_name(f"{k}-60-lama-{int(time.time())}.mp4"))
    t0 = time.time()
    di_pod = "--di-pod" in (p.d / "alat/pasca.py").read_text()      # resep baru: hasil ditinggal di pod, diunduh 6 sambungan di sini
    rc, o = jalan([sys.executable, "alat/pasca.py", f"mentah/{k}.json", f"pasca/{k}-60.mp4", "--tanpa-dlss", "--url", url,
                   "--rife-potong", str(int(r["frame"]))] + (["--di-pod"] if di_pod else []), cwd=p.d, timeout=MAKS_RENDER + int(r["frame"]) * 6)
    (p.d / "pasca" / f"{k}-pasca.log").write_text(o)
    if rc: raise RuntimeError(f"{k}: pasca 60 fps gagal: " + o.strip()[-400:])
    unduh = ""
    if di_pod:
        m = re.search(r"^HASIL-POD (.+)$", o, re.M)
        if not m: raise RuntimeError(f"{k}: pasca.py --di-pod tidak mencetak HASIL-POD: " + o.strip()[-300:])
        mb, dtk_u, n = unduh_paralel(p, m.group(1).strip(), tujuan, label=f"{k} 60fps")
        catat_koneksi(p, mb, dtk_u)
        unduh = f"; unduh {mb:.1f} MB dalam {dtk_u:.1f} dtk, {n} sambungan"
    if not tujuan.exists(): raise RuntimeError(f"{k}: hasil 60 fps tidak ada di laptop")
    p.log(f"{k}: 60 fps jadi dalam {time.time() - t0:.0f} dtk{unduh}", None, "gpu")
    p.ubah(lambda x: [y.update(video60=f"pasca/{k}-60.mp4") for y in x["klip"] if y["id"] == k])


def hapus_pod(p, pid, mulai=None):
    tn = GPU.get("tunnel")
    if tn and tn.poll() is None: tn.terminate()
    p.ubah(lambda x: x["gpu"].update(tahap="menghapus pod"))
    p.log(f"Menghapus pod {pid}.", f"python3 alat/vast.py hapus {pid} --ya", "uang")
    for _ in range(4):
        rc, o = vast(p, "hapus", str(pid), "--ya", timeout=300)
        if "DIHAPUS" in o or "sudah tidak ada" in o: break
        time.sleep(20)
    rc, daftar = vast(p, "daftar")
    masih = rc != 0 or bool(re.search(rf"id_pod {pid}\b", daftar))
    d = p.baca(); mulai = mulai or d.get("gpu", {}).get("mulai") or time.time()
    menit = round((time.time() - mulai) / 60, 1); hj = d.get("gpu", {}).get("per_jam") or d.get("gpu", {}).get("maks") or 0
    if not masih:
        jg = GPU.get("jaga")
        try:
            if jg and jg.poll() is None:
                try: os.killpg(jg.pid, signal.SIGTERM)
                except (OSError, AttributeError): jg.terminate()
            elif (p.d / "jaga-pod.pid").exists():
                jgid = int((p.d / "jaga-pod.pid").read_text())
                try: os.killpg(jgid, signal.SIGTERM)
                except (OSError, AttributeError): os.kill(jgid, signal.SIGTERM)
        except Exception:
            pass

    def isi(x):
        if masih:
            x["gpu"].update(st="nyala", id=pid, masih_ada=True, per_jam=hj, mulai=mulai, tahap="GAGAL DIHAPUS")
        else:
            x["gpu"] = {"st": "mati", "terakhir": pid}
        b = x.setdefault("biaya", {}); b["sewa_menit"] = round(b.get("sewa_menit", 0) + menit, 1); b["per_jam"] = hj
        b["sewa_usd"] = round(b.get("sewa_usd", 0) + menit / 60 * hj, 2); b["jumlah_sewa"] = b.get("jumlah_sewa", 0) + 1
    p.ubah(isi)
    p.log((f"POD {pid} BELUM TERHAPUS dan masih ditagih. Penjaga tetap jalan. " if masih else f"Pod {pid} terhapus sesudah {menit} menit (±${menit / 60 * hj:.2f} sewa, belum termasuk bandwidth). ")
          + "Daftar pod akun: " + " | ".join(x for x in daftar.splitlines() if x.strip())[:240], "python3 alat/vast.py daftar", "uang")
    return not masih


# ---------------------------------------------------------------- penjalan tugas

URUT = ["naskah", "suara", "gambar", "prompt", "siap-sewa", "sewa", "render", "rakit", "ekspor", "selesai"]
# revisi = pemilik menulis catatan, agen mengubah HANYA bagian itu, lalu pemeriksa tahap itu dijalankan lagi.
# "sesudah": tahap paling awal yang boleh direvisi; "kembali": tahap tujuan sesudahnya (pekerjaan sesudahnya perlu diulang).
REVISI = {
    "cerita": {"sesudah": "suara", "cek": "naskah", "kembali": lambda d: "suara",
               "teks": "Ubah rencana.json dan naskah.md sesuai catatan, tetap ikut aturan resep dan kontrak rencana.json."},
    "suara": {"sesudah": "gambar", "cek": "suara",
              "kembali": lambda d: "prompt" if all(k.get("plat") for k in d["klip"]) else "gambar",
              "teks": "Ubah suara (take, potongan, efek, kunci) sesuai catatan; versi lama disimpan dengan nama baru; perbarui suara.json."},
    "gambar": {"sesudah": "prompt", "cek": "gambar", "kembali": lambda d: "prompt",
               "teks": "Buat ulang HANYA gambar yang disebut catatan (nama berkas wajib tetap; yang lama disalin ke nama baru dulu), "
                       "gambar lain jangan disentuh; perbarui gambar.json bila perlu."},
}


def jalankan_revisi(p, data):
    r = REVISI[data["tahap"]]; catatan = str(data["catatan"]).strip()[:1500]; target = str(data.get("target") or "")[:200]
    p.log(f"Revisi {data['tahap']} diminta pemilik: {catatan}" + (f" (sasaran: {target})" if target else ""), None, "agen")
    d = p.baca()
    suara_lokal_aktif = data["tahap"] == "suara" and (d.get("suara_lewat") == "lokal" or (d.get("suara") or {}).get("mode") == "lokal")
    teks = (f"Pemilik meminta perubahan pada bagian {data['tahap'].upper()} proyek ini" + (f", khusus {target}" if target else "") +
            f":\n\n{catatan}\n\n{r['teks']} Ikuti resep {d.get('berkas_resep')} untuk caranya." +
            ("\n" + CARA_GAMBAR.get(d.get("gambar_lewat") or d.get("otak") or otak_bawaan(), CARA_GAMBAR["antigravity"]) if data["tahap"] == "gambar" else "") +
            ("\n" + CARA_SUARA["lokal"] if suara_lokal_aktif else ""))
    ok, pesan = jalankan_agen(p, r["cek"], teks)
    if not ok: raise RuntimeError(bahasa_awam(p, r["cek"], pesan))
    p.ubah(lambda x: x.update(tahap=r["kembali"](x)))
    p.log(f"Revisi {data['tahap']} selesai dan lolos pemeriksaan.", None, "selesai")


def catat_gambar_sebagian(p):
    """gambar yang sudah jadi tetap ditampilkan walau tahapnya belum lengkap"""
    def isi(x):
        wajah_files = sorted((p.d / "tokoh").glob("*-wajah.png")) if (p.d / "tokoh").exists() else []
        for t in x["tokoh"]:
            if (p.d / "tokoh" / f"{t['id']}-wajah.png").exists():
                t["wajah"] = f"tokoh/{t['id']}-wajah.png"
                continue
            slug = re.sub(r"[^a-z0-9]+", "-", (t.get("nama") or "").lower()).strip("-")
            if not slug: continue
            for wf in wajah_files:
                stem = wf.stem[:-6] if wf.stem.endswith("-wajah") else wf.stem
                if stem and (stem == slug or stem in slug):
                    t["wajah"] = f"tokoh/{wf.name}"
                    break
        for k in x["klip"]:
            if (p.d / "acuan" / f"{k['id']}-plat.png").exists(): k["plat"] = f"acuan/{k['id']}-plat.png"
    p.ubah(isi)


def bahasa_awam(p, jenis, pesan):
    """sebab gagal yang dikenal ditulis ulang untuk pemilik awam; rincian teknis tetap ada di catatan kerja"""
    kecil = pesan.lower()
    if jenis == "sewa" and ("tidak ada rtx 5090" in kecil or "tidak ada gpu" in kecil or "keburu diambil" in kecil):
        return ("Studio dengan harga tadi keburu disewa orang lain. Belum ada yang disewa dan belum ada tagihan. "
                "Lihat harga terbaru, lalu mulai lagi.")
    if jenis == "sewa" and ("incompleteread" in kecil or "gagal tersambung ke vast.ai" in kecil or "remotedisconnected" in kecil):
        return ("Sambungan internet ke vast.ai sempat putus di tengah jalan. Belum ada yang disewa dan belum ada tagihan. "
                "Coba mulai syuting lagi.")
    if jenis == "sewa" and "kredit habis" in kecil:
        return "Saldo vast.ai-mu tidak cukup. Belum ada yang disewa. Isi saldo di cloud.vast.ai (Billing, Add Credit), lalu mulai lagi."
    if "sesi codex habis" in kecil:
        return "Sesi akun Codex di laptop ini sudah habis, jadi asisten tidak bisa bekerja. Masuk lagi ke Codex, lalu tekan Coba lagi. Pekerjaanmu tidak hilang."
    if jenis == "gambar" and ("usage_limit" in kecil or "kuota" in kecil or "429" in kecil):
        kapan = ""
        try:
            log = max((p.d / "kerja").rglob(".codex-*.log"), key=lambda f: f.stat().st_mtime)
            m = re.search(r'resets_at\\?":(\d+)', log.read_text(errors="replace"))
            if m: kapan = time.strftime(" Menurut ChatGPT jatahnya pulih %d-%m-%Y pukul %H.%M waktu laptop ini.", time.localtime(int(m.group(1))))
        except Exception:
            pass
        ada = len(list((p.d / "tokoh").glob("*-wajah.png"))) + len(list((p.d / "acuan").glob("*-plat.png")))
        return (f"Jatah membuat gambar di akun ChatGPT-mu sedang habis.{kapan} {ada} gambar yang sudah jadi tetap tersimpan. "
                "Tekan Coba lagi sesudah jatahnya pulih; yang sudah jadi tidak dibuat ulang.")
    if jenis == "suara" and ("quota" in kecil or "kredit" in kecil and "habis" in kecil):
        return "Kredit ElevenLabs-mu tidak cukup. Tambah kredit atau naikkan paket di elevenlabs.io, lalu tekan Coba lagi."
    return re.sub(r"^GAGAL:?\s*", "", pesan)

def jalankan_tugas(jenis, data):
    p = proyek()
    awal_debug = time.monotonic()
    hasil_debug = "gagal"
    debug.catat("MULAI TUGAS", f"{p.d.name if p else '-'} | {jenis}")
    KERJA["jalan"] = jenis; KERJA["batal"] = False; KERJA["persen"] = None; KERJA["sedang"] = None; KERJA["_akhir_prog"] = None
    with _UNDUH_LOCK: KERJA["unduh"] = {}
    # Mac: tahan tidur selama tugas berjalan (uji Mac 16 Des: agen terputus "Your computer went to sleep mid-response").
    # caffeinate -i -s menahan tidur karena diam; menutup layar laptop tetap menidurkannya, jadi aplikasi juga mengingatkan.
    melek = subprocess.Popen(["caffeinate", "-i", "-s"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) \
        if sys.platform == "darwin" and ada("caffeinate") else None
    try:
        p.ubah(lambda x: x.update(galat=None))
        sisa = shutil.disk_usage(p.d).free / 1e9                   # terukur 11 Des: disk penuh di tengah sunting, galatnya tak tercatat
        if sisa < 3 and jenis != "hapus":
            raise RuntimeError(f"Ruang kosong di disk laptop tinggal {sisa:.1f} GB. Kosongkan paling sedikit 3 GB, lalu tekan Coba lagi.")
        if jenis == "revisi":
            jalankan_revisi(p, data)
        elif jenis in TUGAS:
            pastikan_alat(p.d)
            if jenis == "gambar":
                if data.get("lewat") in CARA_GAMBAR: p.ubah(lambda x: x.update(gambar_lewat=data["lewat"]))
            if jenis in ("audisi", "suara"):
                lewat_s = data.get("lewat") or p.baca().get("suara_lewat")
                if lewat_s in CARA_SUARA:
                    p.ubah(lambda x: x.update(suara_lewat=lewat_s))
                if lewat_s == "lokal":
                    ok, pesan = jalankan_suara_lokal(p, jenis, data)
                    if not ok:
                        debug.catat("SUARA LOKAL", pesan)
                        raise RuntimeError(bahasa_awam(p, jenis, pesan))
                    p.log(f"Tahap {jenis} (lokal) selesai dan lolos pemeriksaan.", None, "selesai", proses=jenis, persen=100)
                    hasil_debug = "selesai"
                    return
            if jenis == "rakit":
                if data.get("subtitle_bahasa") in SUBTITLE_OPSI:
                    p.ubah(lambda x: x.update(subtitle_bahasa=data["subtitle_bahasa"]))
            ok, pesan = jalankan_agen(p, jenis)
            # perbaikan otomatis hanya kalau PEMERIKSA yang menolak; kalau agen sendiri melapor GAGAL (kuota habis, layanan
            # menolak), mengulang cuma membuang waktu dan jatah
            if not ok and not KERJA["batal"] and not pesan.upper().startswith("GAGAL") and "dihentikan" not in pesan:
                p.log("Belum lolos pemeriksaan: " + pesan + " Agen diminta memperbaiki sekali.", None, "peringatan")
                ok, pesan = jalankan_agen(p, jenis, teks_tugas(p, jenis) + "\nHasil tugas tadi belum lolos pemeriksaan aplikasi:\n" + pesan +
                                          "\nPerbaiki hanya itu (berkas lain yang sudah benar jangan diubah), lalu berhenti.")
            if not ok:
                debug.catat("HASIL TUGAS", f"{jenis} | {pesan}")
                if jenis == "gambar": catat_gambar_sebagian(p)
                raise RuntimeError(bahasa_awam(p, jenis, pesan))
            p.log(f"Tahap {jenis} selesai dan lolos pemeriksaan.", None, "selesai", proses=jenis, persen=100)
            if jenis == "rakit": salin_otomatis(p, "final")
        elif jenis == "sewa":
            drive = data.get("drive") is True
            if drive:
                KERJA["sedang"] = "Memeriksa Google Drive sebelum sewa"
                try:
                    alat = cek_drive()
                    rc, _ = jalan([alat, "lsd", "gdrive:", "--max-depth", "1"], timeout=30)
                    if rc: raise RuntimeError("Google Drive tidak bisa diakses. Periksa akun gdrive atau pilih penyimpanan lokal.")
                except (RuntimeError, OSError) as e:
                    raise RuntimeError(f"Belum ada yang disewa. {e}") from e
                if KERJA["batal"]: raise RuntimeError("Dibatalkan. Belum ada yang disewa.")
                KERJA["sedang"] = None
            p.ubah(lambda x: x.update(tahap="sewa", koneksi={"id": uuid.uuid4().hex, "mb": 0, "detik": 0, "drive": drive}))
            try:
                sewa_dan_render(p, float(data.get("maks") or d.get("gpu", {}).get("maks") or 0.5), lanjut=bool(data.get("lanjut")))
            finally:
                p.ubah(lambda x: [k.update(st="siap") for k in x["klip"] if k.get("st") in ("jalan", "gagal") and not k.get("video")])
                d = p.baca()
                lengkap = all(k.get("st") == "jadi" and k.get("video") for k in d["klip"])
                p.ubah(lambda x: x.update(tahap="rakit" if lengkap else "siap-sewa"))
            if not lengkap: raise RuntimeError("render belum lengkap; klip yang sudah jadi disimpan, sewa berikutnya hanya merender sisanya")
            salin_otomatis(p, "klip")
        elif jenis == "hapus":
            d = p.baca(); pid = d.get("gpu", {}).get("id")
            if pid: hapus_pod(p, pid)
        elif jenis == "ekspor":
            d = p.baca(); src = p.d / d["final"]
            tujuan = p.d / "final" / f"{slug(d.get('judul') or d['nama'])}.mp4"
            if tujuan.exists(): tujuan = tujuan.with_name(f"{tujuan.stem}-{time.strftime('%H%M%S')}.mp4")
            shutil.copy(src, tujuan)
            p.ubah(lambda x: x.update(tahap="selesai", ekspor=str(tujuan.relative_to(p.d))))
            p.log(f"Diekspor: {tujuan}", None, "selesai", proses="ekspor", persen=100)
        hasil_debug = "selesai"
    except Exception as e:
        debug.catat("GAGAL TUGAS", f"{p.d.name if p else '-'} | {jenis} | progres={KERJA.get('persen')}", e)
        p.log(f"GAGAL {jenis}: {str(e)[:800]}", None, "galat")
        awam = bahasa_awam(p, jenis, str(e)) if jenis == "sewa" else str(e)
        p.ubah(lambda x: x.update(galat=f"{jenis}: {awam[:500]}"))
    finally:
        debug.catat("AKHIR TUGAS", f"{jenis} | {'dibatalkan' if KERJA['batal'] else hasil_debug} | {time.monotonic()-awal_debug:.1f} dtk")
        KERJA["jalan"] = None; KERJA["proc"] = None; KERJA["persen"] = None; KERJA["sedang"] = None; KERJA["_akhir_prog"] = None
        with _UNDUH_LOCK: KERJA["unduh"] = {}
        if melek: melek.terminate()


KUNCI_TUGAS = threading.Lock()


def mulai_tugas(jenis, data):
    with KUNCI_TUGAS:
        if KERJA["jalan"]: return False, f"masih mengerjakan {KERJA['jalan']}"
        KERJA["jalan"] = jenis
    threading.Thread(target=jalankan_tugas, args=(jenis, data), daemon=True).start()
    return True, "mulai"


# ---------------------------------------------------------------- HTTP

TIPE = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css", ".png": "image/png", ".jpg": "image/jpeg",
        ".mp4": "video/mp4", ".wav": "audio/wav", ".mp3": "audio/mpeg", ".json": "application/json", ".md": "text/plain; charset=utf-8", ".txt": "text/plain; charset=utf-8"}
TUGAS_SAH = ("naskah", "audisi", "suara", "gambar", "prompt", "rakit", "sewa", "ekspor", "hapus", "revisi")
PRASYARAT = {"naskah": ("naskah",), "audisi": ("suara",), "suara": ("suara",), "gambar": ("gambar",), "prompt": ("prompt", "siap-sewa"), "sewa": ("siap-sewa",),
             "rakit": ("rakit", "ekspor"), "ekspor": ("ekspor",)}


_saldo_lock = threading.Lock()
_saldo_cache = {}

def saldo_vast():
    """Baca kredit akun yang dipakai alat sewa. Bagikan hasil antar-tab."""
    import hashlib, math
    with _saldo_lock:
        try:
            isi = os.getenv("VAST_API_KEY", "")
            for f in (KUNCI["vast"], HOME / ".config/vastai/vast_api_key"):
                if not isi and f.is_file():
                    isi = f.read_text()
            key = next((s.strip() for s in isi.splitlines() if s.strip()), "")
        except (OSError, UnicodeError):
            return {"status": "gagal"}
        if not key:
            return {"status": "kosong"}
        if not re.fullmatch(r"[A-Za-z0-9_-]{20,}", key):
            return {"status": "gagal"}
        akun = hashlib.sha256(key.encode()).digest()
        if _saldo_cache.get("akun") != akun:
            _saldo_cache.clear()
            _saldo_cache.update(akun=akun, data={})
        data = _saldo_cache["data"]
        if time.monotonic() >= _saldo_cache.get("berikut", 0):
            req = urllib.request.Request("https://console.vast.ai/api/v0/users/current/",
                                         headers={"Authorization": "Bearer " + key, "Accept": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=8) as r:
                    usd = float(json.load(r)["credit"])
                if not math.isfinite(usd):
                    raise ValueError()
                data.update(status="ok", usd=usd, waktu=int(time.time()))
            except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
                data.update(status="gagal")
            _saldo_cache["berikut"] = time.monotonic() + 10
        return data.copy()

def hitung_progres(p: Proyek, d: dict):
    k = KERJA["jalan"]
    if not k:
        return None
    if k == "naskah":
        if (p.d / "storyboard.md").exists(): return 92
        if (p.d / "naskah.md").exists(): return 72
        if (p.d / "rencana.json").exists(): return 45
        return 15
    if k == "audisi":
        tot = max(1, len(d.get("tokoh") or []) * 3)
        ada_mp3 = len(list((p.d / "suara/audisi").glob("*.mp3"))) if (p.d / "suara/audisi").exists() else 0
        if (p.d / "suara/audisi.json").exists(): return 95
        return min(90, 10 + round(80 * min(1.0, ada_mp3 / tot)))
    if k == "suara":
        if (p.d / "suara.json").exists(): return 95
        if (p.d / "suara/audio-episode.wav").exists(): return 85
        if (p.d / "suara/efek.json").exists(): return 68
        potong = list((p.d / "suara/potong").glob("*")) if (p.d / "suara/potong").exists() else []
        if potong:
            tot_d = max(1, len(d.get("dialog") or []))
            return min(65, 45 + round(20 * min(1.0, len(potong) / tot_d)))
        if (p.d / "suara/take.mp3").exists(): return 40
        if (p.d / "suara/dialog.json").exists(): return 20
        return 8
    if k == "gambar":
        if (p.d / "gambar.json").exists(): return 96
        tokoh = [t for t in (d.get("tokoh") or []) if not t.get("narator")]
        klip = d.get("klip") or []
        w_done = sum(1 for t in tokoh if (p.d / "tokoh" / f"{t['id']}-wajah.png").exists())
        b_done = sum(1 for t in tokoh if (p.d / "tokoh" / f"{t['id']}-badan.png").exists())
        p_done = sum(1 for kl in klip if (p.d / "acuan" / f"{kl['id']}-plat.png").exists())
        lok_done = len(list((p.d / "lokasi").glob("*.png"))) if (p.d / "lokasi").exists() else 0
        tot = max(1, len(tokoh) * 2 + len(klip))
        done = w_done + b_done + p_done + min(lok_done, len(klip))
        return min(94, 5 + round(89 * min(1.0, done / tot)))
    if k == "prompt":
        if (p.d / "render.json").exists(): return 95
        klip = d.get("klip") or []
        tot = max(1, len(klip))
        done = sum(1 for kl in klip if (p.d / "prompt" / f"{kl['id']}.txt").exists())
        return min(90, 10 + round(80 * min(1.0, done / tot)))
    if k == "sewa":
        gpu = d.get("gpu") or {}
        gt = gpu.get("tahap") or ""
        klip = d.get("klip") or []
        tot = max(1, len(klip))
        done = sum(1 for kl in klip if kl.get("st") == "jadi")
        if gt == "menunggu pod nyala": return 5
        if not gt or gt == "menyewa": return 0
        if gt == "memasang mesin": return 14
        if gt == "menyambung ke ComfyUI": return 24
        if gt == "menghaluskan 60 fps":
            done60 = sum(1 for kl in klip if kl.get("video60"))
            return min(96, 86 + round(10 * min(1.0, done60 / tot)))
        if gt == "menghapus pod": return 98
        return min(85, 28 + round(57 * min(1.0, done / tot)))
    if k == "rakit":
        if (p.d / "final").exists() and any((p.d / "final").iterdir()): return 95
        if (p.d / "rakit").exists():
            n_rakit = len(list((p.d / "rakit").glob("*")))
            return min(85, 30 + n_rakit * 10)
        return 18
    if k == "ekspor":
        return 95 if d.get("ekspor") else 75
    if k == "hapus":
        return 60
    if k == "revisi":
        t = d.get("tahap")
        if t in ("naskah", "suara", "gambar"):
            return 55
        return 50
    return 50


def ringkas_sedang(p: Proyek, d: dict):
    """Keterangan singkat yang terbaca manusia tentang sub-proses yang sedang berjalan."""
    k = KERJA["jalan"]
    if not k:
        return None
    if k == "naskah":
        if (p.d / "storyboard.md").exists(): return "Memeriksa kelengkapan storyboard & naskah"
        if (p.d / "naskah.md").exists(): return "Menyusun storyboard dari naskah"
        if (p.d / "rencana.json").exists(): return "Menulis naskah dialog & adegan"
        return "Merancang konsep cerita & tokoh"
    if k == "audisi":
        if (p.d / "suara/audisi.json").exists(): return "Menyelesaikan daftar calon suara"
        tot = max(1, len(d.get("tokoh") or []) * 3)
        ada_mp3 = len(list((p.d / "suara/audisi").glob("*.mp3"))) if (p.d / "suara/audisi").exists() else 0
        return f"Membuat sampel suara audisi ({ada_mp3}/{tot})"
    if k == "suara":
        lokal = d.get("suara_lewat") == "lokal"
        if (p.d / "suara.json").exists(): return "Memeriksa sinkronisasi audio & suara.json"
        if (p.d / "suara/audio-episode.wav").exists(): return "Menyiapkan kunci audio tiap adegan"
        if (p.d / "suara/efek.json").exists(): return "Mencampur dialog dan efek suara" + (" lokal" if lokal else "")
        potong = list((p.d / "suara/potong").glob("*")) if (p.d / "suara/potong").exists() else []
        if potong:
            tot_d = max(1, len(d.get("dialog") or []))
            return f"Membuat suara per kalimat ({len(potong)}/{tot_d})" if lokal else f"Memotong suara per kalimat ({len(potong)}/{tot_d})"
        if (p.d / "suara/take.mp3").exists(): return "Merekam suara selesai, memotong per kalimat"
        if (p.d / "suara/dialog.json").exists(): return "Membuat suara dialog & efek lokal" if lokal else "Merekam suara dialog di ElevenLabs"
        return "Menyiapkan suara dialog lokal" if lokal else "Menyiapkan daftar dialog untuk direkam"
    if k == "gambar":
        if (p.d / "gambar.json").exists(): return "Memeriksa kelengkapan semua gambar"
        tokoh = [t for t in (d.get("tokoh") or []) if not t.get("narator")]
        klip = d.get("klip") or []
        w_done = sum(1 for t in tokoh if (p.d / "tokoh" / f"{t['id']}-wajah.png").exists())
        p_done = sum(1 for kl in klip if (p.d / "acuan" / f"{kl['id']}-plat.png").exists())
        return f"Membuat gambar: wajah tokoh {w_done}/{len(tokoh)}, plat adegan {p_done}/{len(klip)}"
    if k == "prompt":
        if (p.d / "render.json").exists(): return "Memeriksa urutan syuting render.json"
        klip = d.get("klip") or []
        done = sum(1 for kl in klip if (p.d / "prompt" / f"{kl['id']}.txt").exists())
        return f"Menulis arahan adegan {done}/{len(klip)}"
    if k == "sewa":
        gpu = d.get("gpu") or {}
        gt = gpu.get("tahap") or ""
        klip = d.get("klip") or []
        done = sum(1 for kl in klip if kl.get("st") == "jadi")
        if gt == "memasang mesin":
            return "Memasang mesin & model di pod" + (f": {gpu['ket']}" if gpu.get("ket") else "")
        if gt == "merender":
            if (KERJA.get("sedang") or "").startswith(("Merender klip", "Mengunduh hasil", "Mengukur sinkronisasi")):
                return KERJA["sedang"]
            aktif = next((kl["id"] for kl in klip if kl.get("st") == "jalan"), None)
            return f"Merender klip {aktif} ({done}/{len(klip)} selesai)" if aktif else f"Merender video ({done}/{len(klip)} selesai)"
        if gt == "menghaluskan 60 fps":
            return "Menghaluskan 60 fps" + (f" ({gpu['ket']})" if gpu.get("ket") else "")
        if gt:
            return gt.capitalize()
    if k == "rakit":
        if (p.d / "final").exists() and any((p.d / "final").iterdir()): return "Memeriksa video akhir & subtitle"
        return "Menyunting & menggabungkan adegan"
    if k == "ekspor":
        return "Menyimpan video final ke folder ekspor"
    if KERJA.get("sedang"):
        return KERJA["sedang"]
    return None


class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a): pass

    def kirim(self, kode, isi, tipe="application/json"):
        if debug.aktif and kode != 500 and isinstance(isi, dict) and (kode >= 400 or isi.get("ok") is False or isi.get("galat")):
            jalur = self.path.split("?")[0]
            pesan = isi.get("galat") or isi.get("pesan")
            if jalur.startswith("/api/") and jalur != "/api/proyek":
                debug.catat("API", f"{self.command} {jalur} HTTP {kode} | {pesan}")
        b = isi if isinstance(isi, bytes) else json.dumps(isi, ensure_ascii=False).encode()
        self.send_response(kode); self.send_header("Content-Type", tipe); self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store"); self.send_header("X-Content-Type-Options", "nosniff"); self.end_headers(); self.wfile.write(b)

    def host_sah(self):
        h = self.headers.get("Host", "")
        sah = {f"127.0.0.1:{PORT['n']}", f"localhost:{PORT['n']}"}
        if PORT.get("lan"):
            sah.add(f"{PORT['lan']}:{PORT['n']}")
        return h in sah

    def boleh(self, q):
        return secrets.compare_digest(self.headers.get("X-Token", "") or q.get("t", [""])[0], TOKEN)

    def berkas(self, f: pathlib.Path):
        if not f.exists() or not f.is_file(): return self.kirim(404, {"galat": "tidak ada"})
        tipe = TIPE.get(f.suffix.lower(), "application/octet-stream"); ukuran = f.stat().st_size; rng = self.headers.get("Range")
        if rng and rng.startswith("bytes="):
            a, _, b = rng[6:].partition("-"); a = int(a or 0); b = min(int(b) if b else ukuran - 1, ukuran - 1)
            with open(f, "rb") as h: h.seek(a); data = h.read(b - a + 1)
            self.send_response(206); self.send_header("Content-Type", tipe); self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Range", f"bytes {a}-{b}/{ukuran}"); self.send_header("Content-Length", str(len(data))); self.end_headers()
            self.wfile.write(data); return
        self.send_response(200); self.send_header("Content-Type", tipe); self.send_header("Content-Length", str(ukuran))
        self.send_header("Accept-Ranges", "bytes"); self.send_header("Cache-Control", "no-store"); self.end_headers()
        with open(f, "rb") as h: shutil.copyfileobj(h, self.wfile)

    def do_GET(self):
        try:
            self._get()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:                       # galat tak terduga dijawab rapi, bukan sambungan putus
            self._galat(e)

    def _galat(self, e):
        debug.catat("HTTP 500", f"{self.command} {self.path.split('?')[0]} | tugas={KERJA.get('jalan')}", e)
        import traceback
        print(sekarang(), "GALAT", self.path.split("?")[0], traceback.format_exc(), flush=True)
        try: self.kirim(500, {"ok": False, "galat": f"galat di aplikasi: {e}", "pesan": f"galat di aplikasi: {e}"})
        except Exception: pass

    def _get(self):
        if not self.host_sah(): return self.kirim(403, {"galat": "host tidak dikenal"})
        u = urllib.parse.urlparse(self.path); q = urllib.parse.parse_qs(u.query)
        if u.path in ("/", "/index.html"):
            if debug.aktif:
                html = (UI / "index.html").read_text(encoding="utf-8")
                html = html.replace('<script src="aset/app.js">', '<script src="aset/debug.js"></script><script src="aset/app.js">')
                return self.kirim(200, html.encode(), "text/html; charset=utf-8")
            return self.berkas(UI / "index.html")
        if u.path == "/favicon.ico": return self.kirim(204, b"", "image/x-icon")
        if u.path.startswith("/aset/"):
            f = (UI / u.path.lstrip("/")).resolve()
            return self.berkas(f) if str(f).startswith(str(UI.resolve())) else self.kirim(403, {"galat": "di luar aset"})
        if not self.boleh(q): return self.kirim(403, {"galat": "token salah"})
        if u.path.startswith("/proyek/"):
            p = proyek()
            if not p: return self.kirim(404, {"galat": "belum ada proyek"})
            f = (p.d / urllib.parse.unquote(u.path[len("/proyek/"):])).resolve()
            if not str(f).startswith(str(p.d.resolve()) + os.sep): return self.kirim(403, {"galat": "di luar proyek"})
            return self.berkas(f)
        if u.path == "/api/persiapan": return self.kirim(200, status_persiapan())
        if u.path == "/api/saldo-vast": return self.kirim(200, saldo_vast())
        if u.path == "/api/proyek/daftar": return self.kirim(200, {"daftar": daftar_proyek()})
        if u.path == "/api/proyek":
            p = proyek()
            if not p: return self.kirim(200, {"ada": False})
            if KERJA["jalan"] == "gambar" or p.baca().get("tahap") == "gambar": catat_gambar_sebagian(p)
            with _UNDUH_LOCK: unduh = list((KERJA.get("unduh") or {}).values())
            d = p.baca(); d["ada"] = True; d["kerja"] = KERJA["jalan"]; d["progres"] = hitung_progres(p, d); d["sedang"] = ringkas_sedang(p, d); d["unduh"] = unduh; d["folder"] = str(p.d); d.pop("sesi", None)
            return self.kirim(200, d)
        if u.path == "/api/log":
            p = proyek(); return self.kirim(200, p.baca_log(int(q.get("dari", ["0"])[0])) if p else [])
        if u.path == "/api/login":
            L = LOGIN.get(q.get("nama", ["codex"])[0])
            return self.kirim(200, {"url": L and L["url"], "kode": L and L["kode"], "selesai": bool(L and L["proc"].poll() is not None)})
        if u.path == "/api/penawaran":
            p = proyek()
            if not p: return self.kirim(404, {"galat": "belum ada proyek"})
            o, g = cari_penawaran(p); return self.kirim(200, o or {"galat": g})
        return self.kirim(404, {"galat": "tidak dikenal"})

    def do_POST(self):
        try:
            self._post()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            self._galat(e)

    def _post(self):
        if not self.host_sah():
            self.close_connection = True
            return self.kirim(403, {"galat": "host tidak dikenal"})
        u = urllib.parse.urlparse(self.path); q = urllib.parse.parse_qs(u.query)
        if not self.boleh(q):
            self.close_connection = True
            return self.kirim(403, {"galat": "token salah"})
        n = int(self.headers.get("Content-Length") or 0)
        if u.path == "/api/debug":
            if not debug.aktif or not 0 < n <= 32768:
                self.close_connection = True
                return self.kirim(400, {"galat": "laporan debug ditolak"})
            debug.catat("BROWSER", self.rfile.read(n).decode("utf-8", "replace"))
            return self.kirim(204, b"")
        if u.path == "/api/unggah":                      # badan = isi berkas apa adanya; nama di header X-Nama
            if not 0 < n <= 30 * 1024 * 1024: return self.kirim(400, {"ok": False, "pesan": "berkas kosong atau lebih dari 30 MB"})
            nama = re.sub(r"[^A-Za-z0-9._-]+", "-", urllib.parse.unquote(self.headers.get("X-Nama", "berkas")))[-60:] or "berkas"
            if pathlib.Path(nama).suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"): return self.kirim(400, {"ok": False, "pesan": "hanya gambar PNG/JPG/WEBP"})
            UNGGAH.mkdir(parents=True, exist_ok=True); f = UNGGAH / f"{uuid.uuid4().hex[:8]}-{nama}"
            f.write_bytes(self.rfile.read(n)); return self.kirim(200, {"ok": True, "id": f.name})
        try:
            data = json.loads(self.rfile.read(n) or b"{}") if n else {}
        except json.JSONDecodeError:
            return self.kirim(400, {"galat": "badan bukan JSON"})
        a = u.path
        if a == "/api/drive":
            p = proyek()
            with KUNCI_TUGAS:
                d = p.baca() if p else {}
                jenis = pilihan_drive(d)
                if (KERJA["jalan"] or not jenis or data.get("jenis") != jenis
                        or data.get("id") != d["koneksi"]["id"] or not isinstance(data.get("unggah"), bool)):
                    return self.kirim(409, {"ok": False, "pesan": "Pilihan sudah berubah. Periksa proyek aktif."})
                if data["unggah"]:
                    KERJA.update(jalan="drive", sedang="Memeriksa Google Drive")
                    threading.Thread(target=proses_drive, args=(p, jenis), daemon=True).start()
                else:
                    p.ubah(lambda x: x["koneksi"].update({jenis: {"status": "tolak"}}))
            return self.kirim(200, {"ok": True})
        if a == "/api/persiapan/bahan": return self.kirim(200, {"hasil": siapkan_bahan()})
        if a == "/api/persiapan/suara-lokal":
            ok, pesan = pasang_suara_lokal()
            return self.kirim(200, {"ok": ok, "pesan": pesan, "suara_lokal": suara_lokal_status()})
        if a == "/api/persiapan/login":
            if not CODEX: return self.kirim(200, {"galat": "Codex belum terpasang."})
            L = mulai_login("codex")
            return self.kirim(200, {"url": L["url"], "kode": L["kode"]})
        if a == "/api/persiapan/kunci":
            if data.get("jenis") not in KUNCI: return self.kirim(400, {"galat": "jenis kunci tidak dikenal"})
            ok, pesan = simpan_kunci(data["jenis"], str(data.get("isi", ""))); return self.kirim(200, {"ok": ok, "pesan": pesan})
        if a == "/api/proyek/baru":
            if KERJA["jalan"]: return self.kirim(409, {"ok": False, "pesan": f"masih mengerjakan {KERJA['jalan']}"})
            lama = proyek()
            if lama and lama.baca().get("gpu", {}).get("id"): return self.kirim(409, {"ok": False, "pesan": "proyek sebelumnya masih punya GPU nyala; hapus dulu"})
            resep = data.get("resep", "drama")
            if resep not in resep_dimiliki(): return self.kirim(400, {"ok": False, "pesan": f"resep {resep} tidak ada di paketmu"})
            induk = str(data.get("induk") or "").strip() or None
            if induk:
                if "/" in induk or "\\" in induk or ".." in induk or not (DATA / induk / "proyek.json").is_file():
                    return self.kirim(400, {"ok": False, "pesan": "episode sebelumnya tidak ditemukan"})
            masukan_induk = {}
            if induk:
                try:
                    masukan_induk = json.loads((DATA / induk / "proyek.json").read_text(encoding="utf-8")).get("masukan") or {}
                except Exception:
                    masukan_induk = {}
            ide = str(data.get("ide", "")).strip(); isian = {k: str(v)[:2000] for k, v in (data.get("isian") or {}).items()}
            berkas = {}
            for m in PRF.PROFIL[resep]["masukan"]:
                if m.get("berkas"):
                    f = UNGGAH / pathlib.Path(str((data.get("berkas") or {}).get(m["k"], ""))).name
                    ada_di_induk = bool(induk and isinstance(masukan_induk.get(m["k"]), str) and (DATA / induk / masukan_induk[m["k"]]).is_file())
                    if m["wajib"] and not (f.name and f.is_file()) and not ada_di_induk:
                        return self.kirim(400, {"ok": False, "pesan": f"{m['label']} belum diunggah"})
                    if f.name and f.is_file(): berkas[m["k"]] = f
                elif m["wajib"] and len(isian.get(m["k"], "").strip()) < 2:
                    if not (induk and len(str(masukan_induk.get(m["k"], "")).strip()) >= 2):
                        return self.kirim(400, {"ok": False, "pesan": f"{m['label']} belum diisi"})
            if not PRF.PROFIL[resep]["masukan"] and len(ide) < 10: return self.kirim(400, {"ok": False, "pesan": "ide terlalu pendek"})
            otak = data.get("otak") if data.get("otak") in OTAK_SAH else otak_bawaan()
            sb = data.get("subtitle_bahasa") if data.get("subtitle_bahasa") in SUBTITLE_OPSI else "auto"
            p_baru = proyek_baru(ide or isian.get("produk") or masukan_induk.get("produk") or f"{PRF.PROFIL[resep]['nama']} {isian.get('tempat1', '') or masukan_induk.get('tempat1', '')}".strip(), otak, resep, berkas, isian, induk=induk)
            if sb != "auto": p_baru.ubah(lambda x: x.update(subtitle_bahasa=sb))
            ok, m = mulai_tugas("naskah", {}); return self.kirim(200, {"ok": ok, "pesan": m})
        if a == "/api/subtitle":
            if KERJA["jalan"]: return self.kirim(409, {"ok": False, "pesan": f"masih mengerjakan {KERJA['jalan']}"})
            sb = data.get("subtitle_bahasa")
            if sb not in SUBTITLE_OPSI: return self.kirim(400, {"ok": False, "pesan": "pilihan bahasa subtitle tidak dikenal"})
            p = proyek()
            if not p: return self.kirim(404, {"ok": False, "pesan": "belum ada proyek"})
            p.ubah(lambda x: x.update(subtitle_bahasa=sb))
            p.log(f"Bahasa subtitle diatur ke: {SUBTITLE_OPSI[sb][0]}.")
            return self.kirim(200, {"ok": True, "subtitle_bahasa": sb})
        if a == "/api/otak":
            if KERJA["jalan"]: return self.kirim(409, {"ok": False, "pesan": f"masih mengerjakan {KERJA['jalan']}"})
            otak = data.get("otak")
            if otak not in OTAK_SAH: return self.kirim(400, {"ok": False, "pesan": "otak tidak dikenal"})
            p = proyek()
            if not p: return self.kirim(404, {"ok": False, "pesan": "belum ada proyek"})
            p.ubah(lambda x: x.update(otak=otak, galat=None))
            p.log(f"Otak diganti ke {otak}.")
            return self.kirim(200, {"ok": True, "otak": otak})
        if a == "/api/pilih-suara":
            p = proyek(); pilih = {str(k): str(v) for k, v in (data.get("pilih") or {}).items() if re.fullmatch(r"[A-Za-z0-9._:-]{2,80}", str(v))}
            p.ubah(lambda x: x.update(pilihan_suara=pilih)); p.log("Pemilik memilih suara: " + ", ".join(f"{k}={v}" for k, v in pilih.items()))
            return self.kirim(200, {"ok": True})
        if a == "/api/tugas":
            jenis = data.get("jenis"); p = proyek()
            if jenis not in TUGAS_SAH or not p: return self.kirim(400, {"ok": False, "pesan": "tugas tidak dikenal atau belum ada proyek"})
            d = p.baca()
            if jenis in PRASYARAT and d["tahap"] not in PRASYARAT[jenis]:
                return self.kirim(409, {"ok": False, "pesan": f"tahap sekarang {d['tahap']}; {jenis} belum waktunya"})
            if jenis == "sewa":
                if data.get("lanjut"):
                    if not d.get("gpu", {}).get("id"): return self.kirim(409, {"ok": False, "pesan": "tidak ada pod yang tercatat menyala"})
                else:
                    try:
                        maks = float(data["maks"]); assert 0.05 < maks < 3
                    except Exception:
                        return self.kirim(400, {"ok": False, "pesan": "harga paling mahal per jam (maks) wajib, 0,05 sampai 3 dolar"})
                    if d.get("gpu", {}).get("id"): return self.kirim(409, {"ok": False, "pesan": "masih ada pod yang tercatat nyala; hapus dulu"})
            if jenis == "gambar" and data.get("lewat") not in (None, "codex", "antigravity", "comfy_local"): return self.kirim(400, {"ok": False, "pesan": "pembuat gambar tidak dikenal"})
            if jenis in ("audisi", "suara") and data.get("lewat") not in (None, "elevenlabs", "lokal"): return self.kirim(400, {"ok": False, "pesan": "pembuat suara tidak dikenal"})
            if jenis == "rakit" and data.get("subtitle_bahasa") not in (None, *SUBTITLE_SAH): return self.kirim(400, {"ok": False, "pesan": "pilihan bahasa subtitle tidak dikenal"})
            if jenis == "revisi":
                if data.get("tahap") not in REVISI or len(str(data.get("catatan", "")).strip()) < 3:
                    return self.kirim(400, {"ok": False, "pesan": "tulis dulu apa yang mau diubah"})
                if URUT.index(d["tahap"]) < URUT.index(REVISI[data["tahap"]]["sesudah"]) or d["tahap"] in ("sewa", "render"):
                    return self.kirim(409, {"ok": False, "pesan": "bagian itu belum jadi atau sedang syuting"})
            ok, m = mulai_tugas(jenis, data); return self.kirim(200 if ok else 409, {"ok": ok, "pesan": m})
        if a == "/api/galat/tutup":
            p = proyek(); p and p.ubah(lambda x: x.update(galat=None)); return self.kirim(200, {"ok": True})
        if a == "/api/pulihkan-syuting":
            # Studio yang dimatikan paksa saat syuting (restart, jendela ditutup, laptop mati) tidak sempat
            # menjalankan blok finally di jalankan_tugas, sehingga proyek tertahan di tahap sewa/render.
            p = proyek()
            if not p: return self.kirim(404, {"ok": False, "pesan": "belum ada proyek"})
            if KERJA["jalan"]: return self.kirim(409, {"ok": False, "pesan": f"masih mengerjakan {KERJA['jalan']}"})
            d = p.baca()
            if d.get("tahap") not in ("sewa", "render"): return self.kirim(409, {"ok": False, "pesan": f"tahap sekarang {d.get('tahap')}; tidak perlu dipulihkan"})
            if d.get("gpu", {}).get("id"): return self.kirim(409, {"ok": False, "pesan": "masih ada pod yang tercatat nyala; matikan studio dulu"})
            p.ubah(lambda x: [k.update(st="siap") for k in x["klip"] if k.get("st") in ("jalan", "gagal") and not (k.get("video") and (p.d / k["video"]).exists())])
            d = p.baca()
            lengkap = all(k.get("st") == "jadi" and k.get("video") for k in d["klip"])
            p.ubah(lambda x: x.update(tahap="rakit" if lengkap else "siap-sewa", galat=None))
            sisa = sum(1 for k in d["klip"] if not (k.get("st") == "jadi" and k.get("video")))
            p.log(f"Syuting yang terputus dipulihkan; {sisa} adegan perlu direkam di sewa berikutnya.", None, "peringatan")
            return self.kirim(200, {"ok": True, "tahap": "rakit" if lengkap else "siap-sewa"})
        if a == "/api/batal":
            KERJA["batal"] = True; pr = KERJA["proc"]
            if pr and pr.poll() is None:
                try: os.killpg(pr.pid, signal.SIGTERM)
                except Exception: pr.terminate()
            return self.kirim(200, {"ok": True})
        return self.kirim(404, {"galat": "tidak dikenal"})


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    # Windows bisa membagi port antarproses, padahal tiap sesi punya token berbeda.
    allow_reuse_address = os.name != "nt"


def ip_lan():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def cetak_qr(url):
    try:
        import qrcode
        qr = qrcode.QRCode(border=2)
        qr.add_data(url)
        qr.make(fit=True)
        qr.print_ascii(invert=True)
    except Exception:
        pass


def main():
    rapikan_izin_ssh()
    a = argparse.ArgumentParser(description="OpikPun Studio")
    a.add_argument("--debug", action="store_true", help="catat diagnostik di log.txt")
    a.add_argument("--host", default="0.0.0.0", help="alamat bind server (default 0.0.0.0 untuk akses Wi-Fi/LAN)")
    a.add_argument("--port", type=int, default=8710); a.add_argument("--tanpa-browser", action="store_true")
    a.add_argument("--token-ke", help="tulis URL lengkap (dengan token) ke berkas ini, hanya bisa dibaca pemilik")
    o = a.parse_args(); srv = None
    for port in range(o.port, o.port + 30):
        try:
            srv = Server((o.host, port), H); break
        except OSError:
            continue
    if srv is None:
        debug.catat("SERVER", "Tidak ada port kosong untuk OpikPun Studio.")
        sys.exit("Tidak ada port kosong untuk OpikPun Studio.")
    debug.catat("SERVER", f"port={port}")
    PORT["n"] = port
    lan = ip_lan() if o.host in ("0.0.0.0", "::") else o.host
    if lan and lan not in ("127.0.0.1", "localhost"):
        PORT["lan"] = lan
    url = f"http://127.0.0.1:{port}/?t={TOKEN}"
    print(f"OpikPun Studio jalan di http://127.0.0.1:{port}/ . Biarkan jendela ini terbuka selama bekerja.", flush=True)
    if PORT.get("lan"):
        url_lan = f"http://{PORT['lan']}:{port}/?t={TOKEN}"
        print(f"Akses perangkat lain (Wi-Fi yang sama): {url_lan}", flush=True)
        cetak_qr(url_lan)
    if o.token_ke:
        f = pathlib.Path(o.token_ke); f.write_text(url); f.chmod(0o600)
    if not o.tanpa_browser and not webbrowser.open(url):
        debug.catat("PERINGATAN", "Browser gagal dibuka otomatis. Buka tautan di terminal.")
        print(f"Buka secara manual di browser: {url}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nOpikPun Studio ditutup.")
    finally:
        debug.catat("SERVER", f"Studio ditutup | tugas aktif={KERJA.get('jalan') or '-'}")
        srv.server_close()


if __name__ == "__main__":
    main()
