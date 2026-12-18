#!/usr/bin/env python3
"""efek-lokal.py: pembuat efek suara (SFX) & musik latar lokal 100% offline untuk OpikPun Studio.

Cara kerja:
  1. Mencari dulu berkas audio lokal milik pengguna di:
     - <proyek>/suara/aset-sfx/
     - ~/OpikPun/aset-sfx/  (atau ~/OpikPun/aset-sfx/musik/ untuk musik)
     Jika ada berkas (.wav/.mp3/.ogg/.flac/.m4a) yang namanya cocok dengan kata kunci prompt,
     berkas itu dipakai (dipotong/diulang + fade otomatis sesuai durasi).
  2. Jika tidak ada aset lokal yang cocok, efek dibuat 100% offline dengan sintesis Python + ffmpeg
     (ambience hujan, angin, malam, warung/kota, ruangan, langkah kaki, ketukan pintu, denting mangkuk/sendok,
     motor/klakson, buka paket/kertas, notif HP, whoosh transisi, dentuman dramatis, air, detak, dll.).

Perintah:
  python alat/efek-lokal.py buat <efek.json> [folder-keluar]
  python alat/efek-lokal.py rakit <efek.json> <dialog.wav> <keluar.wav> [--folder suara/efek]
  python alat/efek-lokal.py satu --prompt "hujan gerimis" --durasi 5 --keluar sfx.wav
  python alat/efek-lokal.py musik --gaya "ceria santai" --durasi 20 --keluar musik/o1.mp3
  python alat/efek-lokal.py daftar-aset
"""
import argparse
import array
import json
import math
import pathlib
import random
import re
import subprocess
import sys
import wave

SR = 44100
SR_SYNTH = 22050
HOME = pathlib.Path.home()
ASET_GLOBAL = HOME / "OpikPun" / "aset-sfx"
EKSTENSI_AUDIO = {".wav", ".mp3", ".ogg", ".flac", ".m4a", ".aac"}


def jalan(cmd, timeout=120):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace")
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except Exception as e:
        return 1, str(e)


def pastikan_folder_aset():
    try:
        ASET_GLOBAL.mkdir(parents=True, exist_ok=True)
        (ASET_GLOBAL / "musik").mkdir(exist_ok=True)
        baca = ASET_GLOBAL / "BACA.txt"
        if not baca.exists():
            baca.write_text(
                "Taruh berkas efek suara milikmu (.wav, .mp3, .ogg, .flac) di folder ini.\n"
                "Beri nama berkas sesuai suaranya, misalnya:\n"
                "  hujan-gerimis.mp3\n"
                "  langkah-kaki.wav\n"
                "  ketuk-pintu.wav\n"
                "  warung-ramai.mp3\n"
                "Untuk musik latar lokal (UGC Nara / Dracin), taruh di subfolder musik/.\n"
                "OpikPun Studio otomatis mencocokkan nama berkas sebelum membuat efek secara sintetis.\n",
                encoding="utf-8",
            )
    except OSError:
        pass


def _token(teks: str) -> set:
    return {w for w in re.findall(r"[a-z0-9]+", (teks or "").lower()) if len(w) >= 3}


def cari_aset_lokal(prompt: str, subfolder: str = ""):
    kata = _token(prompt)
    if not kata:
        return None
    akar = [pathlib.Path.cwd() / "suara" / "aset-sfx", ASET_GLOBAL]
    kandidat = []
    for d0 in akar:
        d = d0 / subfolder if subfolder else d0
        try:
            if not d.is_dir():
                continue
            berkas_iter = list(d.rglob("*"))
        except OSError:
            continue
        for f in berkas_iter:
            try:
                if not f.is_file() or f.suffix.lower() not in EKSTENSI_AUDIO:
                    continue
            except OSError:
                continue
            if not subfolder and "musik" in [x.lower() for x in f.relative_to(d0).parts[:-1]]:
                continue
            tf = _token(f.stem)
            irisan = kata & tf
            if irisan:
                skor = len(irisan) * 10 + sum(len(x) for x in irisan)
                kandidat.append((skor, f))
    if not kandidat:
        return None
    kandidat.sort(key=lambda x: x[0], reverse=True)
    return kandidat[0][1]


