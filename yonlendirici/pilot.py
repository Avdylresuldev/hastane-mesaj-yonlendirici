"""Pilot uygulamanın takibi: hedefler, gerçekleşen, karar önerisi, notlar ve çalışan görüşü.

Karar önerisi sabit kurallarla çıkar. Yeterli kayıt yoksa sonuç söylenmez.
"""

from __future__ import annotations

import json
import random
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from statistics import median
from typing import Any

from .depo import BEKLEME, Depo, DepoHatasi, simdi
from .siniflandirici import mesajlar

SEMA = """
CREATE TABLE IF NOT EXISTS pilot_not (id INTEGER PRIMARY KEY, zaman TEXT, kim TEXT, tur TEXT, metin TEXT);
CREATE TABLE IF NOT EXISTS gorus (kim TEXT, gun TEXT, puan INTEGER, metin TEXT, PRIMARY KEY (kim, gun));
"""
NOT_TURU = {"karar": "Karar", "sorun": "Sorun", "oneri": "Öneri", "egitim": "Eğitim"}
EN_AZ = 20  # bundan az kayıtla yüzde söylemek yanıltır
VARSAYILAN = {"baslangic": "", "gun": 30, "zamaninda": 80, "acil_dakika": 5, "dogru": 85, "gorus": 4}


@dataclass(frozen=True)
class Olcut:
    ad: str
    hedef: str
    simdiki: str
    adet: int
    tamam: bool | None  # None: yeterli kayıt yok
    aciklama: str


def ayarlar(depo: Depo) -> dict[str, Any]:
    a = VARSAYILAN | json.loads(depo.vt.ayar("pilot", "{}"))
    if not a["baslangic"]:
        ilk = depo.db.execute("SELECT MIN(zaman) z FROM mesaj").fetchone()["z"]
        a["baslangic"] = (ilk or simdi())[:10]
    return a


def ayar_yaz(depo: Depo, f: dict[str, str]) -> None:
    try:
        a = {"baslangic": date.fromisoformat(f["baslangic"]).isoformat(),
             **{k: int(f[k]) for k in ("gun", "zamaninda", "acil_dakika", "dogru", "gorus")}}
    except (KeyError, ValueError):
        raise DepoHatasi("Hedefler tam sayı, başlangıç tarih olmalı") from None
    if not (0 < a["zamaninda"] <= 100 and 0 < a["dogru"] <= 100 and 1 <= a["gorus"] <= 5 and a["gun"] > 0):
        raise DepoHatasi("Yüzdeler 1 ile 100, puan 1 ile 5 arasında olmalı")
    depo.vt.ayar_yaz("pilot", json.dumps(a))


def _beklemeler(depo: Depo, baslangic: str) -> list[dict[str, Any]]:
    """Her mesajın geldiği an ile bir çalışanın ilk el attığı an arasındaki süre, dakika."""
    satirlar = depo.db.execute(
        "SELECT m.id, m.zaman, m.acil, m.ilk_birim, m.birim, m.dogrulandi, "
        "(SELECT MIN(g.zaman) FROM gecmis g WHERE g.mesaj_id = m.id AND g.kim != 'program') el "
        "FROM mesaj m WHERE m.zaman >= ? ORDER BY m.zaman", (baslangic,)).fetchall()
    return [{**dict(r), "dakika": None if r["el"] is None else max(0.0, (
        datetime.fromisoformat(r["el"]) - datetime.fromisoformat(r["zaman"])).total_seconds() / 60)} for r in satirlar]


def yuzde(pay: float, payda: float) -> str:
    return f"yüzde {round(100 * pay / payda)}" if payda else "yok"


