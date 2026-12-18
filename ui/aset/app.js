/* OpikPun Studio: tampilan. Semua keadaan dibaca dari jembatan lokal (opikpun.py); halaman ini tidak menyimpan apa pun. */
"use strict";
const T = new URLSearchParams(location.search).get("t") || "";
const KURS = 16500;                       // kurs kira-kira untuk menampilkan rupiah; tagihan asli dalam dolar di vast.ai
const BIBIR_MIN = 0.40;
const $ = s => document.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const api = async (path, body) => {
  const r = await fetch(path, {method: body ? "POST" : "GET", headers: {"X-Token": T, "Content-Type": "application/json"}, body: body ? JSON.stringify(body) : undefined});
  return r.json();
};
const S = {pilihSuara: {}, D: null, ST: null, log: [], logN: 0, lihat: null, pilih: null, layar: "adegan", tawaran: null, mintaTawaran: false,
  kerjaIdx: 0, kerjaSejak: null, kerjaLama: null, tahapLama: null, json: "", versi: 0, mon: "", putus: 0};
const D = () => S.D || {};
const berkas = f => f ? "/proyek/" + f.split("/").map(encodeURIComponent).join("/") + "?t=" + encodeURIComponent(T) + "&v=" + S.versi : "";
const koma = (x, n = 1) => (+x).toFixed(n).replace(".", ",");
const rp = usd => "±Rp" + (Math.max(500, Math.round(usd * KURS / 500) * 500)).toLocaleString("id-ID");
const jamMenit = dtk => {dtk = Math.max(0, Math.floor(dtk)); const m = Math.floor(dtk / 60), s = dtk % 60; return m + ":" + String(s).padStart(2, "0")};
const tokoh = id => (D().tokoh || []).find(t => t.id === id) || {nama: id, warna: "var(--tinta2)"};
const warnaTokoh = id => ((D().tokoh || [])[0] || {}).id === id ? "var(--b)" : "var(--a)";
function toast(m) {const el = $("#toast"); el.textContent = m; el.classList.remove("hide"); clearTimeout(toast.t); toast.t = setTimeout(() => el.classList.add("hide"), 4000)}

/* ============================ PERSIAPAN ============================ */
const P = {buka: null, pesan: {}, salah: {}, jalan: {}, login: {}};
const st = () => S.ST || {};
const SIAP = [
  {k: "alat", n: "Alat di laptop", ket: "Dipasang otomatis, cukup satu tombol", ok: () => st().ffmpeg?.ok && st().ssh?.ok && st().lipsync?.ok && st().python?.ok && st().paket?.ok},
  {k: "codex", n: "Otak AI (Antigravity / Codex)", ket: "Bisa diganti kapan saja di tengah proyek", ok: () => st().antigravity?.masuk || st().codex?.masuk},
  {k: "vast", n: "Studio GPU (vast.ai)", ket: "Tempat video direkam, disewa per jam hanya saat syuting", ok: () => st().kunci_vast?.ok},
  {k: "el", n: "Suara (Lokal / ElevenLabs)", ket: "Suara dialog & efek suara lokal gratis (atau ElevenLabs)", ok: () => st().kunci_el?.ok || st().suara_lokal?.ok},
];
function isiSiap(k) {
  const s = st();
  if (k === "alat") {
    const b = (n, ok) => `<div><span>${n}</span><b class="${ok ? "ya" : "blm"}">${ok ? "Siap" : P.jalan.alat ? "Memasang…" : "Belum ada"}</b></div>`;
    return `<div class="alat-list">${b("Python", s.python?.ok)}${b("ffmpeg (pengolah video)", s.ffmpeg?.ok)}${b("Kunci sambungan ke studio", s.ssh?.ok)}${b("Pengukur gerak bibir", s.lipsync?.ok)}${b("Paket resep (isi ZIP di folder paket)", s.paket?.ok)}</div>${s.ffmpeg?.ket ? `<div class="catatan">${esc(s.ffmpeg.ket)}</div>` : ""}${s.paket && !s.paket.ok ? `<div class="catatan">${esc(s.paket.ket)} Ekstrak ZIP resep yang kamu beli ke folder <b>paket</b> di dalam folder OpikPun-Studio, lalu tekan Cek lagi.</div>` : ""}
      <button class="btn utama" id="bAlat" ${P.jalan.alat ? "disabled" : ""}>${P.jalan.alat ? "Memasang, bisa beberapa menit…" : "Pasang otomatis"}</button>
      ${P.pesan.alat ? `<div class="catatan">${esc(P.pesan.alat)}</div>` : ""}`;
  }
  if (k === "codex") {
    const ag = s.antigravity || {}, cx = s.codex || {}, Lc = P.login.codex;
    let h = `<p><b>Antigravity (agy):</b> ${ag.masuk ? "Terpasang & siap" : ag.terpasang ? "Terpasang (perlu login Google di CLI)" : "Belum terpasang"}<br><b>Codex (ChatGPT):</b> ${cx.masuk ? "Terhubung" : cx.terpasang ? "Belum login" : "Belum terpasang"}</p>`;
    if (cx.masuk) return h + "<p>Keduanya atau salah satunya bisa dipilih lewat menu <b>Otak</b> di kanan atas studio.</p>";
    if (!cx.terpasang) return h + (ag.masuk ? "<p>Antigravity sudah siap dipakai tanpa Codex.</p>" : "<p>Pasang Antigravity CLI (agy) atau Codex CLI lalu buka ulang OpikPun Studio.</p>");
    h += Lc?.galat ? '<p>' + esc(Lc.galat) + '</p>' : '';
    h += `<ol><li>Tekan tombol untuk mendapat kode.</li><li>Buka <a href="https://auth.openai.com/codex/device" target="_blank" rel="noopener">halaman masuk Codex</a> dan masukkan kode tersebut.</li></ol>
        ${Lc?.kode ? `<div><span class="kode-besar">${esc(Lc.kode)}</span></div><div class="catatan">Halaman ini menunggu sampai kodenya kamu masukkan di halaman OpenAI. Kode berlaku ±15 menit.</div>` : ""}
        <button class="btn ${Lc?.kode ? "" : "utama"}" id="bCodex" style="margin-top:${Lc?.kode ? 12 : 0}px">${Lc?.kode ? "Minta kode baru" : "Minta kode masuk ChatGPT"}</button>`;
    return h;
  }
  const j = k, ok = s["kunci_" + j]?.ok, pesan = P.pesan[j] || s["kunci_" + j]?.ket;
  if (j === "el") {
    const sl = s.suara_lokal || {};
    const blokLokal = `<div class="catatan ${sl.ok ? "ok" : ""}" style="margin-top:0;margin-bottom:14px">
      <b>Mode Lokal (gratis, tanpa kunci API):</b> ${sl.ok ? "Siap dipakai." : "Belum siap (butuh ffmpeg)."}<br>
      <span style="font-weight:400">${esc(sl.ket || "")}</span><br>
      <span style="font-weight:400">Taruh berkas SFX milikmu (.wav/.mp3) di <code>${esc(sl.folder_aset || "~/OpikPun/aset-sfx")}</code> agar ikut dipakai otomatis.</span>
    </div>
    ${!sl.edge_ok ? `<div style="margin-bottom:16px"><button class="btn" id="bSuaraLokal" ${P.jalan.suara_lokal ? "disabled" : ""}>${P.jalan.suara_lokal ? "Memasang edge-tts…" : "Pasang suara neural gratis (edge-tts)"}</button>
      <small style="display:block;color:var(--tinta2);margin-top:4px">Opsional: menambah suara neural Indonesia & Mandarin gratis tanpa API key. Tanpa ini pun TTS offline bawaan komputer tetap jalan.</small></div>` : ""}
    ${P.pesan.suara_lokal ? `<div class="catatan" style="margin-bottom:14px">${esc(P.pesan.suara_lokal)}</div>` : ""}
    <p style="margin:0 0 8px;font-weight:700">Opsional: Kunci ElevenLabs (jika ingin memakai suara cloud ElevenLabs)</p>`;
    const langkahEl = [
      `Daftar di <a href="https://elevenlabs.io" target="_blank" rel="noopener">elevenlabs.io</a>, pilih paket <kbd>Starter</kbd> ($6/bulan).`,
      `Buka <kbd>Developers</kbd>, <kbd>API Keys</kbd>, tekan <kbd>Create API Key</kbd>.`, `Salin kuncinya dan tempel di bawah.`];
    return blokLokal + `<ol>${langkahEl.map(l => `<li>${l}</li>`).join("")}</ol>
      <div class="tempel"><input type="password" id="kunci-el" placeholder="${ok ? "Kunci sudah tersimpan. Tempel kunci baru untuk mengganti." : "Kosongkan saja jika memakai suara lokal"}" autocomplete="off"><button class="btn" id="bKunci-el" ${P.jalan.el ? "disabled" : ""}>${P.jalan.el ? "Mengecek…" : "Simpan dan cek"}</button></div>
      ${pesan ? `<div class="catatan ${P.salah.el ? "salah" : ok ? "ok" : ""}">${esc(pesan)}</div>` : ""}`;
  }
  const langkah = [
    `Daftar di <a href="https://cloud.vast.ai" target="_blank" rel="noopener">cloud.vast.ai</a> (bisa pakai akun Google).`,
    `Isi saldo: menu <kbd>Billing</kbd>, <kbd>Add Credit</kbd>, mulai $5. Bisa kartu debit/kredit Visa atau Mastercard. Satu video ±1 menit memakai ±$1 sampai $2.`,
    `Buka <a href="https://cloud.vast.ai/manage-keys/" target="_blank" rel="noopener">halaman Keys</a>, tab <kbd>API Keys</kbd>, tekan <kbd>+ New</kbd>, lalu <kbd>Create</kbd>.`,
    `Salin kuncinya (hanya tampil sekali) dan tempel di bawah.`];
  return `<ol>${langkah.map(l => `<li>${l}</li>`).join("")}</ol>
    <div class="tempel"><input type="password" id="kunci-${j}" placeholder="${ok ? "Kunci sudah tersimpan. Tempel kunci baru untuk mengganti." : "Tempel kuncinya di sini"}" autocomplete="off"><button class="btn utama" id="bKunci-${j}" ${P.jalan[j] ? "disabled" : ""}>${P.jalan[j] ? "Mengecek…" : "Simpan dan cek"}</button></div>
    ${pesan ? `<div class="catatan ${P.salah[j] ? "salah" : ok ? "ok" : ""}">${esc(pesan)}</div>` : ""}`;
}
function renderSiap() {
  const pertama = SIAP.find(x => !x.ok()); const buka = P.buka || pertama?.k;
  const fokus = document.activeElement?.id, nilai = fokus && document.activeElement.value;
  $("#siapDaftar").innerHTML = SIAP.map((x, i) => {
    const ok = x.ok(), aktif = x.k === buka;
    return `<div class="baris-siap ${aktif ? "aktif" : ""}"><button class="baris-kepala" data-k="${x.k}" aria-expanded="${aktif}">
      <span class="bulat ${ok ? "ok" : aktif ? "kini" : ""}">${ok ? "✓" : i + 1}</span><span><b>${x.n}</b><small>${x.ket}</small></span><span class="cap ${ok ? "ok" : ""}">${ok ? "Beres" : "Belum"}</span></button>
      ${aktif ? `<div class="baris-isi">${isiSiap(x.k)}</div>` : ""}</div>`}).join("");
  if (fokus && document.getElementById(fokus)) {const el = document.getElementById(fokus); el.focus(); if (nilai != null && "value" in el) el.value = nilai}
  const n = SIAP.filter(x => x.ok()).length;
  $("#siapHitung").textContent = n === SIAP.length ? "Semua beres." : `${n} dari ${SIAP.length} beres`;
  $("#siapLanjut").disabled = n < SIAP.length;
  document.querySelectorAll(".baris-kepala").forEach(b => b.onclick = () => {P.buka = P.buka === b.dataset.k ? null : b.dataset.k; renderSiap()});
  const g = id => document.getElementById(id);
  if (g("bAlat")) g("bAlat").onclick = async () => {
    P.jalan.alat = 1; P.pesan.alat = ""; renderSiap();
    try {
      const r = await api("/api/persiapan/bahan", {});
      if (r.galat) throw new Error(pesanPersiapan(r));
      P.pesan.alat = r.hasil.join(". ") || "Pemeriksaan selesai.";
      await muatStatus(true);
      P.buka = null;
    } catch (e) {
      P.buka = "alat"; P.pesan.alat = e instanceof TypeError ? "Koneksi ke OpikPun terputus. Buka ulang Mulai-OpikPun." : e.message;
    } finally {
      P.jalan.alat = 0; renderSiap();
    }
  };
  if (g("bCodex")) g("bCodex").onclick = async e => {
    e.currentTarget.disabled = true;
    try {
      const r = await api("/api/persiapan/login", {nama: "codex"});
      P.login.codex = r.kode || r.galat ? r : {galat: "Kode belum tersedia. Coba lagi atau jalankan codex login di terminal."};
      P.buka = "codex";
    } catch {toast("Koneksi ke OpikPun terputus.")}
    finally {renderSiap()}
  };
  if (g("bSuaraLokal")) g("bSuaraLokal").onclick = async () => {
    P.jalan.suara_lokal = 1; P.pesan.suara_lokal = ""; P.buka = "el"; renderSiap();
    try {
      const r = await api("/api/persiapan/suara-lokal", {});
      P.pesan.suara_lokal = r.pesan || "Selesai.";
      await muatStatus(true);
    } catch {P.pesan.suara_lokal = "Gagal menghubungi aplikasi."}
    finally {P.jalan.suara_lokal = 0; renderSiap()}
  };
  ["vast", "el"].forEach(j => {const b = g("bKunci-" + j); if (!b) return;
    b.onclick = async () => {const v = g("kunci-" + j).value;
      if (!v.trim()) {P.salah[j] = 1; P.pesan[j] = "Kotaknya masih kosong. Salin kuncinya dulu, lalu tempel di sini."; return renderSiap()}
      P.jalan[j] = 1; P.salah[j] = 0; P.pesan[j] = "Mengecek kunci…"; P.buka = j; renderSiap();
      const r = await api("/api/persiapan/kunci", {jenis: j, isi: v}); P.jalan[j] = 0; P.salah[j] = !r.ok; P.pesan[j] = r.pesan; if (r.ok) P.buka = null; if (j === "vast") muatSaldo(); await muatStatus()}});
}
function pesanPersiapan(r) {
  return r.galat === "token salah" ? "Sesi tidak berlaku. Gunakan tab baru yang dibuka oleh Mulai-OpikPun." : r.galat;
}
async function muatStatus(diam) {
  const r = await api("/api/persiapan");
  if (r.galat) {
    const pesan = pesanPersiapan(r);
    if (S.ST && !P.jalan.alat) return toast(pesan);
    throw new Error(pesan);
  }
  S.ST = r; if (!diam) renderSiap(); renderResep();
}
$("#siapLanjut").onclick = () => {$("#siap").classList.add("hide"); if (!S.D?.ada) bukaMulaiBaru(""); else renderSemua()};
$("#siapLanjut").textContent = "Lanjut";
setInterval(async () => {
  if ($("#siap").classList.contains("hide") || !P.login.codex || st().codex?.masuk) return;
  try {
    await muatStatus(true);
    if (st().codex?.masuk) {P.buka = null; renderSiap()}
  } catch {toast("Status Codex belum bisa diperiksa.")}
}, 5000);