def olah_aset_ke_wav(src: pathlib.Path, dst: pathlib.Path, durasi: float):
    dst.parent.mkdir(parents=True, exist_ok=True)
    fade_out = max(0.0, durasi - min(0.35, durasi * 0.2))
    fade_in = min(0.15, durasi * 0.15)
    cmd = [
        "ffmpeg", "-nostdin", "-v", "error", "-y",
        "-stream_loop", "-1", "-i", str(src),
        "-t", f"{durasi:.3f}",
        "-ac", "1", "-ar", str(SR),
        "-af", f"afade=t=in:st=0:d={fade_in:.2f},afade=t=out:st={fade_out:.2f}:d={min(0.35, durasi * 0.2):.2f},dynaudnorm=p=0.85",
        "-c:a", "pcm_s16le", str(dst),
    ]
    rc, o = jalan(cmd)
    if rc != 0 or not dst.exists():
        raise RuntimeError(f"Gagal mengolah aset lokal {src.name}: {o[-200:]}")


# ---------------------------------------------------------------- helper sintesis WAV

def _simpan_pcm(samples, keluar: pathlib.Path, sr=SR_SYNTH):
    keluar.parent.mkdir(parents=True, exist_ok=True)
    # Normalisasi lembut agar tidak klip
    puncak = max((abs(x) for x in samples), default=0.0)
    skala = 0.85 / puncak if puncak > 0.85 else (0.75 / puncak if 0.001 < puncak < 0.2 else 1.0)
    arr = array.array("h", (max(-32767, min(32767, int(x * skala * 32767))) for x in samples))
    tmp = keluar.with_suffix(".tmp.wav")
    with wave.open(str(tmp), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(arr.tobytes())
    # Resample bersih ke 44.1kHz
    rc, _ = jalan(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(tmp), "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", str(keluar)])
    tmp.unlink(missing_ok=True)
    if rc != 0 or not keluar.exists():
        raise RuntimeError(f"ffmpeg gagal menyimpan {keluar}")


def _ffmpeg_synth(afilter: str, durasi: float, keluar: pathlib.Path):
    keluar.parent.mkdir(parents=True, exist_ok=True)
    fade_in = min(0.25, durasi * 0.15)
    fade_d = min(0.35, durasi * 0.2)
    fade_st = max(0.0, durasi - fade_d)
    cmd = [
        "ffmpeg", "-nostdin", "-v", "error", "-y",
        "-f", "lavfi", "-i", f"{afilter},atrim=0:{durasi:.3f},afade=t=in:st=0:d={fade_in:.2f},afade=t=out:st={fade_st:.2f}:d={fade_d:.2f}",
        "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", str(keluar),
    ]
    rc, o = jalan(cmd)
    if rc != 0 or not keluar.exists():
        raise RuntimeError(f"ffmpeg sintesis gagal: {o[-250:]}")


# ---------------------------------------------------------------- generator SFX prosedural

def _sfx_langkah(durasi: float, rng: random.Random, keluar: pathlib.Path):
    n = max(1, int(durasi * SR_SYNTH))
    buf = [0.0] * n
    t = 0.12
    idx = 0
    while t < durasi - 0.15:
        off = int(t * SR_SYNTH)
        # Thud tumit + gesekan pasir singkat
        f_thud = rng.uniform(75, 115) * (0.95 if idx % 2 else 1.05)
        amp = rng.uniform(0.55, 0.85)
        l_step = int(0.16 * SR_SYNTH)
        lp = 0.0
        for i in range(min(l_step, n - off)):
            tt = i / SR_SYNTH
            env = math.exp(-tt * 28.0) * math.sin(min(1.0, tt / 0.008) * math.pi * 0.5)
            thud = math.sin(2 * math.pi * f_thud * tt * math.exp(-tt * 4.0)) * env * 0.75
            nz = rng.uniform(-1.0, 1.0)
            lp = lp * 0.72 + nz * 0.28
            grit = (nz - lp) * math.exp(-tt * 38.0) * 0.35
            buf[off + i] += (thud + grit) * amp
        t += rng.uniform(0.46, 0.58)
        idx += 1
    _simpan_pcm(buf, keluar)


