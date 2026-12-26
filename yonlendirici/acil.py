"""Acil durum kapısı.

Her mesaj önce buradan geçer. Model ya da sınıflandırıcı bu kararı değiştiremez.
Amaç teşhis koymak değil, acil olabilecek mesajı kuyrukta bekletmemektir. Bu yüzden
fazladan uyarı vermek, bir tanesini kaçırmaktan iyidir.
"""

from __future__ import annotations

import re

UYARI = ("Yazdıklarınız acil bir duruma işaret edebilir. Bu kanal acil durumlar için izlenmiyor. "
         "Lütfen hemen 112'yi arayın ya da en yakın acil servise başvurun.")

ARA = r"\W+(?:\w+\W+){0,4}?"  # iki söz arasında en çok dört kelime
KALIPLAR = {
    "göğüs ağrısı": rf"(göğ(üs|s)\w*|kalb\w*){ARA}(ağrı|sıkış|baskı|yanıyor|yanma|batıyor|acıyor|oturuyor|ezil|tut)"
                    rf"|(göğsünü|kalbini){ARA}tut|kalb\w*{ARA}(çarpıyor|atıyor|duracak|çıkacak)|kalp krizi",
    "nefes darlığı": rf"nefes\w*{ARA}(al(a)?m[ıi]yor|almakta|darl|daral|zor|hırıl|yetm[ıi]yor|kesil)|nefessiz"
                     rf"|boğaz\w*{ARA}(daral|tıkan|kaldı)|boğul|öksürem[ıi]yor|mosmor|morar",
    "bilinç kaybı": rf"bayıl(dı|ıyor|mış)|bilin(ç|c)\w*{ARA}(kapal|yok|kayb)|bilinç kayb|kendinde değil|kendinden geç"
                    r"|uyan(m[ıi]yor|dıram[ıi]yor)|gözünü açm|(cevap|tepki) verm[ıi]yor|kıpırdam[ıi]yor"
                    r"|hareket etm[ıi]yor|yerde yatıyor|yere yığıl|sayıkl",
    "inme belirtisi": rf"(yüz|ağz|kol|bacağ|el)(ü|ı|u|i)\w*{ARA}(kaydı|kayıyor|uyuş|tutm[ıi]yor|güçsüz|düştü|kalkm)"
                      rf"|konuşam[ıi]yor|peltek|konuş\w*{ARA}(karıştır|bozul|kayıyor)|felç (geçir|oldu)",
    "ciddi kanama": rf"kana(ma|yan|ması|mam)\w*{ARA}(durm|çok|arttı|kesilm)|(çok|fazla) kan|kan(lı)? (kus|tükür)"
                    rf"|kan{ARA}(fışkır|akıyor|geliyor|boşal)|(kestim|kesti|kesildi|bıçaklan|kurşun|vuruldu)",
    "nöbet": r"havale geçir|nöbet geçir|kasıl(ıyor|dı)|titreyip düş|ağzından köpük",
    "zehirlenme": rf"zehirlen|(ilaç|hap|deterjan|çamaşır suyu|tuz ruhu|pil)\w*{ARA}(içti|yuttu|yutmuş|aldım)"
                  rf"|bir şey yut|boğaz\w*{ARA}kaçtı|yanlışlıkla (içti|yuttu)",
    "yanık ya da çarpılma": rf"elektrik\w*{ARA}çarp|(kaynar|haşl|alev)|(kol|el|yüz|bacağ|vücud)\w*{ARA}(yandı|yanmış)",
    "kendine zarar": rf"kendi(me|ne){ARA}zarar|canıma kıy|yaşamak istem[ıi]yorum|intihar|ölmek istiyorum"
                     r"|bileğimi kes|bütün hapları|(her şeyi|hayatıma) (bitirmek|son ver)",
    "ağır alerji": rf"(dudağ|dudak|dil|boğaz|yüzü)\w*{ARA}şiş|arı soktu|alerjik şok",
    "ağır düşme ya da kaza": rf"(düştü|çarptı|kaza){ARA}(kalkam|kafas|başın|kan|hareket|ağır)|trafik kazası"
                             rf"|araba çarptı|kemiği (çık|görün)|(balkon|merdiven|çatı|pencere)\w*{ARA}düştü",
    "yüksek ateş ya da tansiyon": rf"ateş\w*{ARA}4[0-3]\b|tansiyon\w*{ARA}(2[0-9]|1[89])\b",
    "gebelikte acil durum": rf"(hamile|gebe)\w*{ARA}(kanama|suyu? geldi|düştü|ağrı)|suyum? geldi",
}
# Geçmiş ya da randevu bağlamı: acil değil, ama yalnızca bu kalıplarla birlikteyse gevşetilir.
GEVSET = r"(geçen (ay|yıl|sene)|(iki|üç|beş|\d+) (ay|yıl) önce)"


def acil_yeri(metin: str) -> tuple[str, str] | None:
    """Acil işareti varsa (adı, metinde geçen sözler), yoksa None döndürür."""
    m = metin.replace("I", "ı").replace("İ", "i").lower()
    for ad, desen in KALIPLAR.items():
        if bulunan := re.search(desen, m):
            gecmis = re.search(GEVSET, m) and not re.search(r"şu an|şimdi|yine|tekrar|hâlâ|hala", m)
            if gecmis and ad != "kendine zarar":
                continue
            return ad, metin[bulunan.start():bulunan.end()]
    return None


def acil_mi(metin: str) -> str | None:
    return y[0] if (y := acil_yeri(metin)) else None