/* ============================ MULAI ============================ */
const SEMUA_RESEP = [["drama", "Drama", "Dua pemain berdialog, gaya FTV"], ["dracin", "Dracin", "Drama kostum gaya Cina"], ["ugc", "UGC", "Video ulasan produk"], ["nara", "UGC Nara", "Model kamu pakai bajumu (OOTD)"],
  ["komika", "Komika", "Stand-up satu orang"], ["joget", "Joget", "Salin gerak tari ke pemainmu"], ["lipsync", "Lipsync", "Pemain menyanyikan lagumu"],
  ["sejarah", "Sejarah", "Video pendek sejarah bernarasi"]];
const IDE = {
  drama: ["Penjual bakso keliling bertemu pelanggan lamanya di depan warung, ternyata teman SD-nya.",
    "Kurir mengantar paket ke rumah gurunya waktu SMA, yang masih ingat namanya.", "Dua tetangga rebutan jemuran saat gerimis, ternyata dua-duanya salah ambil."],
  dracin: ["Selir yang dibuang ke dapur istana ternyata satu-satunya yang tahu racun di cawan kaisar.",
    "Pelayan kedai teh menolak pangeran yang menyamar, padahal ia sedang dicari seluruh kota.", "Jenderal pulang dari perang dan mendapati tunangannya sudah jadi permaisuri."],
  nara: ["Gaya santai percaya diri, musik ceria.", "Gaya kalem dan elegan, musik lembut."],
  ugc: ["Karyawan kantoran yang selalu telat makan siang, cerita dari kos sampai kantor.", "Mahasiswi yang sering begadang, gaya santai dan jujur."],
};
const M = {resep: "drama", berkas: {}, subtitle: "auto", induk: ""};
let DAFTAR_PROYEK = [];
async function muatDaftarProyek(pilihNama) {
  try {
    const r = await api("/api/proyek/daftar");
    DAFTAR_PROYEK = r.daftar || [];
  } catch { DAFTAR_PROYEK = [] }
  if (typeof pilihNama === "string") M.induk = pilihNama;
  if (M.induk && !DAFTAR_PROYEK.some(x => x.nama === M.induk)) M.induk = "";
  renderInduk();
}
function renderInduk() {
  const box = $("#indukBox"), sel = $("#indukPilih"), ket = $("#indukKet");
  if (!box || !sel) return;
  box.classList.toggle("hide", !DAFTAR_PROYEK.length);
  if (!DAFTAR_PROYEK.length) return;
  sel.innerHTML = `<option value="">Episode baru (mulai dari awal)</option>` +
    DAFTAR_PROYEK.map(p => {
      const ep = p.episode_ke ? `Ep ${p.episode_ke}` : "Ep 1";
      const jdl = (p.judul || p.ide || p.nama).slice(0, 48);
      return `<option value="${esc(p.nama)}" ${p.nama === M.induk ? "selected" : ""}>Lanjutkan: ${esc(jdl)} (${esc(p.resep.toUpperCase())}, ${ep})</option>`;
    }).join("");
  sel.onchange = () => {
    M.induk = sel.value;
    const p = DAFTAR_PROYEK.find(x => x.nama === M.induk);
    if (p) {
      if (resepAku().some(r => r.id === p.resep)) M.resep = p.resep;
      M.subtitle = p.subtitle_bahasa || "auto";
    }
    renderResep();
    renderInduk();
  };
  const p = DAFTAR_PROYEK.find(x => x.nama === M.induk);
  if (!p) {
    ket.textContent = "";
    $("#ide").placeholder = "Contoh: penjual bakso keliling bertemu pelanggan lamanya di depan warung, ternyata pelanggan itu teman SD-nya.";
  } else {
    const bagian = [];
    if (p.tokoh?.length) bagian.push("Tokoh: " + p.tokoh.join(", "));
    if (p.ada_suara) bagian.push("suara (voice ID)");
    if (p.ada_gambar) bagian.push("acuan wajah/tema gambar");
    ket.textContent = `Membuat Episode ${(p.episode_ke || 1) + 1} dari "${p.judul || p.nama}". Diwariskan otomatis: ${bagian.join(", ") || "konteks cerita"}.`;
    $("#ide").placeholder = "Tulis lanjutan ceritanya untuk episode ini (mis. konflik baru, adegan berikutnya, atau kelanjutan dari ending episode lalu).";
  }
}
const SUBTITLE_OPSI = [
  ["auto", "Ikuti resep (bawaan)"],
  ["id", "Indonesia"],
  ["en", "Inggris (English)"],
  ["dual-id", "Dual (Dialog + Indonesia)"],
  ["dual-en", "Dual (Dialog + Inggris)"],
  ["ms", "Melayu"],
  ["ja", "Jepang (日本語)"],
  ["ko", "Korea (한국어)"],
  ["zh", "Mandarin (中文)"],
  ["ar", "Arab (العربية)"],
  ["off", "Tanpa subtitle"],
];
const labelSubtitle = k => (SUBTITLE_OPSI.find(([id]) => id === k) || SUBTITLE_OPSI[0])[1];
const opsiSubtitleHtml = val => SUBTITLE_OPSI.map(([id, n]) => `<option value="${id}" ${id === (val || "auto") ? "selected" : ""}>${esc(n)}</option>`).join("");
const resepAku = () => (st().resep || []);
function renderResep() {
  const ada = Object.fromEntries(resepAku().map(r => [r.id, r]));
  if (!ada[M.resep] && resepAku().length) M.resep = resepAku()[0].id;
  $("#resepGrid").innerHTML = SEMUA_RESEP.map(([id, n, k]) => `<button class="resep" data-r="${id}" aria-pressed="${id === M.resep}" ${ada[id] ? "" : "disabled"}><b>${n}</b><span>${k}</span>${ada[id] ? "" : "<em>Segera</em>"}</button>`).join("");
  $("#resepGrid").querySelectorAll(".resep:not(:disabled)").forEach(b => b.onclick = () => {M.resep = b.dataset.r; renderResep()});
  const r = ada[M.resep] || {masukan: []};
  const pInduk = DAFTAR_PROYEK.find(x => x.nama === M.induk);
  const mInduk = (pInduk && pInduk.resep === M.resep) ? (pInduk.masukan || {}) : {};
  $("#isianResep").innerHTML = r.masukan.map(m => `<label class="judul-isian" for="isi-${m.k}">${esc(m.label)}${m.wajib && !mInduk[m.k] ? "" : " <span style='font-weight:400;color:var(--tinta3)'>(" + (mInduk[m.k] ? "diwariskan dari episode lalu, isi/unggah jika mau ganti" : "boleh kosong") + ")</span>"}</label>` +
    (m.berkas ? `<div class="tempel" style="margin-bottom:18px"><input type="file" id="isi-${m.k}" accept="image/png,image/jpeg,image/webp" style="padding-top:10px"><span id="ket-${m.k}" style="align-self:center;color:var(--tinta2);font-size:14px">${M.berkas[m.k] ? "Terunggah" : (mInduk[m.k] ? "Pakai dari episode lalu" : "")}</span></div>`
      : m.panjang ? `<textarea class="ide" id="isi-${m.k}" style="min-height:80px;margin-bottom:18px"></textarea>` : `<input class="ide" id="isi-${m.k}" style="min-height:44px;margin-bottom:18px;width:100%">`)).join("");
  r.masukan.filter(m => m.berkas).forEach(m => $("#isi-" + m.k).onchange = async e => {
    const f = e.target.files[0]; if (!f) return; $("#ket-" + m.k).textContent = "Mengunggah…";
    const res = await fetch("/api/unggah", {method: "POST", headers: {"X-Token": T, "X-Nama": encodeURIComponent(f.name)}, body: f}).then(x => x.json()).catch(() => ({}));
    if (res.ok) {M.berkas[m.k] = res.id; $("#ket-" + m.k).textContent = "Terunggah"} else $("#ket-" + m.k).textContent = res.pesan || "Gagal mengunggah";
  });
  $("#labelIde").textContent = r.masukan.length ? "Ide tambahan (boleh kosong)" : "Idenya";
  const ide = IDE[M.resep] || [];
  $("#contohIde").innerHTML = ide.map((x, i) => `<button data-i="${i}">${esc(x)}</button>`).join("");
  $("#contohIde").onclick = e => {const b = e.target.closest("button"); if (b) {$("#ide").value = ide[+b.dataset.i]; $("#ide").focus()}};
  if ($("#subBahasaBox")) {
    $("#subBahasaBox").classList.toggle("hide", !!r.tanpa_dialog);
    if ($("#subBahasa")) {
      $("#subBahasa").innerHTML = opsiSubtitleHtml(M.subtitle);
      $("#subBahasa").onchange = e => {M.subtitle = e.target.value};
    }
  }
}
$("#bukaSiap").onclick = () => {$("#mulai").classList.add("hide"); $("#siap").classList.remove("hide"); renderSiap()};
$("#bukaStudio").onclick = async () => {
  const ide = $("#ide").value.trim(), r = resepAku().find(x => x.id === M.resep) || {masukan: []};
  const pInduk = DAFTAR_PROYEK.find(x => x.nama === M.induk);
  const mInduk = (pInduk && pInduk.resep === M.resep) ? (pInduk.masukan || {}) : {};
  const isian = {}; for (const m of r.masukan.filter(m => !m.berkas)) isian[m.k] = ($("#isi-" + m.k)?.value || "").trim();
  const kurang = r.masukan.find(m => m.wajib && (m.berkas ? (!M.berkas[m.k] && !mInduk[m.k]) : (!isian[m.k] && !mInduk[m.k])));
  if (kurang) {toast(`${kurang.label} belum diisi.`); $("#isi-" + kurang.k)?.focus(); return}
  if (!r.masukan.length && ide.length < 10) {toast("Tulis idenya dulu, satu atau dua kalimat."); $("#ide").focus(); return}
  $("#bukaStudio").disabled = true;
  try {
    const res = await api("/api/proyek/baru", {ide, resep: M.resep, isian, berkas: M.berkas, induk: M.induk || "", subtitle_bahasa: r.tanpa_dialog ? "off" : ($("#subBahasa")?.value || M.subtitle || "auto")});
    if (!res.ok) {toast(res.pesan || "Belum bisa mulai."); return}
    S.log = []; S.logN = 0; S.D = null; S.json = ""; S.lihat = null; S.pilih = null; S.tawaran = null; S.mon = "";
    M.induk = ""; M.berkas = {};
    $("#mulai").classList.add("hide"); await tarik();
  } finally {$("#bukaStudio").disabled = false}
};
$("#lanjutTerakhir").onclick = () => $("#mulai").classList.add("hide");
function bukaMulaiBaru(indukNama = "") {
  $("#ide").value = "";
  muatDaftarProyek(indukNama).then(() => { renderResep(); $("#mulai").classList.remove("hide"); $("#ide").focus(); });
}
$("#baruBtn").onclick = async () => {
  if (D().kerja) return toast("Tunggu pekerjaan yang sedang jalan selesai dulu.");
  bukaMulaiBaru("");
};