def _sfx_pintu(durasi: float, rng: random.Random, keluar: pathlib.Path):
    n = max(1, int(durasi * SR_SYNTH))
    buf = [0.0] * n
    # 3 ketukan kayu resonan
    ketukan = [0.12, 0.42, 0.72]
    for kt in ketukan:
        if kt >= durasi - 0.1:
            break
        off = int(kt * SR_SYNTH)
        f1 = rng.uniform(145, 175)
        f2 = f1 * 2.13
        f3 = f1 * 3.45
        l_k = int(0.22 * SR_SYNTH)
        for i in range(min(l_k, n - off)):
            tt = i / SR_SYNTH
            env = math.exp(-tt * 24.0)
            sig = (0.65 * math.sin(2 * math.pi * f1 * tt) +
                   0.30 * math.sin(2 * math.pi * f2 * tt) * math.exp(-tt * 15.0) +
                   0.15 * math.sin(2 * math.pi * f3 * tt) * math.exp(-tt * 35.0) +
                   0.25 * rng.uniform(-1, 1) * math.exp(-tt * 90.0)) * env
            buf[off + i] += sig * 0.85
    # Klik selot halus di akhir jika durasi cukup
    if durasi > 1.1:
        off = int(1.05 * SR_SYNTH)
        for i in range(min(int(0.18 * SR_SYNTH), n - off)):
            tt = i / SR_SYNTH
            buf[off + i] += (math.sin(2 * math.pi * 620 * tt) * 0.3 + rng.uniform(-1, 1) * 0.4) * math.exp(-tt * 42.0) * 0.5
    _simpan_pcm(buf, keluar)


def _sfx_peralatan(durasi: float, rng: random.Random, keluar: pathlib.Path):
    """Denting mangkuk, sendok, gelas, cawan di warung/dapur."""
    n = max(1, int(durasi * SR_SYNTH))
    buf = [0.0] * n
    t = 0.1
    while t < durasi - 0.25:
        off = int(t * SR_SYNTH)
        f0 = rng.uniform(1750, 2900)
        f1 = f0 * rng.uniform(1.48, 1.72)
        f2 = f0 * rng.uniform(2.3, 2.75)
        amp = rng.uniform(0.35, 0.72)
        l_p = int(0.45 * SR_SYNTH)
        for i in range(min(l_p, n - off)):
            tt = i / SR_SYNTH
            sig = (0.55 * math.sin(2 * math.pi * f0 * tt) * math.exp(-tt * 11.0) +
                   0.35 * math.sin(2 * math.pi * f1 * tt) * math.exp(-tt * 16.0) +
                   0.20 * math.sin(2 * math.pi * f2 * tt) * math.exp(-tt * 24.0)) * min(1.0, tt / 0.002)
            buf[off + i] += sig * amp
        t += rng.uniform(0.35, 0.85)
    _simpan_pcm(buf, keluar)


def _sfx_notif(durasi: float, rng: random.Random, keluar: pathlib.Path):
    n = max(1, int(durasi * SR_SYNTH))
    buf = [0.0] * n
    nada = [(0.05, 880.0), (0.20, 1174.66)]  # A5 -> D6 bersih hangat
    for st, f in nada:
        off = int(st * SR_SYNTH)
        l_n = int(min(0.65, max(0.2, durasi - st)) * SR_SYNTH)
        for i in range(min(l_n, n - off)):
            tt = i / SR_SYNTH
            env = math.exp(-tt * 6.5) * min(1.0, tt / 0.008)
            sig = (0.75 * math.sin(2 * math.pi * f * tt) + 0.22 * math.sin(2 * math.pi * f * 2 * tt) * math.exp(-tt * 10.0)) * env
            buf[off + i] += sig * 0.7
    _simpan_pcm(buf, keluar)


