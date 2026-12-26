# Hastane Mesaj Yönlendirici

Hastaneye yazılan mesajları randevu, faturalama, laboratuvar gibi doğru birime ayırır. Acil olabilecek mesajı hiç bekletmeden 112'ye yönlendirir. Tıbbi öneri vermez.

*Routes patient messages to the right hospital unit. A fixed emergency check runs before any model, low-confidence messages go to a person, and it never gives medical advice.*

![Gelen kutusu](docs/kutu.png)

> Bu bir yazılım örneğidir. Gerçek hastalarla kullanılmak üzere hazırlanmadı ve klinik olarak doğrulanmadı.

## Çalıştır

```bash
pip install -r requirements.txt
python -m yonlendirici.web      # http://127.0.0.1:5004
```

API anahtarı yoksa yerel küçük model çalışır. `ANTHROPIC_API_KEY` tanımlıysa sınıflandırmayı Claude yapar.

## Nasıl çalışır

```mermaid
flowchart LR
  A[Mesaj] --> B{Acil kapısı}
  B -- evet --> C[112 uyarısı]
  B -- hayır --> D[Sınıflandırıcı]
  D -- emin --> E[İlgili birim]
  D -- emin değil --> F[Danışma görevlisi]
```

## Tasarım kararları

- **Acil kapısı modelden önce.** Kural tabanlıdır ve hiçbir model kararını değiştiremez. Fazladan uyarı vermek, birini kaçırmaktan iyidir.
- **Emin değilse insan.** Güven 0,5'in altındaysa mesaj danışmaya gider.
- **Hazır yanıt.** Hastaya giden metin model tarafından yazılmaz, birime göre sabittir. Uydurma tıbbi bilgi riski kalmaz.

## Ölçüm

`python degerlendir.py` çıktısı.

**Acil kapısı.** İlk sette 18 acil mesajın 15'i yakalandı; kaçan üçüne göre kalıplar genişletildi. Asıl sınama, düzeltmeden sonra yazılan ikinci set:

| Set | Yakalanan | Boş alarm |
| --- | --- | --- |
| İlk set (düzeltmeden sonra) | 18/18 | 0/15 |
| Sonraki set | 10/12 | 0/8 |

Kaçan iki mesaj: "Kocam yerde yatıyor, cevap vermiyor" ve "merdivenden düştü, kıpırdamıyor". Kalıplar bitmez; gerçek kullanımda kuralın yanına bir model de eklenmeli.

**Birime ayırma.** 84 mesaj, 6 birim, çapraz doğrulama:

| Yöntem | Doğruluk |
| --- | --- |
| Kelime sayma | %58 |
| Küçük model (TF-IDF ve lojistik regresyon) | %57 |

Küçük model bu kadar az örnekle kelime saymayı geçemiyor. Güven eşiği onu yine de kullanılabilir yapıyor: 0,5 eşiğinde mesajların %31'i otomatik gidiyor ve bunların %82'si doğru. Dil modeline geçmenin gerekçesi bu tablo.

## Sınırlar

- Mesajların hepsi elle yazıldı, gerçek hasta verisi yok. Ekrandaki örnekler eğitim mesajlarına benzediği için güven oranı yüksek görünüyor.
- Claude ile doğruluk ölçülmedi. `python degerlendir.py --claude` ile ölçülebilir.
- Kişisel veri maskeleme bu projede yok, [kvkk-maskeleme](https://github.com/Avdylresuldev/kvkk-maskeleme) ile eklenmeli.

## Test

```bash
pip install pytest && pytest
```