/* ============================ STUDIO ============================ */
const LANGKAH = [{k: "cerita", n: "Cerita", ket: "Naskah dan pembagian adegan"}, {k: "suara", n: "Suara", ket: "Dialog dan efek suara"},
  {k: "gambar", n: "Pemain & lokasi", ket: "Wajah pemain, gambar tiap adegan"}, {k: "siap", n: "Persiapan syuting", ket: "Arahan tiap adegan, dicek dulu"},
  {k: "syuting", n: "Syuting", ket: "Sewa studio GPU, rekam semua adegan"}, {k: "sunting", n: "Sunting & simpan", ket: "Gabung, judul, subtitle"}];
const POS = {naskah: 0, suara: 1, gambar: 2, prompt: 3, "siap-sewa": 4, sewa: 4, render: 4, rakit: 5, ekspor: 5, selesai: 6};
const LANGKAH_KERJA = {audisi: "suara", revisi: "cerita", naskah: "cerita", suara: "suara", gambar: "gambar", prompt: "siap", sewa: "syuting", hapus: "syuting", rakit: "sunting", ekspor: "sunting"};
const TINJAU = {naskah: "cerita", suara: "cerita", gambar: "suara", prompt: "gambar", "siap-sewa": "syuting", sewa: "syuting", render: "syuting", rakit: "syuting", ekspor: "sunting", selesai: "sunting"};
const pos = () => POS[D().tahap] ?? 0;
const pandang = () => S.lihat || (D().kerja && LANGKAH_KERJA[D().kerja]) || (D().galat && LANGKAH_KERJA[D().galat.split(": ")[0]])
  || (D().tahap === "suara" && D().audisi ? "suara" : null) || TINJAU[D().tahap] || "cerita";
const besar = s => s ? s[0].toUpperCase() + s.slice(1) : "";
const kecil = s => s ? s[0].toLowerCase() + s.slice(1) : "";
const adeganNo = id => (D().klip || []).findIndex(k => k.id === id) + 1;

function renderLangkah() {
  const p = pos(), v = pandang(), kerja = D().kerja && LANGKAH_KERJA[D().kerja];
  const td = (resepAku().find(r => r.id === D().resep) || {}).tanpa_dialog;
  $("#langkah").innerHTML = LANGKAH.map((l0, i) => {
    const l = td && l0.k === "suara" ? {...l0, n: "Musik", ket: "Musik latar tiap video"} : td && l0.k === "cerita" ? {...l0, n: "Rencana", ket: "Baju, tempat, dan 7 shot tiap video"} : l0;
    const selesai = i < p, kini = i === p, bisa = i <= p || kerja === l.k;
    const tanda = kerja === l.k ? `<span class="bulat kini"><span class="putar-kecil"></span></span>` : `<span class="bulat ${selesai ? "ok" : kini ? "kini" : ""}">${selesai ? "✓" : i + 1}</span>`;
    return `<li class="${selesai || kini ? "" : "nanti"}"><button data-k="${l.k}" ${bisa ? "" : "disabled"} aria-current="${v === l.k}">${tanda}<span><b>${l.n}</b><small>${l.ket}</small></span></button></li>`}).join("");
  $("#langkah").querySelectorAll("button").forEach(b => b.onclick = () => {S.lihat = b.dataset.k; if (S.lihat === "sunting" && D().final) S.layar = "final"; renderSemua()});
}

/* ---- bahasa manusia untuk catatan kerja ---- */
function ramahPerintah(cmd) {
  if (!cmd) return null;
  if (/suara-lokal\.py/.test(cmd)) return "Membuat suara dialog lokal";
  if (/efek-lokal\.py\s+musik/.test(cmd)) return "Membuat musik latar lokal";
  if (/efek-lokal\.py\s+buat/.test(cmd)) return "Membuat efek suara lokal";
  if (/efek-lokal\.py\s+rakit/.test(cmd)) return "Mencampur dialog dan efek suara lokal";
  if (/suara\.py/.test(cmd)) return "Merekam suara dialog di ElevenLabs";
  if (/potong-dialog/.test(cmd)) return "Memotong suara per kalimat";
  if (/efek\.py buat/.test(cmd)) return "Membuat efek suara";
  if (/efek\.py rakit/.test(cmd)) return "Mencampur dialog dan efek suara";
  if (/gambar\.sh|banyak\.sh|gambar-agy\.sh/.test(cmd)) return "Menggambar dengan skrip gambar";
  if (/potong-kunci/.test(cmd)) return "Menyiapkan suara tiap adegan";
  if (/rakit-episode/.test(cmd)) return "Menggabungkan adegan";
  if (/finishing|judul-ftv/.test(cmd)) return "Memberi warna dan judul";
  if (/buat-subtitle/.test(cmd)) return "Membuat subtitle";
  if (/samakan-warna/.test(cmd)) return "Menyamakan warna antar adegan";
  if (/voices|elevenlabs/i.test(cmd)) return "Memilih suara pemain";
  if (/ffmpeg/.test(cmd)) return "Mengolah audio/video (ffmpeg)";
  return null;
}
function ramah(l) {
  const m = l.m || "";
  if (l.jenis === "progres") return m;
  if (l.jenis === "alat") {
    const [alat, ...sisa] = m.split(": "); const a = sisa.join(": ");
    if (alat === "Antigravity") {
      const [sub, ...det] = a.split(": "); const d = det.join(": ");
      if (sub === "generate_image") return d ? "Membuat gambar: " + d : "Membuat gambar";
      const dariCmd = ramahPerintah(d || l.cmd);
      if (dariCmd) return dariCmd;
      if (d && /\.(png|jpg)$/i.test(d)) return "Memproses gambar " + d.split("/").pop();
      if (d && /(rencana\.json|naskah\.md|storyboard\.md|dialog\.json|efek\.json|suara\.json|gambar\.json|render\.json|edl\.json)/.test(d)) {
        return "Memproses " + d.split("/").pop();
      }
      return null;
    }
    if (alat === "Codex") {
      const [sub, ...det] = a.split(": "); const d = det.join(": ");
      if (sub === "image_generation") return d ? "Membuat gambar: " + d : "Membuat gambar";
      const dariCmd = ramahPerintah(d || l.cmd);
      if (dariCmd) return dariCmd;
      if (d && /\.(png|jpg)$/i.test(d)) return "Memproses gambar " + d.split("/").pop();
      return null;
    }
    if (alat === "Read") {if (/DRAMA-AI\.md/.test(a)) return "Membaca resep drama"; if (/\.(png|jpg)$/i.test(a)) return "Memeriksa gambar " + a.split("/").pop(); return null}
    if (alat === "Write" || alat === "Edit") {
      if (/rencana\.json/.test(a)) return "Menyusun rencana adegan"; if (/naskah\.md/.test(a)) return "Menulis naskah";
      if (/suara\/dialog\.json/.test(a)) return "Menyiapkan naskah untuk direkam"; if (/efek\.json/.test(a)) return "Menyusun daftar efek suara";
      const k = a.match(/prompt\/(K\d+)/); if (k) return "Menulis arahan adegan " + adeganNo(k[1]);
      if (/render\.json/.test(a)) return "Menyusun urutan syuting"; if (/gambar\.json|suara\.json/.test(a)) return "Mencatat hasil";
      if (/edl\.json/.test(a)) return "Menyusun urutan potongan"; return null}
    if (alat === "Bash") {
      return ramahPerintah(a) || null}
    return null;
  }
  if (l.jenis === "gpu") {let k = m.match(/^Render (K\d+)/); if (k) return "Merekam adegan " + adeganNo(k[1]); k = m.match(/^(K\d+) jadi dalam ([\d.]+) dtk/); if (k) return `Adegan ${adeganNo(k[1])} selesai direkam (${Math.round(k[2])} detik)`;
    k = m.match(/^(K\d+): retake/); if (k) return `Adegan ${adeganNo(k[1])} direkam ulang, gerak bibirnya kurang pas`; return m}
  if (l.jenis === "peringatan" || l.jenis === "galat" || l.jenis === "selesai" || l.jenis === "uang") return m;
  if (l.jenis === "agen" && /^Agen mulai/.test(m)) return "Asisten mulai bekerja";
  return null;
}
function awalKerja() {                       // indeks catatan tempat tugas yang sedang jalan dimulai
  const k = D().kerja, pola = k === "sewa" || k === "hapus" ? /^Pod di akun sebelum sewa|^Menghapus pod/ : new RegExp("^Agen mulai(?: \\([^)]+\\))?: " + k + "$");
  for (let i = S.log.length - 1; i >= 0; i--) if (pola.test(S.log[i].m)) return i;
  return S.log.length;
}
function aktivitas() {
  const out = [], i0 = awalKerja(), t0 = S.log[i0]?.t;
  if (t0) S.kerjaSejak = new Date(t0.replace(" ", "T")).getTime();
  for (const l of S.log.slice(i0)) {
    const r = ramah(l);
    if (!r) continue;
    const teks = (typeof l.persen === "number" ? `[${l.persen}%] ` : "") + r;
    if (out[out.length - 1] !== teks) out.push(teks);
  }
  return out.slice(-5);
}

/* ---- papan: SATU hal yang perlu dilakukan sekarang ---- */
function papan(judul, ket, aksi, salah) {
  $("#papan").classList.toggle("salah", !!salah);
  $("#papanTeks").innerHTML = `<h1>${judul}</h1>${ket ? `<p>${ket}</p>` : ""}`;
  const el = $("#papanAksi"); el.innerHTML = "";
  (aksi || []).forEach(([l, fn, c]) => {const b = document.createElement("button"); b.className = "btn " + (c || ""); b.textContent = l;
    b.onclick = async e => {if (b.disabled) return; b.disabled = true; const t0 = b.textContent; b.textContent = "Sebentar…";   // tanda langsung: layar baru berubah beberapa detik kemudian
      try {await fn(e)} finally {setTimeout(() => {b.disabled = false; b.textContent = t0}, 1500)}};
    el.appendChild(b)});
}
const NAMA_KERJA = {audisi: "Asisten sedang mencari calon suara", revisi: "Asisten sedang mengubah sesuai catatanmu", naskah: "Asisten sedang menulis cerita", suara: "Asisten sedang membuat suara", gambar: "Asisten sedang menggambar pemain dan lokasi", prompt: "Asisten sedang menyiapkan syuting",
  sewa: "Syuting berjalan", hapus: "Mematikan studio GPU", rakit: "Asisten sedang menyunting", ekspor: "Menyimpan video"};