def _sfx_dramatis(durasi: float, rng: random.Random, keluar: pathlib.Path):
    n = max(1, int(durasi * SR_SYNTH))
    buf = [0.0] * n
    fase = 0.0
    lp = 0.0
    for i in range(n):
        t = i / SR_SYNTH
        # Sub-bass pitch drop 105Hz -> 36Hz + tekstur impact rendah
        freq = 36.0 + 69.0 * math.exp(-t * 4.5)
        fase += 2 * math.pi * freq / SR_SYNTH
        env = math.exp(-t * (1.8 / max(0.8, durasi * 0.6))) * min(1.0, t / 0.015)
        nz = rng.uniform(-1.0, 1.0)
        lp = lp * 0.92 + nz * 0.08
        impact = lp * math.exp(-t * 9.0) * 0.65
        buf[i] = (math.sin(fase) * 0.85 + 0.25 * math.sin(fase * 2.0) * math.exp(-t * 5.0) + impact) * env
    _simpan_pcm(buf, keluar)


def _sfx_whoosh(durasi: float, rng: random.Random, keluar: pathlib.Path, logam=False):
    n = max(1, int(durasi * SR_SYNTH))
    buf = [0.0] * n
    y1 = y2 = 0.0
    for i in range(n):
        t = i / SR_SYNTH
        p = t / max(0.05, durasi)
        env = math.sin(math.pi * p) ** 1.6
        # Filter dinamis menyapu frekuensi rendah -> tinggi -> rendah
        alpha = 0.04 + 0.32 * math.sin(math.pi * p)
        nz = rng.uniform(-1.0, 1.0)
        y1 = y1 + alpha * (nz - y1)
        y2 = y2 + (alpha * 0.5) * (y1 - y2)
        bp = (y1 - y2) * 2.8
        ring = 0.0
        if logam:
            ring = (0.35 * math.sin(2 * math.pi * (1900 + 600 * p) * t) + 0.2 * math.sin(2 * math.pi * 3150 * t)) * math.exp(-abs(p - 0.45) * 6.0)
        buf[i] = (bp + ring) * env
    _simpan_pcm(buf, keluar)


def _sfx_paket(durasi: float, rng: random.Random, keluar: pathlib.Path):
    """Kertas / plastik / membuka paket."""
    n = max(1, int(durasi * SR_SYNTH))
    buf = [0.0] * n
    prev = 0.0
    for i in range(n):
        t = i / SR_SYNTH
        # Ledakan kecil beruntun seperti remasan kertas/plastik
        mod = max(0.0, math.sin(2 * math.pi * 3.5 * t) * 0.5 + 0.5)
        mod *= (0.4 + 0.6 * max(0.0, math.sin(2 * math.pi * 11.3 * t + 0.7)))
        env = min(1.0, t / 0.08) * min(1.0, max(0.0, durasi - t) / 0.15)
        nz = rng.uniform(-1.0, 1.0)
        hp = nz - prev * 0.85
        prev = nz
        buf[i] = hp * mod * env * 0.65
    _simpan_pcm(buf, keluar)


def _sfx_kendaraan(durasi: float, rng: random.Random, keluar: pathlib.Path, klakson=False):
    n = max(1, int(durasi * SR_SYNTH))
    buf = [0.0] * n
    fase = 0.0
    lp = 0.0
    for i in range(n):
        t = i / SR_SYNTH
        p = t / max(0.1, durasi)
        env = min(1.0, t / 0.15) * min(1.0, max(0.0, durasi - t) / 0.35)
        if klakson and 0.25 < p < 0.72:
            horn = (0.55 * math.sin(2 * math.pi * 415 * t) + 0.45 * math.sin(2 * math.pi * 523 * t)) * 0.55
        else:
            horn = 0.0
        # Derum mesin melambat
        rpm = 68.0 - 26.0 * p
        fase += 2 * math.pi * rpm / SR_SYNTH
        nz = rng.uniform(-1.0, 1.0)
        lp = lp * 0.88 + nz * 0.12
        eng = (0.5 * math.sin(fase) + 0.3 * math.sin(fase * 2.0) + 0.35 * lp) * (0.85 - 0.35 * p)
        buf[i] = (eng * 0.65 + horn) * env
    _simpan_pcm(buf, keluar)


