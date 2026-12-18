"""profil.py: apa yang khas tiap resep di OpikPun Studio (Drama, Dracin, UGC).

Alur aplikasinya sama untuk semua resep: CERITA -> SUARA -> GAMBAR -> PERSIAPAN SYUTING -> SYUTING (aplikasi sendiri yang menyewa
GPU, merender lewat alat/kirim.py resep, lalu menghapus pod) -> SUNTING. Yang berbeda per resep hanya:
  - isian yang wajib diberikan pemilik di awal (foto produk, dsb.),
  - teks tugas untuk agen (bagian resep mana, ukuran video, default untuk hal yang resep suruh "tanyakan pemilik"),
  - font, pasca 60 fps di pod, apakah klip harus menutup satu trek suara tanpa celah, batas frame.
Kontrak berkas (rencana.json, suara.json, gambar.json, render.json, final/episode.mp4) SAMA untuk semua resep dan ditulis di
KONTRAK; teks per resep cukup menyebut isinya.
Teks memakai .format(): {ide} {masukan} {md} {cara} {suara_pilihan}; kurung kurawal JSON ditulis ganda.
"""

LATO = {"Lato-Black.ttf": "https://github.com/google/fonts/raw/main/ofl/lato/Lato-Black.ttf",
        "Lato-Bold.ttf": "https://github.com/google/fonts/raw/main/ofl/lato/Lato-Bold.ttf"}
MASHANZHENG = {"MaShanZheng-Regular.ttf": "https://github.com/google/fonts/raw/main/ofl/mashanzheng/MaShanZheng-Regular.ttf"}

KONTRAK = {
    "naskah": """
KONTRAK APLIKASI (wajib, apa pun resepnya): tulis rencana.json di folder proyek:
{{"judul": "...", "tokoh": [{{"id": "A", "nama": "NAMA", "ket": "ciri wajah, rambut, baju (bahasa Indonesia, untuk tampilan)",
   "ket_en": "deskripsi yang sama dalam bahasa Inggris untuk prompt", "suara": "jenis suara yang dicari", "narator": false}}],
 "dialog": [{{"s": "A", "x": "kalimat persis seperti akan diucapkan", "tag": "[English subtext tag]", "arti": "terjemahan Indonesia kalau kalimatnya bukan bahasa Indonesia"}}],
 "klip": [{{"id": "<id klip sesuai resep>", "nama": "nama pendek", "jenis": "tanpa-dialog|multishot|tunggal", "lokasi": "...",
   "ket": "satu kalimat isi klip", "shots": [{{"cam": "ukuran shot + siapa + aksi", "d": [indeks dialog yang diucapkan tokoh yang TAMPIL di shot ini]}}]}}],
 "beat": ["..."]}}
- "klip" = satu render GPU. "d" = indeks dialog mulai 0. Tiap indeks dipakai paling banyak sekali, urut sesuai klip.
- Kalimat yang tidak diucapkan tokoh yang tampil (narator, suara dari luar layar) TIDAK masuk "d"; penuturnya tokoh dengan "narator": true.
Tulis juga naskah.md (beat, naskah per kalimat dengan subteks, rencana kamera) untuk dibaca pemilik.""",
    "suara": """
KONTRAK APLIKASI: tulis suara.json:
{{"voice": {{"<id tokoh>": "<voice_id>"}}, "nama_suara": {{"<id tokoh>": "nama suara (ElevenLabs atau lokal)"}},
 "trek": {{"<id tokoh>": "jalur wav suara bersih tokoh itu saja (untuk mengukur gerak bibir)"}},
 "episode": "jalur wav/mp3 seluruh suara (dialog + narator + efek) untuk didengar pemilik",
 "jam": [[mulai, selesai], ...]}}
"jam" = satu pasang detik per kalimat rencana.json, urutan sama, diukur di trek yang sama dengan yang dipakai saat rakit.""",
    "gambar": """
KONTRAK APLIKASI: tulis gambar.json:
{{"tokoh": {{"<id tokoh>": "jalur foto wajah tokoh"}}, "plat": {{"<id klip>": "jalur gambar Picture 1 klip itu" atau ["beberapa jalur"]}},
 "lain": {{"nama": "jalur gambar lain (badan, produk, busana)"}}, "catatan": "..."}}
Semua tokoh yang tampil wajib punya foto wajah; semua klip wajib punya plat. Gambar yang sudah ada dan sudah benar jangan dibuat
ulang (periksa dulu dengan ls dan Read).""",
    "prompt": """
KONTRAK APLIKASI: tulis render.json (daftar, urut sesuai klip rencana.json):
[{{"klip": "<id>", "prompt": "prompt/<id>.txt", "kunci": "jalur wav kunci klip ini (panjang tepat frame/24 dtk)", "ref": ["Picture 1", "Picture 2", ...],
  "mp": angka, "realism": angka (kalau resep memakainya), "seed": angka, "mulai": detik klip ini di trek episode (untuk timeline),
  "frame": N (17k+5), "penutur": ["<id tokoh yang bicara di klip ini>"],
  "bibir": {{"wav": "trek suara bersih penutur untuk mengukur bibir", "mulai": detik awal klip di trek itu}} (kosongkan {{}} kalau tanpa dialog)}}]
Jangan mengirim apa pun ke GPU: aplikasi yang menyewa dan merender sesudah pemilik setuju. Semua pemeriksaan alat/kirim.py
(kata terlarang, bagian wajib, jumlah frame) dijalankan aplikasi di laptop sebelum sewa.""",
    "rakit": """
KONTRAK APLIKASI: salin video akhir yang siap diunggah (versi kirim) ke final/episode.mp4 (video + audio). Jangan menimpa berkas
lain; versi baru = nama baru. Semua hasil antara (versi kerja, -fin, folder -kerja/-sub, uji) di rakit/, BUKAN di final/ (uji Mac
16 Des: ±1,3 GB hasil antara tertinggal di final/). final/ hanya berisi versi kirim, caption.txt, dan info.txt.
Versi kirim untuk media sosial: H.264, ±8–12 Mbps (video 30 dtk ±30–45 MB), bukan berkas ratusan MB.
Jika ada PENGATURAN SUBTITLE PEMILIK di bagian bawah tugas ini, utamakan pengaturan bahasa subtitle tersebut daripada bawaan resep.""",
}

