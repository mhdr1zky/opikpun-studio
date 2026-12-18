(() => {
  const token = new URLSearchParams(location.search).get("t");
  let terakhir = "", waktu = 0;
  function lapor(jenis, error, lokasi = "") {
    const detail = String(error?.stack || error?.message || error || "Tanpa detail");
    const pesan = (jenis + " " + lokasi + "\n" + detail).slice(0, 7000)
      .replace(/(https?:\/\/[^\s?]+)\?\S+/gi, "$1?[disamarkan]");
    if (!token || (pesan === terakhir && Date.now() - waktu < 10000)) return;
    terakhir = pesan;
    waktu = Date.now();
    fetch("/api/debug", {
      method: "POST", headers: {"X-Token": token}, body: pesan, keepalive: true
    }).catch(() => {});
  }
  window.addEventListener("error", e => lapor("JavaScript", e.error || e.message,
    (e.filename || "").split("?")[0] + ":" + e.lineno + ":" + e.colno));
  window.addEventListener("unhandledrejection", e => lapor("Promise", e.reason));
})();