def _sfx_detak(durasi: float, rng: random.Random, keluar: pathlib.Path, jam=False):
    n = max(1, int(durasi * SR_SYNTH))
    buf = [0.0] * n
    t = 0.05
    step = 0.5 if jam else 0.85
    tick = 0
    while t < durasi - 0.1:
        off = int(t * SR_SYNTH)
        if jam:
            f = 1800.0 if tick % 2 == 0 else 1450.0
            for i in range(min(int(0.04 * SR_SYNTH), n - off)):
                tt = i / SR_SYNTH
                buf[off + i] += math.sin(2 * math.pi * f * tt) * math.exp(-tt * 95.0) * 0.7
        else:
            for dt, f0, amp in ((0.0, 62.0, 0.85), (0.18, 52.0, 0.55)):
                o2 = int((t + dt) * SR_SYNTH)
                for i in range(min(int(0.14 * SR_SYNTH), max(0, n - o2))):
                    tt = i / SR_SYNTH
                    buf[o2 + i] += math.sin(2 * math.pi * f0 * tt) * math.exp(-tt * 22.0) * amp
        t += step
        tick += 1
    _simpan_pcm(buf, keluar)


def buat_satu_sfx(prompt: str, durasi: float, keluar: pathlib.Path, seed: int = 42):
    durasi = max(0.35, min(90.0, float(durasi)))
    aset = cari_aset_lokal(prompt)
    if aset:
        olah_aset_ke_wav(aset, keluar, durasi)
        return f"aset-lokal:{aset.name}"

    p = (prompt or "").lower()
    rng = random.Random(seed)

    # Cocokkan kategori SFX
    if re.search(r"hujan|gerimis|rain|basah", p):
        _ffmpeg_synth("anoisesrc=color=pink:r=44100:a=0.35,bandpass=f=1800:width_type=q:w=0.6,lowpass=f=6200,highpass=f=220", durasi, keluar)
        return "synth:hujan"
    if re.search(r"malam|jangkrik|cricket|night", p):
        _ffmpeg_synth("anoisesrc=color=brown:r=44100:a=0.14,lowpass=f=500,tremolo=f=0.25:d=0.4", durasi, keluar)
        return "synth:malam"
    if re.search(r"angin|wind|gunung|istana|kuil|udara", p):
        _ffmpeg_synth("anoisesrc=color=pink:r=44100:a=0.28,bandpass=f=480:width_type=q:w=1.2,tremolo=f=0.35:d=0.55", durasi, keluar)
        return "synth:angin"
    if re.search(r"langkah|footstep|berjalan|jalan kaki", p):
        _sfx_langkah(durasi, rng, keluar)
        return "synth:langkah"
    if re.search(r"pintu|ketuk|knock|door", p):
        _sfx_pintu(durasi, rng, keluar)
        return "synth:pintu"
    if re.search(r"mangkuk|sendok|piring|gelas|cawan|teh|kopi|bakso|dapur|clink", p):
        _sfx_peralatan(durasi, rng, keluar)
        return "synth:peralatan"
    if re.search(r"notif|ponsel|hp|pesan|dering|bell|lonceng|ring|chime|chat", p):
        _sfx_notif(durasi, rng, keluar)
        return "synth:notif"
    if re.search(r"pedang|sword|slash", p):
        _sfx_whoosh(durasi, rng, keluar, logam=True)
        return "synth:pedang"
    if re.search(r"whoosh|swoosh|transisi|geser|swipe", p):
        _sfx_whoosh(durasi, rng, keluar, logam=False)
        return "synth:whoosh"
    if re.search(r"dentum|boom|impact|dramatis|tegang|kaget|jatuh|brakk|hit|thud", p):
        _sfx_dramatis(durasi, rng, keluar)
        return "synth:dramatis"
    if re.search(r"paket|kertas|plastik|kotak|unbox|buka|rustle", p):
        _sfx_paket(durasi, rng, keluar)
        return "synth:paket"
    if re.search(r"motor|mobil|klakson|kendaraan|kurir|horn|rem|mesin", p):
        _sfx_kendaraan(durasi, rng, keluar, klakson=bool(re.search(r"klakson|horn", p)))
        return "synth:kendaraan"
    if re.search(r"jam|clock|detak|jantung|heartbeat|tick", p):
        _sfx_detak(durasi, rng, keluar, jam=bool(re.search(r"jam|clock|tick", p)))
        return "synth:detak"
    if re.search(r"air|tuang|splash|pour|sungai|ombak", p):
        _ffmpeg_synth("anoisesrc=color=pink:r=44100:a=0.3,bandpass=f=1100:width_type=q:w=0.9,tremolo=f=2.4:d=0.45", durasi, keluar)
        return "synth:air"
    if re.search(r"warung|pasar|jalan|kota|kafe|ramai|crowd|traffic|outdoor|luar", p):
        _ffmpeg_synth("anoisesrc=color=brown:r=44100:a=0.22,bandpass=f=320:width_type=q:w=0.5,tremolo=f=0.4:d=0.25", durasi, keluar)
        return "synth:suasana-kota"

    # Default: ambience ruangan hangat halus
    _ffmpeg_synth("anoisesrc=color=brown:r=44100:a=0.10,lowpass=f=420,highpass=f=60", durasi, keluar)
    return "synth:ruangan"


