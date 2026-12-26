"""Mesajı yapılacak işe çevirir. Metinler sabittir, model yazmaz; tıbbi öneri içermez."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

from .depo import BEKLEME, Depo
from .siniflandirici import BIRIM_ADI

ISTEK = {
    "randevu": ("Randevu isteği", "Uygun saati bul, cevapla"),
    "fatura": ("Ödeme ya da fatura sorusu", "Kayda bak, cevapla"),
    "sonuc": ("Sonuç sorusu", "Sonuç çıktı mı bak, yorumlamadan bildir"),
    "sikayet": ("Şikâyet ya da teşekkür", "Kaydet, yazılı cevap ver"),
    "belge": ("Belge isteği", "Kimliği doğrula, belgeyi hazırla"),
    "tibbi": ("Tıbbi soru", "Hekime ilet, buradan öneri verme"),
}


@dataclass(frozen=True)
class Is:
    oncelik: int
    m: dict[str, Any]
    baslik: str
    yap: str
    adimlar: list[str]
    cevap: str = ""

    @property
    def mailto(self) -> str:
        adres = quote(self.m["iletisim"]) if "@" in self.m["iletisim"] else ""
        return f"mailto:{adres}?subject={quote('Mesajınız hakkında')}&body={quote(self.cevap)}"


def sure(dakika: int) -> str:
    return f"{dakika} dakika" if dakika < 60 else f"{dakika // 60} saat" if dakika < 1440 else f"{dakika // 1440} gün"


def is_yap(m: dict[str, Any], depo: Depo) -> Is:
    bekledi = m["durum"] == "yeni" and m["dakika"] >= BEKLEME
    if m["acil"]:
        telefon = m["iletisim"] and "@" not in m["iletisim"]
        return Is(0 if m["durum"] == "yeni" else 2, m, f"Acil olabilir: {m['acil']}", "Hemen ara", [
            f"Hemen ara: {m['iletisim']}." if telefon else
            "Telefon yazmamış. Hasta kaydından numarasını bul, hemen ara.",
            "112'yi aradı mı, acile geliyor mu öğren. Program 112'yi aramasını yazdı ama okuduğunu bilemez.",
            "Acil servise haber ver, sonra “Ele aldım” düğmesine bas."])
    if m["birim"] == "belirsiz":
        return Is(1 if bekledi else 3, m, "Hangi birime ait, program emin değil", "Oku ve birimi seç", [
            "Mesajı oku. Acil bir şey varsa hemen ara, program kaçırmış olabilir.",
            "Doğru birimi seç. Program bir dahaki sefere bundan öğrenir."])
    baslik, yap = ISTEK[m["birim"]]
    ilk = "Mesajı baştan sona oku. Acil bir şey varsa hemen ara, program kaçırmış olabilir."
    return Is(1 if bekledi else 4, m, baslik, yap, [ilk, f"{yap}. Hazır cevap aşağıda.",
              f"{BIRIM_ADI[m['birim']]} yanlışsa doğru birimi seç."], depo.yanit(m["birim"]))


def isler(mesajlar: list[dict[str, Any]], depo: Depo) -> list[Is]:
    return sorted((is_yap(m, depo) for m in mesajlar), key=lambda i: (i.oncelik, i.m["zaman"]))


def isaretli(m: dict[str, Any]) -> list[tuple[str, bool]]:
    i = m["metin"].find(m["acil_sozler"]) if m["acil_sozler"] else -1
    if i < 0:
        return [(m["metin"], False)]
    son = i + len(m["acil_sozler"])
    return [p for p in ((m["metin"][:i], False), (m["metin"][i:son], True), (m["metin"][son:], False)) if p[0]]