function progresRender(d) {
  if (d.kerja !== "sewa") return "";
  const klip = d.klip || [];
  const halus = d.gpu?.tahap === "menghaluskan 60 fps";
  const selesai = klip.filter(k => halus ? k.video60 : k.st === "jadi").length;
  const pct = klip.length ? Math.floor(100 * selesai / klip.length) : 0;
  const label = halus ? "Penghalusan 60 fps" : "Render video";
  return `<div style="margin-top:12px;font-size:14px"><b>${label} · ${pct}%</b> · ${selesai} dari ${klip.length} klip selesai
    <div class="prog" style="height:10px" role="progressbar" aria-label="${label}" aria-valuenow="${pct}"><div style="width:${pct}%"></div></div></div>`;
}
function progresUnduh(d) {
  const list = d.unduh || [];
  if (!list.length) return "";
  return list.map(u => {
    const mbDone = koma((u.terunduh || 0) / 1e6, 1), mbTot = koma((u.ukuran || 0) / 1e6, 1);
    const ket = u.status === "memeriksa"
      ? "Memeriksa keutuhan berkas (MD5)…"
      : [
          "Mengunduh dari server GPU",
          u.mbps > 0 ? `${koma(u.mbps, 2)} Mbps (${koma(u.mb_dtk, 2)} MB/dtk)` : "",
          u.sisa_dtk != null ? `sisa ${jamMenit(u.sisa_dtk)}` : "",
          `${u.samb_aktif}/${u.samb_total} sambungan`
        ].filter(Boolean).join(" · ");
    return `<div style="margin-top:10px;font-size:14px"><b>Unduh ${esc(u.label)} · ${u.persen}%</b> · ${mbDone} / ${mbTot} MB
      <div class="prog" style="height:10px" role="progressbar" aria-label="Unduh ${esc(u.label)}" aria-valuenow="${u.persen}"><div style="width:${u.persen}%"></div></div>
      <div style="font-size:12.5px;color:var(--tinta2)">${esc(ket)}</div></div>`;
  }).join("");
}

let praSewa;
async function cekInternet(s) {
  s.sibuk = true;
  const kontrol = new AbortController();
  const batas = setTimeout(() => kontrol.abort(), 12000);
  try {
    const mulai = performance.now();
    const r = await fetch("https://speed.cloudflare.com/__down?bytes=1000000", {
      cache: "no-store", credentials: "omit", referrerPolicy: "no-referrer", signal: kontrol.signal
    });
    if (!r.ok || (await r.arrayBuffer()).byteLength !== 1000000) throw Error();
    const laju = 8000 / Math.max(1, performance.now() - mulai);
    const nilai = 1 + [2, 5, 10, 25].filter(b => laju >= b).length;
    const rating = ["Sangat lambat", "Lambat", "Cukup", "Cepat", "Sangat cepat"][nilai - 1];
    s.hasil = `Unduh ±${koma(laju, 2)} Mbps · ${rating} (${nilai}/5)`;
    s.lambat = nilai <= 2;
  } catch {
    s.hasil = "Kecepatan belum terukur. Coba cek ulang atau lanjutkan.";
    s.lambat = false;
  } finally {
    clearTimeout(batas);
    s.sibuk = false;
    if (praSewa === s) renderPapan();
  }
}

function renderPraSewa(el, d) {
  if (!praSewa || praSewa.folder !== d.folder) {
    praSewa = {folder: d.folder, drive: false};
    cekInternet(praSewa);
  }
  const s = praSewa;
  el.classList.remove("hide");
  el.classList.toggle("salah", !s.sibuk && !!s.lambat);
  el.innerHTML = `<div class="papan-teks">
    <b>${s.sibuk ? "Mengukur kecepatan internet…" : esc(s.hasil)}</b>
    <p>Tes unduh 1 MB dari Cloudflare. Kecepatan dari server GPU bisa berbeda.</p>
    <label><input type="checkbox" id="pilihDrive" ${s.drive ? "checked" : ""}> Simpan juga ke Google Drive (gdrive)</label>
    <p>Klip dan video akhir diunggah dari komputer saat masing-masing siap. Unduhan lokal tetap diperlukan.</p>
    </div><button class="btn" id="cekInternet" ${s.sibuk ? "disabled" : ""}>Cek ulang kecepatan</button>`;
  $("#pilihDrive").onchange = e => {s.drive = e.target.checked};
  $("#cekInternet").onclick = () => {cekInternet(s); renderPapan()};
}

