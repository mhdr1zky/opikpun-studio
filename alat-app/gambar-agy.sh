#!/bin/bash
# gambar-agy.sh: bikin gambar dengan Nano Banana (Gemini) lewat Antigravity CLI `agy`, jalur 3 skill nano-banana paket OpikPun AI.
#
#   bash alat/gambar-agy.sh <folder-keluar> <berkas-prompt | "prompt langsung"> [id-percakapan]
#
# - Gambar acuan ditaruh di <folder-keluar> dan disebut di prompt ("Open and look at acuan-x.png first ...").
# - Set yang harus nyambung (tokoh/tempat sama) = SATU percakapan: pakai id-percakapan yang dicetak panggilan pertama.
# - Mencetak satu baris akhir: "OK gambar=<n> percakapan=<id> folder=<folder>" atau "GAGAL: <sebab>" (keluar bukan nol).
#   Nol gambar SELALU dianggap gagal. Jatah habis dilaporkan terang supaya tidak diulang-ulang.
set -uo pipefail
OUT="${1:?folder keluar}"; SRC="${2:?prompt}"; CID="${3:-}"
command -v agy >/dev/null 2>&1 || { echo "GAGAL: perintah agy (Antigravity CLI) tidak ditemukan di laptop ini"; exit 5; }
mkdir -p "$OUT"
if [ -f "$SRC" ]; then PROMPT=$(cat "$SRC"); else PROMPT="$SRC"; fi
cd "$OUT" || { echo "GAGAL: folder $OUT tidak bisa dibuka"; exit 5; }
RULES="Use your image generation tool. Save every image you make into the current directory as PNG, using exactly the file names requested below (if none are requested, name them 1.png, 2.png, ...). Do not edit, crop, or post-process the images. Do not create any other files. Reply with the file names and their pixel sizes.

"
sidik() { for f in *.png; do [ -f "$f" ] && echo "$f $( { md5sum "$f" 2>/dev/null || md5 -q "$f"; } | cut -d' ' -f1)"; done; }
LAMA=$(sidik)
T=$(date +%s); LOG=".agy-$T.json"; ERR=".agy-$T.err"
ARGS=(-p "$RULES$PROMPT" --dangerously-skip-permissions --output-format json --print-timeout 600s)
[ -n "$CID" ] && ARGS=(--conversation "$CID" "${ARGS[@]}")
agy "${ARGS[@]}" </dev/null >"$LOG" 2>"$ERR"; RC=$?
N=0
while read -r baris; do [ -z "$baris" ] && continue; echo "$LAMA" | grep -qxF "$baris" || N=$((N+1)); done <<< "$(sidik)"
BARU=$(sed -n 's/.*"conversation_id": *"\([^"]*\)".*/\1/p' "$LOG" | head -1)
if [ "$N" -eq 0 ]; then
  if grep -qiE 'quota|RESOURCE_EXHAUSTED|rate.?limit|usage limit|limit (has been )?reached|too many requests|429' "$LOG" "$ERR" 2>/dev/null; then
    echo "GAGAL: jatah gambar Gemini (agy) sedang habis. Tidak ada gambar dibuat. Log: $OUT/$LOG"; exit 3
  fi
  if grep -qiE 'sign in|not signed in|unauthenticated|login' "$ERR" 2>/dev/null; then
    echo "GAGAL: agy belum masuk ke akun Google di laptop ini"; exit 4
  fi
  echo "GAGAL: agy tidak menghasilkan gambar (kode $RC). Log: $OUT/$LOG dan $OUT/$ERR"; exit 2
fi
echo "OK gambar=$N percakapan=${BARU:-$CID} folder=$OUT"
