from types import SimpleNamespace as N

import pytest

from degerlendir import acil_olc, capraz_dogrula, oran
from yonlendirici.acil import acil_mi
from yonlendirici.akis import yonlendir
from yonlendirici.siniflandirici import ClaudeSiniflandirici, KelimeSiniflandirici, ModelKarari
from yonlendirici.web import uygulama


class Sabit:
    def __init__(self, birim, guven):
        self.sonuc, self.cagri = (birim, guven), 0

    def tahmin(self, metin):
        self.cagri += 1
        return self.sonuc


def test_acil_mesaj_siniflandiriciya_gitmez():
    s = Sabit("randevu", 1.0)
    k = yonlendir("Göğüs ağrım var ama randevum haftaya", s)
    assert k.acil == "göğüs ağrısı" and "112" in k.yanit and s.cagri == 0


def test_gecmis_olay_acil_sayilmaz_ama_simdiki_sayilir():
    assert acil_mi("Üç ay önce göğüs ağrısı için gelmiştim, faturam yanlış") is None
    assert acil_mi("İki yıl önce kalp krizi geçirdim, şu an yine göğsümde ağrı var")


def test_acil_kapisi_ilk_sette_kacirmaz():
    yakalanan, toplam, bos, _, _ = acil_olc()["ilk_set"]
    assert yakalanan == toplam and bos == 0


@pytest.mark.parametrize(("guven", "birim"), [(0.9, "fatura"), (0.49, "belirsiz")])
def test_dusuk_guven_insana_gider(guven, birim):
    assert yonlendir("Faturam yanlış", Sabit("fatura", guven)).birim == birim


def test_tibbi_soruya_oneri_verilmez():
    k = yonlendir("Bu ilacı bıraksam olur mu?", Sabit("tibbi", 0.9))
    assert "tıbbi öneri verilmiyor" in k.yanit


def test_esik_yukselince_dogruluk_artar():
    t = capraz_dogrula(tekrar=1)
    assert oran([x for x in t if x[1] >= 0.5]) > oran(t)


def test_kelime_bulunamazsa_belirsiz():
    assert KelimeSiniflandirici().tahmin("Merhaba")[0] == "belirsiz"


@pytest.mark.parametrize(("yanit", "beklenen"), [
    (N(stop_reason="end_turn", parsed_output=ModelKarari(birim="belge", emin=True)), ("belge", 1.0)),
    (N(stop_reason="end_turn", parsed_output=ModelKarari(birim="belge", emin=False)), ("belge", 0.0)),
    (N(stop_reason="refusal", parsed_output=None), ("belirsiz", 0.0)),
])
def test_claude_cevabi_yorumlanir(yanit, beklenen):
    sahte = N(messages=N(parse=lambda **_: yanit))
    assert ClaudeSiniflandirici(sahte).tahmin("x") == beklenen


def test_web_acili_uste_koyar():
    c = uygulama().test_client()
    c.post("/", data={"metin": "<b>Nefes alamıyorum</b>"})
    sayfa = c.get("/").text
    assert sayfa.index("Nefes alamıyorum") < sayfa.index("Faturam yanlış")
    assert "<b>Nefes" not in sayfa