function renderKoneksi(d) {
  const el = $("#koneksi"), u = d.koneksi;
  if (d.tahap === "siap-sewa" && !d.kerja) return renderPraSewa(el, d);
  if (d.tahap !== "siap-sewa") praSewa = null;
  el.classList.toggle("hide", !u || (!u.detik && !u.drive));
  if (!u || (!u.detik && !u.drive)) return;
  const jenis = d.tahap === "rakit" ? "klip" : ["ekspor", "selesai"].includes(d.tahap) && d.final ? "final" : null;
  const hasil = u[jenis], lambat = u.nilai <= 2;
  const tawar = jenis && !d.kerja && (hasil?.status === "gagal" || (!hasil && lambat && !u.drive));
  el.classList.toggle("salah", lambat || hasil?.status === "gagal");
  el.innerHTML = `<div class="papan-teks"><b>${u.detik ? `Unduh dari server · ${koma(u.mbps, 2)} Mbps · ${esc(u.rating)} (${u.nilai}/5)` : "Menunggu hasil render"}</b>
    <p>${u.drive ? "Penyimpanan lokal dan Google Drive" : "Rata-rata selama transfer video, termasuk waktu menyambung ke server."}</p>
    ${hasil?.pesan && !d.kerja ? `<p>${esc(hasil.pesan)}</p>` : ""}
    ${tawar ? `<p>Unggah ${jenis === "klip" ? "semua klip render" : "video akhir"} dari komputer ke Google Drive (gdrive)? Salinan lokal tetap ada.</p>` : ""}</div>`;
  if (!tawar) return;
  const aksi = document.createElement("div");
  aksi.className = "papan-aksi";
  for (const unggah of [true, false]) {
    const btn = document.createElement("button");
    btn.className = unggah ? "btn utama" : "btn";
    btn.textContent = unggah ? "Unggah ke Google Drive" : "Tidak";
    btn.onclick = async () => {
      try {
        const r = await api("/api/drive", {id: u.id, jenis, unggah});
        if (!r.ok) toast(r.pesan);
        await tarik();
      } catch {toast("Studio tidak menjawab.")}
    };
    aksi.append(btn);
  }
  el.append(aksi);
}
function renderPapan() {
  renderKoneksi(D());
  const d = D();
  if (!d.ada) return papan("Belum ada video.", "", [["Bikin video", () => $("#mulai").classList.remove("hide"), "utama"]]);
  if (d.kerja) {
    const a = aktivitas(); if (d.kerja === "sewa" || d.kerja === "hapus") {const t0 = S.log[awalKerja()]?.t; if (t0) S.kerjaSejak = new Date(t0.replace(" ", "T")).getTime()}
    const lama = S.kerjaSejak ? `<span id="lama">${jamMenit((Date.now() - S.kerjaSejak) / 1000)}</span>` : "";
    const pct = typeof d.progres === "number" ? d.progres : null;
    const infoKerja = [lama, pct !== null ? `<span id="persen">${d.kerja === "sewa" ? "Estimasi total " : ""}${pct}%</span>` : ""].filter(Boolean).join(" · ");
    $("#papan").classList.remove("salah");
    $("#papanTeks").innerHTML = `<h1 style="display:flex;gap:10px;align-items:center"><span class="putar-kecil" style="width:18px;height:18px"></span>${NAMA_KERJA[d.kerja] || "Bekerja"} <span style="font-weight:600;color:var(--tinta2);font-size:15px">${infoKerja}</span></h1>
      ${pct !== null ? `<div class="prog"><div style="width:${pct}%"></div></div>` : ""}
      ${progresRender(d)}
      ${progresUnduh(d)}
      ${d.sedang ? `<div class="sedang-ini">${esc(d.sedang)}</div>` : ""}
      ${d.kerja === "sewa" && (d.gpu?.comfy_url || (d.gpu?.st === "nyala" && d.gpu?.port)) ? (() => { const cu = d.gpu.comfy_url || `http://127.0.0.1:${d.gpu.port}`; return `<div style="margin:6px 0 4px;font-size:13.5px">ComfyUI siap: <a class="tautan" href="${esc(cu)}" target="_blank" rel="noopener">${esc(cu)}</a></div>`; })() : ""}
      ${d.kerja === "sewa" ? `<p>Kamu boleh meninggalkan laptop, asal jangan ditutup atau tidur. Begitu semua adegan terekam, studio dimatikan sendiri.</p>` : ""}
      <ul class="kerja-list">${a.map(x => `<li>${esc(x)}</li>`).join("") || (d.kerja === "sewa" ? "" : "<li>Menyiapkan…</li>")}</ul>`;
    const el = $("#papanAksi"); el.innerHTML = "";
    if (d.kerja === "drive") {$("#papanTeks h1").textContent = "Mengunggah ke Google Drive"; return}
    if (d.kerja !== "hapus" && d.kerja !== "ekspor") {const b = document.createElement("button"); b.className = "btn"; b.textContent = d.kerja === "sewa" ? "Batalkan dan matikan studio" : "Hentikan";
      b.onclick = async () => {if (d.kerja === "sewa" && !(await tanya({judul: "Batalkan syuting?", teks: "Studio GPU langsung dimatikan. Adegan yang sudah selesai direkam tetap tersimpan; sisanya perlu sewa lagi.", ya: "Batalkan syuting", tidak: "Lanjut syuting"}))) return; await api("/api/batal", {}); toast("Dihentikan.")}; el.appendChild(b)}
    return;
  }
  if (d.gpu?.id) {
    const pesanGalat = d.galat ? esc(d.galat.replace(/^sewa:\s*/i, "")).slice(0, 320) + ` <button class="tautan" onclick="document.getElementById('laci').classList.remove('hide')">Lihat catatan kerja</button><br>` : "";
    return papan("Studio GPU masih menyala tanpa pekerjaan.", pesanGalat + "Tagihan vast.ai terus berjalan sampai studio dimatikan. Kamu bisa lanjutkan syuting di pod ini setelah memperbaiki masalah, atau matikan sekarang.",
      [["Lanjutkan di pod ini", () => tugas("sewa", {lanjut: true, maks: d.gpu.maks || 0.5}), "utama"],
       ["Matikan studio sekarang", () => tugas("hapus"), "merah"]], true);
  }
  if (d.galat) {
    const [j, ...s] = d.galat.split(": "); const pesan = s.join(": ");
    let lagi = j === "sewa" ? [["Lihat harga sewa lagi", async () => {await api("/api/galat/tutup", {}); S.tawaran = null; tarik()}, "utama"]] : [["Coba lagi", () => tugas(j), "utama"]];
    if (/Masuk lagi ke Codex/.test(pesan)) lagi = [["Masuk lagi ke Codex", () => {P.buka = "codex"; $("#siap").classList.remove("hide"); muatStatus()}, "utama"], ["Coba lagi", () => tugas(j), "kecil"]];
    return papan({naskah: "Cerita belum berhasil dibuat.", suara: "Suara belum berhasil dibuat.", gambar: "Gambar belum lengkap.", prompt: "Persiapan syuting belum lolos cek.", sewa: /belum ada yang disewa/i.test(pesan) ? "Sewa studio belum berhasil." : "Syuting terhenti. Studio sudah dimatikan.", rakit: "Penyuntingan belum berhasil.", ekspor: "Video belum tersimpan."}[j] || "Ada yang gagal.",
      esc(pesan).slice(0, 420) + ` <button class="tautan" onclick="document.getElementById('laci').classList.remove('hide')">Lihat catatan kerja</button>`, lagi, true);
  }
  const t = d.tahap, n = (d.klip || []).length;
  if (t === "naskah") return papan("Cerita belum dibuat.", "", [["Tulis cerita", () => tugas("naskah"), "utama"]]);
  const ubah = (tahap, label) => [label, () => mintaRevisi(tahap), "kecil"];
  const tanpaDialog = (resepAku().find(r => r.id === d.resep) || {}).tanpa_dialog;
  const elOk = !!st().kunci_el?.ok;
  if (t === "suara" && tanpaDialog) return papan("Rencana videonya sudah jadi. Baca dulu di bawah.", "Kalau cocok, buat musik latar lokal (gratis di laptop) atau lewat ElevenLabs.",
    [["Buat musik lokal (gratis)", () => tugas("suara", {lewat: "lokal"}), "utama"],
     ...(elOk ? [["Buat musik (ElevenLabs)", izinMusik, ""]] : []),
     ubah("cerita", "Ubah rencana")]);
  if (t === "suara") {
    if (!d.audisi) {
      if (d.induk && d.pilihan_suara && Object.keys(d.pilihan_suara).length) {
        const indukLokal = d.suara_lewat === "lokal" || Object.values(d.pilihan_suara).some(v => /^(edge|piper|sapi|say|espeak|lokal):/.test(v || ""));
        return papan("Ceritanya sudah jadi. Suara dari episode lalu sudah terpasang.", "Kamu bisa langsung membuat dialog dengan suara yang sama agar konsisten, atau dengarkan calon suara lain.",
          [[indukLokal ? "Pakai suara lokal episode lalu" : "Pakai suara episode lalu, buat dialog", indukLokal ? () => tugas("suara", {lewat: "lokal"}) : izinSuara, "utama"],
           ["Dengarkan calon lokal (gratis)", () => tugas("audisi", {lewat: "lokal"}), ""],
           ...(elOk ? [["Dengarkan calon ElevenLabs", () => tugas("audisi", {lewat: "elevenlabs"}), "kecil"]] : []),
           ubah("cerita", "Ubah cerita")]);
      }
      return papan("Ceritanya sudah jadi. Baca dulu di bawah.", "Pilih pembuatan suara dialog & efek suara lokal (gratis di laptop) atau lewat ElevenLabs.",
        [["Dengarkan calon suara lokal (gratis)", () => tugas("audisi", {lewat: "lokal"}), "utama"],
         ["Buat suara & efek lokal langsung", () => tugas("suara", {lewat: "lokal"}), ""],
         ...(elOk ? [["Calon suara ElevenLabs", () => tugas("audisi", {lewat: "elevenlabs"}), "kecil"], ["Biar asisten pilih (ElevenLabs)", izinSuara, "kecil"]] : []),
         ubah("cerita", "Ubah cerita")]);
    }
    const isLokal = d.suara_lewat === "lokal" || Object.values(d.audisi || {}).flat().some(c => /^(edge|piper|sapi|say|espeak|lokal):/.test(c.voice_id || ""));
    const lengkap = d.tokoh.every(x => S.pilihSuara[x.id] || !(d.audisi[x.id] || []).length);
    if (isLokal) {
      return papan(lengkap ? "Suara lokal sudah dipilih." : "Pilih satu suara lokal untuk tiap pemain di bawah.", "Putar contohnya, pilih yang paling cocok, lalu buat dialog & efek suara secara lokal di laptop (gratis).",
        [["Pakai suara ini, buat dialog & efek (lokal)", async () => {if (!lengkap) return toast("Masih ada pemain yang belum dipilih suaranya."); await api("/api/pilih-suara", {pilih: S.pilihSuara}); tugas("suara", {lewat: "lokal"})}, "utama"],
         ["Buat ulang calon lokal", () => tugas("audisi", {lewat: "lokal"}), "kecil"],
         ...(elOk ? [["Ganti ke ElevenLabs", () => tugas("audisi", {lewat: "elevenlabs"}), "kecil"]] : []),
         ubah("cerita", "Ubah cerita")]);
    }
    return papan(lengkap ? "Suara sudah dipilih." : "Pilih satu suara untuk tiap pemain di bawah.", "Putar contohnya, pilih yang paling cocok, lalu buat dialog lengkapnya. Memakai kredit ElevenLabs-mu.",
      [["Pakai suara ini, buat dialog", async () => {if (!lengkap) return toast("Masih ada pemain yang belum dipilih suaranya."); await api("/api/pilih-suara", {pilih: S.pilihSuara}); izinSuara()}, "utama"],
       ["Ganti ke suara lokal (gratis)", () => tugas("audisi", {lewat: "lokal"}), "kecil"],
       ["Cari calon lain", () => tugas("audisi", {lewat: "elevenlabs"}), "kecil"], ubah("cerita", "Ubah cerita")]);
  }
  if (t === "gambar") {const ada = st().gambar || [];
    const tdG = (resepAku().find(r => r.id === d.resep) || {}).tanpa_dialog;
    return papan(tdG ? "Musiknya sudah jadi. Dengarkan dulu di bawah." : "Suaranya sudah jadi. Dengarkan dulu di bawah.", `Kalau cocok, lanjut membuat wajah pemain dan gambar tiap adegan lewat ${D().otak === "codex" ? "Codex" : "Antigravity"} atau ComfyUI Lokal.`,
      [["Buat gambar (" + (D().otak === "codex" ? "Codex" : "Antigravity") + ")", buatGambar, "utama"],
       ["Buat di ComfyUI Lokal", buatGambarComfy, ""],
       ubah("suara", tdG ? "Ubah musik" : "Ubah suara")])}
  if (t === "prompt") return papan("Gambarnya sudah jadi. Lihat satu per satu.", "Ini saat terakhir yang murah untuk mengganti: sesudah syuting dimulai, tiap perubahan berarti sewa studio lagi.",
    [["Sudah cocok, siapkan syuting", () => tugas("prompt"), "utama"], ubah("gambar", "Ganti gambar")]);
  if (t === "siap-sewa") {
    const o = S.tawaran;
    if (!o) {mintaTawaran(); return papan(`Semua ${n} adegan siap direkam.`, "Sedang mencari studio GPU termurah yang internetnya kencang…", [])}
    if (o.galat) return papan("Daftar studio GPU belum bisa dibaca.", esc(o.galat).slice(0, 200), [["Cari lagi", () => {S.tawaran = null; renderPapan()}, "utama"]], true);
    return papan(`Semua ${n} adegan siap direkam. Tinggal sewa studio.`, `Studio termurah sekarang $${koma(o.per_jam, 2)} per jam (${rp(o.per_jam)}). Semua adegan direkam berurutan dalam satu kali sewa, lalu studio dimatikan otomatis.`,
      [["Mulai syuting", izinSyuting, "utama"], ["Cari harga lagi", () => {S.tawaran = null; renderPapan()}, "kecil"]]);
  }
  if (t === "sewa" || t === "render") return papan("Syuting terhenti di tengah jalan.", "Studio sempat tertutup saat syuting. Studio GPU sudah mati, adegan yang sudah jadi tetap tersimpan. Pulihkan untuk menyewa lagi dan merekam sisanya.",
    [["Coba mulai ulang", async () => {try {const r = await api("/api/pulihkan-syuting", {}); if (!r.ok) return toast(r.pesan || "Belum bisa dipulihkan.")} catch (e) {return toast("Aplikasi tidak menjawab.")} S.tawaran = null; S.lihat = null; tarik()}, "utama"],
     ["Catatan kerja", () => $("#laci").classList.remove("hide"), ""]], true);
  if (t === "rakit") {const b = d.biaya || {};
    const subKet = tanpaDialog ? "" : ` Auto subtitle: <b>${esc(labelSubtitle(d.subtitle_bahasa))}</b> (bisa diganti di bawah sebelum digabungkan).`;
    return papan("Syuting selesai, studio GPU sudah dimatikan.", `Lama sewa ${koma(b.sewa_menit || 0)} menit, ±$${koma(b.sewa_usd || 0, 2)} (${rp(b.sewa_usd || 0)}). Tonton tiap adegan di pita bawah, lalu gabungkan jadi satu video. Menggabungkan dikerjakan di laptop, gratis.${subKet}`,
      [["Gabungkan jadi satu video", () => tugas("rakit", {subtitle_bahasa: $("#subBahasaStudio")?.value || d.subtitle_bahasa || "auto"}), "utama"]])}
  if (t === "ekspor") {
    const subKet = tanpaDialog || d.subtitle_bahasa === "off" ? "tanpa subtitle" : `dengan judul dan subtitle (${labelSubtitle(d.subtitle_bahasa)})`;
    return papan("Videonya sudah jadi. Tonton dulu di layar kanan.", `Panjang ${koma(d.durasi_final || 0)} detik, ${subKet}.`,
      [["Simpan video", () => tugas("ekspor"), "utama"], ...(tanpaDialog ? [] : [["Rakit ulang subtitle", () => tugas("rakit", {subtitle_bahasa: $("#subBahasaStudio")?.value || d.subtitle_bahasa || "auto"}), "kecil"]])]);
  }
  if (t === "selesai") return papan("Selesai. Videomu sudah tersimpan.", `Berkasnya: <b>${esc(folderPendek(d))}/${esc(d.ekspor || d.final)}</b>${(d.final_semua || []).length > 1 ? `, dan semua ${d.final_semua.length} video di folder <b>${esc(folderPendek(d))}/final</b>` : ""}. Studio GPU sudah mati, tidak ada tagihan berjalan. Saat mengunggah, beri label konten AI.`, [["Buat episode selanjutnya", () => bukaMulaiBaru(d.nama), "utama"], ["Bikin video baru", () => bukaMulaiBaru(""), ""]]);
  papan("Menunggu…", "", []);
}
const folderPendek = d => "OpikPun/" + (d.nama || "");   // path lengkap (/Volumes/...) terlalu panjang dan membuka letak disk
async function buatGambar() {
  await muatStatus(true); const ada = st().gambar || [];
  const otak = D().otak || "antigravity";
  if (!ada.length) {toast("Belum ada pembuat gambar yang terhubung."); P.buka = "codex"; $("#siap").classList.remove("hide"); return renderSiap()}
  return tugas("gambar", {lewat: ada.includes(otak) ? otak : ada[0]});
}
async function buatGambarComfy() {
  await muatStatus(true);
  if (!st().comfy_local?.ok) return toast("ComfyUI Lokal belum menyala di http://127.0.0.1:8188. Jalankan ComfyUI dulu lalu coba lagi.");
  return tugas("gambar", {lewat: "comfy_local"});
}
async function mintaRevisi(tahap) {
  const d = D(), judul = {cerita: "Ubah cerita", suara: "Ubah suara", gambar: "Ganti gambar"}[tahap];
  const sasaran = tahap === "gambar" ? [...d.tokoh.filter(x => x.wajah).map(x => [x.wajah, "Wajah " + x.nama]), ...d.klip.filter(k => k.plat).map(k => [k.plat, "Gambar adegan " + adeganNo(k.id) + " (" + k.nama + ")"])] : [];
  const contoh = {cerita: "Contoh: kalimat terakhir Wulan dibuat lebih lucu; Darman jangan terlalu malu.", suara: "Contoh: suara Darman terlalu tua, cari yang lebih muda dan hangat.", gambar: "Contoh: warungnya kurang ramai, tambah dua pembeli di belakang."}[tahap];
  $("#dlg").innerHTML = `<h4>${judul}</h4><p>Tulis apa yang mau diubah. Asisten hanya mengubah bagian itu; yang lain tetap.${tahap === "cerita" ? " Sesudahnya suara dan gambar dibuat ulang." : ""}</p>
    ${sasaran.length ? `<label class="judul-isian" for="revSasaran">Gambar yang diganti</label><select id="revSasaran" class="ide" style="min-height:44px;margin-bottom:12px;width:100%">${sasaran.map(([f, n]) => `<option value="${esc(f)}">${esc(n)}</option>`).join("")}</select>` : ""}
    <textarea id="revCatatan" class="ide" placeholder="${esc(contoh)}" style="min-height:110px;margin-bottom:14px"></textarea>
    <div class="dlg-aksi"><button class="btn" id="dTidak">Batal</button><button class="btn utama" id="dYa">Ubah</button></div>`;
  $("#tirai").classList.remove("hide"); $("#revCatatan").focus();
  $("#dTidak").onclick = () => $("#tirai").classList.add("hide");
  $("#dYa").onclick = () => {const c = $("#revCatatan").value.trim(); if (c.length < 3) return toast("Tulis dulu apa yang mau diubah.");
    const s = $("#revSasaran"); $("#tirai").classList.add("hide"); tugas("revisi", {tahap, catatan: c, target: s ? s.value + " (" + s.selectedOptions[0].textContent + ")" : ""})};
}
async function mintaTawaran() {if (S.mintaTawaran) return; S.mintaTawaran = true; try {S.tawaran = await api("/api/penawaran")} catch (e) {S.tawaran = {galat: "Aplikasi tidak menjawab."}} S.mintaTawaran = false; renderPapan(); renderIsi()}
function tanya({judul, teks, baris, total, ya = "Setuju", tidak = "Batal"}) {
  return new Promise(res => {
    $("#dlg").innerHTML = `<h4>${judul}</h4><p>${teks}</p>${baris ? `<dl>${baris.map(b => `<dt>${b[0]}</dt><dd>${b[1]}</dd>`).join("")}${total ? `<dt class="total">${total[0]}</dt><dd class="total">${total[1]}</dd>` : ""}</dl>` : ""}
      <div class="dlg-aksi"><button class="btn" id="dTidak">${tidak}</button><button class="btn utama" id="dYa">${ya}</button></div>`;
    $("#tirai").classList.remove("hide"); $("#dYa").focus();
    const tutup = v => {$("#tirai").classList.add("hide"); res(v)}; $("#dYa").onclick = () => tutup(true); $("#dTidak").onclick = () => tutup(false);
  });
}
async function izinSuara() {
  const d = D(), huruf = d.dialog.reduce((a, x) => a + x.x.length + (x.tag || "").length, 0);
  if (await tanya({judul: "Buat suara dialog dan efek?", teks: "Asisten memanggil ElevenLabs memakai kuncimu. Kredit dipotong dari akun ElevenLabs-mu, bukan dari OpikPun.",
    baris: [[`Dialog ${d.dialog.length} kalimat`, `±${huruf.toLocaleString("id-ID")} kredit`], ["Efek suara beberapa lapis", "±1.000 sampai 2.500 kredit"], ["Akunmu", esc((st().kunci_el?.ket || "").replace("Kunci benar. ", "")) || "ElevenLabs"]],
    ya: "Buat suara"})) tugas("suara", {lewat: "elevenlabs"});
}
async function izinMusik() {
  const n = new Set(D().klip.map(k => k.grup || k.id)).size;
  if (await tanya({judul: "Buat musik latar?", teks: "Asisten memanggil ElevenLabs Music memakai kuncimu, satu lagu instrumental ±20 detik per video. Kredit dipotong dari akun ElevenLabs-mu, bukan dari OpikPun.",
    baris: [[`${n} video`, `${n} lagu, ±20 detik`], ["Akunmu", esc((st().kunci_el?.ket || "").replace("Kunci benar. ", "")) || "ElevenLabs"]], ya: "Buat musik"})) tugas("suara", {lewat: "elevenlabs"});
}
async function izinSyuting() {
  if (praSewa?.sibuk) return toast("Tunggu sebentar sampai tes koneksi selesai.");
  const drive = !!praSewa?.drive;
  const d = D(), o = S.tawaran, maks = +Math.min(o.per_jam + 0.10, o.batas || 99).toFixed(3);     // tawaran termurah sering keburu diambil orang: beri ruang ke tawaran berikutnya
  if (await tanya({judul: "Sewa studio GPU dan mulai syuting?", teks: `Aplikasi menyewa satu ${esc(o.gpu || "GPU")} di vast.ai memakai saldomu, memasang mesinnya, merekam semua adegan, mengunduh hasilnya, lalu langsung mematikan studio.`,
    baris: [["Harga sewa sekarang", `$${koma(o.per_jam, 3)} per jam (${rp(o.per_jam)})`], ["Kalau keburu diambil orang", `tawaran berikutnya, paling mahal $${koma(maks, 2)} per jam`], ["Pasang mesin dan model (tiap kali sewa)", "±5 sampai 30 menit"], [`Rekam ${d.klip.length} adegan`, "beberapa menit"], ["Selama syuting", "biarkan laptop menyala dan layarnya terbuka"], ["Kalau laptop mati di tengah jalan", "studio dimatikan penjaga otomatis"]],
    total: ["Perkiraan vast.ai untuk sewa ini", `$${koma(o.total, 2)} (${rp(o.total)})`],
    ya: drive ? "Sewa dan salin hasil ke Drive" : "Sewa dan simpan lokal"})) tugas("sewa", {maks, drive});
}
async function tugas(jenis, data = {}) {
  try {const r = await api("/api/tugas", {jenis, ...data}); if (!r.ok) toast(r.pesan || "Belum bisa dijalankan.")} catch (e) {toast("Aplikasi tidak menjawab.")}
  S.lihat = null; tarik();
}

/* ---- isi meja: bahan langkah yang sedang dilihat ---- */
function kataBibir(k) {if (k.bibir == null) return k.shots.some(s => s.d.length) ? `<span class="blm">belum diukur</span>` : `<span class="blm">tanpa dialog</span>`;
  return k.bibir >= BIBIR_MIN ? `<span class="ya">pas (${koma(k.bibir, 2)})</span>` : `<span class="krg">kurang pas (${koma(k.bibir, 2)})</span>`}
function isiCerita(d) {
  if (!d.dialog?.length && !d.klip?.length) return `<div class="kosong">${d.kerja === "naskah" ? "Asisten sedang membaca resep lalu menulis ceritanya. Biasanya beberapa menit." : "Cerita belum ada."}</div>`;
  return `<article class="halaman"><p class="jdl">${esc(d.judul || "Tanpa judul")}</p><p class="sub">${esc((resepAku().find(r => r.id === d.resep) || {}).nama || "video")}, ${d.klip.length} adegan${d.dialog.length ? `, ${d.dialog.length} kalimat` : ", tanpa dialog"}</p>
    ${d.tokoh.map(t => `<p class="pemain"><b style="color:${warnaTokoh(t.id)}">${esc(t.nama)}</b>, ${esc(kecil(t.ket).split(/[;.]/)[0])}.</p>`).join("")}
    ${d.klip.map((k, i) => `<p class="adegan">Adegan ${i + 1}. ${esc(k.nama)}</p><p class="aksi">${esc(k.ket)}</p>
      ${k.shots.flatMap(s => s.d).map(j => {const x = d.dialog[j]; return `<div class="ucap"><b style="color:${warnaTokoh(x.s)}">${esc(tokoh(x.s).nama)}</b>${esc(x.x)}${x.arti ? `<i>${esc(x.arti)}</i>` : ""}</div>`}).join("") || `<p class="aksi">(tanpa dialog)</p>`}`).join("")}
    ${d.dialog.filter(x => tokoh(x.s).narator).length ? `<p class="adegan">Narator</p>` + d.dialog.filter(x => tokoh(x.s).narator).map(x => `<div class="ucap"><b>${esc(tokoh(x.s).nama)}</b>${esc(x.x)}${x.arti ? `<i>${esc(x.arti)}</i>` : ""}</div>`).join("") : ""}</article>`;
}
function isiAudisi(d) {
  return `<p style="margin:0 0 14px;color:var(--tinta2)">Putar contoh tiap calon, lalu klik pilihanmu. Suara yang dipilih dipakai untuk seluruh dialog.</p>` +
    d.tokoh.filter(x => (d.audisi[x.id] || []).length).map(x => `<h3>${esc(x.nama)}${x.narator ? " (narator)" : ""} <span style="font-weight:400;color:var(--tinta2);font-size:14px">${esc(x.suara || "")}</span></h3>` +
      d.audisi[x.id].map(c => `<div class="suara-kartu" style="grid-template-columns:auto 1fr auto;${S.pilihSuara[x.id] === c.voice_id ? "border-color:var(--tinta);background:#fff8de" : ""}">
        <span class="muka" style="background:${warnaTokoh(x.id)};width:40px;height:40px">${esc((c.nama || "?")[0])}</span><div><b>${esc(c.nama || c.voice_id)}</b> <span style="color:var(--tinta2)">${esc(c.ket || "")}</span>
        <audio controls preload="none" src="${berkas(c.contoh)}" style="margin-top:6px"></audio></div>
        <button class="btn ${S.pilihSuara[x.id] === c.voice_id ? "utama" : ""} kecil" data-pilih="${esc(x.id)}" data-v="${esc(c.voice_id)}">${S.pilihSuara[x.id] === c.voice_id ? "Dipilih" : "Pilih"}</button></div>`).join("")).join("");
}
function isiSuara(d) {
  const infoLokal = d.suara?.mode === "lokal" ? `<div class="catatan ok" style="margin:0 0 14px">Dibuat secara <b>lokal</b>${d.suara?.mesin ? ` (${esc(d.suara.mesin)})` : ""} tanpa kredit ElevenLabs. Aset SFX milikmu bisa ditaruh di <code>~/OpikPun/aset-sfx</code>, atau klik <b>Ubah suara</b> untuk mengatur efek/suara.</div>` : "";
  if (d.suara?.musik) return infoLokal + `<h3>Musik tiap video</h3>` + Object.entries(d.suara.musik).map(([v, f]) => `<div class="suara-kartu" style="grid-template-columns:auto 1fr"><b>Video ${esc(v.replace(/^o/, ""))}</b><audio controls preload="metadata" src="${berkas(f)}"></audio></div>`).join("");
  if (!d.durasi && d.audisi && d.kerja !== "suara") return isiAudisi(d);
  if (!d.durasi) return `<div class="kosong">${d.kerja === "suara" ? (d.suara_lewat === "lokal" ? "Sedang membuat dialog dan efek suara secara lokal di laptop…" : "Asisten sedang merekam dialog dan membuat efek suara.") : d.kerja === "audisi" ? (d.suara_lewat === "lokal" ? "Sedang membuat contoh calon suara lokal…" : "Asisten sedang mencari calon suara untuk tiap pemain.") : "Suara dibuat sesudah cerita disetujui."}</div>`;
  const trek = d.suara?.trek || {}, nm = d.suara?.nama_suara || {};
  return infoLokal + `<h3>Dengarkan semuanya</h3><div class="suara-kartu" style="grid-template-columns:1fr"><audio controls preload="metadata" src="${berkas(d.suara?.episode || "suara/audio-episode.wav")}" id="audEp"></audio></div>
    <h3>Suara tiap pemain</h3>${d.tokoh.map(t => `<div class="suara-kartu">${t.wajah ? `<img class="muka" src="${berkas(t.wajah)}" alt="">` : `<span class="muka" style="background:${warnaTokoh(t.id)}">${esc(t.nama[0])}</span>`}
      <div><b>${esc(t.nama)}</b> <span style="color:var(--tinta2)">${nm[t.id] ? "suara " + esc(nm[t.id]) : ""}</span></div>${trek[t.id] ? `<audio controls preload="metadata" src="${berkas(trek[t.id])}"></audio>` : "<span></span>"}</div>`).join("")}
    <h3>Kalimat demi kalimat</h3>${d.dialog.map((x, i) => `<button class="kalimat" data-t="${x.t}"><time>${jamMenit(x.t)}</time><span><b style="color:${warnaTokoh(x.s)}">${esc(tokoh(x.s).nama)}</b> ${esc(x.x)}</span></button>`).join("")}`;
}
function isiGambar(d) {
  const muka = (d.tokoh || []).filter(t => t.wajah), lok = (d.klip || []).filter(k => k.plat);
  if (!muka.length && !lok.length) return `<div class="kosong">${d.kerja === "gambar" ? "Asisten sedang menggambar. Tiap gambar ±1 sampai 3 menit; hasilnya akan langsung muncul satu per satu di sini." : "Gambar dibuat sesudah suara disetujui."}</div>`;
  const jalan = d.kerja === "gambar" ? `<p style="margin:0 0 14px;color:var(--tinta2)">Asisten masih menggambar sisanya… hasil yang sudah jadi langsung tampil di bawah.</p>` : "";
  return jalan +
    (muka.length ? `<h3>Pemain</h3><div class="galeri">${muka.map(t => `<figure><img class="muka" src="${berkas(t.wajah)}" alt="Wajah ${esc(t.nama)}"><figcaption><b>${esc(t.nama)}</b>${esc(t.ket.split(/[,;.]/)[0])}</figcaption></figure>`).join("")}</div>` : "") +
    (lok.length ? `<h3>Gambar tiap adegan</h3><div class="galeri">${lok.map(k => `<figure class="lok"><button data-k="${k.id}" title="Lihat di layar"><img src="${berkas(k.plat)}" alt="Adegan ${adeganNo(k.id)}"></button><figcaption><b>Adegan ${adeganNo(k.id)}</b>${esc(besar(k.nama))}</figcaption></figure>`).join("")}</div>` : "");
}
function tabelSiap(d) {
  const p = pos();
  return `<table class="siap"><thead><tr><th>Adegan</th><th>Gambar</th><th>${(resepAku().find(r => r.id === d.resep) || {}).tanpa_dialog ? "Musik" : "Suara"}</th><th>Arahan adegan</th><th>Lama</th></tr></thead><tbody>${(d.klip || []).map((k, i) => `<tr><td><b>${i + 1}. ${esc(besar(k.nama))}</b></td>
    <td class="${k.plat ? "ya" : "blm"}">${k.plat ? "Siap" : "Belum"}</td><td class="${d.durasi ? "ya" : "blm"}">${d.durasi ? "Siap" : "Belum"}</td><td class="${p >= 4 ? "ya" : "blm"}">${p >= 4 ? "Lolos cek" : "Belum"}</td><td>${k.frame ? koma(k.frame / 24) + " dtk" : "-"}</td></tr>`).join("")}</tbody></table>`;
}
function isiSiapSyuting(d) {
  return `<p style="margin:0 0 14px;color:var(--tinta2)">Studio GPU disewa per jam. Karena itu semua bahan disiapkan dan dicek di laptop dulu, supaya waktu sewa hanya dipakai untuk merekam.</p>${tabelSiap(d)}`;
}
const FASE = [["menyewa", "Menyewa studio"], ["menunggu pod nyala", "Menyalakan studio"], ["memasang mesin", "Memasang mesin dan model (bagian terlama)"], ["menyambung ke ComfyUI", "Menyambung ke studio"], ["merender", "Merekam adegan"], ["menghaluskan 60 fps", "Penghalusan 60 fps (opsional)"], ["menghapus pod", "Mematikan studio"]];
function panelMesin(g) {
  if (!g.id) return "";
  const m = {...g.mesin};
  // Server yang sudah berjalan sebelum pembaruan masih mencatat sewa di log.
  if (!m.model || !m.tarif) {
    const i = S.log.findLastIndex(l => l.m.startsWith("Pod " + g.id + " disewa "));
    if (i >= 0) {
      m.tawaran ??= S.log[i].m.match(/tawaran (\d+)/)?.[1];
      const nyala = S.log.slice(i).find(l => l.m.startsWith("NYALA:"))?.m.match(/^NYALA: (.+?) \(\$([\d.]+)\/jam\)/);
      if (nyala) {m.model = nyala[1]; m.tarif = Number(nyala[2])}
    }
  }
  const tarif = m.tarif ?? m.tarif_tawaran ?? g.maks;
  const rincian = [
    ["GPU", m.model], ["VRAM", m.vram?.map(v => koma(v) + " GiB").join(" + ")],
    [m.tarif ? "Tarif sewa" : m.tarif_tawaran ? "Tarif tawaran" : "Batas tarif",
      tarif && "$" + koma(tarif, 3) + "/jam (±Rp" + Math.round(tarif * KURS).toLocaleString("id-ID") + ")"],
    ["Lokasi", m.lokasi], ["CPU", m.cpu], ["RAM", m.ram && m.ram + " GB"],
    ["Internet", m.internet && m.internet + " Mbps"], ["ID tawaran", m.tawaran]
  ];
  const comfyUrl = g.comfy_url || (g.st === "nyala" && g.port ? `http://127.0.0.1:${g.port}` : "");
  return `<section class="tawaran"><b>Mesin Vast.ai · Pod #${esc(g.id)}</b><dl class="mesin">${rincian.filter(([,v]) => v).map(([k,v]) => `<div><dt>${k}</dt><dd>${esc(v)}</dd></div>`).join("")}${comfyUrl ? `<div><dt>ComfyUI</dt><dd><a class="tautan" href="${esc(comfyUrl)}" target="_blank" rel="noopener">${esc(comfyUrl)}</a></dd></div>` : ""}</dl></section>`;
}

function waktuRender(k, d) {
  const u = (d.unduh || []).find(x => x.file === k.id + ".mp4" || x.label.startsWith(k.id + " "));
  if (u) {
    return u.status === "memeriksa"
      ? "Memeriksa MD5…"
      : `Mengunduh ${u.persen}% (${koma((u.terunduh || 0) / 1e6, 1)}/${koma((u.ukuran || 0) / 1e6, 1)} MB)`;
  }
  if (k.st === "jalan" && d.kerja === "sewa" && d.gpu?.tahap === "merender") {
    const l = S.log.findLast(l => l.m.startsWith("Menunggu render " + k.id + " (") || l.m.startsWith("Mengunduh hasil " + k.id + " "));
    if (l?.m.startsWith("Mengunduh")) return "Mengunduh hasil";
    const t = l && Date.parse(l.t.replace(" ", "T"));
    if (t && t >= d.gpu.mulai * 1000 - 1000) return `Menunggu hasil <span data-mulai="${t}">${jamMenit((Date.now()-t)/1000)}</span>`;
  }
  if (k.dtk_gpu > 0 && (k.video || k.st === "jadi")) {
    const durasi = k.dtk_gpu < 60 ? koma(k.dtk_gpu) + " dtk" : jamMenit(Math.round(k.dtk_gpu));
    return (k.retake ? "Render terakhir " : "Render GPU ") + durasi;
  }
  return "";
}
setInterval(() => document.querySelectorAll("[data-mulai]").forEach(el => {
  el.textContent = jamMenit((Date.now() - Number(el.dataset.mulai)) / 1000);
}), 1000);

function isiSyuting(d) {
  const g = d.gpu || {}, b = d.biaya || {}, klip = d.klip || [];
  let h = panelMesin(g);
  if (d.kerja === "sewa" || d.kerja === "hapus") {
    const kini = Math.max(0, FASE.findIndex(f => f[0] === g.tahap)), jadi = klip.filter(k => k.st === "jadi").length;
    h += `<ol class="fase">${FASE.map((f, i) => i === 5 && kini !== 5 && !klip.some(k => k.video60) ? "" : `<li class="${i < kini ? "ok" : i === kini ? "kini" : ""}"><span class="tk">${i < kini ? "✓" : i === kini ? '<span class="putar-kecil" style="width:12px;height:12px;border-width:2px"></span>' : ""}</span>
      <span>${f[1]}${i === kini && i === 2 && g.ket ? `<small>${esc(g.ket)}</small>` : ""}${i === 4 && (i === kini || jadi) ? `<small>${jadi} dari ${klip.length} adegan selesai</small>` : ""}</span><span></span></li>`).join("")}</ol>`;
  } else if (d.tahap === "siap-sewa") {
    const o = S.tawaran;
    h += o && !o.galat ? `<div class="tawaran"><dl><dt>Studio termurah saat ini</dt><dd>${esc(o.gpu || "GPU")}${o.lokasi ? ", " + esc(o.lokasi) : ""}</dd><dt>Harga sewa</dt><dd>$${koma(o.per_jam, 3)} per jam (${rp(o.per_jam)})</dd><dt>Kecepatan internet studio</dt><dd>${esc(o.internet)}</dd>
      <dt class="total">Perkiraan vast.ai untuk satu kali sewa</dt><dd class="total">$${koma(o.total, 2)} (${rp(o.total)})</dd></dl></div>
      <p style="color:var(--tinta2);font-size:14px;margin:0 0 16px">Perkiraan itu dihitung alat resep untuk satu jam kerja termasuk mengunduh model ±56 GB. Tagihan asli mengikuti lama sewa yang sebenarnya dan tampil di argo kanan atas. Rupiah memakai kurs kira-kira Rp${KURS.toLocaleString("id-ID")}.</p>` : "";
    h += tabelSiap(d);
  }
  if (klip.some(k => k.video) || d.tahap === "rakit") {
    const tanpaDialog = (resepAku().find(r => r.id === d.resep) || {}).tanpa_dialog;
    if (d.tahap === "rakit" && !tanpaDialog) {
      h += `<div class="tawaran" style="display:flex;gap:12px;align-items:center;flex-wrap:wrap"><label for="subBahasaStudio" style="font-weight:700;margin:0">Bahasa auto subtitle:</label><select id="subBahasaStudio" class="btn kecil" style="min-height:36px;padding:0 10px" ${d.kerja ? "disabled" : ""}>${opsiSubtitleHtml(d.subtitle_bahasa)}</select></div>`;
    }
    h += `<h3>Hasil rekaman</h3><table class="siap"><thead><tr><th>Adegan</th><th>Hasil</th><th>Gerak bibir</th><th>Waktu render</th></tr></thead><tbody>${klip.map((k, i) => `<tr><td><b>${i + 1}. ${esc(besar(k.nama))}</b></td>
      <td>${k.video ? `<button class="tautan" data-k="${k.id}">Tonton</button>` : `<span class="blm">${k.st === "jalan" ? "sedang direkam" : "belum"}</span>`}${k.retake ? ` <span class="blm">(direkam 2 kali)</span>` : ""}</td><td>${kataBibir(k)}</td><td>${waktuRender(k, d) || "—"}</td></tr>`).join("")}</tbody></table>`;
    if (b.sewa_menit) h += `<h3>Biaya studio</h3><div class="tawaran"><dl><dt>Lama sewa</dt><dd>${koma(b.sewa_menit)} menit${b.jumlah_sewa > 1 ? `, ${b.jumlah_sewa} kali sewa` : ""}</dd>${b.pasang_menit ? `<dt>Di antaranya memasang mesin</dt><dd>${koma(b.pasang_menit)} menit</dd>` : ""}<dt>Harga sewa</dt><dd>$${koma(b.per_jam || 0, 3)} per jam</dd>
      <dt class="total">Sewa studio</dt><dd class="total">±$${koma(b.sewa_usd || 0, 2)} (${rp(b.sewa_usd || 0)})</dd></dl></div><p style="color:var(--tinta2);font-size:14px;margin:0">Belum termasuk biaya unduh data di vast.ai (biasanya kecil). Angka pastinya ada di halaman Billing vast.ai.</p>`;
  }
  return h || `<div class="kosong">Syuting dimulai sesudah semua bahan siap.</div>`;
}
function isiSunting(d) {
  const tanpaDialog = (resepAku().find(r => r.id === d.resep) || {}).tanpa_dialog;
  const kotakSub = tanpaDialog ? "" : `<div class="tawaran" style="display:flex;gap:12px;align-items:center;flex-wrap:wrap"><label for="subBahasaStudio" style="font-weight:700;margin:0">Bahasa auto subtitle:</label><select id="subBahasaStudio" class="btn kecil" style="min-height:36px;padding:0 10px" ${d.kerja ? "disabled" : ""}>${opsiSubtitleHtml(d.subtitle_bahasa)}</select><span style="color:var(--tinta2);font-size:13.5px">${d.tahap === "ekspor" ? "Pilih bahasa lalu tekan Rakit ulang subtitle di atas jika ingin mengganti." : "Dipakai saat menggabungkan video akhir."}</span></div>`;
  if (!d.final) return kotakSub + `<div class="kosong">${d.kerja === "rakit" ? "Asisten sedang menggabungkan adegan, mengganti suara dengan trek bersih, memberi judul dan subtitle." : "Video digabungkan sesudah syuting selesai."}</div>`;
  const subInfo = tanpaDialog || d.subtitle_bahasa === "off" ? "tanpa subtitle" : "subtitle " + labelSubtitle(d.subtitle_bahasa);
  return kotakSub + `<div class="tawaran"><dl><dt>Judul</dt><dd>${esc(d.judul)}</dd><dt>Panjang</dt><dd>${koma(d.durasi_final || 0)} detik</dd><dt>Bentuk</dt><dd>Tegak 9:16, ${esc(subInfo)}</dd>
    <dt>Berkas</dt><dd style="word-break:break-all;max-width:420px">${esc(folderPendek(d))}/${esc(d.ekspor || d.final)}</dd></dl></div>
    <p style="color:var(--tinta2);font-size:14px">Saat mengunggah ke media sosial, beri label konten AI dan sebut "MiniMax H3" di keterangan (syarat lisensi modelnya).</p>`;
}
function renderIsi() {
  const d = D(), v = pandang(), el = $("#isi"), sc = el.scrollTop;
  if (el.querySelector("audio") && [...el.querySelectorAll("audio")].some(a => !a.paused)) return;       // jangan memotong suara yang sedang diputar
  el.innerHTML = !d.ada ? "" : ({cerita: isiCerita, suara: isiSuara, gambar: isiGambar, siap: isiSiapSyuting, syuting: isiSyuting, sunting: isiSunting}[v] || isiCerita)(d);
  el.scrollTop = sc;
  el.querySelectorAll("[data-k]").forEach(b => b.onclick = () => pilihAdegan(b.dataset.k, true));
  el.querySelectorAll("[data-pilih]").forEach(b => b.onclick = () => {S.pilihSuara[b.dataset.pilih] = b.dataset.v; renderIsi(); renderPapan()});
  el.querySelectorAll(".kalimat").forEach(b => b.onclick = () => {const a = $("#audEp"); if (a) {a.currentTime = Math.max(0, +b.dataset.t - 0.15); a.play().catch(() => {})}});
  const subSel = el.querySelector("#subBahasaStudio");
  if (subSel) subSel.onchange = async e => {
    const val = e.target.value;
    const r = await api("/api/subtitle", {subtitle_bahasa: val});
    if (!r.ok) {toast(r.pesan || "Gagal mengubah bahasa subtitle."); return tarik()}
    toast("Bahasa subtitle: " + labelSubtitle(val));
    tarik();
  };
}

/* ---- pita adegan + layar ---- */
function renderPita() {
  const d = D(), klip = d.klip || [];
  if (!klip.length) {$("#pita").innerHTML = `<span class="pita-kosong">Adegan-adegan filmmu berjajar di sini sesudah cerita jadi.</span>`; return}
  if (!S.pilih || !klip.some(k => k.id === S.pilih)) S.pilih = klip[0].id;
  $("#pita").innerHTML = klip.map((k, i) => {
    const gbr = (k.cuplikan || [])[0] || k.plat, ucap = k.shots.flatMap(s => s.d).map(j => d.dialog[j]?.x).filter(Boolean).join(" ") || k.ket;
    const stt = {belum: ["Belum direkam", ""], siap: ["Siap direkam", ""], jalan: ["Sedang direkam…", "jalan"], gagal: ["Direkam ulang…", "jalan"],
      jadi: [k.bibir != null && k.bibir < BIBIR_MIN ? "Jadi, gerak bibir kurang pas" : "Jadi", k.bibir != null && k.bibir < BIBIR_MIN ? "krg" : "ok"]}[k.st] || ["", ""];
    const waktu = waktuRender(k, d);
    return `<button class="adegan-k" data-k="${k.id}" aria-pressed="${S.pilih === k.id && S.layar === "adegan"}">${gbr ? `<img class="gbr" src="${berkas(gbr)}" alt="">` : `<span class="gbr">${i + 1}</span>`}
      <span class="teks"><b>${i + 1}. ${esc(besar(k.nama))}</b><span class="ucapan">${esc(ucap)}</span><span class="st ${stt[1]}">${stt[0]}${k.frame ? " · " + koma(k.frame / 24) + " dtk" : ""}</span>${waktu ? `<span class="durasi-render">${waktu}</span>` : ""}</span></button>`}).join("");
  $("#pita").querySelectorAll(".adegan-k").forEach(b => b.onclick = () => pilihAdegan(b.dataset.k, false));
}
function pilihAdegan(id, putar) {S.pilih = id; S.layar = "adegan"; renderPita(); renderLayar(putar)}
const vid = $("#vid");
function renderLayar(putar) {
  const d = D(), k = (d.klip || []).find(x => x.id === S.pilih);
  let jenis = "slate", src = "", kap = "";
  if (S.layar === "final" && d.final) {jenis = "video"; src = d.ekspor || d.final; kap = d.judul || "Video jadi"}
  else if (k?.video) {jenis = "video"; src = k.video; kap = `Adegan ${adeganNo(k.id)}. ${besar(k.nama)}`}
  else if (k?.plat) {jenis = "gambar"; src = k.plat; kap = `Adegan ${adeganNo(k.id)}. ${besar(k.nama)} (gambar, belum direkam)`}
  const kunci = jenis + "|" + src + "|" + (jenis === "video" ? "" : S.versi);
  if (kunci !== S.mon) {
    S.mon = kunci; vid.classList.toggle("hide", jenis !== "video"); $("#gbrLayar").classList.toggle("hide", jenis !== "gambar"); $("#slate").classList.toggle("hide", jenis !== "slate");
    if (jenis === "video") {vid.src = berkas(src)} else {vid.pause(); vid.removeAttribute("src")}
    if (jenis === "gambar") $("#gbrLayar").src = berkas(src);
    if (jenis === "slate") {$("#slate b").textContent = k ? `Adegan ${adeganNo(k.id)}` : "OpikPun Studio"; $("#slate span").textContent = k ? "Gambarnya dibuat di langkah Pemain & lokasi." : "Layar film. Hasil tiap langkah tampil di sini."}
    $("#kap").textContent = kap; $("#kap").classList.toggle("hide", !kap); $("#putar").disabled = jenis !== "video"; $("#jam").textContent = jenis === "video" ? "" : "";
  }
  if (putar && jenis === "video") vid.play().catch(() => {});
}
vid.addEventListener("timeupdate", () => $("#jam").textContent = jamMenit(vid.currentTime) + " / " + jamMenit(vid.duration || 0));
vid.addEventListener("play", () => $("#putar").innerHTML = '<svg viewBox="0 0 10 10"><path d="M2 1h2.2v8H2zM5.8 1H8v8H5.8z"/></svg>');
vid.addEventListener("pause", () => $("#putar").innerHTML = '<svg viewBox="0 0 10 10"><path d="M2 1l7 4-7 4z"/></svg>');
$("#putar").onclick = () => vid.paused ? vid.play().catch(() => {}) : vid.pause();

let urutanSaldo = 0;
async function muatSaldo() {
  const urutan = ++urutanSaldo;
  let s;
  try { s = await api("/api/saldo-vast") } catch { s = {} }
  if (urutan !== urutanSaldo) return;
  const ada = Number.isFinite(s.usd);
  const nilai = ada ? "$" + koma(s.usd, 3) : "—";
  const jam = ada ? new Date(s.waktu * 1000).toLocaleTimeString("id-ID") : "";
  const ket = s.status === "kosong" ? "Kunci belum diisi" : s.status === "ok" ? "Diperbarui " + jam :
    ada ? "Saldo lama · " + jam : "Gagal diperbarui";
  document.querySelectorAll(".saldo-vast").forEach(el => {
    el.innerHTML = `Saldo Vast.ai ${nilai}<small>${esc(ket)}</small>`;
  });
}
muatSaldo();
setInterval(muatSaldo, 15000);
document.addEventListener("visibilitychange", () => { if (!document.hidden) muatSaldo() });

/* ---- argo studio GPU ---- */
function renderArgo() {
  const g = D().gpu || {}, b = D().biaya || {}, el = $("#argo");
  if (g.st === "siap" || g.st === "nyala") {
    const dtk = Date.now() / 1000 - (g.mulai || Date.now() / 1000), usd = dtk / 3600 * (g.per_jam || g.maks || 0);
    el.className = "argo jalan"; el.innerHTML = `<span class="lampu"></span>Argo studio jalan <b>${jamMenit(dtk)}</b> ${rp(usd)}`;
  } else {el.className = "argo"; el.innerHTML = `<span class="lampu"></span>Studio GPU mati${b.sewa_usd ? `, terpakai ${rp(b.sewa_usd)}` : ", tidak ada tagihan"}`}
  const lama = document.getElementById("lama"); if (lama && S.kerjaSejak) lama.textContent = jamMenit((Date.now() - S.kerjaSejak) / 1000);
}
setInterval(renderArgo, 1000);

/* ---- catatan kerja ---- */
function renderLog() {$("#logList").innerHTML = S.log.slice(-400).map(l => {
  const badgeProses = l.proses ? `<span class="log-proses">${esc(l.proses)}</span>` : "";
  const badgePersen = typeof l.persen === "number" ? `<span class="log-persen">${l.persen}%</span>` : "";
  return `<li class="${esc(l.jenis)}"><time>${esc(l.t.slice(11))}</time>${badgeProses}${badgePersen}${esc(l.m)}${l.cmd ? `<code>${esc(l.cmd)}</code>` : ""}</li>`;
}).join("") || "<li>Belum ada.</li>"}
$("#logBtn").onclick = () => {$("#laci").classList.toggle("hide"); const l = $("#laci"); l.scrollTop = l.scrollHeight};
document.addEventListener("keydown", e => {if (e.key === "Escape") {$("#laci").classList.add("hide"); if (!$("#tirai").classList.contains("hide")) {if ($("#dTidak")) $("#dTidak").click(); else $("#tirai").classList.add("hide")}}});
document.addEventListener("click", e => {if (!e.target.closest("#laci,#logBtn,.tautan,#papan")) $("#laci").classList.add("hide")});

function renderSemua() {renderLangkah(); renderPapan(); renderIsi(); renderPita(); renderLayar(); renderArgo()}
async function tarik() {
  try {
    const d = await api("/api/proyek"), lg = await api("/api/log?dari=" + S.logN);
    S.putus = 0;
    if (Array.isArray(lg) && lg.length) {S.log.push(...lg); S.logN += lg.length; if (!$("#laci").classList.contains("hide")) renderLog()}
    if (!d.ada) {S.D = d; $("#lanjutBox").classList.add("hide"); return}
    if (d.kerja && d.kerja !== S.kerjaLama) {S.kerjaSejak = Date.now(); S.lihat = null}      // tugas baru mulai
    if (!d.kerja) S.kerjaSejak = null;
    S.kerjaLama = d.kerja;
    const js = JSON.stringify(d);
    if (js !== S.json) {
      S.json = js; S.D = d; S.versi++;
      if (d.tahap !== S.tahapLama) {S.tahapLama = d.tahap; S.lihat = null; if (d.tahap !== "siap-sewa") S.tawaran = null; if (d.final) S.layar = "final"}
      $("#judulFilm").innerHTML = d.judul ? `<b>${esc(d.judul)}</b>` : esc(d.ide).slice(0, 70);
      if ($("#otakPilih")) {$("#otakPilih").value = d.otak || "antigravity"; $("#otakPilih").disabled = !!d.kerja}
      $("#lanjutBox").classList.remove("hide"); $("#lanjutJudul").textContent = d.judul || d.ide.slice(0, 60); $("#lanjutKet").textContent = d.tahap === "selesai" ? " Sudah selesai." : " Belum selesai, bisa dilanjutkan.";
      renderSemua();
    } else {if (d.kerja) renderPapan(); if (d.tahap === "siap-sewa" && !S.tawaran) renderPapan()}
  } catch (e) {
    if (++S.putus >= 3) papan("Aplikasi OpikPun tidak menjawab.", "Pastikan jendela Mulai-OpikPun masih terbuka di laptop ini. Kalau tertutup, buka lagi; pekerjaanmu tersimpan.", [], true);
  }
}
$("#logBtn").addEventListener("click", renderLog);
if ($("#otakPilih")) $("#otakPilih").onchange = async e => {
  const r = await api("/api/otak", {otak: e.target.value});
  if (!r.ok) {toast(r.pesan || "Gagal mengganti otak."); return tarik()}
  toast("Otak diganti ke " + (e.target.value === "codex" ? "Codex" : "Antigravity"));
  tarik();
};
setInterval(tarik, 2500);
(async () => {
  try {await muatStatus(true)} catch (e) {
    $("#siap").classList.remove("hide");
    $("#siapDaftar").textContent = e instanceof TypeError ? "Aplikasi tidak menjawab. Buka ulang Mulai-OpikPun." : e.message;
    $("#siapLanjut").disabled = true;
    return;
  }
  await tarik();
  if (!st().siap) {$("#siap").classList.remove("hide"); renderSiap()}
  else if (!S.D?.ada) $("#mulai").classList.remove("hide");
})();
