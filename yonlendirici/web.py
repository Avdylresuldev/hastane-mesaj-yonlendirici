"""Web arayüzü ve mesaj alma API'si. Başlatmak için: python -m yonlendirici"""

from __future__ import annotations

import hashlib
import secrets
import tempfile
import time
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from flask import Flask, Response, abort, flash, g, redirect, render_template, request, url_for
from werkzeug.exceptions import HTTPException, NotFound

from . import pilot
from .acil import UYARI
from .akis import Karar, yonlendir
from .depo import BEKLEME, DURUM_ADI, Depo, DepoHatasi
from .hesap import giris_kur, yonetici_ister
from .rehber import is_yap, isaretli, isler, sure
from .siniflandirici import BIRIM_ADI, ClaudeSiniflandirici, KucukModel, capraz_olc, mesajlar
from .vt import KayitYok, Vt

ACIL_SORULARI = ["Göğüste ağrı ya da baskı", "Nefes almakta zorlanma", "Bayılma ya da kendinde olmama",
                 "Yüzde kayma, konuşma bozukluğu, kol ya da bacakta güçsüzlük", "Durmayan kanama",
                 "Zehirlenme ya da yanlış ilaç", "Ağır düşme, kaza ya da yanık", "Nöbet geçirme",
                 "Kendine zarar verme düşüncesi"]
AYDINLATMA = ("Yazdıklarınız yalnızca sorunuzu ilgili birime iletmek ve size dönmek için kullanılır, iş bitince en geç "
              "{gun} gün içinde silinir.")
ORNEK = [
    (2, "Kemal Ö.", "0532 000 11 22", "Babam göğsünde baskı var diyor, terliyor. Ne yapalım?"),
    (4, "Elif Ö.", "0532 000 33 44", "Kardiyoloji için randevu almak istiyorum, en erken ne zaman?"),
    (6, "", "elif@example.com", "Merhaba, bir şey soracaktım"),
    (22, "Murat Ö.", "0532 000 55 66", "Kan tahlilimin sonucu çıktı mı?"),
    (9, "Ayşe Ö.", "0532 000 77 88", "Faturam yanlış kesilmiş, düzeltir misiniz?"),
    (12, "Selin Ö.", "", "Bu ilacı hamileyken kullanabilir miyim?"),
    (41, "Hakan Ö.", "hakan@example.com", "İki saat bekledim, kimse ilgilenmedi"),
    (13, "Zeynep Ö.", "0532 000 99 00", "Ameliyat raporumun kopyasını almak istiyorum"),
]


