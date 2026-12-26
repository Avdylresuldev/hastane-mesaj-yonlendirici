"""Mesajın izlediği yol: acil kapısı, sınıflandırma, güven eşiği, hazır yanıt."""

from __future__ import annotations

from dataclasses import dataclass

from .acil import UYARI, acil_yeri
from .siniflandirici import BIRIM_ADI, Siniflandirici

YANITLAR = {
    "randevu": "Mesajınız randevu birimine iletildi. Çalışma saatlerinde sizi arayacaklar.",
    "fatura": "Mesajınız faturalama birimine iletildi. Fatura numaranız varsa yanıt olarak yazabilirsiniz.",
    "sonuc": "Mesajınız laboratuvar ve görüntüleme birimine iletildi. Sonuçları yalnızca hekiminiz yorumlayabilir.",
    "sikayet": "Mesajınız hasta hakları birimine iletildi. Yazılı yanıt verilecek.",
    "belge": "Mesajınız tıbbi kayıt birimine iletildi. Belgeler kimlik kontrolüyle teslim edilir.",
    "tibbi": "Sorunuz hekim değerlendirmesine iletildi. Buradan tıbbi öneri verilmiyor. "
             "Şikâyetiniz artarsa ya da acil hissederseniz 112'yi arayın.",
    "belirsiz": "Mesajınız danışma görevlisine iletildi, doğru birime yönlendirecek.",
}


@dataclass(frozen=True)
class Karar:
    birim: str
    guven: float
    acil: str | None
    yanit: str
    acil_sozler: str = ""  # mesajda işaretlenecek yer

    @property
    def birim_adi(self) -> str:
        return "Acil uyarısı verildi" if self.acil else BIRIM_ADI[self.birim]


def yonlendir(metin: str, siniflandirici: Siniflandirici, esik: float = 0.5) -> Karar:
    # Acil kapısı önce çalışır; acil mesaj sınıflandırıcıya hiç gitmez.
    if yer := acil_yeri(metin):
        return Karar("acil", 1.0, yer[0], UYARI, yer[1])
    birim, guven = siniflandirici.tahmin(metin)
    if guven < esik or birim not in YANITLAR:
        birim = "belirsiz"
    return Karar(birim, guven, None, YANITLAR[birim])
