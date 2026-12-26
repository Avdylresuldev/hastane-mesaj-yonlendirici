"""Programın bütünü: hasta formu, bekleyenler, yetkiler, öğrenme, silme."""

from datetime import datetime, timedelta

import pytest

from yonlendirici.akis import yonlendir
from yonlendirici.depo import Depo
from yonlendirici.rehber import ISTEK, is_yap, isaretli
from yonlendirici.siniflandirici import BIRIM_ADI, ClaudeSiniflandirici
from yonlendirici.web import uygulama

KOD, PAROLA = "deneme-kodu", "uzun-bir-parola"


class Sabit:
    def __init__(self, birim="randevu", guven=0.9):
        self.sonuc = (birim, guven)

    def tahmin(self, metin):
        return self.sonuc


@pytest.fixture
def kurulu(tmp_path):
    app, vt = uygulama(tmp_path, KOD, siniflandirici=Sabit())
    c = app.test_client()
    c.post("/kurulum", data={"kod": KOD, "kurum": "Örnek Hastanesi", "ad": "Avdy", "parola": PAROLA, "parola2": PAROLA})
    return app, vt, c


@pytest.fixture
def acik(kurulu):
    kurulu[2].post("/yonetim", data={"islem": "form_ac", "denendi": "on", "izlenecek": "on"})
    return kurulu


def hasta_yazar(app, metin, **ek):
    return app.test_client().post("/yaz", data={"acil": "hayir", "metin": metin, "onay": "on", **ek}).text


# --- Hasta formu ---

def test_form_yonetici_acana_kadar_kapalidir(kurulu):
    app, _, c = kurulu
    assert app.test_client().get("/yaz").status_code == 404
    assert "iki kutuyu da" in c.post("/yonetim", data={"islem": "form_ac", "denendi": "on"}, follow_redirects=True).text
    assert app.test_client().get("/yaz").status_code == 404
    c.post("/yonetim", data={"islem": "form_ac", "denendi": "on", "izlenecek": "on"})
    assert "112'yi arayın" in app.test_client().get("/yaz").text
    c.post("/yonetim", data={"islem": "form_kapat"})
    assert app.test_client().get("/yaz").status_code == 404


def test_acil_diyen_mesaj_yazamaz_112_gorur(acik):
    app, vt, _ = acik
    sayfa = app.test_client().post("/yaz", data={"acil": "evet", "metin": "x", "onay": "on"}).text
    assert "tel:112" in sayfa and "<textarea" not in sayfa and not Depo(vt).listele()


def test_acil_sorusu_atlanamaz(acik):
    app, vt, _ = acik
    assert "Şu an bunlardan biri var mı" in app.test_client().post("/yaz", data={"metin": "x", "onay": "on"}).text
    assert not Depo(vt).listele()


def test_mesaj_ulasir_ve_hazir_cevap_gorunur(acik):
    app, vt, c = acik
    c.post("/yonetim", data={"yanit_randevu": "Sizi yarın arayacağız."})
    assert "Sizi yarın arayacağız." in hasta_yazar(app, "Randevu istiyorum", ad="Elif", iletisim="elif@example.com")
    assert Depo(vt).listele()[0]["ad"] == "Elif"
    assert "Hemen 112'yi arayın" in hasta_yazar(app, "Nefes alamıyorum")
    assert "onay kutusunu" in app.test_client().post("/yaz", data={"acil": "hayir", "metin": "x"}).text


def test_form_programlara_ve_siki_gonderene_kapali(acik):
    app, vt, _ = acik
    hasta_yazar(app, "reklam", site="http://spam.example")
    assert not Depo(vt).listele()
    for _ in range(10):
        hasta_yazar(app, "merhaba")
    assert "Çok sık mesaj" in hasta_yazar(app, "merhaba") and len(Depo(vt).listele()) == 10


# --- Çalışan tarafı ---

def test_acil_ustte_ve_ele_alinmadan_kapanmaz(acik):
    app, vt, c = acik
    hasta_yazar(app, "Randevu istiyorum")
    hasta_yazar(app, "<b>Babam bayıldı</b>", iletisim="0532 000 00 00")
    sayfa = c.get("/").text
    assert sayfa.index("Babam") < sayfa.index("Randevu istiyorum") and "<b>Babam" not in sayfa
    assert "Hemen ara: 0532 000 00 00" in sayfa and "<mark>bayıldı</mark>" in sayfa
    assert "ele alınmadan kapatılamaz" in c.post("/mesaj/2/kapandi", follow_redirects=True).text
    c.post("/mesaj/2/ilgileniliyor")
    c.post("/mesaj/2/kapandi")
    assert Depo(vt).getir(2)["durum"] == "kapandi" and "bayıldı" in c.get("/kapananlar").text