def uygulama(klasor: Path, kurulum_kodu: str = "", demo: bool = False, siniflandirici: Any = None) -> tuple[Flask, Vt]:
    """siniflandirici yalnızca testte verilir."""
    app = Flask(__name__)
    vt = Vt(klasor / "mesaj.db", "")
    depo = Depo(vt)
    vt.db.executescript(pilot.SEMA)
    giris_kur(app, vt, klasor, kurulum_kodu, demo, acik=("hasta_formu", "api_mesaj", "api_fhir"),
              birimler={k: v for k, v in BIRIM_ADI.items() if k != "belirsiz"})
    durum: dict[str, Any] = {"temizlik": 0.0}
    istekler: dict[str, list[float]] = defaultdict(list)

    def ornekler() -> tuple[list[str], list[str], int]:
        """Hazır örnekler ve çalışanların doğruladıkları. Aynı yazı iki kez girerse ölçüm olduğundan iyi çıkar."""
        x, y = mesajlar()
        yeni = {m: b for m, b in zip(*depo.ogrenilen(), strict=True) if m not in set(x)}
        return [*x, *yeni], [*y, *yeni.values()], len(yeni)

    def egit() -> None:
        x, y, _ = ornekler()
        durum["model"] = KucukModel().egit(x, y)
        durum["ornek_sayisi"] = len(x)

    egit()

    def yonlendirici() -> Any:
        if siniflandirici:
            return siniflandirici
        # Sağlık verisi dışarı ancak yönetici anahtarı elle girince çıkar; ortam değişkenine bakılmaz.
        anahtar = vt.ayar("claude_anahtari")
        return ClaudeSiniflandirici(anahtar=anahtar) if anahtar else durum["model"]

    def esik() -> float:
        return float(vt.ayar("esik", "0.5"))

    def saklama() -> int:
        return int(vt.ayar("saklama_gun", "90"))

    def form_acik() -> bool:
        return demo or vt.ayar("form_acik") == "1"

    def al(metin: str, kaynak: str, ad: str = "", iletisim: str = "") -> tuple[int, Karar]:
        k = yonlendir(metin, yonlendirici(), esik())
        return depo.ekle(metin, k, kaynak, ad, iletisim), k

    if demo:
        vt.ayar_yaz("kurum", "Örnek Hastanesi")
        for dakika, ad, iletisim, metin in ORNEK:
            zaman = (datetime.now() - timedelta(minutes=dakika)).isoformat(timespec="seconds")
            depo.ekle(metin, yonlendir(metin, yonlendirici(), esik()), "form", ad, iletisim, zaman)
        pilot.demo_doldur(depo)

    app.jinja_env.globals.update(BIRIM=BIRIM_ADI, DURUM=DURUM_ADI, BEKLEME=BEKLEME, sure=sure, isaretli=isaretli,
                                 UYARI=UYARI)

    @app.context_processor
    def ek() -> dict[str, Any]:
        return {"okuma": "Claude" if vt.ayar("claude_anahtari") else "yerel model", "form_acik": form_acik()}

    @app.before_request
    def temizlik() -> None:
        if time.time() - durum["temizlik"] > 3600:
            durum["temizlik"] = time.time()
            depo.eskileri_sil(saklama())

    @app.after_request
    def basliklar(y: Response) -> Response:
        y.headers.setdefault("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                             "frame-ancestors 'none'; form-action 'self'")
        y.headers.update({"X-Content-Type-Options": "nosniff", "Referrer-Policy": "same-origin"})
        if request.endpoint != "static":
            y.headers["Cache-Control"] = "no-store"  # hasta mesajı ortak bilgisayarda önbellekte kalmasın
        return y

    @app.errorhandler(HTTPException)
    def hata(e: HTTPException) -> Any:
        if request.path.startswith("/api/"):
            return {"hata": e.description}, e.code
        metin = {403: "Bu işlem için yetkin yok.", 404: "Aradığın sayfa burada yok.",
                 429: "Çok sık mesaj gönderildi. Acil bir durumsa 112'yi arayın, değilse biraz sonra yeniden deneyin."}
        return render_template("hata.html", metin=metin.get(e.code or 500, "Beklenmeyen bir sorun oluştu.")), e.code

    @app.errorhandler(KayitYok)
    def kayit_yok(_: KayitYok) -> Any:
        return hata(NotFound())

    @app.errorhandler(DepoHatasi)
    def islem_hatasi(e: DepoHatasi) -> Any:
        flash(f"{e}. Hiçbir kayıt değişmedi.", "hata")
        return redirect("/")

    def hiz_siniri(kim: str, azami: int) -> None:
        simdi = time.monotonic()
        istekler[kim] = [t for t in istekler[kim] if simdi - t < 600]
        if len(istekler[kim]) >= azami:
            abort(429)
        istekler[kim].append(simdi)

    # --- Hasta tarafı: girişsiz ---

    @app.route("/yaz", methods=["GET", "POST"])
    def hasta_formu() -> Any:
        if not form_acik():
            abort(404)
        aydinlatma = (vt.ayar("aydinlatma") or AYDINLATMA).replace("{gun}", str(saklama()))
        f = request.form
        if request.method == "GET" or f.get("acil") not in ("evet", "hayir"):
            return render_template("yaz.html", adim=1, sorular=ACIL_SORULARI)
        if f["acil"] == "evet":
            return render_template("yaz.html", adim="acil")
        metin = f.get("metin", "").strip()[:2000]
        if not metin or "onay" not in f:
            return render_template("yaz.html", adim=2, aydinlatma=aydinlatma, eksik="metin" in f)
        if f.get("site"):  # insanların görmediği kutu doluysa gönderen bir programdır
            return render_template("yaz.html", adim=3, yanit=depo.yanit("belirsiz"), acil=False)
        hiz_siniri(request.remote_addr or "", 10)
        _, k = al(metin, "form", f.get("ad", ""), f.get("iletisim", ""))
        return render_template("yaz.html", adim=3, yanit=k.yanit if k.acil else depo.yanit(k.birim), acil=bool(k.acil))

    def api_kapisi() -> None:
        verilen = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        ozet = vt.ayar("api_anahtari_ozeti")
        if not ozet or not secrets.compare_digest(hashlib.sha256(verilen.encode()).hexdigest(), ozet):
            abort(401, "API anahtarı yanlış ya da tanımlı değil")

    @app.get("/api/fhir/Communication")
    def api_fhir() -> Any:
        """Hastane bilgi sistemi bekleyen mesajları HL7 FHIR R4 biçiminde buradan okur."""
        api_kapisi()
        kayitlar = [pilot.fhir(m, BIRIM_ADI.get(m["birim"], "")) for m in depo.listele()]
        return {"resourceType": "Bundle", "type": "searchset", "total": len(kayitlar),
                "entry": [{"resource": k} for k in kayitlar]}, 200, {"Content-Type": "application/fhir+json"}

    @app.post("/api/mesaj")
    def api_mesaj() -> Any:
        """WhatsApp, web sitesi gibi başka bir kanal mesajı buraya gönderir."""
        api_kapisi()
        v = request.get_json(silent=True) or {}
        metin = str(v.get("metin", "")).strip()[:2000]
        if not metin:
            abort(400, "metin alanı zorunlu")
        hiz_siniri("api", 600)
        kimlik, k = al(metin, str(v.get("kaynak", "api"))[:30], str(v.get("ad", "")), str(v.get("iletisim", "")))
        return {"id": kimlik, "acil": bool(k.acil), "birim": k.birim,
                "yanit": k.yanit if k.acil else depo.yanit(k.birim)}, 201

    # --- Çalışan tarafı ---

    @app.get("/")
    def bugun_sayfasi() -> str:
        benim = g.kullanici["birim"]
        secili = request.args.get("birim", "") if not benim else benim
        hepsi = depo.listele(benim)
        gorunen = [m for m in hepsi if not secili or m["birim"] == secili or m["acil"]]
        return render_template("bugun.html", isler=isler(gorunen, depo), secili=secili, benim=benim,
                               sayac={b: sum(m["birim"] == b for m in hepsi) for b in BIRIM_ADI}, toplam=len(hepsi),
                               hic_yok=not vt.db.execute("SELECT 1 FROM mesaj").fetchone())

    @app.get("/kapananlar")
    def kapananlar() -> str:
        return render_template("kapananlar.html", mesajlar=depo.listele(g.kullanici["birim"], kapali=True))

    @app.get("/mesaj/<int:kimlik>")
    def mesaj(kimlik: int) -> str:
        m = depo.getir(kimlik, g.kullanici["birim"])
        return render_template("mesaj.html", i=is_yap(m, depo), gecmis=depo.gecmis(kimlik))

    @app.post("/mesaj/<int:kimlik>/<any(birim, ilgileniliyor, kapandi, yeni):islem>")
    def mesaj_islem(kimlik: int, islem: str) -> Any:
        depo.getir(kimlik, g.kullanici["birim"])
        if islem == "birim":
            depo.yonlendir(kimlik, request.form.get("birim", ""), g.kullanici["ad"])
            flash("Birim kaydedildi.", "iyi")
        else:
            depo.durum(kimlik, islem, g.kullanici["ad"])
        return redirect("/")

    @app.post("/gorus")
    def gorus() -> Any:
        pilot.gorus_ver(depo, g.kullanici["ad"], request.form.get("puan", ""), request.form.get("metin", ""))
        flash("Görüşün kaydedildi. Günde bir kez sayılır, istersen değiştirebilirsin.", "iyi")
        return redirect("/")

    @app.get("/egitim")
    def egitim() -> str:
        return render_template("egitim.html")

    @app.route("/pilot", methods=["GET", "POST"])
    @yonetici_ister
    def pilot_sayfasi() -> Any:
        if request.method == "POST":
            f = request.form
            if "baslangic" in f:
                pilot.ayar_yaz(depo, f)
                flash("Hedefler kaydedildi.", "iyi")
            else:
                pilot.not_ekle(depo, f.get("tur", ""), f.get("metin", ""), g.kullanici["ad"])
            return redirect(url_for("pilot_sayfasi"))
        return render_template("pilot.html", p=pilot.durum(depo), TUR=pilot.NOT_TURU, EN_AZ=pilot.EN_AZ)

    @app.route("/ogrenme", methods=["GET", "POST"])
    @yonetici_ister
    def ogrenme() -> Any:
        if request.method == "POST":
            egit()
            flash("Program doğrulanan mesajlardan yeniden öğrendi.", "iyi")
            return redirect(url_for("ogrenme"))
        x, y, yeni = ornekler()
        return render_template("ogrenme.html", karne=depo.karne(), hazir=len(x) - yeni, ogrenilen=yeni,
                               kullanilan=durum["ornek_sayisi"], olcum=capraz_olc(x, y, esik()), esik=esik())

    @app.route("/yonetim", methods=["GET", "POST"])
    @yonetici_ister
    def yonetim() -> Any:
        if request.method == "POST":
            _ayarla(request.form)
            return redirect(url_for("yonetim"))
        kullanicilar = vt.db.execute("SELECT * FROM kullanici WHERE aktif = 1 ORDER BY ad").fetchall()
        return render_template("yonetim.html", anahtar=vt.ayar("claude_anahtari"), kullanicilar=kullanicilar,
                               yanitlar={b: depo.yanit(b) for b in BIRIM_ADI}, saklama=saklama(), esik=esik(),
                               aydinlatma=vt.ayar("aydinlatma") or AYDINLATMA,
                               api_var=bool(vt.ayar("api_anahtari_ozeti")))

    def _ayarla(f: Any) -> None:
        if ad := f.get("kurum", "").strip():
            vt.ayar_yaz("kurum", ad)
        if "anahtar" in f:
            vt.ayar_yaz("claude_anahtari", f["anahtar"].strip())
        if "saklama" in f and f["saklama"].isdigit() and int(f["saklama"]) > 0:
            vt.ayar_yaz("saklama_gun", f["saklama"])
            vt.ayar_yaz("esik", str(min(0.95, max(0.3, float(f.get("esik", "0.5"))))))
            vt.ayar_yaz("aydinlatma", f.get("aydinlatma", "").strip())
        for b in BIRIM_ADI:
            if f.get(f"yanit_{b}", "").strip():
                depo.yanit_yaz(b, f[f"yanit_{b}"])
        if f.get("islem") == "form_ac":
            if not all(f.get(k) for k in ("denendi", "izlenecek")):
                flash("Hasta formunu açmak için iki kutuyu da işaretle.", "hata")
                return
            vt.ayar_yaz("form_acik", "1")
        if f.get("islem") == "form_kapat":
            vt.ayar_yaz("form_acik", "")
        if f.get("islem") == "api":
            yeni = secrets.token_urlsafe(32)
            vt.ayar_yaz("api_anahtari_ozeti", hashlib.sha256(yeni.encode()).hexdigest())
            flash(f"API anahtarın: {yeni} Şimdi kopyala, bir daha gösterilmez.", "iyi")
            return
        flash("Ayarlar kaydedildi.", "iyi")

    @app.get("/yedek.db")
    @yonetici_ister
    def yedek() -> Response:
        with tempfile.TemporaryDirectory() as t:
            vt.yedek(Path(t) / "yedek.db")
            return Response((Path(t) / "yedek.db").read_bytes(), mimetype="application/octet-stream",
                            headers={"Content-Disposition": f"attachment; filename=mesaj-yedek-{date.today()}.db"})

    return app, vt