# ---------------------------------------------------------------- generator musik latar lokal (UGC Nara / Dracin)

def buat_musik_lokal(gaya: str, durasi: float, keluar: pathlib.Path, seed: int = 101):
    durasi = max(4.0, min(120.0, float(durasi)))
    aset = cari_aset_lokal(gaya, subfolder="musik")
    keluar.parent.mkdir(parents=True, exist_ok=True)
    if aset:
        tmp_wav = keluar.with_suffix(".tmp.wav")
        olah_aset_ke_wav(aset, tmp_wav, durasi)
        if keluar.suffix.lower() == ".mp3":
            jalan(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(tmp_wav), "-b:a", "192k", str(keluar)])
            tmp_wav.unlink(missing_ok=True)
        else:
            tmp_wav.replace(keluar)
        return f"aset-lokal:{aset.name}"

    g = (gaya or "").lower()
    rng = random.Random(seed)
    sr = SR_SYNTH
    n = int(durasi * sr)
    buf = [0.0] * n

    # Pilih progresi akor & tempo sesuai gaya (tanpa celah hening di tengah!)
    if re.search(r"dracin|cina|istana|klasik|tradisional|kerajaan|mandarin", g):
        bpm = 84.0
        # Pentatonik D minor / F mayor (D4, F4, G4, A4, C5, D5)
        chords = [[293.66, 349.23, 440.00], [261.63, 329.63, 392.00], [220.00, 293.66, 349.23], [246.94, 329.63, 440.00]]
        melodi = [587.33, 523.25, 440.00, 392.00, 349.23, 440.00, 523.25, 587.33]
        perkusi = False
    elif re.search(r"lembut|kalem|elegan|hangat|romantis|pelan|slow|chill|lofi", g):
        bpm = 92.0
        chords = [[261.63, 329.63, 392.00, 493.88], [220.00, 261.63, 329.63, 392.00],
                  [174.61, 220.00, 261.63, 329.63], [196.00, 246.94, 293.66, 392.00]]
        melodi = [523.25, 659.25, 587.33, 493.88, 440.00, 523.25, 392.00, 440.00]
        perkusi = True
    else:
        # Ceria / OOTD / pop upbeat
        bpm = 114.0
        chords = [[261.63, 329.63, 392.00], [196.00, 246.94, 392.00], [220.00, 261.63, 329.63], [174.61, 220.00, 349.23]]
        melodi = [523.25, 587.33, 659.25, 783.99, 659.25, 587.33, 523.25, 659.25]
        perkusi = True

    beat = 60.0 / bpm
    bar = beat * 4.0

    for i in range(n):
        t = i / sr
        bar_idx = int(t / bar) % len(chords)
        t_bar = t % bar
        t_beat = t % beat
        t_half = t % (beat * 0.5)
        chord = chords[bar_idx]

        # Pad / Rhodes lembut kontinu (menjaga energi merata tanpa bagian kosong)
        pad_env = 0.72 + 0.28 * math.exp(-t_bar * 1.4)
        pad = sum(math.sin(2 * math.pi * f * t) + 0.25 * math.sin(2 * math.pi * f * 2 * t) for f in chord) / len(chord)
        bass_f = chord[0] * 0.5
        bass = math.sin(2 * math.pi * bass_f * t) * (0.45 + 0.45 * math.exp(-t_beat * 5.0))

        # Petikan arpeggio / melodi
        m_idx = int(t / (beat * 0.5)) % len(melodi)
        m_f = melodi[m_idx]
        pluck = (0.7 * math.sin(2 * math.pi * m_f * t) + 0.3 * math.sin(2 * math.pi * m_f * 2 * t)) * math.exp(-t_half * 9.5)

        drum = 0.0
        if perkusi:
            # Kick di ketukan 1 & 3, shaker lembut di setiap setengah ketukan
            b_no = int(t / beat) % 4
            if b_no in (0, 2) and t_beat < 0.14:
                kf = 48.0 + 75.0 * math.exp(-t_beat * 32.0)
                drum += math.sin(2 * math.pi * kf * t_beat) * math.exp(-t_beat * 18.0) * 0.48
            if t_half < 0.035:
                drum += rng.uniform(-1.0, 1.0) * math.exp(-t_half * 90.0) * 0.14

        fade = min(1.0, t / 0.35) * min(1.0, max(0.0, durasi - t) / 0.75)
        buf[i] = (pad * 0.36 * pad_env + bass * 0.34 + pluck * 0.24 + drum) * fade

    tmp_wav = keluar.with_suffix(".musik.tmp.wav")
    _simpan_pcm(buf, tmp_wav, sr=sr)
    if keluar.suffix.lower() == ".mp3":
        rc, o = jalan(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(tmp_wav), "-b:a", "192k", str(keluar)])
        tmp_wav.unlink(missing_ok=True)
        if rc != 0 or not keluar.exists():
            raise RuntimeError(f"ffmpeg gagal mengubah musik ke mp3: {o[-200:]}")
    else:
        tmp_wav.replace(keluar)
    return "synth:musik-lokal"