def durum(depo: Depo) -> dict[str, Any]:
    a = ayarlar(depo)
    hepsi = _beklemeler(depo, a["baslangic"])
    normal = [m["dakika"] for m in hepsi if not m["acil"] and m["dakika"] is not None]
    acil = [m["dakika"] for m in hepsi if m["acil"] and m["dakika"] is not None]
    oto = [m for m in hepsi if m["dogrulandi"] and not m["acil"] and m["ilk_birim"] != "belirsiz"]
    dogru = sum(m["ilk_birim"] == m["birim"] for m in oto)
    puanlar = [r["puan"] for r in depo.db.execute("SELECT puan FROM gorus WHERE gun >= ?", (a["baslangic"],))]
    zamaninda = sum(d <= BEKLEME for d in normal)
    ortalama = sum(puanlar) / len(puanlar) if puanlar else 0
    olcutler = [
        Olcut(f"{BEKLEME} dakika içinde ele alınan", f"en az yüzde {a['zamaninda']}", yuzde(zamaninda, len(normal)),
              len(normal), None if len(normal) < EN_AZ else 100 * zamaninda >= a["zamaninda"] * len(normal),
              "Vardiya başlarında yığılma var mı, günlük çizelgeye bak."),
        Olcut("Acil olabilecek mesaja ilk bakış", f"en çok {a['acil_dakika']} dakika",
              f"{round(median(acil))} dakika" if acil else "yok", len(acil),
              None if len(acil) < 5 else median(acil) <= a["acil_dakika"],
              "Mesajları sürekli izleyen biri belli mi? Değilse pilot durdurulmalı."),
        Olcut("Programın kendisi yönlendirdiğinde doğru birim", f"en az yüzde {a['dogru']}", yuzde(dogru, len(oto)),
              len(oto), None if len(oto) < EN_AZ else 100 * dogru >= a["dogru"] * len(oto),
              "Öğrenme sayfasından yeni örnekleri öğret ya da emin olma sınırını yükselt."),
        Olcut("Çalışan görüşü", f"en az {a['gorus']} / 5", f"{ortalama:.1f} / 5".replace(".", ",") if puanlar
              else "yok",
              len(puanlar), None if len(puanlar) < 5 else ortalama >= a["gorus"],
              "Düşük puan verenlerle konuş, yazdıkları aşağıda."),
    ]
    gunler: dict[str, list[float]] = defaultdict(list)
    for m in hepsi:
        if m["dakika"] is not None and not m["acil"]:
            gunler[m["zaman"][:10]].append(m["dakika"])
    bitis = date.fromisoformat(a["baslangic"]) + timedelta(days=a["gun"])
    return {"ayar": a, "olcut": olcutler, "toplam": len(hepsi), "karar": _karar(olcutler),
            "gunler": [(g, median(d), len(d)) for g, d in sorted(gunler.items())][-21:],
            "kalan": (bitis - date.today()).days, "bitis": bitis.isoformat(),
            "insan": yuzde(sum(m["ilk_birim"] == "belirsiz" for m in hepsi if not m["acil"]),
                           sum(not m["acil"] for m in hepsi)),
            "gorusler": depo.db.execute("SELECT * FROM gorus WHERE metin != '' ORDER BY gun DESC LIMIT 8").fetchall(),
            "notlar": depo.db.execute("SELECT * FROM pilot_not ORDER BY id DESC LIMIT 30").fetchall()}


def _karar(olcutler: list[Olcut]) -> tuple[str, str]:
    kalan = [o for o in olcutler if o.tamam is False]
    if olcutler[1].tamam is False:
        return "Durdur ve düzelt", ("Acil olabilecek mesajlara geç bakılıyor. "
                                    "Hasta güvenliği için diğer sonuçlar beklenmez.")
    if any(o.tamam is None for o in olcutler):
        return "Karar için erken", "Bazı ölçütlerde yeterli kayıt yok. Pilotu sürdür, sonra yeniden bak."
    if kalan:
        return "Düzelt ve sürdür", (f"{len(olcutler) - len(kalan)} hedef tuttu, {len(kalan)} hedef tutmadı. "
                                    "Yaygınlaştırmadan önce düzelt.")
    return "Yaygınlaştırılabilir", "Bütün hedefler tuttu. Son kararı yönetim ve hekimler verir."


def not_ekle(depo: Depo, tur: str, metin: str, kim: str) -> None:
    if tur not in NOT_TURU or len(metin.strip()) < 3:
        raise DepoHatasi("Not boş olamaz")
    with depo.db as db:
        db.execute("INSERT INTO pilot_not (zaman, kim, tur, metin) VALUES (?,?,?,?)",
                   (simdi(), kim, tur, metin.strip()))


def gorus_ver(depo: Depo, kim: str, puan: str, metin: str) -> None:
    if puan not in ("1", "2", "3", "4", "5"):
        raise DepoHatasi("1 ile 5 arasında puan ver")
    with depo.db as db:
        db.execute("INSERT OR REPLACE INTO gorus VALUES (?,?,?,?)",
                   (kim, date.today().isoformat(), int(puan), metin.strip()[:500]))