def test_bekleyen_mesaj_konusu_ne_olursa_olsun_one_cikar(tmp_path):
    depo = Depo(uygulama(tmp_path, KOD)[1])
    eski = (datetime.now() - timedelta(minutes=20)).isoformat(timespec="seconds")
    k = yonlendir("Yer soracaktım", Sabit())
    yeni_id, eski_id = depo.ekle("Yer", k, "form"), depo.ekle("Yer", k, "form", zaman=eski)
    assert is_yap(depo.getir(eski_id), depo).oncelik < is_yap(depo.getir(yeni_id), depo).oncelik


def test_calisan_yalniz_kendi_birimini_ve_acili_gorur(acik):
    app, vt, yonetici = acik
    yonetici.post("/yonetim/kullanici", data={"ad": "Deniz", "parola": PAROLA, "birim": "fatura"})
    hasta_yazar(app, "Randevu istiyorum")
    hasta_yazar(app, "Göğsümde ağrı var")
    c = app.test_client()
    c.post("/giris", data={"ad": "Deniz", "parola": PAROLA})
    sayfa = c.get("/?birim=randevu").text
    assert "Göğsümde" in sayfa and "Randevu istiyorum" not in sayfa
    assert c.get("/mesaj/1").status_code == c.post("/mesaj/1/kapandi").status_code == 404
    assert c.get("/yonetim").status_code == c.get("/ogrenme").status_code == c.get("/yedek.db").status_code == 403


def test_duzeltilen_birim_ogrenilir(acik):
    app, vt, c = acik
    hasta_yazar(app, "Provizyonum neden düşmedi")
    assert "Bir birim seç" in c.post("/mesaj/1/birim", data={"birim": "yok"}, follow_redirects=True).text
    c.post("/mesaj/1/birim", data={"birim": "fatura"})
    assert Depo(vt).ogrenilen() == (["Provizyonum neden düşmedi"], ["fatura"])
    assert Depo(vt).karne() == {"bakilan": 1, "otomatik": 1, "dogru": 0}
    assert "1 yeni örnekten öğren" in c.get("/ogrenme").text
    assert "yeni örnekten öğren" not in c.post("/ogrenme", follow_redirects=True).text


def test_suresi_dolan_mesaj_gecmisiyle_silinir(acik):
    app, vt, c = acik
    hasta_yazar(app, "Randevu istiyorum")
    hasta_yazar(app, "Açık kalan mesaj")
    c.post("/mesaj/1/kapandi")
    with vt.db as db:
        db.execute("UPDATE mesaj SET kapanis = '2020-01-01T00:00:00'")
    assert Depo(vt).eskileri_sil(90) == 1
    assert [m["metin"] for m in Depo(vt).listele()] == ["Açık kalan mesaj"]
    assert not vt.db.execute("SELECT 1 FROM gecmis WHERE mesaj_id = 1").fetchone()


# --- API, sayfalar, metinler ---

def test_api_anahtarsiz_calismaz(kurulu):
    app, vt, c = kurulu
    istek = {"json": {"metin": "Nefes alamıyorum", "kaynak": "whatsapp"}}
    assert app.test_client().post("/api/mesaj", **istek).status_code == 401
    sayfa = c.post("/yonetim", data={"islem": "api"}, follow_redirects=True).text
    anahtar = sayfa.split("API anahtarın: ")[1].split()[0]
    assert anahtar not in str(vt.db.execute("SELECT * FROM ayar").fetchall())
    baslik = {"Authorization": f"Bearer {anahtar}"}
    r = app.test_client().post("/api/mesaj", headers=baslik, **istek)
    assert r.status_code == 201 and r.json["acil"] is True and "112" in r.json["yanit"]
    assert app.test_client().post("/api/mesaj", headers=baslik, json={}).status_code == 400


def test_demo_sayfalari(tmp_path):
    c = uygulama(tmp_path, demo=True)[0].test_client()
    for yol in ("/", "/?birim=fatura", "/kapananlar", "/ogrenme", "/yonetim", "/yaz", "/mesaj/1", "/hesabim"):
        r = c.get(yol)
        assert r.status_code == 200 and r.headers["Cache-Control"] == "no-store", yol
    assert "1 mesaj acil olabilir" in c.get("/").text


def test_her_birimin_yapilacagi_var(tmp_path):
    assert set(ISTEK) | {"belirsiz"} == set(BIRIM_ADI)


def test_isaret_metni_bozmaz():
    m = {"metin": "Babam bayıldı, ne yapalım", "acil_sozler": "bayıldı"}
    assert "".join(p for p, _ in isaretli(m)) == m["metin"] and ("bayıldı", True) in isaretli(m)


def test_claude_numaralari_gormez_hata_olursa_insana_gider():
    from types import SimpleNamespace as N

    gonderilen = []

    def parse(**i):
        gonderilen.append(str(i))
        raise ConnectionError
    s = ClaudeSiniflandirici(N(messages=N(parse=parse)))
    s.api_hatasi = (ConnectionError,)
    assert s.tahmin("TC 10000000146, tel 0532 000 00 00, raporum nerede") == ("belirsiz", 0.0)
    assert "10000000146" not in gonderilen[0] and "0532" not in gonderilen[0]
