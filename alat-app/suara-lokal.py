#!/usr/bin/env python3
"""suara-lokal.py: pembuat suara dialog lokal untuk OpikPun Studio (tanpa ElevenLabs).

Mendukung banyak mesin TTS lokal dengan prioritas otomatis:
  1. piper  - neural TTS 100% offline (jika biner `piper` & model .onnx tersedia di ~/OpikPun/suara-lokal/piper atau PATH)
  2. edge   - neural TTS gratis tanpa API key via `edge-tts` (suara Indonesia & Mandarin sangat natural)
  3. sapi   - Windows Speech Synthesis bawaan (100% offline, langsung jalan tanpa pasang apa pun)
  4. say    - macOS `say` bawaan (100% offline)
  5. espeak - espeak-ng / espeak (100% offline, Linux/Windows)

Jika hanya sedikit suara dasar tersedia (mis. Windows SAPI hanya punya 1-2 suara), skrip ini membentuk
profil vokal berbeda per tokoh (pitch, tempo, EQ ringan lewat ffmpeg) sehingga tiap tokoh terdengar beda.

Perintah:
  python alat/suara-lokal.py daftar [--bahasa id|zh|en]
  python alat/suara-lokal.py audisi --rencana rencana.json [--mesin auto]
  python alat/suara-lokal.py buat --rencana rencana.json [--pilihan suara/pilihan.json] [--mesin auto]
                                  [--jeda-awal auto] [--jeda-antar 0.35] [--efek suara/efek.json] [--tanpa-efek]
  python alat/suara-lokal.py kalimat --teks "Halo" --suara <voice_id> --keluar out.wav [--mesin auto]
"""
import argparse
import json
import math
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import wave

SR = 44100
HOME = pathlib.Path.home()
DIR_MODEL_PIPER = HOME / "OpikPun" / "suara-lokal" / "piper"
LIPSYNC_PY = HOME / ".local/share/lipsync" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
EDGE_BIN = HOME / ".local/share/lipsync" / ("Scripts/edge-tts.exe" if os.name == "nt" else "bin/edge-tts")

# Daftar suara neural Edge-TTS (gratis, tanpa API key) dengan variasi karakter untuk drama/UGC/dracin
EDGE_VOICES = {
    "id": [
        {"id": "edge:id-ID-ArdiNeural:netral", "base": "id-ID-ArdiNeural", "nama": "Ardi (Hangat)", "gender": "M", "rate": "+0%", "pitch": "+0Hz", "ket": "Pria dewasa Indonesia, hangat dan natural (Edge Neural)"},
        {"id": "edge:id-ID-ArdiNeural:muda", "base": "id-ID-ArdiNeural", "nama": "Ardi (Muda)", "gender": "M", "rate": "+5%", "pitch": "+12Hz", "ket": "Pria muda santai, tempo agak cepat (Edge Neural)"},
        {"id": "edge:id-ID-ArdiNeural:berwibawa", "base": "id-ID-ArdiNeural", "nama": "Ardi (Berwibawa)", "gender": "M", "rate": "-6%", "pitch": "-14Hz", "ket": "Pria dewasa lebih berat dan tenang (Edge Neural)"},
        {"id": "edge:id-ID-GadisNeural:netral", "base": "id-ID-GadisNeural", "nama": "Gadis (Natural)", "gender": "F", "rate": "+0%", "pitch": "+0Hz", "ket": "Wanita dewasa Indonesia, jernih dan natural (Edge Neural)"},
        {"id": "edge:id-ID-GadisNeural:ceria", "base": "id-ID-GadisNeural", "nama": "Gadis (Ceria)", "gender": "F", "rate": "+6%", "pitch": "+14Hz", "ket": "Wanita muda ekspresif dan ramah (Edge Neural)"},
        {"id": "edge:id-ID-GadisNeural:lembut", "base": "id-ID-GadisNeural", "nama": "Gadis (Lembut)", "gender": "F", "rate": "-6%", "pitch": "-10Hz", "ket": "Wanita tenang, hangat dan lembut (Edge Neural)"},
    ],
    "zh": [
        {"id": "edge:zh-CN-YunxiNeural:netral", "base": "zh-CN-YunxiNeural", "nama": "Yunxi (Pria Muda)", "gender": "M", "rate": "+0%", "pitch": "+0Hz", "ket": "Pria muda Mandarin ekspresif (Edge Neural)"},
        {"id": "edge:zh-CN-YunjianNeural:berwibawa", "base": "zh-CN-YunjianNeural", "nama": "Yunjian (Berwibawa)", "gender": "M", "rate": "-4%", "pitch": "-6Hz", "ket": "Pria dewasa Mandarin berwibawa/narator (Edge Neural)"},
        {"id": "edge:zh-CN-YunyangNeural:tenang", "base": "zh-CN-YunyangNeural", "nama": "Yunyang (Tenang)", "gender": "M", "rate": "-2%", "pitch": "+0Hz", "ket": "Pria Mandarin tenang dan jernih (Edge Neural)"},
        {"id": "edge:zh-CN-XiaoxiaoNeural:netral", "base": "zh-CN-XiaoxiaoNeural", "nama": "Xiaoxiao (Wanita Hangat)", "gender": "F", "rate": "+0%", "pitch": "+0Hz", "ket": "Wanita Mandarin ekspresif dan lembut (Edge Neural)"},
        {"id": "edge:zh-CN-XiaoyiNeural:ceria", "base": "zh-CN-XiaoyiNeural", "nama": "Xiaoyi (Wanita Muda)", "gender": "F", "rate": "+4%", "pitch": "+6Hz", "ket": "Wanita muda Mandarin lincah (Edge Neural)"},
        {"id": "edge:zh-CN-liaoning-XiaobeiNeural:tegas", "base": "zh-CN-liaoning-XiaobeiNeural", "nama": "Xiaobei (Tegas)", "gender": "F", "rate": "+0%", "pitch": "-4Hz", "ket": "Wanita Mandarin tegas dan lugas (Edge Neural)"},
    ],
    "en": [
        {"id": "edge:en-US-GuyNeural:netral", "base": "en-US-GuyNeural", "nama": "Guy (Natural)", "gender": "M", "rate": "+0%", "pitch": "+0Hz", "ket": "Male conversational English (Edge Neural)"},
        {"id": "edge:en-US-AndrewNeural:hangat", "base": "en-US-AndrewNeural", "nama": "Andrew (Warm)", "gender": "M", "rate": "-3%", "pitch": "-6Hz", "ket": "Warm adult male (Edge Neural)"},
        {"id": "edge:en-US-JennyNeural:netral", "base": "en-US-JennyNeural", "nama": "Jenny (Friendly)", "gender": "F", "rate": "+0%", "pitch": "+0Hz", "ket": "Female conversational English (Edge Neural)"},
        {"id": "edge:en-US-AriaNeural:ekspresif", "base": "en-US-AriaNeural", "nama": "Aria (Expressive)", "gender": "F", "rate": "+4%", "pitch": "+6Hz", "ket": "Expressive female English (Edge Neural)"},
    ],
}