# ---------------------------------------------------------------- subperintah CLI

def _muat_daftar_efek(efek_json: pathlib.Path) -> list:
    raw = json.loads(efek_json.read_text(encoding="utf-8"))
    if isinstance(raw, list):
        items = raw
    elif isinstance(raw, dict):
        items = raw.get("efek") or raw.get("sfx") or raw.get("items") or []
    else:
        items = []
    hasil = []
    for idx, x in enumerate(items):
        if not isinstance(x, dict):
            continue
        eid = str(x.get("id") or x.get("nama") or f"sfx_{idx:02d}")
        aman = re.sub(r"[^A-Za-z0-9_-]+", "_", eid).strip("_") or f"sfx_{idx:02d}"
        prompt = str(x.get("prompt") or x.get("ket") or x.get("deskripsi") or x.get("nama") or "suasana ruangan")
        dur = float(x.get("durasi") or x.get("lama") or x.get("duration") or 2.0)
        mulai = float(x.get("mulai") or x.get("t") or x.get("start") or 0.0)
        vol = float(x.get("volume") if x.get("volume") is not None else (x.get("db") if x.get("db") is not None else -15.0))
        berkas = x.get("berkas") or x.get("file") or f"{aman}.wav"
        hasil.append({"id": aman, "prompt": prompt, "durasi": dur, "mulai": mulai, "volume": vol, "berkas": berkas})
    return hasil


def cmd_buat(args):
    pastikan_folder_aset()
    efek_json = pathlib.Path(args.efek_json)
    out_dir = pathlib.Path(args.folder)
    out_dir.mkdir(parents=True, exist_ok=True)
    items = _muat_daftar_efek(efek_json)
    ringkas = []
    for idx, it in enumerate(items):
        target = pathlib.Path(it["berkas"])
        if not target.is_absolute() and len(target.parts) == 1:
            target = out_dir / target.name
        sumber = buat_satu_sfx(it["prompt"], it["durasi"], target, seed=100 + idx * 17)
        ringkas.append(f"{it['id']}({sumber})")
    print(f"OK efek lokal dibuat: {len(items)} berkas di {out_dir} [{', '.join(ringkas[:8])}]")


