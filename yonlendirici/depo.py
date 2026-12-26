"""Hasta mesajlarını saklar. Silme süresi dolan kapalı mesaj, geçmişiyle birlikte kalıcı olarak silinir."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from typing import Any

from .akis import YANITLAR, Karar
from .siniflandirici import BIRIM_ADI
from .vt import KayitYok, Vt

SEMA = """
CREATE TABLE IF NOT EXISTS mesaj (
  id INTEGER PRIMARY KEY, zaman TEXT, kaynak TEXT, ad TEXT DEFAULT '', iletisim TEXT DEFAULT '', metin TEXT,
  acil TEXT DEFAULT '', acil_sozler TEXT DEFAULT '', ilk_birim TEXT, birim TEXT, guven REAL,
  dogrulandi INTEGER DEFAULT 0, durum TEXT DEFAULT 'yeni', sorumlu TEXT DEFAULT '', kapanis TEXT);
CREATE TABLE IF NOT EXISTS gecmis (
  id INTEGER PRIMARY KEY, mesaj_id INTEGER REFERENCES mesaj ON DELETE CASCADE, zaman TEXT, kim TEXT, olay TEXT);
CREATE TABLE IF NOT EXISTS yanit (birim TEXT PRIMARY KEY, metin TEXT);
"""
DURUM_ADI = {"yeni": "Yeni", "ilgileniliyor": "İlgileniliyor", "kapandi": "Kapandı"}
BEKLEME = 15  # dakika: bu sürede kimsenin ele almadığı mesaj, konusu ne olursa olsun öne çıkar


class DepoHatasi(ValueError):
    pass


def simdi() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Depo:
    def __init__(self, vt: Vt):
        self.vt = vt
        self.db.executescript(SEMA)

    @property
    def db(self) -> sqlite3.Connection:
        return self.vt.db

    def ekle(self, metin: str, k: Karar, kaynak: str, ad: str = "", iletisim: str = "", zaman: str = "") -> int:
        with self.db as db:
            yeni = db.execute(
                "INSERT INTO mesaj (zaman, kaynak, ad, iletisim, metin, acil, acil_sozler, ilk_birim, birim, guven) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                (zaman or simdi(), kaynak, ad.strip()[:100], iletisim.strip()[:100], metin, k.acil or "", k.acil_sozler,
                 k.birim, k.birim, k.guven)).lastrowid
            self._gecmis(yeni, "program", f"Geldi: {'acil olabilir' if k.acil else BIRIM_ADI[k.birim]}")
        return yeni

    def getir(self, kimlik: int, birim: str = "") -> dict[str, Any]:
        """birim: çalışanın birimi. Başka birimin mesajı yokmuş gibi davranılır; acil olabilecek mesajı herkes görür."""
        r = self.db.execute("SELECT * FROM mesaj WHERE id = ?", (kimlik,)).fetchone()
        if r is None or (birim and r["birim"] != birim and not r["acil"]):
            raise KayitYok(kimlik)
        return _satir(r)

    def listele(self, birim: str = "", kapali: bool = False) -> list[dict[str, Any]]:
        kosul, sira = ("=", "kapanis DESC LIMIT 200") if kapali else ("!=", "zaman")
        return [_satir(r) for r in self.db.execute(
            f"SELECT * FROM mesaj WHERE durum {kosul} 'kapandi' AND (? = '' OR birim = ? OR acil != '') "
            f"ORDER BY {sira}", (birim, birim))]

    def yonlendir(self, kimlik: int, birim: str, kim: str) -> None:
        """Kişinin seçtiği birim doğru kabul edilir ve modelin öğrenmesinde kullanılır."""
        if birim not in YANITLAR or birim == "belirsiz":
            raise DepoHatasi("Bir birim seç")
        m = self.getir(kimlik)
        with self.db as db:
            db.execute("UPDATE mesaj SET birim = ?, dogrulandi = 1 WHERE id = ?", (birim, kimlik))
            self._gecmis(kimlik, kim, f"Birim doğrulandı: {BIRIM_ADI[birim]}" if m["birim"] == birim else
                         f"Yönlendirildi: {BIRIM_ADI[birim]}")

    def durum(self, kimlik: int, yeni: str, kim: str) -> None:
        m = self.getir(kimlik)
        if yeni not in DURUM_ADI:
            raise DepoHatasi("Bilinmeyen durum")
        if yeni == "kapandi" and m["acil"] and m["durum"] == "yeni":
            raise DepoHatasi("Acil olabilecek mesaj ele alınmadan kapatılamaz")
        with self.db as db:
            db.execute("UPDATE mesaj SET durum = ?, sorumlu = ?, kapanis = ? WHERE id = ?",
                       (yeni, kim, simdi() if yeni == "kapandi" else None, kimlik))
            self._gecmis(kimlik, kim, DURUM_ADI[yeni])

    def gecmis(self, kimlik: int) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM gecmis WHERE mesaj_id = ? ORDER BY id", (kimlik,)).fetchall()

    def eskileri_sil(self, gun: int) -> int:
        sinir = (datetime.now() - timedelta(days=gun)).isoformat(timespec="seconds")
        with self.db as db:
            return db.execute("DELETE FROM mesaj WHERE durum = 'kapandi' AND kapanis < ?", (sinir,)).rowcount

    # Öğrenme

    def ogrenilen(self) -> tuple[list[str], list[str]]:
        r = self.db.execute("SELECT metin, birim FROM mesaj WHERE dogrulandi = 1 AND acil = ''").fetchall()
        return [x["metin"] for x in r], [x["birim"] for x in r]

    def karne(self) -> dict[str, int]:
        """Kişilerin doğruladığı mesajlarda program ne kadar haklıydı?"""
        r = self.db.execute("SELECT COUNT(*) n, SUM(ilk_birim != 'belirsiz') oto, SUM(ilk_birim = birim) dogru "
                            "FROM mesaj WHERE dogrulandi = 1 AND acil = ''").fetchone()
        return {"bakilan": r["n"], "otomatik": r["oto"] or 0, "dogru": r["dogru"] or 0}

    # Hazır cevaplar

    def yanit(self, birim: str) -> str:
        r = self.db.execute("SELECT metin FROM yanit WHERE birim = ?", (birim,)).fetchone()
        return r["metin"] if r else YANITLAR[birim]

    def yanit_yaz(self, birim: str, metin: str) -> None:
        with self.db as db:
            db.execute("INSERT OR REPLACE INTO yanit VALUES (?,?)", (birim, metin.strip()))

    def _gecmis(self, kimlik: int | None, kim: str, olay: str) -> None:
        self.db.execute("INSERT INTO gecmis (mesaj_id, zaman, kim, olay) VALUES (?,?,?,?)",
                        (kimlik, simdi(), kim, olay))


def _satir(r: sqlite3.Row) -> dict[str, Any]:
    d = dict(r)
    d["dakika"] = max(0, int((datetime.now() - datetime.fromisoformat(d["zaman"])).total_seconds() // 60))
    return d