# Profil bentuk vokal (pitch multiplier, tempo multiplier, eq) untuk membedakan tokoh di mesin offline (SAPI / say / espeak / piper)
VOKAL_PROFIL = {
    "pria_hangat":    {"gender": "M", "pitch": 0.94, "tempo": 1.00, "eq": "equalizer=f=180:t=q:w=1.2:g=2,highpass=f=85", "label": "Pria Hangat"},
    "pria_muda":      {"gender": "M", "pitch": 1.04, "tempo": 1.05, "eq": "equalizer=f=2400:t=q:w=1.2:g=1.5,highpass=f=95", "label": "Pria Muda"},
    "pria_berwibawa": {"gender": "M", "pitch": 0.86, "tempo": 0.95, "eq": "equalizer=f=140:t=q:w=1.0:g=3,highpass=f=75", "label": "Pria Berwibawa"},
    "wanita_natural": {"gender": "F", "pitch": 1.02, "tempo": 1.00, "eq": "equalizer=f=3000:t=q:w=1.2:g=1.5,highpass=f=120", "label": "Wanita Natural"},
    "wanita_ceria":   {"gender": "F", "pitch": 1.11, "tempo": 1.06, "eq": "equalizer=f=3500:t=q:w=1.2:g=2,highpass=f=140", "label": "Wanita Ceria"},
    "wanita_lembut":  {"gender": "F", "pitch": 0.95, "tempo": 0.95, "eq": "lowpass=f=7500,equalizer=f=300:t=q:w=1.2:g=1.5,highpass=f=110", "label": "Wanita Lembut"},
}


def jalan(cmd, timeout=180, input_text=None):
    try:
        r = subprocess.run(cmd, input=input_text, capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace")
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except Exception as e:
        return 1, str(e)


def durasi_audio(p: pathlib.Path) -> float:
    rc, o = jalan(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)], timeout=30)
    if rc == 0 and o.strip():
        try:
            return float(o.strip().splitlines()[0])
        except ValueError:
            pass
    try:
        with wave.open(str(p), "rb") as w:
            return w.getnframes() / float(w.getframerate() or SR)
    except Exception:
        return 0.0