def cmd_rakit(args):
    efek_json = pathlib.Path(args.efek_json)
    dialog_wav = pathlib.Path(args.dialog)
    keluar = pathlib.Path(args.keluar)
    out_dir = pathlib.Path(args.folder)
    keluar.parent.mkdir(parents=True, exist_ok=True)

    items = _muat_daftar_efek(efek_json)
    inputs = ["-i", str(dialog_wav)]
    filter_parts = ["[0:a]aresample=44100,aformat=channel_layouts=mono[dlg]"]
    mix_labels = ["[dlg]"]

    idx_in = 1
    for it in items:
        f = pathlib.Path(it["berkas"])
        if not f.exists():
            f = out_dir / f.name
        if not f.exists():
            f = out_dir / f"{it['id']}.wav"
        if not f.exists():
            continue
        inputs += ["-i", str(f)]
        delay_ms = max(0, int(round(it["mulai"] * 1000)))
        vol_db = max(-36.0, min(6.0, float(it["volume"])))
        lbl = f"[s{idx_in}]"
        filter_parts.append(f"[{idx_in}:a]aresample=44100,aformat=channel_layouts=mono,volume={vol_db:.1f}dB,adelay={delay_ms}|{delay_ms}{lbl}")
        mix_labels.append(lbl)
        idx_in += 1

    if len(mix_labels) == 1:
        cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(dialog_wav), "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", str(keluar)]
    else:
        filter_parts.append(f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=2:normalize=0,alimiter=limit=0.95[out]")
        cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(filter_parts),
               "-map", "[out]", "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", str(keluar)]

    rc, o = jalan(cmd, timeout=180)
    if rc != 0 or not keluar.exists():
        sys.exit("GAGAL merakit dialog + efek lokal: " + o[-300:])
    print(f"OK rakit audio lokal: {keluar} ({len(mix_labels) - 1} efek dicampur)")


def cmd_satu(args):
    pastikan_folder_aset()
    sumber = buat_satu_sfx(args.prompt, args.durasi, pathlib.Path(args.keluar))
    print(f"OK efek dibuat: {args.keluar} ({sumber})")


def cmd_musik(args):
    pastikan_folder_aset()
    sumber = buat_musik_lokal(args.gaya, args.durasi, pathlib.Path(args.keluar), seed=args.seed)
    print(f"OK musik lokal dibuat: {args.keluar} ({sumber})")


def cmd_daftar_aset(_args):
    pastikan_folder_aset()
    berkas = []
    for d in (pathlib.Path.cwd() / "suara" / "aset-sfx", ASET_GLOBAL):
        try:
            if d.is_dir():
                for f in sorted(d.rglob("*")):
                    if f.is_file() and f.suffix.lower() in EKSTENSI_AUDIO:
                        berkas.append(str(f))
        except OSError:
            continue
    print(json.dumps({"folder_global": str(ASET_GLOBAL), "berkas": berkas}, indent=2, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser(description="Pembuat efek suara & musik latar lokal (offline) untuk OpikPun Studio")
    sub = ap.add_subparsers(dest="aksi", required=True)

    p1 = sub.add_parser("buat", help="Buat semua berkas SFX dari efek.json")
    p1.add_argument("efek_json")
    p1.add_argument("folder", nargs="?", default="suara/efek")
    p1.set_defaults(fn=cmd_buat)

    p2 = sub.add_parser("rakit", help="Campur dialog.wav dan semua SFX dari efek.json")
    p2.add_argument("efek_json")
    p2.add_argument("dialog")
    p2.add_argument("keluar")
    p2.add_argument("--folder", default="suara/efek")
    p2.set_defaults(fn=cmd_rakit)

    p3 = sub.add_parser("satu", help="Buat satu berkas SFX")
    p3.add_argument("--prompt", required=True)
    p3.add_argument("--durasi", type=float, default=2.5)
    p3.add_argument("--keluar", required=True)
    p3.set_defaults(fn=cmd_satu)

    p4 = sub.add_parser("musik", help="Buat satu musik latar instrumental lokal")
    p4.add_argument("--gaya", default="ceria santai")
    p4.add_argument("--durasi", type=float, default=20.0)
    p4.add_argument("--keluar", required=True)
    p4.add_argument("--seed", type=int, default=101)
    p4.set_defaults(fn=cmd_musik)

    p5 = sub.add_parser("daftar-aset", help="Lihat daftar berkas SFX lokal pengguna")
    p5.set_defaults(fn=cmd_daftar_aset)

    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
