#!/usr/bin/env python3
"""vast_aman.py: lapisan anti-gagal untuk alat/vast.py (gzip, baca bertahap, retry IncompleteRead/jaringan,
cache template ComfyUI, dan cegah sewa ganda saat sambungan putus di tengah PUT /asks)."""
import gzip, http.client, json, os, pathlib, socket, ssl, sys, time, urllib.error, urllib.parse, urllib.request

CACHE_FILE = pathlib.Path.home() / "OpikPun" / ".vast_comfy_template.json"
CACHE_TTL = 24 * 3600
TRANSIENT_HTTP = (408, 425, 429, 500, 502, 503, 504, 520, 521, 522, 524)


def _decode_body(raw: bytes, encoding: str) -> str:
    if not raw:
        return ""
    enc = (encoding or "").lower()
    if "gzip" in enc or raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    return raw.decode("utf-8", errors="replace")


def _read_all(resp, chunk_size=65536) -> bytes:
    """Baca isi respons per potongan; kalau server memutus lebih awal (IncompleteRead),
    lempar ulang dengan data parsialnya supaya pemanggil bisa mencoba parse atau retry."""
    buf = bytearray()
    while True:
        try:
            chunk = resp.read(chunk_size)
        except http.client.IncompleteRead as e:
            if e.partial:
                buf.extend(e.partial)
            raise http.client.IncompleteRead(bytes(buf), e.expected)
        if not chunk:
            break
        buf.extend(chunk)
    return bytes(buf)


def _try_parse_json(raw: bytes, encoding: str):
    if not raw:
        return {}
    t = _decode_body(raw, encoding)
    return json.loads(t) if t.strip() else {}