PROFIL = {
    # ------------------------------------------------------------------ DRAMA (uji 10 dan 14 Des, mesin pi-H3)
    "drama": {
        "nama": "Drama", "ket": "Dua pemain berdialog, gaya FTV",
        "masukan": [], "font": {}, "pasca": False, "kontinu": True, "frame_maks": 345, "audisi": False,
        "naskah": """Baca {md} sampai habis (semua bagian dan lampiran; skrip sudah dibongkar ke alat/ dan templat/, contoh di contoh/).
Lalu kerjakan fase cerita/naskah resep untuk ide pemilik ini:

IDE: {ide}

Ukuran video proyek ini (keputusan pemilik): drama PENDEK 20-30 detik, TEPAT 3 klip render dengan id K1, K2, K3:
  K1 = shot pembuka tanpa dialog (suasana atau kedatangan), 4-6 detik;
  K2 = multishot dua penutur di satu lokasi (2-4 kalimat pendek, satu penutur per shot), paling lama 14 detik;
  K3 = shot tunggal satu penutur (1-2 kalimat), paling lama 10 detik.
Dua tokoh dewasa Indonesia rekaan. Ikuti semua aturan resep (kail, logika fisik, subteks, rencana kamera, yang bicara MCU).
Cerita harus utuh dalam tiga klip itu: ada kail, ada balasan, ada penutup.""",
        "suara": """Kerjakan fase suara dan efek suara {md} untuk rencana.json dan naskah.md di folder ini.
{suara_pilihan}
- suara/dialog.json dari templat/dialog.json: SEMUA kalimat rencana.json, jumlah dan urutan sama persis (satu input per kalimat).
- python3 alat/suara.py suara/dialog.json suara/take.mp3, lalu python3 alat/potong-dialog.py dengan --kunci-file ~/.elevenlabs_key
  (--tokoh <voice_id>=<NAMA>; --jeda awal=<detik K1> supaya shot pembuka punya ruang). GAGAL dari alat = buat ulang take (maks 2 kali).
- Efek suara untuk ketiga klip: suara/efek.json dari templat/efek.json, lalu efek.py buat dan efek.py rakit.
Hasil resep: suara/jam-induk.json, suara/kunci-penuh.wav, suara/audio-episode.wav, trek tiap tokoh. "jam" suara.json = mulai/selesai
tiap giliran jam-induk.json; "episode" = suara/audio-episode.wav.""",
        "gambar": """Kerjakan fase tokoh, plat, dan still patokan {md}, tanpa Blender (posisi ditulis dengan kata).
{cara}
Yang wajib jadi (PNG, vertical 9:16 untuk plat): tokoh/<ID>-wajah.png tiap tokoh (close-up wajah dari depan, latar abu polos);
acuan/K1-plat.png (plat/keyframe pembuka), acuan/K2-plat.png (STILL PATOKAN dua tokoh di posisi multishot), acuan/K3-plat.png
(keyframe penutur K3). Satu lokasi = satu plat induk, plat lain diturunkan darinya, dengan foto wajah tokoh sebagai acuan.
Periksa tiap gambar (Read): wajah Indonesia sesuai ciri, jumlah jari, cuaca, properti, benda di jalur gerak tokoh.""",
        "prompt": """Kerjakan persiapan render {md} untuk K1, K2, K3.
- Jam kata dari suara/jam-induk.json. Tiap klip: jam mulai di trek episode dan N = 17k+5 frame yang memuat semua katanya plus pegangan.
  K1 mulai di detik 0. Ketiga klip menutup seluruh suara/audio-episode.wav TANPA celah (tumpang sedikit boleh), K3 sampai ujung trek.
- python3 alat/potong-kunci.py suara/kunci-penuh.wav <mulai> <N> suara/kunci-<KLIP>.wav untuk tiap klip.
- Tulis prompt/<KLIP>.txt TANGAN dengan Write dari templat resep, Picture 1 = acuan/<KLIP>-plat.png, lalu foto wajah tokoh yang tampil,
  "identity reference: the face of <Picture N>" di retention_analysis, jam [Shot N] = jam kata dikurangi mulai klip.
- Klip multishot (K2) yang Picture 1-nya still patokan BERDUA: model memakai Picture 1 sebagai frame pertama (terukur: tanpa ini
  kalimat pertama terucap di shot yang salah). [Shot 1] K2 = shot berdua persis <Picture 1> ±1 detik tanpa kalimat; mulai klip
  ±1,2 detik sebelum kata pertama; [Shot 2] potong ke MCU penutur pertama ±0,2 detik sebelum katanya; satu penutur per shot
  (terukur 14 Des: bibir 0,24 -> 0,46).
- "bibir": wav = trek tokoh penutur (atau suara/dialog-induk.wav kalau dua penutur), mulai = mulai klip di trek episode.""",
        "rakit": """Semua klip sudah dirender di mentah/<KLIP>.mp4 (24 fps; 60 fps, DLSS, FaceRefine tidak dipilih).
Alat yang butuh numpy/cv2 (alat/finishing.py) dijalankan dengan Python alat: alat/py-alat alat/finishing.py ... (persis begitu).
Kerjakan fase rakit (EDL memotong di hening memakai jam suara/jam-induk.json dan "mulai" render.json), musik: LEWATI (trek audio =
suara/audio-episode.wav), finishing dengan judul dari rencana.json, lalu subtitle. Suara bawaan klip H3 diganti trek suara bersih.
Periksa satu frame tiap klip di hasil akhir (Read): warna wajar, judul terbaca, subtitle di area dada tidak menutup wajah.""",
    },
    # ------------------------------------------------------------------ UGC (ulasan produk, satu tokoh)
    "ugc": {
        "nama": "UGC", "ket": "Video ulasan produk untuk affiliate",
        "masukan": [{"k": "produk", "label": "Nama produk persis seperti di listing", "wajib": True},
                    {"k": "harga", "label": "Harga", "wajib": False},
                    {"k": "klaim", "label": "Klaim yang tertulis di listing (satu per baris)", "wajib": True, "panjang": True},
                    {"k": "foto", "label": "Foto produk dari listing (tanpa model)", "wajib": True, "berkas": True}],
        "font": {"fonts": LATO}, "pasca": True, "kontinu": False, "frame_maks": 345, "audisi": True,
        "naskah": """Baca {md} sampai habis (semua bagian dan lampiran; skrip sudah dibongkar ke alat/ dan templat/, contoh di contoh/).
Lalu kerjakan fase produk dan naskah resep ini.

Isian pemilik (sudah final, jangan ditanyakan lagi):
{masukan}
IDE tambahan pemilik (boleh kosong): {ide}

Foto produk dari pemilik ada di folder masukan/ (lihat isian). Produk harus satu benda kaku yang dipegang satu tangan; kalau
foto/produknya jelas melanggar syarat resep (produk wajah, kain/baju, layar, tulisan panjang), awali ringkasan dengan "GAGAL:" dan sebabnya.
Klaim hanya yang tertulis di isian. Tokoh rekaan dewasa Indonesia (nama, umur, pekerjaan, kota), satu tokoh, id "A".
Empat kalimat sesuai resep (ragu -> bukti -> hasil -> rekomendasi), satu kalimat per klip; id klip u1, u2, u3, u4, masing-masing
satu shot berisi kalimatnya sendiri, lokasi sesuai resep (empat tempat).""",
        "suara": """Kerjakan fase suara {md} untuk rencana.json di folder ini (suara/dialog.json dari templat, take, cek kata, efek suara,
kunci per shot dengan alat/potong-kunci.py batas lalu buat, panjang tiap kunci sesuai frame klip yang dipakai resep).
{suara_pilihan}
Cek kata take dengan alat resep; kata salah ucap = buat take baru dengan nama baru (maks 2 kali).
"trek" tokoh A = trek suara bersih yang dipakai mengukur bibir; "jam" = mulai/selesai tiap kalimat di trek take;
"episode" = gabungan keempat kunci berurutan (buat dengan ffmpeg ke suara/episode-dengar.wav) untuk didengar pemilik.""",
        "gambar": """Kerjakan fase kit gambar {md} (satu sesi untuk semua gambar supaya tokoh dan tempat konsisten).
{cara}
Foto produk dari pemilik (folder masukan/) DISALIN ke folder kerja gambar dan dipakai sebagai acuan produk; bentuk, warna, dan
tulisan produk harus sama dengan foto itu. Nama dan letak berkas mengikuti resep (kit/wajah.png, kit/badan.png, kit/produk.png,
kit/plat-<tempat>.png). Periksa tiap gambar (Read) sesuai resep: satu orang, produk sama, plat tanpa benda yang bertentangan dengan naskah.
gambar.json: tokoh A = kit/wajah.png; plat u1..u4 = plat tempat masing-masing; lain = badan dan produk.""",
        "prompt": """Kerjakan persiapan prompt {md} untuk u1..u4: salin templat prompt per shot ke prompt/u1.txt .. prompt/u4.txt lalu tulis
ulang TANGAN dengan Write (tanpa skrip cari-ganti), urutan Picture dan kalimat wajib persis resep, kata terlarang resep dihindari.
"ref" urut sesuai Picture di prompt; "kunci" = suara/kunci-uN.wav; frame sesuai panjang kunci; seed seperti contoh resep;
"bibir": wav = kunci klip itu, mulai 0. "mulai" = jumlah panjang klip sebelumnya (untuk timeline).""",
        "rakit": """Semua klip sudah dirender dan dihaluskan ke 60 fps oleh aplikasi: pasca/<id>-60.mp4 (mentah 24 fps di mentah/<id>.mp4).
Kerjakan fase rakit {md}: rakit/rakit.json dari templat (keluar = nama baru di rakit/; versi kirim disalin ke final/), teks .ass, rakit.py, lalu cek hasil dengan
alat resep (--cek). Font Lato sudah disiapkan aplikasi di fonts/. Tulis juga final/info.txt dan final/caption.txt sesuai resep.""",
    },
    # ------------------------------------------------------------------ DRACIN (drama kostum Cina, Mandarin + subtitle)
    "dracin": {
        "nama": "Dracin", "ket": "Drama kostum gaya Cina",
        "masukan": [], "font": {"font": {**MASHANZHENG, **LATO}}, "pasca": False, "kontinu": False, "frame_maks": 226, "audisi": True, "mp_maks": 0.8,
        "naskah": """Baca {md} sampai habis (semua bagian dan lampiran; skrip sudah dibongkar ke alat/ dan templat/).
Lalu kerjakan fase naskah dan storyboard resep untuk ide pemilik ini:

IDE: {ide}

Ukuran video proyek ini (keputusan pemilik untuk uji): cuplikan PENDEK 30-40 detik, PALING BANYAK 4 klip render (id g01, g02, ...),
tiap klip satu lokasi berisi 2-3 shot sesuai resep (paling lama 226 frame). Dialog bahasa Mandarin dengan terjemahan Indonesia
(kolom "arti"); narator boleh ada (tokoh dengan "narator": true, tidak masuk "d"). Semua tokoh dewasa, wajah rekaan
Indonesia/Asia Tenggara sesuai resep. Tulis storyboard sesuai templat resep (storyboard.md) selain rencana.json.""",
        "suara": """Kerjakan fase suara {md} (satu take dialog Mandarin termasuk narator, potong per giliran, musik per babak sesuai resep).
{suara_pilihan}
Alat penyelaras kata resep (potong-dialog.py, cek-take.py) membuang huruf Mandarin; kalau hasilnya gagal atau tidak masuk akal,
pakai jalan cadangan resep: jam karakter dari Scribe (suara/scribe.json) dan potong dengan ffmpeg di celah antar-giliran.
Stinger/efek dari berkas CC0: LEWATI (pemilik belum memberi berkas). Musik ElevenLabs: satu cue sesuai resep, sudah diizinkan.
"trek" = suara bersih tiap tokoh yang tampil (tanpa narator); "jam" = mulai/selesai tiap kalimat di trek induk;
"episode" = dialog + narator + musik untuk didengar pemilik.""",
        "gambar": """Kerjakan fase plat lokasi dan tokoh {md} (satu plat induk per lokasi, plat per shot diturunkan darinya; tokoh: wajah
dan busana sesuai templat resep). Tanpa Blender.
{cara}
gambar.json: tokoh = foto wajah tiap tokoh yang tampil; plat <id klip> = daftar plat shot-shot klip itu sesuai urutan Picture;
lain = foto busana tiap tokoh. Periksa tiap gambar (Read): wajah Asia Tenggara rekaan, busana dinasti, jari, benda di jalur gerak.""",
        "prompt": """Kerjakan persiapan render multishot {md} untuk semua klip: kunci per klip (suara tokoh yang TAMPIL saja, tanpa narator)
dengan alat/potong-kunci.py, prompt/<id>.txt TANGAN dengan Write dari templat resep (Picture k = lokasi Shot k, lalu busana dan
wajah tokoh; satu penutur per shot; dialog di <d>[Chinese] ...</d>), kata terlarang resep dihindari.
"bibir": wav = trek tokoh penutur (atau trek induk tanpa narator kalau beberapa penutur), mulai = mulai klip di trek itu.
"mp": 0.8 untuk SEMUA klip (keputusan pemilik 17 Des: 0,8 MP sudah lebih dari cukup; contoh Ep1 1,5 MP di resep jangan diikuti,
terukur 286–421 dtk GPU per klip).""",
        "rakit": """Semua klip sudah dirender di mentah/<id>.mp4 (24 fps; pasca 60 fps tidak dipilih, jadi "fps": 24 dan tanpa "video").
Alat yang butuh numpy/cv2 dijalankan dengan Python alat: alat/py-alat alat/rakit-dracin.py ... dan alat/py-alat alat/finishing-dracin.py ...
(persis begitu). Kerjakan fase musik/rakit, finishing (benturan dan judul bawaan: none), dan versi kirim sesuai resep. Font sudah
disiapkan aplikasi di font/. Tiap tulisan Mandarin diberi terjemahan; teks tidak menutup wajah.""",
    },
    # ------------------------------------------------------------------ UGC NARA (OOTD/try-on: satu model tetap, beberapa baju, satu sewa)
    "nara": {
        "nama": "UGC Nara", "ket": "Model kamu pakai bajumu, video OOTD",
        "masukan": [{"k": "wajah", "label": "Foto wajah model (satu orang dewasa, wajah jelas)", "wajib": True, "berkas": True},
                    {"k": "baju1", "label": "Foto baju 1", "wajib": True, "berkas": True},
                    {"k": "tempat1", "label": "Tempat video baju 1 (mis. Jalan Braga Bandung)", "wajib": False},
                    {"k": "baju2", "label": "Foto baju 2", "wajib": False, "berkas": True},
                    {"k": "tempat2", "label": "Tempat video baju 2", "wajib": False},
                    {"k": "baju3", "label": "Foto baju 3", "wajib": False, "berkas": True},
                    {"k": "tempat3", "label": "Tempat video baju 3", "wajib": False}],
        "font": {}, "pasca": True, "kontinu": False, "frame_maks": 107, "audisi": False, "tanpa_dialog": True, "klip_maks": 21,
        "naskah": """Baca {md} sampai habis (semua bagian dan lampiran; skrip sudah dibongkar ke alat/ dan templat/, contoh di contoh/).
Proyek ini membuat SATU video OOTD per baju, semua dengan satu model yang sama, dan semua direkam dalam satu kali sewa GPU.

Isian pemilik (sudah final, jangan ditanyakan lagi):
{masukan}
IDE tambahan pemilik (boleh kosong): {ide}

Foto wajah model dan foto tiap baju ada di masukan/ (lihat isian). Jumlah video = jumlah foto baju yang ada (o1 = baju1, o2 = baju2, o3 = baju3).
Tempat kosong: pilih sendiri satu lokasi jalanan nyata yang cocok dengan gaya bajunya (tiap video lokasi berbeda).
Tokoh: satu, id "A", nama "Nara" kecuali pemilik menulis nama lain di IDE; "ket"/"ket_en" = ciri wajah dari foto (etnis, rambut),
baju TIDAK ditulis di tokoh (baju beda per video). Tanpa dialog: "dialog": [] dan semua "d": [].
Klip = 7 shot per video, id o1k1..o1k7, o2k1..o2k7, ...; tiap klip satu shot. Shot DIPILIH dari kumpulan shot resep (§4b "Kumpulan shot", 47 shot) mengikuti aturan memilih resep, cocok dengan jenis baju
dan tempat video itu. Tiap video dalam proyek ini WAJIB berbeda urutan dan gerakannya (paling banyak 2 shot yang sama antar-video);
tulis di naskah.md kode shot yang dipakai tiap video supaya bisa diperiksa. tambahkan "video": "o1" dst di tiap klip,
"lokasi" = tempat video itu, "ket" = aksi + baju yang dipakai. Judul = nama koleksi singkat.
naskah.md: per video: baju (uraian dari foto), tempat, tabel 7 shot (kamera HP + aksi).""",
        "suara": """Video ini tanpa dialog. Buat musik latar instrumental untuk tiap video dengan alat/musik.py (ElevenLabs Music, sudah diizinkan
pemilik): satu gaya per video yang cocok dengan baju dan tempatnya (tulis ke musik/gaya-<video>.txt, contoh templat/musik-gaya.txt),
panjang 20 dtk, keluar musik/<video>.mp3. Kalau alat melaporkan bagian sepi di tengah, buat ulang sekali dengan kalimat "no fade out" resep.
suara.json: {{"musik": {{"o1": "musik/o1.mp3", ...}}, "episode": "musik/o1.mp3", "jam": []}}.""",
        "gambar": """Kerjakan langkah acuan dan plat resep {md} (§3 langkah 1-2), untuk TIAP video:
{cara}
1. Lembar karakter: model dari foto wajah pemilik memakai baju dari foto baju video itu (satu sesi gambar per video: foto wajah + foto
   baju sebagai acuan). Lembar berisi wajah besar, badan depan, badan belakang, latar polos terang, tanpa tulisan. Simpan
   acuan/<video>/lembar.png. Wajah harus orang yang sama dengan foto pemilik; baju (warna, motif, potongan, tulisan) sama dengan foto baju.
2. Potong acuan rapat dengan PIL ke acuan/<video>/wajah.png, badan-depan.png, badan-belakang.png.
3. Plat: satu sesi gambar per video, 7 plat KOSONG tanpa tokoh di tempat video itu, satu per shot sesuai sudut kamera §4
   (templat/prompt-plat-contoh.txt), simpan plat/<video>/p1.png..p7.png. Plat haram dipakai ulang antar-shot/antar-video.
Periksa tiap gambar (Read): satu orang, wajah sama dengan foto pemilik, baju sama, plat tanpa orang di tengah.
gambar.json: tokoh A = acuan/o1/wajah.png; plat <id klip> = plat shot itu (o1k1 = plat/o1/p1.png, dst);
lain = {{"lembar-o1": ..., "badan-depan-o1": ..., "badan-belakang-o1": ..., ...}}.""",
        "prompt": """Tulis prompt tiap klip (§5 resep, format templat/prompt-shot-contoh.txt) dengan Write, satu berkas per klip prompt/<id>.txt,
TANGAN tanpa skrip cari-ganti. Picture 1 = plat shot itu, Picture 2 = wajah video itu, Picture 3 = badan-depan, Picture 4 = badan-belakang
(close-up k3 dan k6 cukup Picture 1-3). subject_definitions menulis model + baju video itu lengkap (warna, motif, tulisan persis).
Bibir terkatup/senyum, tanpa dialog, nol kata negatif dan kata terlarang resep. Tanpa kunci suara.
render.json per klip: "kunci": "" , "penutur": [], "bibir": {{}}, "frame": 73 (shot bertanda ⚠ di kumpulan shot: 107, sesuai saran resep),
"mp": 1.33, "seed": angka berbeda per klip, "mulai": 0. Aksi tiap prompt mengikuti kalimat contoh shot itu di kumpulan shot resep (§4b).""",
        "rakit": """Semua klip sudah dirender di mentah/<id>.mp4 (24 fps, 73 frame) dan dihaluskan ke 60 fps oleh aplikasi di pasca/<id>-60.mp4.
Video WAJIB 60 fps (keputusan pemilik 15 Des). Untuk TIAP video: lihat lembar frame tiap klip (alat ffmpeg), tulis edl/<video>.tsv
(7 baris, urut k1..k7, ambil ±62 frame terbaik tiap klip; angka frame dalam satuan 24 fps klip mentah), lalu
python3 alat/rakit-ootd.py edl/<video>.tsv musik/<video>.mp3 rakit/<video>.mp4 --warna --fps 60
lalu salin rakit/<video>.mp4 ke final/<video>.mp4 (folder kerja alat tetap di rakit/).
(kalau rakit-ootd.py belum punya --fps, awali ringkasan dengan "GAGAL: rakit-ootd.py belum mendukung --fps 60")
Periksa tiap hasil (lembar frame). Salin final/o1.mp4 ke final/episode.mp4 (video pertama, untuk layar aplikasi).
Tulis final/caption.txt: satu caption OOTD singkat per video (nama video sebagai judul baris) + label "Video dibuat dengan AI".""",
    },
}
