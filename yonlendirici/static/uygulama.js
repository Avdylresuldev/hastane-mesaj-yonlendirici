// Sayfa bu dosya olmadan da çalışır; burada yalnızca kolaylıklar var.
document.documentElement.classList.add("js");

// Bekleyen mesajlar kendiliğinden yenilenir; bir yazı yazılırken ya da kutu açıkken sayfa elinden alınmaz.
const yenile = document.querySelector("[data-yenile]");
if (yenile) setInterval(() => {
  const mesgul = document.activeElement?.matches("input,select,textarea") || getSelection().toString() || window.degisti;
  if (!mesgul && !document.hidden) location.reload();
}, 30000);
addEventListener("toggle", () => { window.degisti = true; }, true);

document.addEventListener("click", async (e) => {
  const d = e.target.closest("[data-kopyala]");
  if (!d) return;
  const pre = d.closest(".mesaj").querySelector("pre"), eski = d.textContent;
  try { await navigator.clipboard.writeText(pre.textContent); d.textContent = "Kopyalandı"; }
  catch { getSelection().selectAllChildren(pre); d.textContent = "Seçildi, Ctrl+C yap"; }  // http üzerinde pano kapalı olabilir
  setTimeout(() => { d.textContent = eski; }, 2500);
});