def pasang(ns: dict):
    """Perkuat fungsi api, template_comfy, cmd_sewa, dan cmd_tunggu pada modul vast.py (tanpa mengubah konstanta resep)."""
    kunci = ns["kunci"]
    API = ns["API"]
    API1 = ns.get("API1", "https://console.vast.ai/api/v1")
    LABEL = ns.get("LABEL", "opikpun-ai")
    DISK_GB = ns.get("DISK_GB", 80)
    IMAGE = ns.get("IMAGE", "vastai/comfy:v0.49.0-cuda-13.2-py312")

    def api_aman(metode, jalur, data=None, ulang=6, dasar=None, timeout=90):
        url = (dasar or API) + jalur
        body_bytes = None if data is None else json.dumps(data).encode("utf-8")
        terakhir = None
        for i in range(ulang):
            headers = {
                "Authorization": "Bearer " + kunci(),
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Accept-Encoding": "gzip",
                "Connection": "close",
                "User-Agent": "opikpun-studio/2.7",
            }
            req = urllib.request.Request(url, method=metode, data=body_bytes, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    enc = r.headers.get("Content-Encoding", "")
                    try:
                        raw = _read_all(r)
                    except http.client.IncompleteRead as e:
                        # Kadang Content-Length server meleset sedikit padahal JSON sudah utuh
                        try:
                            return _try_parse_json(e.partial, enc)
                        except Exception:
                            raise e
                    return _try_parse_json(raw, enc)
            except urllib.error.HTTPError as e:
                try:
                    raw_err = e.read()
                    badan = _decode_body(raw_err, e.headers.get("Content-Encoding", ""))[:400]
                except Exception:
                    badan = ""
                if e.code in TRANSIENT_HTTP and i < ulang - 1:
                    time.sleep(min(20, 2 * (i + 1)))
                    continue
                if e.code in (401, 403) or "auth_error" in badan or "Invalid user key" in badan:
                    sys.exit(
                        "DITOLAK: kunci API vast.ai salah, sudah dihapus, atau tidak punya izin. Buat kunci baru di vast.ai -> Keys -> API Keys, "
                        "simpan lagi ke ~/.vast_api_key, lalu ulangi: python3 alat/vast.py cek"
                    )
                sys.exit(f"GAGAL vast.ai {metode} {jalur} ({e.code}): {badan}")
            except (
                http.client.IncompleteRead,
                http.client.HTTPException,
                urllib.error.URLError,
                TimeoutError,
                socket.timeout,
                ssl.SSLError,
                OSError,
                json.JSONDecodeError,
                gzip.BadGzipFile,
                EOFError,
            ) as e:
                terakhir = e
                if i < ulang - 1:
                    time.sleep(min(20, 2 * (i + 1)))
                    continue
                sys.exit(f"GAGAL tersambung ke vast.ai ({metode} {jalur}) setelah {ulang}x coba: {terakhir}")

    def _baca_cache_template():
        try:
            if CACHE_FILE.is_file():
                d = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
                if d.get("hash_id") and (time.time() - float(d.get("ts", 0))) < CACHE_TTL:
                    return d["hash_id"]
        except Exception:
            pass
        return None

    def _simpan_cache_template(hash_id: str):
        try:
            CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
            tmp = CACHE_FILE.with_suffix(".tmp")
            tmp.write_text(json.dumps({"hash_id": hash_id, "ts": time.time()}), encoding="utf-8")
            tmp.replace(CACHE_FILE)
        except Exception:
            pass

    def template_comfy_aman(paksa_segar=False):
        if not paksa_segar:
            cached = _baca_cache_template()
            if cached:
                return cached
        # Saring langsung di server (creator_id resmi 62897) agar payload hanya beberapa KB, bukan 3,6 MB
        kandidat_filter = (
            {"name": {"eq": "ComfyUI"}, "creator_id": {"eq": 62897}},
            {"name": {"eq": "ComfyUI"}},
        )
        for flt in kandidat_filter:
            try:
                L = api_aman("GET", "/template/?select_filters=" + urllib.parse.quote(json.dumps(flt)), ulang=5).get("templates", [])
                L = [x for x in L if x.get("creator_id") == 62897 and x.get("image") == "vastai/comfy"]
                if L:
                    h = max(L, key=lambda x: x.get("created_at") or 0)["hash_id"]
                    _simpan_cache_template(h)
                    return h
            except SystemExit:
                if flt is kandidat_filter[-1]:
                    raise
        sys.exit("Template ComfyUI resmi vast.ai tidak ketemu")

    def _daftar_pod_aman():
        return api_aman("GET", "/instances/", dasar=API1, ulang=5).get("instances", [])

    def cmd_sewa_aman(a):
        if "--ya" not in a:
            sys.exit("BERBAYAR: tanya pemilik dulu (sebut $/jam-nya), lalu ulangi dengan --ya")
        maks_jam = ns.get("MAKS_JAM", 0.13)
        gpu_label = ns.get("GPU", "GPU")
        maks = float(a[a.index("--maks") + 1]) if "--maks" in a else maks_jam
        pilih = [int(x) for i, x in enumerate(a) if x.isdigit() and (i == 0 or a[i - 1] != "--maks")]
        calon = pilih or [x["id"] for x in ns["tawaran"]() if x["dph_total"] <= maks]
        if not calon:
            sys.exit(f"Tidak ada {gpu_label} di bawah ${maks:.2f}/jam sekarang")

        # Catat pod yang sudah ada sebelum sewa: jika PUT putus di tengah jalan, kita cek akun agar tidak menyewa ganda
        try:
            pod_sebelum = {x["id"] for x in _daftar_pod_aman()}
        except SystemExit:
            pod_sebelum = set()

        th = template_comfy_aman()
        for oid in calon[:5]:
            payload = json.dumps({
                "client_id": "me",
                "template_hash_id": th,
                "image": ns.get("IMAGE", IMAGE),
                "disk": ns.get("DISK_GB", DISK_GB),
                "label": ns.get("LABEL", LABEL),
            }).encode("utf-8")

            berhasil_baca = None
            pindah_tawaran = False
            for coba in range(3):
                req = urllib.request.Request(
                    f"{API}/asks/{oid}/",
                    method="PUT",
                    headers={
                        "Authorization": "Bearer " + kunci(),
                        "Content-Type": "application/json",
                        "Accept": "application/json",
                        "Accept-Encoding": "gzip",
                        "Connection": "close",
                        "User-Agent": "opikpun-studio/2.7",
                    },
                    data=payload,
                )
                try:
                    with urllib.request.urlopen(req, timeout=90) as r:
                        enc = r.headers.get("Content-Encoding", "")
                        raw = _read_all(r)
                        berhasil_baca = _try_parse_json(raw, enc)
                    break
                except urllib.error.HTTPError as e:
                    try:
                        badan = _decode_body(e.read(), e.headers.get("Content-Encoding", ""))[:300]
                    except Exception:
                        badan = ""
                    if "insufficient_credit" in badan:
                        sys.exit("KREDIT HABIS: pemilik isi dulu di cloud.vast.ai -> Billing -> Add Credit (minimal $5).")
                    if "no_such_ask" in badan or "not available" in badan or "already" in badan.lower():
                        print(f"tawaran {oid} keburu diambil orang, coba berikutnya")
                        pindah_tawaran = True
                        break
                    if e.code == 400 and "template" in badan.lower() and coba == 0:
                        # Cache template mungkin kedaluwarsa: segarkan sekali
                        th = template_comfy_aman(paksa_segar=True)
                        payload = json.dumps({
                            "client_id": "me",
                            "template_hash_id": th,
                            "image": ns.get("IMAGE", IMAGE),
                            "disk": ns.get("DISK_GB", DISK_GB),
                            "label": ns.get("LABEL", LABEL),
                        }).encode("utf-8")
                        continue
                    if e.code in TRANSIENT_HTTP and coba < 2:
                        time.sleep(3 * (coba + 1))
                        continue
                    sys.exit(f"GAGAL menyewa {oid} ({e.code}): {badan}")
                except (
                    http.client.IncompleteRead,
                    http.client.HTTPException,
                    urllib.error.URLError,
                    TimeoutError,
                    socket.timeout,
                    ssl.SSLError,
                    OSError,
                    json.JSONDecodeError,
                    gzip.BadGzipFile,
                    EOFError,
                ) as e:
                    # Cek dulu apakah pod sebenarnya sudah terbuat di akun vast.ai
                    time.sleep(3)
                    try:
                        baru = [
                            x for x in _daftar_pod_aman()
                            if x.get("id") not in pod_sebelum and x.get("label") == ns.get("LABEL", LABEL)
                        ]
                        if baru:
                            pid_baru = baru[0]["id"]
                            print(f"DISEWA: id_pod {pid_baru} (tawaran {oid}, tagihan mulai jalan). Lanjut: python3 alat/vast.py tunggu {pid_baru}")
                            return
                    except SystemExit:
                        pass
                    if coba < 2:
                        time.sleep(2 * (coba + 1))
                        continue
                    print(f"tawaran {oid} gagal karena gangguan jaringan ({e}), coba tawaran berikutnya")
                    pindah_tawaran = True
                    break

            if pindah_tawaran or berhasil_baca is None:
                continue
            pid = berhasil_baca.get("new_contract")
            if berhasil_baca.get("success") and pid:
                print(f"DISEWA: id_pod {pid} (tawaran {oid}, tagihan mulai jalan). Lanjut: python3 alat/vast.py tunggu {pid}")
                return
            sys.exit(f"GAGAL menyewa: {berhasil_baca}")
        sys.exit("Semua tawaran keburu diambil atau gagal dihubungi. Jalankan cari lagi.")

    # Pasang ke namespace vast.py
    ns["api"] = api_aman
    if "daftar_pod" in ns:
        ns["daftar_pod"] = _daftar_pod_aman
    if "template_comfy" in ns:
        ns["template_comfy"] = template_comfy_aman
    if "cmd_sewa" in ns:
        ns["cmd_sewa"] = cmd_sewa_aman
        if isinstance(ns.get("P"), dict):
            ns["P"]["sewa"] = cmd_sewa_aman
