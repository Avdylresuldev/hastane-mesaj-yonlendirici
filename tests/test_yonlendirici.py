from types import SimpleNamespace as N

import pytest

from degerlendir import acil_olc, oran
from yonlendirici.acil import acil_mi
from yonlendirici.akis import yonlendir
from yonlendirici.siniflandirici import (
    ClaudeSiniflandirici,
    KelimeSiniflandirici,
    ModelKarari,
    capraz_dogrula,
    mesajlar,
)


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


def test_bilinen_acil_mesajlar_kacmaz_bos_alarm_vermez():
    for ad, (yakalanan, toplam, bos, _, kacan) in acil_olc().items():
        assert (yakalanan, bos) == (toplam, 0), (ad, kacan)


@pytest.mark.parametrize(("guven", "birim"), [(0.9, "fatura"), (0.49, "belirsiz")])
def test_dusuk_guven_insana_gider(guven, birim):
    assert yonlendir("Faturam yanlış", Sabit("fatura", guven)).birim == birim


def test_tibbi_soruya_oneri_verilmez():
    k = yonlendir("Bu ilacı bıraksam olur mu?", Sabit("tibbi", 0.9))
    assert "tıbbi öneri verilmiyor" in k.yanit


def test_esik_yukselince_dogruluk_artar():
    t = capraz_dogrula(*mesajlar(), tekrar=1)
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
