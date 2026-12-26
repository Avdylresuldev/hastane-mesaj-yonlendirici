"""Acil kapısını ve sınıflandırıcıları ölçer: python degerlendir.py [--claude]"""

from __future__ import annotations

import argparse
import json

import numpy as np
from sklearn.model_selection import StratifiedKFold

from yonlendirici.acil import acil_mi
from yonlendirici.siniflandirici import VERI, ClaudeSiniflandirici, KelimeSiniflandirici, KucukModel, mesajlar


def acil_olc() -> dict[str, tuple[int, int, int, int, list[str]]]:
    sonuc = {}
    for ad, s in json.loads((VERI / "acil_sinama.json").read_text(encoding="utf-8")).items():
        kacan = [m for m in s["acil"] if not acil_mi(m)]
        bos = sum(acil_mi(m) is not None for m in s["normal"])
        sonuc[ad] = (len(s["acil"]) - len(kacan), len(s["acil"]), bos, len(s["normal"]), kacan)
    return sonuc


def capraz_dogrula(tekrar: int = 3) -> list[tuple[str, float, str]]:
    """(tahmin, güven, doğru) üçlüleri. Her mesaj, onu görmemiş modelle sınanır."""
    x, y = (np.array(a) for a in mesajlar())
    sonuc = []
    for tohum in range(tekrar):
        for egitim, sinama in StratifiedKFold(5, shuffle=True, random_state=tohum).split(x, y):
            model = KucukModel().egit(list(x[egitim]), list(y[egitim]))
            sonuc += [(*model.tahmin(m), d) for m, d in zip(x[sinama], y[sinama], strict=True)]
    return sonuc


def oran(tahminler: list[tuple[str, float, str]]) -> float:
    return sum(t == d for t, _, d in tahminler) / max(len(tahminler), 1)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--claude", action="store_true", help="Claude ile de ölç (API anahtarı ve ücret gerekir)")
    a = p.parse_args()

    print("ACİL KAPISI")
    for ad, (y, n, bos, nn, kacan) in acil_olc().items():
        print(f"  {ad:<12} yakalanan {y}/{n}, boş alarm {bos}/{nn}")
        for m in kacan:
            print(f"    kaçan: {m}")

    x, y = mesajlar()
    yontemler = {"kelime sayma": [(*KelimeSiniflandirici().tahmin(m), d) for m, d in zip(x, y, strict=True)],
                 "küçük model": capraz_dogrula()}
    if a.claude:
        c = ClaudeSiniflandirici()
        yontemler["Claude"] = [(*c.tahmin(m), d) for m, d in zip(x, y, strict=True)]
    print(f"\nBİRİME AYIRMA ({len(x)} mesaj, 6 birim)")
    for ad, t in yontemler.items():
        print(f"  {ad:<14}{oran(t):.0%}")

    print("\nGÜVEN EŞİĞİ (küçük model; eşiğin altı danışmaya gider)")
    for esik in (0.0, 0.3, 0.4, 0.5, 0.6):
        gecen = [t for t in yontemler["küçük model"] if t[1] >= esik]
        print(f"  {esik}: otomatik {len(gecen) / len(yontemler['küçük model']):.0%}, bunlarda doğru {oran(gecen):.0%}")
