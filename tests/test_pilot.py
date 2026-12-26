"""Pilot takibi, çalışan görüşü ve FHIR çıktısı."""

import re
from datetime import datetime, timedelta

import pytest

from yonlendirici import pilot
from yonlendirici.akis import yonlendir
from yonlendirici.depo import Depo
from yonlendirici.web import uygulama

KOD, PAROLA = "deneme-kodu", "uzun-bir-parola"


class Sabit:
    def tahmin(self, metin):
        return "randevu", 0.9


@pytest.fixture
def kurulu(tmp_path):
    app, vt = uygulama(tmp_path, KOD, siniflandirici=Sabit())
    c = app.test_client()
    c.post("/kurulum", data={"kod": KOD, "kurum": "Örnek", "ad": "Avdy", "parola": PAROLA, "parola2": PAROLA})
    return app, Depo(vt), c


def mesajlar_ekle(depo, adet, dakika, birim="randevu", metin="Randevu almak istiyorum"):
    """Her mesaj bir saat önce gelmiş, `dakika` sonra ele alınmış ve birimi doğrulanmış olur."""
    geldi = datetime.now() - timedelta(hours=1)
    for _ in range(adet):
        k = depo.ekle(metin, yonlendir(metin, Sabit()), "form", zaman=geldi.isoformat(timespec="seconds"))
        with depo.db as db:
            el = (geldi + timedelta(minutes=dakika)).isoformat(timespec="seconds")
            db.execute("INSERT INTO gecmis (mesaj_id, zaman, kim, olay) VALUES (?,?,'Avdy','İlgileniliyor')", (k, el))
            db.execute("UPDATE mesaj SET birim = iif(acil = '', ?, birim), dogrulandi = 1 WHERE id = ?",
                       (birim, k))


def olcut(depo, sira):
    return pilot.durum(depo)["olcut"][sira]


def test_az_kayitla_sonuc_soylenmez(kurulu):
    depo = kurulu[1]
    mesajlar_ekle(depo, pilot.EN_AZ - 1, 5)
    assert olcut(depo, 0).tamam is None and pilot.durum(depo)["karar"][0] == "Karar için erken"
    mesajlar_ekle(depo, 1, 5)
    assert olcut(depo, 0).tamam is True and olcut(depo, 0).simdiki == "yüzde 100"


def test_gec_bakilan_ve_yanlis_giden_mesaj_hedefi_dusurur(kurulu):
    depo = kurulu[1]
    mesajlar_ekle(depo, 15, 5)
    mesajlar_ekle(depo, 5, 40, birim="fatura")
    assert (olcut(depo, 0).simdiki, olcut(depo, 0).tamam) == ("yüzde 75", False)
    assert (olcut(depo, 2).simdiki, olcut(depo, 2).tamam) == ("yüzde 75", False)


def test_acile_gec_bakilinca_pilot_durur(kurulu):
    depo = kurulu[1]
    mesajlar_ekle(depo, 30, 5)
    mesajlar_ekle(depo, 5, 12, metin="Babamın göğsünde baskı var")
    assert pilot.durum(depo)["karar"][0] == "Durdur ve düzelt"


def test_butun_hedefler_tutunca_karar_yine_insanda(kurulu):
    depo = kurulu[1]
    mesajlar_ekle(depo, 30, 5)
    mesajlar_ekle(depo, 5, 2, metin="Babamın göğsünde baskı var")
    for i in range(5):
        pilot.gorus_ver(depo, f"kişi{i}", "5", "")
    karar = pilot.durum(depo)["karar"]
    assert karar[0] == "Yaygınlaştırılabilir" and "hekimler verir" in karar[1]


def test_gorus_gunde_bir_kez_sayilir(kurulu):
    _, depo, c = kurulu
    c.post("/gorus", data={"puan": "2", "metin": "Yavaş"})
    c.post("/gorus", data={"puan": "4", "metin": "Alıştım"})
    assert olcut(depo, 3).adet == 1 and olcut(depo, 3).simdiki == "4,0 / 5"
    assert "1 ile 5 arasında" in c.post("/gorus", data={"puan": "9"}, follow_redirects=True).text


def test_pilot_sayfasi_yalniz_yoneticiye(kurulu):
    app, _, c = kurulu
    assert "Karar için erken" in c.get("/pilot").text
    c.post("/pilot", data={"tur": "karar", "metin": "Öğlen nöbet <b>"})
    assert "Öğlen nöbet &lt;b&gt;" in c.get("/pilot").text
    hedef = {"baslangic": "2026-12-01", "gun": "45", "zamaninda": "90", "acil_dakika": "3", "dogru": "80", "gorus": "4"}
    assert "en az yüzde 90" in c.post("/pilot", data=hedef, follow_redirects=True).text
    assert "Yüzdeler 1 ile 100" in c.post("/pilot", data={**hedef, "dogru": "900"}, follow_redirects=True).text
    c.post("/yonetim/kullanici", data={"ad": "Deniz", "parola": PAROLA, "rol": "calisan", "birim": "randevu"})
    calisan = app.test_client()
    calisan.post("/giris", data={"ad": "Deniz", "parola": PAROLA})
    assert calisan.get("/pilot").status_code == 403 and calisan.get("/egitim").status_code == 200


def test_fhir_anahtarla_okunur(kurulu):
    _, depo, c = kurulu
    assert c.get("/api/fhir/Communication").status_code == 401
    mesajlar_ekle(depo, 1, 5, metin="Babamın göğsünde baskı var")
    sayfa = c.post("/yonetim", data={"islem": "api"}, follow_redirects=True).text
    baslik = {"Authorization": "Bearer " + re.search(r"API anahtarın: (\S+)", sayfa)[1]}
    y = c.get("/api/fhir/Communication", headers=baslik)
    kayit = y.json["entry"][0]["resource"]
    assert y.headers["Content-Type"] == "application/fhir+json" and y.json["total"] == 1
    assert (kayit["resourceType"], kayit["priority"], kayit["status"]) == ("Communication", "stat", "in-progress")
    assert datetime.fromisoformat(kayit["sent"]).tzinfo  # FHIR saat dilimi ister


def test_demo_pilot_gecmisi(tmp_path):
    c = uygulama(tmp_path, demo=True)[0].test_client()
    sayfa = c.get("/pilot").text
    assert "Rakamlar uydurma" in sayfa and "sonuç için az" not in sayfa
    assert "acil olabilir" in c.get("/").text  # geçmiş, bekleyen mesajları değiştirmez
