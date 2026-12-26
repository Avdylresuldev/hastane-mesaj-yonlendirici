"""Çalışan programı dışarıdan dener: kurar, formu açar, hasta gibi yazar, mesajı ele alır.

python tests/kurulum_dene.py             ilk kurulum
python tests/kurulum_dene.py --tekrar    yeniden başlatınca kayıtlar duruyor mu?

GitHub Actions bunu temiz Windows, Mac ve Linux makinelerinde çalıştırır. Ek kütüphane istemez.
"""

import http.cookiejar
import os
import sys
import time
import urllib.parse
import urllib.request

ADRES = "http://127.0.0.1:5004"
HESAP = {"ad": "deneme", "parola": "yalnizca-deneme-icin"}
acici = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def iste(yol: str, form: dict | None = None) -> str:
    veri = None if form is None else urllib.parse.urlencode(form).encode()
    with acici.open(ADRES + yol, veri, timeout=60) as y:
        return y.read().decode("utf-8", errors="replace")


def bekle(saniye: int = 240) -> None:
    son = time.monotonic() + saniye
    while time.monotonic() < son:
        try:
            iste("/saglik")
            return
        except OSError:
            time.sleep(1)
    sys.exit("Program açılmadı")


if __name__ == "__main__":
    bekle()
    if "--tekrar" in sys.argv:
        iste("/giris", HESAP)
        assert "Nefes alamıyorum" in iste("/kapananlar"), "kayıtlar kaybolmuş"
        sys.exit(print("Yeniden başlatınca kayıtlar duruyor"))
    iste("/kurulum", {**HESAP, "parola2": HESAP["parola"], "kurum": "Deneme Hastanesi",
                      "kod": os.environ["KURULUM_KODU"]})
    iste("/yonetim", {"islem": "form_ac", "denendi": "on", "izlenecek": "on"})
    hasta = {"acil": "hayir", "metin": "Nefes alamıyorum", "iletisim": "0532 000 00 00", "onay": "on"}
    assert "Hemen 112" in iste("/yaz", hasta), "hastaya 112 gösterilmedi"
    assert "Hemen ara: 0532 000 00 00" in iste("/"), "acil mesaj üste çıkmadı"
    iste("/mesaj/1/ilgileniliyor", {})
    assert "Bekleyen mesaj yok" in iste("/mesaj/1/kapandi", {}), "mesaj kapanmadı"
    print("Kuruldu, acil mesajı üste çıkardı, ele alınınca kapandı")
