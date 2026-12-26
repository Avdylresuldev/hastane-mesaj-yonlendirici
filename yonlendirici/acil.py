"""Acil durum kapısı.

Her mesaj önce buradan geçer. Model ya da sınıflandırıcı bu kararı değiştiremez.
Amaç teşhis koymak değil, acil olabilecek mesajı kuyrukta bekletmemektir. Bu yüzden
fazladan uyarı vermek, bir tanesini kaçırmaktan iyidir.
"""

from __future__ import annotations

import re

UYARI = ("Yazdıklarınız acil bir duruma işaret edebilir. Bu kanal acil durumlar için izlenmiyor. "
         "Lütfen hemen 112'yi arayın ya da en yakın acil servise başvurun.")

KALIPLAR = {
    "göğüs ağrısı": r"(göğ(üs|süm|sünde|sümde)|kalbi)\w*\s+(\w+\s+){0,2}(ağrı|sıkış|baskı|yan)",
    "nefes darlığı": r"nefes\w*\s+(\w+\s+){0,2}(al(a)?m[ıi]yor|darl|daral|zor)"
                     r"|boğaz\w*\s+(\w+\s+){0,2}daral|boğuluyor|morar",
    "bilinç kaybı": r"bayıl(dı|ıyor|mış)|bilinc\w*\s+(kapal|yok|kayb)|bilinç kayb|uyandıram[ıi]yor",
    "inme belirtisi": r"(yüzü|ağzı|kolu)\w*\s+(\w+\s+){0,2}(kaydı|uyuş|tutmuyor)|konuşam[ıi]yor|peltek",
    "ciddi kanama": r"kanama\w*\s+(\w+\s+){0,2}(durmuyor|durmadı|çok)|(çok|fazla) kan",
    "nöbet": r"havale geçir|nöbet geçir|kasıl(ıyor|dı)",
    "zehirlenme": r"zehirlen|(ilaç|hap|deterjan|çamaşır suyu)\w*\s+(\w+\s+){0,2}(içti|yuttu)",
    "kendine zarar": r"kendime zarar|canıma kıy|yaşamak istemiyorum",
    "ağır alerji": r"(dudağ|dil|boğaz)\w*\s+(\w+\s+){0,2}şiş",
}
# Geçmiş ya da randevu bağlamı: acil değil, ama yalnızca bu kalıplarla birlikteyse gevşetilir.
GEVSET = r"(geçen (ay|yıl|sene)|(iki|üç|beş|\d+) (ay|yıl) önce)"


def acil_mi(metin: str) -> str | None:
    """Acil işareti varsa adını, yoksa None döndürür."""
    m = metin.replace("I", "ı").replace("İ", "i").lower()
    for ad, desen in KALIPLAR.items():
        if re.search(desen, m):
            gecmis = re.search(GEVSET, m) and not re.search(r"şu an|şimdi|yine|tekrar|hâlâ|hala", m)
            if gecmis and ad != "kendine zarar":
                continue
            return ad
    return None