def fhir(m: dict[str, Any], birim_adi: str) -> dict[str, Any]:
    """Mesajı HL7 FHIR R4 Communication kaydına çevirir. Hasta kimliği eşleştirilmez, yalnızca yazdığı ad gider."""
    bolge = datetime.now().astimezone().tzinfo
    zaman = datetime.fromisoformat(m["zaman"]).replace(tzinfo=bolge).isoformat()
    kayit = {
        "resourceType": "Communication", "id": f"mesaj-{m['id']}",
        "status": "completed" if m["durum"] == "kapandi" else "in-progress",
        "category": [{"text": "Acil olabilir" if m["acil"] else birim_adi}],
        "priority": "stat" if m["acil"] else "routine", "sent": zaman, "received": zaman,
        "recipient": [{"display": "Acil değerlendirme" if m["acil"] else birim_adi}],
        "payload": [{"contentString": m["metin"]}],
    }
    if m["ad"]:
        kayit["sender"] = {"display": m["ad"]}
    return kayit


def demo_doldur(depo: Depo) -> None:
    """Üç haftalık uydurma pilot geçmişi. Rakamlar gerçek bir hastaneye ait değildir."""
    r = random.Random(11)
    metinler, birimler = mesajlar()
    acil_sozu = ["Nefes almakta zorlanıyorum", "Eşim bayıldı, kendine gelmiyor", "Göğsümde baskı var"]
    bugun = datetime.now().replace(minute=0, second=0, microsecond=0)
    with depo.db as db:
        for g in range(21, 0, -1):
            for _ in range(r.randrange(6, 12)):
                i = r.randrange(len(metinler))
                acil = r.random() < 0.06
                geldi = bugun - timedelta(days=g) + timedelta(minutes=r.randrange(0, 540) - 300)
                tipik = (3 if acil else 7 + g * 0.45) * r.uniform(0.35, 1.7)
                el = geldi + timedelta(minutes=tipik)
                emin = r.random() < 0.55
                ilk = "acil" if acil else birimler[i] if emin and r.random() < 0.82 else (
                    r.choice(birimler) if emin else "belirsiz")
                kimlik = db.execute(
                    "INSERT INTO mesaj (zaman, kaynak, metin, acil, ilk_birim, birim, guven, dogrulandi, durum, "
                    "sorumlu, kapanis) VALUES (?,?,?,?,?,?,?,1,'kapandi','demo',?)",
                    (geldi.isoformat(timespec="seconds"), "form", r.choice(acil_sozu) if acil else metinler[i],
                     "örnek" if acil else "", ilk, "acil" if acil else birimler[i], 0.7 if emin else 0.35,
                     (el + timedelta(minutes=20)).isoformat(timespec="seconds"))).lastrowid
                db.execute("INSERT INTO gecmis (mesaj_id, zaman, kim, olay) VALUES (?,?,?,?)",
                           (kimlik, el.isoformat(timespec="seconds"), "demo", "İlgileniliyor"))
        for g, kim, puan, metin in ((15, "Danışma", 3, "İlk hafta birim seçmek zaman aldı."), (12, "Randevu", 4, ""),
                                    (9, "Laboratuvar", 4, "Sonuç soruları artık bana doğrudan geliyor."),
                                    (6, "Hasta hakları", 5, ""),
                                    (4, "Randevu", 5, "Bekleyen mesaj artık gözden kaçmıyor."),
                                    (2, "Danışma", 4, "")):
            gun = (date.today() - timedelta(days=g)).isoformat()
            db.execute("INSERT INTO gorus VALUES (?,?,?,?)", (kim, gun, puan, metin))
        for g, tur, metin in ((20, "egitim", "Danışma ve randevu birimine yarım saatlik eğitim verildi."),
                              (13, "sorun", "Öğle arasında mesajlar 25 dakika bekliyor."),
                              (12, "karar", "Öğle arasında nöbetçi danışma görevlisi mesajları izleyecek.")):
            zaman = (datetime.now() - timedelta(days=g)).isoformat(timespec="seconds")
            db.execute("INSERT INTO pilot_not (zaman, kim, tur, metin) VALUES (?,?,?,?)", (zaman, "demo", tur, metin))
