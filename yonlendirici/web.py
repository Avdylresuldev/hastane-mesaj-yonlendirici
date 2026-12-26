"""Gelen kutusu ekranı: python -m yonlendirici.web   http://127.0.0.1:5004

Mesajlar bellekte tutulur, sunucu kapanınca silinir.
"""

from __future__ import annotations

import os

from flask import Flask, redirect, render_template, request, url_for

from .akis import yonlendir
from .siniflandirici import ClaudeSiniflandirici, KucukModel, mesajlar

DEMO = [
    "Kardiyoloji için randevu almak istiyorum, en erken ne zaman?", "Göğsümde baskı var, sol koluma vuruyor",
    "Kan tahlilimin sonucu çıktı mı?", "Faturam yanlış kesilmiş, düzeltir misiniz?",
    "Bu ilacı hamileyken kullanabilir miyim?", "İki saat bekledim, kimse ilgilenmedi", "Merhaba, bir şey soracaktım",
]


def uygulama() -> Flask:
    app = Flask(__name__)
    claude = bool(os.environ.get("ANTHROPIC_API_KEY"))
    siniflandirici = ClaudeSiniflandirici() if claude else KucukModel().egit(*mesajlar())
    kutu = [(m, yonlendir(m, siniflandirici)) for m in DEMO]

    @app.get("/")
    def liste() -> str:
        sirali = sorted(kutu, key=lambda x: x[1].acil is None)
        return render_template("kutu.html", kutu=sirali, yontem="Claude" if claude else "yerel küçük model")

    @app.post("/")
    def ekle() -> object:
        metin = request.form.get("metin", "").strip()[:1000]
        if metin:
            kutu.insert(0, (metin, yonlendir(metin, siniflandirici)))
        return redirect(url_for("liste"))

    return app


if __name__ == "__main__":
    uygulama().run(port=5004)