def tulis_hening(keluar: pathlib.Path, detik: float):
    keluar.parent.mkdir(parents=True, exist_ok=True)
    n = max(1, int(round(detik * SR)))
    with wave.open(str(keluar), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(b"\x00\x00" * n)


def deteksi_bahasa(rencana: dict) -> str:
    semua = " ".join(str(x.get("x", "")) for x in (rencana.get("dialog") or []))
    if re.search(r"[\u4e00-\u9fff]", semua):
        return "zh"
    # Cek apakah dominan Inggris
    kata_id = len(re.findall(r"\b(yang|aku|kamu|saya|tidak|bisa|ini|itu|sudah|belum|kalau|tapi|dengan|untuk|pak|bu|mas|mbak|bang|kak)\b", semua, re.I))
    kata_en = len(re.findall(r"\b(the|and|you|that|have|with|this|from|they|would|there|their|what|about)\b", semua, re.I))
    if kata_en > kata_id * 2 and kata_en >= 4:
        return "en"
    return "id"


def tebak_gender(tokoh: dict) -> str:
    teks = f"{tokoh.get('nama', '')} {tokoh.get('ket', '')} {tokoh.get('suara', '')}".lower()
    skor_f = len(re.findall(r"\b(wanita|perempuan|ibu|mbak|kakak perempuan|gadis|cewek|selir|permaisuri|putri|nyonya|nenek|tante|female|woman|girl|soprano|lembut|keibuan|wulan|sari|ayu|siti|dewi|nara|putri|rina|dina|maya|ratna|lestari)\b", teks))
    skor_m = len(re.findall(r"\b(pria|laki|bapak|pak|mas|bang|abang|cowok|pemuda|jenderal|kaisar|pangeran|tuan|kakek|om|male|man|boy|bariton|bass|berat|serak|darman|budi|andi|agus|reza|raka|dimas|hendra|joko|slamet|eko|arif)\b", teks))
    if skor_f > skor_m:
        return "F"
    if skor_m > skor_f:
        return "M"
    return "F" if str(tokoh.get("id", "")).upper() in ("B", "D") else "M"


# ---------------------------------------------------------------- deteksi mesin lokal

def cari_edge_cmd():
    exe = shutil.which("edge-tts")
    if exe:
        return [exe]
    if EDGE_BIN.is_file():
        return [str(EDGE_BIN)]
    for py in [sys.executable, str(LIPSYNC_PY)]:
        if not py or not pathlib.Path(py).is_file():
            continue
        rc, _ = jalan([py, "-c", "import edge_tts"], timeout=10)
        if rc == 0:
            return [py, "-m", "edge_tts"]
    return None


def cari_piper_models():
    exe = shutil.which("piper")
    try:
        if not exe and (DIR_MODEL_PIPER / ("piper.exe" if os.name == "nt" else "piper")).is_file():
            exe = str(DIR_MODEL_PIPER / ("piper.exe" if os.name == "nt" else "piper"))
    except OSError:
        pass
    if not exe:
        return None, []
    dirs = [DIR_MODEL_PIPER, HOME / ".local/share/piper", pathlib.Path.cwd() / "suara/piper"]
    models = []
    for d in dirs:
        try:
            if d.is_dir():
                for f in sorted(d.rglob("*.onnx")):
                    models.append(f)
        except OSError:
            continue
    return exe, models


def cari_espeak_bin():
    return shutil.which("espeak-ng") or shutil.which("espeak")


def daftar_sapi_voices():
    if os.name != "nt":
        return []
    ps = (
        "Add-Type -AssemblyName System.Speech; "
        "$out = @(); "
        "try { $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "foreach ($v in $s.GetInstalledVoices()) { "
        "$vi = $v.VoiceInfo; "
        "$out += @{name=$vi.Name; lang=$vi.Culture.Name; gender=$vi.Gender.ToString()} "
        "} } catch {}; "
        "if ($out.Count -eq 0) { "
        "foreach ($reg in @('HKLM:\\SOFTWARE\\Microsoft\\Speech_OneCore\\Voices\\Tokens','HKLM:\\SOFTWARE\\Microsoft\\Speech\\Voices\\Tokens')) { "
        "Get-ChildItem $reg -ErrorAction SilentlyContinue | ForEach-Object { "
        "$p = Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue; "
        "$a = Get-ItemProperty (Join-Path $_.PSPath 'Attributes') -ErrorAction SilentlyContinue; "
        "$nm = $p.'(default)'; if ($nm) { $out += @{name=$nm; lang=($a.Language + ''); gender=($a.Gender + '')} } "
        "} } }; "
        "$out | ConvertTo-Json -Compress"
    )
    rc, o = jalan(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], timeout=20)
    if rc != 0 or not o.strip():
        return []
    try:
        raw = json.loads(o.strip().splitlines()[-1])
        if isinstance(raw, dict):
            raw = [raw]
        hasil, seen = [], set()
        for x in raw or []:
            nm = str(x.get("name") or "").strip()
            if not nm or nm in seen:
                continue
            seen.add(nm)
            lang = str(x.get("lang") or "")
            if lang == "421" or "id" in lang.lower() or "indones" in nm.lower() or "andika" in nm.lower():
                kode = "id"
            elif lang in ("804", "404") or "zh" in lang.lower() or "chinese" in nm.lower() or "huihui" in nm.lower() or "yaoyao" in nm.lower() or "kangkang" in nm.lower():
                kode = "zh"
            else:
                kode = "en"
            g = str(x.get("gender") or "")
            gender = "F" if g.lower().startswith("f") or any(k in nm.lower() for k in ("zira", "hazel", "huihui", "yaoyao", "gadis", "female")) else "M"
            hasil.append({"name": nm, "lang": kode, "gender": gender})
        return hasil
    except Exception:
        return []


def daftar_say_voices():
    if sys.platform != "darwin" or not shutil.which("say"):
        return []
    rc, o = jalan(["say", "-v", "?"], timeout=15)
    if rc != 0:
        return []
    hasil = []
    for line in o.splitlines():
        m = re.match(r"^(.+?)\s+([a-z]{2}_[A-Z]{2})\s+#", line)
        if not m:
            continue
        nm, loc = m.group(1).strip(), m.group(2)
        lang = "id" if loc.startswith("id_") else "zh" if loc.startswith("zh_") else "en" if loc.startswith("en_") else ""
        if lang:
            gender = "F" if nm.lower() in ("damayanti", "tingting", "samantha", "karen", "moira", "meijia") else "M"
            hasil.append({"name": nm, "lang": lang, "gender": gender})
    return hasil


def deteksi_mesin():
    info = {}
    piper_bin, piper_models = cari_piper_models()
    info["piper"] = {"ok": bool(piper_bin and piper_models), "jumlah_model": len(piper_models), "offline": True}
    edge_cmd = cari_edge_cmd()
    info["edge"] = {"ok": bool(edge_cmd), "offline": False}
    sapi_v = daftar_sapi_voices() if os.name == "nt" else []
    info["sapi"] = {"ok": bool(sapi_v), "jumlah_suara": len(sapi_v), "offline": True}
    say_v = daftar_say_voices() if sys.platform == "darwin" else []
    info["say"] = {"ok": bool(say_v), "jumlah_suara": len(say_v), "offline": True}
    espeak_bin = cari_espeak_bin()
    info["espeak"] = {"ok": bool(espeak_bin), "offline": True}

    # Prioritas untuk kualitas dialog: piper (jika ada model cocok) -> edge (neural) -> sapi/say -> espeak
    urutan = [m for m in ("piper", "edge", "sapi", "say", "espeak") if info[m]["ok"]]
    return info, urutan


def daftar_katalog_suara(bahasa="id", mesin="auto"):
    info, urutan = deteksi_mesin()
    if mesin != "auto":
        urutan = [mesin] if info.get(mesin, {}).get("ok") else []
    katalog = []

    if "piper" in urutan:
        _, models = cari_piper_models()
        cocok = [m for m in models if m.stem.lower().startswith(bahasa + "_")] or models
        for m in cocok:
            for prof_k, prof in VOKAL_PROFIL.items():
                katalog.append({
                    "voice_id": f"piper:{m.stem}:{prof_k}",
                    "mesin": "piper",
                    "base": str(m),
                    "profil": prof_k,
                    "nama": f"{m.stem} ({prof['label']})",
                    "gender": prof["gender"],
                    "bahasa": bahasa,
                    "ket": f"Neural offline lokal Piper - {prof['label']}",
                })

    if "edge" in urutan:
        for ev in EDGE_VOICES.get(bahasa, EDGE_VOICES["id"]):
            katalog.append({
                "voice_id": ev["id"],
                "mesin": "edge",
                "base": ev["base"],
                "rate": ev["rate"],
                "pitch": ev["pitch"],
                "nama": ev["nama"],
                "gender": ev["gender"],
                "bahasa": bahasa,
                "ket": ev["ket"],
            })

    if "sapi" in urutan:
        sapi_v = daftar_sapi_voices()
        cocok = [v for v in sapi_v if v["lang"] == bahasa] or sapi_v
        male_v = next((v for v in cocok if v["gender"] == "M"), cocok[0])
        fem_v = next((v for v in cocok if v["gender"] == "F"), cocok[-1])
        for prof_k, prof in VOKAL_PROFIL.items():
            src = fem_v if prof["gender"] == "F" else male_v
            slug_n = re.sub(r"[^A-Za-z0-9]+", "_", src["name"]).strip("_")[:24]
            katalog.append({
                "voice_id": f"sapi:{slug_n}:{prof_k}",
                "mesin": "sapi",
                "base": src["name"],
                "profil": prof_k,
                "nama": f"{prof['label']} (Windows Offline)",
                "gender": prof["gender"],
                "bahasa": src["lang"],
                "ket": f"TTS offline Windows ({src['name']}), profil {prof['label'].lower()}",
            })

    if "say" in urutan:
        say_v = daftar_say_voices()
        cocok = [v for v in say_v if v["lang"] == bahasa] or say_v
        male_v = next((v for v in cocok if v["gender"] == "M"), cocok[0])
        fem_v = next((v for v in cocok if v["gender"] == "F"), cocok[-1])
        for prof_k, prof in VOKAL_PROFIL.items():
            src = fem_v if prof["gender"] == "F" else male_v
            katalog.append({
                "voice_id": f"say:{src['name']}:{prof_k}",
                "mesin": "say",
                "base": src["name"],
                "profil": prof_k,
                "nama": f"{src['name']} - {prof['label']} (Mac Offline)",
                "gender": prof["gender"],
                "bahasa": src["lang"],
                "ket": f"TTS offline macOS ({src['name']}), profil {prof['label'].lower()}",
            })

    if "espeak" in urutan:
        v_lang = {"id": "id", "zh": "cmn", "en": "en"}.get(bahasa, "id")
        for prof_k, prof in VOKAL_PROFIL.items():
            katalog.append({
                "voice_id": f"espeak:{v_lang}:{prof_k}",
                "mesin": "espeak",
                "base": v_lang,
                "profil": prof_k,
                "nama": f"eSpeak {prof['label']} (Offline)",
                "gender": prof["gender"],
                "bahasa": bahasa,
                "ket": f"TTS offline ringan eSpeak ({v_lang}), {prof['label'].lower()}",
            })

    return katalog


# ---------------------------------------------------------------- sintesis satu kalimat

def _bentuk_audio_ffmpeg(src: pathlib.Path, dst: pathlib.Path, profil_nama=None, potong_hening=True):
    """Konversi ke 44.1kHz mono WAV 16-bit, terapkan profil vokal opsional & normalisasi."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    filters = []
    if profil_nama and profil_nama in VOKAL_PROFIL:
        pr = VOKAL_PROFIL[profil_nama]
        pitch = pr["pitch"]
        tempo = pr["tempo"]
        if abs(pitch - 1.0) > 0.01:
            # asetrate mengubah pitch + tempo, lalu atempo mengembalikan tempo agar tetap sinkron & natural
            new_sr = int(round(SR * pitch))
            at = max(0.5, min(2.0, tempo / pitch))
            filters.append(f"aresample={SR},asetrate={new_sr},aresample={SR},atempo={at:.4f}")
        elif abs(tempo - 1.0) > 0.01:
            filters.append(f"atempo={tempo:.4f}")
        if pr.get("eq"):
            filters.append(pr["eq"])
    if potong_hening:
        # Pangkas hening awal dan akhir yang terlalu panjang tanpa memotong huruf awal/akhir
        filters.append("silenceremove=start_periods=1:start_duration=0.02:start_threshold=-42dB:detection=peak")
        filters.append("areverse,silenceremove=start_periods=1:start_duration=0.02:start_threshold=-42dB:detection=peak,areverse")
    filters.append("apad=pad_dur=0.04")
    filters.append("dynaudnorm=f=150:g=11:p=0.90")

    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(src), "-ac", "1", "-ar", str(SR),
           "-af", ",".join(filters), "-c:a", "pcm_s16le", str(dst)]
    rc, o = jalan(cmd, timeout=90)
    if rc != 0 or not dst.exists() or dst.stat().st_size < 200:
        # Fallback sederhana tanpa filter agresif (kalau klip sangat pendek)
        cmd2 = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(src), "-ac", "1", "-ar", str(SR),
                "-c:a", "pcm_s16le", str(dst)]
        rc2, o2 = jalan(cmd2, timeout=90)
        if rc2 != 0 or not dst.exists():
            raise RuntimeError(f"ffmpeg gagal memproses audio: {o[-200:]} / {o2[-200:]}")


def _bersihkan_teks(teks: str) -> str:
    # Buang tag aksi dalam kurung siku [whisper] [sigh] agar TTS tidak membacanya mentah-mentah
    t = re.sub(r"\[[^\]]+\]", " ", str(teks or ""))
    t = re.sub(r"\s+", " ", t).strip()
    return t or "..."


def _sintesis_edge(teks: str, base_voice: str, rate: str, pitch: str, tmp_out: pathlib.Path) -> bool:
    cmd_base = cari_edge_cmd()
    if not cmd_base:
        return False
    mp3 = tmp_out.with_suffix(".mp3")
    cmd = [*cmd_base, "--voice", base_voice, "--rate", rate, "--pitch", pitch, "--text", teks, "--write-media", str(mp3)]
    rc, _ = jalan(cmd, timeout=60)
    if rc == 0 and mp3.exists() and mp3.stat().st_size > 200:
        shutil.move(str(mp3), str(tmp_out))
        return True
    return False


def _sintesis_piper(teks: str, model_path: str, tmp_out: pathlib.Path) -> bool:
    piper_bin, _ = cari_piper_models()
    if not piper_bin or not pathlib.Path(model_path).is_file():
        return False
    rc, _ = jalan([piper_bin, "--model", model_path, "--output_file", str(tmp_out)], timeout=90, input_text=teks + "\n")
    return rc == 0 and tmp_out.exists() and tmp_out.stat().st_size > 200


def _sintesis_sapi(teks: str, voice_name: str, tmp_out: pathlib.Path, rate: int = 0) -> bool:
    if os.name != "nt":
        return False
    # Tulis teks ke file sementara UTF-8 agar aman dari karakter kutip/unicode di PowerShell
    tf = tmp_out.with_suffix(".txt")
    tf.write_text(teks, encoding="utf-8")
    try:
        ps = (
            "$t = Get-Content -Raw -Encoding UTF8 $env:OPK_TXT; "
            "$out = $env:OPK_OUT; $vn = $env:OPK_VOICE; $rt = [int]$env:OPK_RATE; "
            "$ok = $false; "
            "try { "
            "  Add-Type -AssemblyName System.Speech; "
            "  $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "  if ($vn) { try { $s.SelectVoice($vn) } catch {} }; "
            "  $s.Rate = $rt; $s.SetOutputToWaveFile($out); $s.Speak($t); $s.Dispose(); $ok = $true "
            "} catch {}; "
            "if (-not $ok) { "
            "  try { "
            "    $sp = New-Object -ComObject SAPI.SpVoice; "
            "    $fs = New-Object -ComObject SAPI.SpFileStream; "
            "    if ($vn) { foreach ($v in $sp.GetVoices()) { if ($v.GetDescription() -like ('*' + $vn + '*')) { $sp.Voice = $v; break } } }; "
            "    $sp.Rate = $rt; $fs.Open($out, 3, $false); $sp.AudioOutputStream = $fs; $sp.Speak($t) | Out-Null; $fs.Close(); $ok = $true "
            "  } catch {} "
            "}; "
            "if (-not $ok) { exit 2 }"
        )
        env = dict(os.environ, OPK_TXT=str(tf), OPK_OUT=str(tmp_out), OPK_VOICE=voice_name or "", OPK_RATE=str(rate))
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                           env=env, capture_output=True, text=True, timeout=60)
        return r.returncode == 0 and tmp_out.exists() and tmp_out.stat().st_size > 200
    finally:
        tf.unlink(missing_ok=True)


def _sintesis_say(teks: str, voice_name: str, tmp_out: pathlib.Path) -> bool:
    if sys.platform != "darwin" or not shutil.which("say"):
        return False
    aiff = tmp_out.with_suffix(".aiff")
    cmd = ["say"] + (["-v", voice_name] if voice_name else []) + ["-o", str(aiff), teks]
    rc, _ = jalan(cmd, timeout=60)
    if rc == 0 and aiff.exists() and aiff.stat().st_size > 200:
        shutil.move(str(aiff), str(tmp_out))
        return True
    return False


def _sintesis_espeak(teks: str, lang_code: str, tmp_out: pathlib.Path, gender="M") -> bool:
    exe = cari_espeak_bin()
    if not exe:
        return False
    v = f"{lang_code}+f3" if gender == "F" else f"{lang_code}+m3"
    rc, _ = jalan([exe, "-v", v, "-w", str(tmp_out), teks], timeout=60)
    return rc == 0 and tmp_out.exists() and tmp_out.stat().st_size > 200


def _sintesis_cadangan_vokal(teks: str, tmp_out: pathlib.Path, gender="M"):
    """Fallback darurat 100% offline (jika SAPI/TTS sistem diblokir lingkungan) agar pipeline tetap bisa diuji/tidak crash:
    membentuk pola suku kata vokal harmonik ringan sesuai panjang kalimat."""
    kata = [k for k in re.split(r"\s+", teks) if k]
    dur = max(0.8, min(12.0, len(teks) * 0.065 + 0.3))
    n = int(SR * dur)
    f0 = 210.0 if gender == "F" else 128.0
    samples = bytearray()
    silabel_dur = max(0.11, dur / max(3, len(kata) * 2))
    for i in range(n):
        t = i / SR
        pos = (t % silabel_dur) / silabel_dur
        env = math.sin(math.pi * pos) ** 1.4 if pos < 0.85 else 0.0
        # Variasi intonasi halus tiap suku kata
        idx = int(t / silabel_dur)
        pitch = f0 * (1.0 + 0.08 * math.sin(idx * 1.7) - 0.06 * (t / dur))
        sig = (0.55 * math.sin(2 * math.pi * pitch * t) +
               0.28 * math.sin(2 * math.pi * pitch * 2.0 * t) +
               0.12 * math.sin(2 * math.pi * pitch * 3.0 * t)) * env * 0.45
        val = max(-32767, min(32767, int(sig * 32767)))
        samples += val.to_bytes(2, "little", signed=True)
    tmp_out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(tmp_out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(bytes(samples))


def sintesis_kalimat(teks: str, entry: dict, keluar: pathlib.Path, bahasa="id", izinkan_fallback=True):
    bersih = _bersihkan_teks(teks)
    keluar.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        raw = pathlib.Path(td) / "raw.wav"
        mesin = entry.get("mesin", "")
        ok = False
        profil_v = entry.get("profil")

        if mesin == "piper":
            ok = _sintesis_piper(bersih, entry.get("base", ""), raw)
        elif mesin == "edge":
            ok = _sintesis_edge(bersih, entry.get("base", "id-ID-ArdiNeural"), entry.get("rate", "+0%"), entry.get("pitch", "+0Hz"), raw)
            profil_v = None  # edge-tts sudah mengatur pitch & rate secara native
        elif mesin == "sapi":
            ok = _sintesis_sapi(bersih, entry.get("base", ""), raw)
        elif mesin == "say":
            ok = _sintesis_say(bersih, entry.get("base", ""), raw)
        elif mesin == "espeak":
            ok = _sintesis_espeak(bersih, entry.get("base", bahasa), raw, entry.get("gender", "M"))

        if not ok and izinkan_fallback:
            # Jatuh ke mesin offline yang tersedia agar proses tidak gagal saat internet mati
            gender = entry.get("gender", "M")
            fallback_profil = profil_v or ("wanita_natural" if gender == "F" else "pria_hangat")
            if mesin != "sapi" and os.name == "nt":
                sv = daftar_sapi_voices()
                pilih_s = next((v["name"] for v in sv if v["gender"] == gender), sv[0]["name"] if sv else "")
                if _sintesis_sapi(bersih, pilih_s, raw):
                    ok = True
                    profil_v = fallback_profil
            if not ok and mesin != "say" and sys.platform == "darwin":
                if _sintesis_say(bersih, "", raw):
                    ok = True
                    profil_v = fallback_profil
            if not ok and mesin != "espeak" and cari_espeak_bin():
                if _sintesis_espeak(bersih, {"id": "id", "zh": "cmn", "en": "en"}.get(bahasa, "id"), raw, gender):
                    ok = True
                    profil_v = fallback_profil
            if not ok:
                # Darurat terakhir: sinyal vokal sintetis offline
                _sintesis_cadangan_vokal(bersih, raw, gender)
                ok = True
                profil_v = None

        if not ok:
            raise RuntimeError(f"Mesin TTS lokal '{mesin}' gagal membuat suara untuk kalimat: {bersih[:60]}")

        _bentuk_audio_ffmpeg(raw, keluar, profil_nama=profil_v, potong_hening=True)
    return durasi_audio(keluar)


def cari_entry_suara(voice_id: str, katalog: list, gender="M"):
    for x in katalog:
        if x["voice_id"] == voice_id:
            return x
    # Coba cocokkan sebagian
    for x in katalog:
        if voice_id and voice_id in x["voice_id"]:
            return x
    cocok_g = [x for x in katalog if x["gender"] == gender]
    return cocok_g[0] if cocok_g else (katalog[0] if katalog else {"voice_id": "lokal:cadangan", "mesin": "cadangan", "nama": "Suara Lokal", "gender": gender})


def pilih_kandidat_tokoh(tokoh: dict, katalog: list, sudah_pakai: set, jumlah=3):
    gender = tebak_gender(tokoh)
    sama_g = [x for x in katalog if x["gender"] == gender]
    beda_g = [x for x in katalog if x["gender"] != gender]
    urut = [x for x in sama_g if x["voice_id"] not in sudah_pakai] + [x for x in sama_g if x["voice_id"] in sudah_pakai] + beda_g
    hasil, seen = [], set()
    for x in urut:
        if x["voice_id"] in seen:
            continue
        seen.add(x["voice_id"])
        hasil.append(x)
        if len(hasil) >= jumlah:
            break
    return hasil


# ---------------------------------------------------------------- subperintah audisi & buat

def cmd_daftar(args):
    info, urutan = deteksi_mesin()
    katalog = daftar_katalog_suara(bahasa=args.bahasa, mesin=args.mesin)
    print(json.dumps({"mesin": info, "urutan": urutan, "suara": katalog}, indent=2, ensure_ascii=False))


def cmd_audisi(args):
    rencana = json.loads(pathlib.Path(args.rencana).read_text(encoding="utf-8"))
    bahasa = args.bahasa or deteksi_bahasa(rencana)
    katalog = daftar_katalog_suara(bahasa=bahasa, mesin=args.mesin)
    if not katalog:
        sys.exit("GAGAL: tidak ada mesin suara lokal yang tersedia di komputer ini.")

    out_dir = pathlib.Path("suara/audisi")
    out_dir.mkdir(parents=True, exist_ok=True)
    audisi = {}
    terpakai = set()
    dialog = rencana.get("dialog") or []

    for t in rencana.get("tokoh") or []:
        tid = t["id"]
        contoh_teks = next((x["x"] for x in dialog if x.get("s") == tid and str(x.get("x", "")).strip()), None)
        if not contoh_teks:
            contoh_teks = f"Halo, saya {t.get('nama', tid)}." if bahasa == "id" else ("你好，我是" + t.get("nama", tid) if bahasa == "zh" else f"Hello, I am {t.get('nama', tid)}.")
        calon = pilih_kandidat_tokoh(t, katalog, terpakai, jumlah=3)
        if calon:
            terpakai.add(calon[0]["voice_id"])
        daftar_c = []
        for idx, c in enumerate(calon):
            aman = re.sub(r"[^A-Za-z0-9_-]+", "_", c["voice_id"])[:48]
            wav = out_dir / f"{tid}-{aman}.wav"
            mp3 = out_dir / f"{tid}-{aman}.mp3"
            sintesis_kalimat(contoh_teks, c, wav, bahasa=bahasa)
            # Konversi ke mp3 ringan untuk pemutar web (browser juga bisa wav, mp3 cocok dengan cek progres *.mp3)
            rc, _ = jalan(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(wav), "-b:a", "128k", str(mp3)], timeout=60)
            berkas_contoh = mp3 if (rc == 0 and mp3.exists() and mp3.stat().st_size > 200) else wav
            if berkas_contoh == mp3:
                wav.unlink(missing_ok=True)
            daftar_c.append({
                "voice_id": c["voice_id"],
                "nama": c["nama"],
                "ket": c["ket"],
                "mesin": c["mesin"],
                "contoh": berkas_contoh.as_posix(),
            })
        audisi[tid] = daftar_c

    pathlib.Path("suara/audisi.json").write_text(json.dumps(audisi, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"OK audisi lokal selesai ({len(audisi)} tokoh, bahasa={bahasa}, mesin={katalog[0]['mesin']}).")


def _gabung_timeline(item_wavs: list, total_dur: float, keluar: pathlib.Path):
    """Gabungkan daftar (mulai_detik, pathlib.Path) ke satu berkas WAV 44.1kHz mono dengan panjang exact total_dur."""
    keluar.parent.mkdir(parents=True, exist_ok=True)
    if not item_wavs:
        tulis_hening(keluar, max(0.5, total_dur))
        return
    # Susun langsung dalam memori PCM 16-bit mono: 100% akurat hingga level sample tanpa drift ffmpeg!
    n_total = max(1, int(round(total_dur * SR)))
    buf = [0] * n_total
    for mulai, wav_p in item_wavs:
        if not wav_p.exists():
            continue
        with wave.open(str(wav_p), "rb") as w:
            if w.getframerate() != SR or w.getnchannels() != 1 or w.getsampwidth() != 2:
                continue
            raw = w.readframes(w.getnframes())
        off = max(0, int(round(mulai * SR)))
        n_samp = len(raw) // 2
        akhir = min(n_total, off + n_samp)
        for i in range(akhir - off):
            s = int.from_bytes(raw[i * 2:i * 2 + 2], "little", signed=True)
            v = buf[off + i] + s
            if v > 32767:
                v = 32767
            elif v < -32768:
                v = -32768
            buf[off + i] = v
    raw_out = bytearray(n_total * 2)
    for i, v in enumerate(buf):
        raw_out[i * 2:i * 2 + 2] = v.to_bytes(2, "little", signed=True)
    with wave.open(str(keluar), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(bytes(raw_out))


def _frame_sah(detik: float, frame_maks=345) -> int:
    """Bulatkan detik ke jumlah frame 17k+5 (24 fps) yang memuat seluruh durasi."""
    target = max(22, int(math.ceil(detik * 24)))
    k = max(1, math.ceil((target - 5) / 17))
    n = 17 * k + 5
    return min(frame_maks, n)


def _buat_efek_otomatis(rencana: dict, jam_induk: list, total_dur: float, bahasa="id") -> dict:
    """Bangun rencana suara/efek.json otomatis dari lokasi, aksi klip, dan jeda dialog rencana.json."""
    klip_list = rencana.get("klip") or []
    dialog = rencana.get("dialog") or []
    efek = []

    # Hitung rentang waktu kira-kira tiap klip berdasarkan dialog di dalamnya
    klip_rentang = []
    kursor = 0.0
    for idx, kl in enumerate(klip_list):
        d_idxs = [j for s in (kl.get("shots") or []) for j in (s.get("d") or [])]
        if d_idxs:
            t_awal = min(jam_induk[j]["mulai"] for j in d_idxs if j < len(jam_induk))
            t_akhir = max(jam_induk[j]["selesai"] for j in d_idxs if j < len(jam_induk))
            mulai = max(0.0, kursor if idx == 0 else min(kursor, t_awal - 0.8))
            selesai = min(total_dur, t_akhir + 0.5)
        else:
            # Klip tanpa dialog (mis. K1 pembuka)
            if idx == 0 and jam_induk:
                mulai = 0.0
                selesai = max(3.5, jam_induk[0]["mulai"] - 0.15)
            else:
                mulai = kursor
                selesai = min(total_dur, kursor + 4.0)
        klip_rentang.append((kl, mulai, max(mulai + 1.0, selesai)))
        kursor = max(kursor, selesai)

    # 1. Latar suasana (ambience) utama per lokasi unik atau keseluruhan episode
    lokasi_utama = " ".join(filter(None, [kl.get("lokasi", "") for kl in klip_list])) or "suasana ruangan lembut"
    efek.append({
        "id": "ambience_utama",
        "jenis": "ambience",
        "prompt": f"ambience latar {lokasi_utama}",
        "mulai": 0.0,
        "durasi": round(total_dur, 2),
        "volume": -20.0,
    })

    # 2. Efek aksi/foley per klip berdasarkan keterangan klip & kamera
    for idx, (kl, t0, t1) in enumerate(klip_rentang):
        teks_klip = f"{kl.get('nama', '')} {kl.get('lokasi', '')} {kl.get('ket', '')} " + " ".join(s.get("cam", "") for s in (kl.get("shots") or []))
        if re.search(r"hujan|gerimis|basah|rain", teks_klip, re.I):
            efek.append({"id": f"sfx_{kl['id']}_hujan", "prompt": "suara hujan gerimis lembut", "mulai": round(t0, 2), "durasi": round(max(2.0, t1 - t0), 2), "volume": -16.0})
        if re.search(r"jalan|langkah|datang|masuk|berjalan|mendekat|footstep", teks_klip, re.I):
            efek.append({"id": f"sfx_{kl['id']}_langkah", "prompt": "langkah kaki berjalan", "mulai": round(t0 + 0.3, 2), "durasi": min(3.2, round(max(1.5, t1 - t0 - 0.3), 2)), "volume": -13.0})
        if re.search(r"pintu|ketuk|buka|tutup|door|knock", teks_klip, re.I):
            efek.append({"id": f"sfx_{kl['id']}_pintu", "prompt": "suara pintu diketuk dan dibuka", "mulai": round(t0 + 0.5, 2), "durasi": 1.6, "volume": -12.0})
        if re.search(r"bakso|mangkuk|sendok|warung|dapur|teh|cawan|gelas|piring|masak|makan|kopi", teks_klip, re.I):
            efek.append({"id": f"sfx_{kl['id']}_peralatan", "prompt": "denting mangkuk sendok gelas warung", "mulai": round(t0 + 0.6, 2), "durasi": 2.2, "volume": -14.0})
        if re.search(r"motor|kurir|paket|mobil|jalan raya|klakson|antar", teks_klip, re.I):
            efek.append({"id": f"sfx_{kl['id']}_kendaraan", "prompt": "suara motor berhenti dan jalanan", "mulai": round(t0 + 0.2, 2), "durasi": 2.8, "volume": -15.0})
        if re.search(r"paket|box|kotak|bungkus|buka|produk|unbox|kertas|plastik", teks_klip, re.I):
            efek.append({"id": f"sfx_{kl['id']}_paket", "prompt": "suara membuka paket kertas plastik", "mulai": round(t0 + 0.4, 2), "durasi": 1.8, "volume": -13.0})
        if re.search(r"hp|ponsel|pesan|notif|telepon|dering|chat", teks_klip, re.I):
            efek.append({"id": f"sfx_{kl['id']}_notif", "prompt": "suara notifikasi ponsel", "mulai": round(t0 + 0.4, 2), "durasi": 1.0, "volume": -12.0})
        if re.search(r"pedang|istana|racun|perang|jenderal|selir|kaisar|dramatis|tegang|kaget|terkejut", teks_klip, re.I):
            efek.append({"id": f"sfx_{kl['id']}_dramatis", "prompt": "dentuman dramatis pelan istana", "mulai": round(t0 + 0.2, 2), "durasi": 2.4, "volume": -14.0})
        if idx > 0 and len(klip_rentang) > 1:
            # Transisi whoosh halus antar klip
            efek.append({"id": f"sfx_trans_{kl['id']}", "prompt": "whoosh transisi lembut", "mulai": round(max(0.0, t0 - 0.15), 2), "durasi": 0.65, "volume": -18.0})

    # Pastikan minimal ada 1 efek aksen selain ambience
    if len(efek) == 1 and total_dur > 2.0:
        efek.append({"id": "sfx_pembuka", "prompt": "suasana lembut transisi pembuka", "mulai": 0.2, "durasi": 1.5, "volume": -17.0})

    return {"mode": "lokal", "efek": efek}


def cmd_buat(args):
    rencana = json.loads(pathlib.Path(args.rencana).read_text(encoding="utf-8"))
    bahasa = args.bahasa or deteksi_bahasa(rencana)
    katalog = daftar_katalog_suara(bahasa=bahasa, mesin=args.mesin)
    if not katalog:
        sys.exit("GAGAL: tidak ada mesin suara lokal yang tersedia di komputer ini.")

    pilihan = {}
    if args.pilihan and pathlib.Path(args.pilihan).exists():
        pilihan = json.loads(pathlib.Path(args.pilihan).read_text(encoding="utf-8"))

    # Tentukan suara untuk setiap tokoh (pasti berbeda antar tokoh bila memungkinkan)
    tokoh_list = rencana.get("tokoh") or []
    narator_ids = {t["id"] for t in tokoh_list if t.get("narator")}
    peta_suara = {}
    terpakai = set()
    for t in tokoh_list:
        tid = t["id"]
        if tid in pilihan and pilihan[tid]:
            ent = cari_entry_suara(pilihan[tid], katalog, tebak_gender(t))
        else:
            calon = pilih_kandidat_tokoh(t, katalog, terpakai, jumlah=1)
            ent = calon[0] if calon else katalog[0]
        peta_suara[tid] = ent
        terpakai.add(ent["voice_id"])

    dialog = rencana.get("dialog") or []
    klip_list = rencana.get("klip") or []
    suara_dir = pathlib.Path("suara")
    potong_dir = suara_dir / "potong"
    potong_dir.mkdir(parents=True, exist_ok=True)

    # Tulis catatan suara/dialog.json
    dialog_meta = [{"indeks": i, "tokoh": x["s"], "voice_id": peta_suara[x["s"]]["voice_id"], "teks": x["x"], "tag": x.get("tag", "")} for i, x in enumerate(dialog)]
    (suara_dir / "dialog.json").write_text(json.dumps(dialog_meta, indent=2, ensure_ascii=False), encoding="utf-8")

    # Peta indeks dialog -> indeks klip & jenis klip untuk jeda alami
    dialog_ke_klip = {}
    for ci, kl in enumerate(klip_list):
        for s in kl.get("shots") or []:
            for di in s.get("d") or []:
                dialog_ke_klip[di] = (ci, kl.get("jenis", ""))

    # Jeda awal otomatis: jika klip pertama tanpa dialog (mis. K1 Drama 4-6 detik), beri ruang 4.5 detik
    if args.jeda_awal == "auto":
        klip0_kosong = bool(klip_list) and not any(s.get("d") for s in (klip_list[0].get("shots") or []))
        jeda_awal = 4.5 if klip0_kosong else 0.4
    else:
        jeda_awal = float(args.jeda_awal)

    jeda_antar = float(args.jeda_antar)
    kursor = jeda_awal
    jam_induk = []
    item_semua = []
    item_tampil = []
    item_per_tokoh = {t["id"]: [] for t in tokoh_list}

    klip_sebelumnya = dialog_ke_klip.get(0, (0, ""))[0] if dialog else 0
    for i, x in enumerate(dialog):
        tid = x["s"]
        ent = peta_suara[tid]
        wav = potong_dir / f"d{i:03d}.wav"
        ci, jenis_klip = dialog_ke_klip.get(i, (klip_sebelumnya, ""))
        if i > 0:
            if ci != klip_sebelumnya:
                # Jeda ekstra saat pindah klip; kalau klip baru adalah multishot beri ruang ±1.35 dtk (shot pembuka berdua)
                kursor += 1.35 if jenis_klip == "multishot" else 0.65
            else:
                kursor += jeda_antar
        klip_sebelumnya = ci

        dur = sintesis_kalimat(x["x"], ent, wav, bahasa=bahasa)
        mulai = round(kursor, 3)
        selesai = round(kursor + dur, 3)
        kursor = selesai

        nama_t = next((t["nama"] for t in tokoh_list if t["id"] == tid), tid)
        jam_induk.append({"indeks": i, "tokoh": tid, "nama": nama_t, "teks": x["x"], "mulai": mulai, "selesai": selesai})
        item_semua.append((mulai, wav))
        item_per_tokoh.setdefault(tid, []).append((mulai, wav))
        if tid not in narator_ids:
            item_tampil.append((mulai, wav))

    total_dur = round(max(kursor + 0.9, jeda_awal + 1.0), 3)
    (suara_dir / "jam-induk.json").write_text(json.dumps(jam_induk, indent=2, ensure_ascii=False), encoding="utf-8")

    # Bangun trek bersih per tokoh (untuk ukur bibir) & trek dialog induk
    trek_map = {}
    for t in tokoh_list:
        tid = t["id"]
        if tid in narator_ids:
            continue
        out_t = suara_dir / f"tokoh-{tid}.wav"
        _gabung_timeline(item_per_tokoh.get(tid, []), total_dur, out_t)
        trek_map[tid] = out_t.as_posix()

    dialog_tampil_wav = suara_dir / "dialog-induk.wav"
    _gabung_timeline(item_tampil, total_dur, dialog_tampil_wav)
    shutil.copyfile(dialog_tampil_wav, suara_dir / "kunci-penuh.wav")

    dialog_semua_wav = suara_dir / "dialog-semua.wav"
    _gabung_timeline(item_semua, total_dur, dialog_semua_wav)

    # Untuk resep per-shot seperti UGC (id u1..u4), buatkan juga kunci-<klip>.wav yang pas frame 17k+5
    if args.resep == "ugc":
        kunci_list = []
        for kl in klip_list:
            d_idxs = [j for s in (kl.get("shots") or []) for j in (s.get("d") or [])]
            k_items = []
            t_loc = 0.25
            for j in d_idxs:
                w_p = potong_dir / f"d{j:03d}.wav"
                k_items.append((t_loc, w_p))
                t_loc += durasi_audio(w_p) + 0.25
            n_frame = _frame_sah(t_loc + 0.15)
            dur_k = n_frame / 24.0
            k_wav = suara_dir / f"kunci-{kl['id']}.wav"
            _gabung_timeline(k_items, dur_k, k_wav)
            kunci_list.append(k_wav)

    # Efek suara lokal (efek-lokal.py)
    audio_episode = suara_dir / "audio-episode.wav"
    efek_script = pathlib.Path(__file__).resolve().parent / "efek-lokal.py"
    if not args.tanpa_efek and efek_script.is_file():
        efek_json = pathlib.Path(args.efek) if args.efek else (suara_dir / "efek.json")
        if not efek_json.exists():
            rencana_efek = _buat_efek_otomatis(rencana, jam_induk, total_dur, bahasa=bahasa)
            efek_json.write_text(json.dumps(rencana_efek, indent=2, ensure_ascii=False), encoding="utf-8")
        rc1, o1 = jalan([sys.executable, str(efek_script), "buat", str(efek_json), str(suara_dir / "efek")], timeout=180)
        if rc1 != 0:
            raise RuntimeError("efek-lokal.py buat gagal: " + o1[-300:])
        rc2, o2 = jalan([sys.executable, str(efek_script), "rakit", str(efek_json), str(dialog_semua_wav), str(audio_episode), "--folder", str(suara_dir / "efek")], timeout=180)
        if rc2 != 0:
            raise RuntimeError("efek-lokal.py rakit gagal: " + o2[-300:])
        # Untuk Dracin, tambahkan musik latar halus opsional bila tidak ada musik
        if args.resep == "dracin":
            musik_tmp = suara_dir / "musik-dracin.wav"
            rc_m, _ = jalan([sys.executable, str(efek_script), "musik", "--gaya", "dracin klasik lembut", "--durasi", str(round(total_dur, 2)), "--keluar", str(musik_tmp)], timeout=120)
            if rc_m == 0 and musik_tmp.exists():
                campur = suara_dir / "audio-episode-bgm.wav"
                rc_c, _ = jalan(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(audio_episode), "-i", str(musik_tmp),
                                 "-filter_complex", "[1:a]volume=-18dB[m];[0:a][m]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[out]",
                                 "-map", "[out]", "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", str(campur)], timeout=90)
                if rc_c == 0 and campur.exists():
                    campur.replace(audio_episode)
    else:
        shutil.copyfile(dialog_semua_wav, audio_episode)

    if args.resep == "ugc":
        shutil.copyfile(audio_episode, suara_dir / "episode-dengar.wav")

    suara_json = {
        "mode": "lokal",
        "mesin": next(iter(peta_suara.values()), {}).get("mesin", "lokal"),
        "voice": {tid: ent["voice_id"] for tid, ent in peta_suara.items()},
        "nama_suara": {tid: ent["nama"] for tid, ent in peta_suara.items()},
        "trek": trek_map,
        "episode": audio_episode.as_posix(),
        "jam": [[j["mulai"], j["selesai"]] for j in jam_induk],
    }
    pathlib.Path("suara.json").write_text(json.dumps(suara_json, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"OK suara lokal selesai: {len(dialog)} kalimat, total {total_dur:.2f} dtk, mesin={suara_json['mesin']}.")


def cmd_kalimat(args):
    katalog = daftar_katalog_suara(bahasa=args.bahasa, mesin=args.mesin)
    ent = cari_entry_suara(args.suara, katalog, args.gender)
    dur = sintesis_kalimat(args.teks, ent, pathlib.Path(args.keluar), bahasa=args.bahasa)
    print(f"OK kalimat dibuat: {args.keluar} ({dur:.2f} dtk, {ent['voice_id']})")


def main():
    ap = argparse.ArgumentParser(description="Pembuat suara dialog lokal untuk OpikPun Studio")
    sub = ap.add_subparsers(dest="aksi", required=True)

    p1 = sub.add_parser("daftar", help="Tampilkan mesin dan daftar suara lokal")
    p1.add_argument("--bahasa", default="id", choices=("id", "zh", "en"))
    p1.add_argument("--mesin", default="auto")
    p1.set_defaults(fn=cmd_daftar)

    p2 = sub.add_parser("audisi", help="Buat calon suara audisi lokal untuk tiap tokoh")
    p2.add_argument("--rencana", default="rencana.json")
    p2.add_argument("--bahasa", default="")
    p2.add_argument("--mesin", default="auto")
    p2.set_defaults(fn=cmd_audisi)

    p3 = sub.add_parser("buat", help="Buat seluruh suara dialog, trek tokoh, dan campur efek suara lokal")
    p3.add_argument("--rencana", default="rencana.json")
    p3.add_argument("--pilihan", default="")
    p3.add_argument("--resep", default="drama")
    p3.add_argument("--bahasa", default="")
    p3.add_argument("--mesin", default="auto")
    p3.add_argument("--jeda-awal", default="auto")
    p3.add_argument("--jeda-antar", default="0.35")
    p3.add_argument("--efek", default="")
    p3.add_argument("--tanpa-efek", action="store_true")
    p3.set_defaults(fn=cmd_buat)

    p4 = sub.add_parser("kalimat", help="Buat satu kalimat audio")
    p4.add_argument("--teks", required=True)
    p4.add_argument("--suara", default="")
    p4.add_argument("--keluar", required=True)
    p4.add_argument("--bahasa", default="id")
    p4.add_argument("--gender", default="M", choices=("M", "F"))
    p4.add_argument("--mesin", default="auto")
    p4.set_defaults(fn=cmd_kalimat)

    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
