# Mesaj Yönlendirici

https://github.com/user-attachments/assets/c15f319a-6952-4ec1-8df8-7c02ce4e757a

Bir buçuk dakikalık Türkçe tanıtım. **Video sessiz başlar, sesi hoparlör simgesinden aç.** Konuşan ses bilgisayarla üretildi, videodaki firmalar, kişiler ve kayıtlar uydurma. Video açılmazsa [buradan indir](https://github.com/Avdylresuldev/hastane-mesaj-yonlendirici/raw/main/docs/tanitim.mp4).

Hastaneye yazılan mesajı ilgili birime ayırır. **Acil olabileceği en üste koyar, çalışana ne yapacağını söyler, kimsenin bakmadığı mesajı öne çıkarır.** Pilot uygulamanın işe yarayıp yaramadığını da ölçer. Tıbbi öneri vermez, hastaya giden cevabı model yazmaz.

*Routes patient messages to the right hospital unit, puts possible emergencies first and tells staff what to do next. Patients are asked about emergencies before they can write. It tracks the pilot against its targets and exports to HL7 FHIR. It never gives medical advice. Runs on the hospital's own computer.*

![Bekleyen mesajlar](docs/bekleyenler.png)

> **Önce oku.** Program acil mesajı sözlerinden tanımaya çalışır ama **birçoğunu kaçırır**: kuralların görmediği 36 yeni acil mesajın 14'ünü tanıdı. Klinik olarak doğrulanmadı. Bu yüzden hasta formu kapalı gelir. Yönetici, kendi hekimleriyle denediğini ve mesajları sürekli okuyan biri olduğunu onaylamadan açılmaz.

## Hemen dene

**Windows, hiçbir şey kurmadan:**

1. [MesajYonlendirici.exe dosyasını indir](https://github.com/Avdylresuldev/hastane-mesaj-yonlendirici/releases/latest/download/MesajYonlendirici.exe).
2. Çift tıkla. Windows uyarı verirse **Ek bilgi**, sonra **Yine de çalıştır** de. Uyarı, dosyanın ücretli bir imzası olmadığı için çıkar.
3. Siyah pencerede **1** yazıp Enter'a bas. İlk açılış yarım dakika sürebilir, sonra tarayıcı kendiliğinden açılır.

**Mac ve Linux** (Python 3.11 ya da yenisi gerekir):

```bash
git clone https://github.com/Avdylresuldev/hastane-mesaj-yonlendirici
cd hastane-mesaj-yonlendirici
./baslat.sh --demo
```

Windows'ta kaynak koddan çalıştırmak istersen `baslat.bat` dosyasına çift tıkla.

## İki dakikalık örnek

1. Ana sayfada en üstte kırmızı çizgili mesaj var: "Babam göğsünde baskı var diyor." Programın acil saydığı söz altı çizili, yanında kimi arayacağın yazıyor.
2. Alttaki iki mesajın süresi kırmızı. Konuları acil değil, ama 15 dakikadır kimse bakmamış.
3. Renkli çizgilere tıkla, yalnızca o birimin mesajları kalır.
4. "Merhaba, bir şey soracaktım" mesajında program emin değil. Birimi sen seç; bir dahaki sefere bundan öğrenir.
5. Sağ üstten **Hasta formu**nu aç. Yazmadan önce acil durum soruluyor. **Evet** dersen mesaj kutusu hiç açılmaz, 112 çıkar.

6. **Pilot** sayfasını aç. Dört hedeften üçü tutmuş, biri tutmamış. Program "Düzelt ve sürdür" diyor. Rakamlar uydurmadır.

| Pilot takibi | Hasta formu |
| --- | --- |
| ![Pilot](docs/pilot.png) | ![Hasta formu](docs/hasta-formu.png) |

## Kendi kurumunda kullan

1. Programı aç, **2** yaz. Kurum adını, kullanıcı adını ve parolanı gir.
2. **Yönetim** sayfasında her birimin hazır cevabını, aydınlatma metnini ve mesajların kaç gün saklanacağını yaz. Metinleri hukuk birimine onaylat.
3. Çalışanlara hesap aç. Her çalışan yalnızca kendi biriminin mesajlarını ve acil olabilecekleri görür.
4. Acil kuralını hekimlerinle, kendi örneklerinizle dene. Sonra hasta formunu aç ve adresini web sitene koy.

5. **Eğitim** sayfasını yeni çalışana okut, sonra **Pilot** sayfasında hedeflerini yaz ve her hafta bak.

WhatsApp ya da başka bir kanal mesajı `POST /api/mesaj` adresine gönderebilir:

```bash
curl -X POST http://127.0.0.1:5004/api/mesaj -H "Authorization: Bearer ANAHTAR" \
  -H "Content-Type: application/json" -d '{"metin": "Randevu almak istiyorum", "iletisim": "0532 000 00 00"}'
```

Hastane bilgi sistemi bekleyen mesajları HL7 FHIR R4 `Communication` biçiminde `GET /api/fhir/Communication` adresinden okur, aynı anahtarla. Hasta kimliği eşleştirilmez, mesajda yazan ad gider.

Mesajları bu bilgisayardaki küçük bir model yönlendirir, hiçbir şey dışarı çıkmaz. Yönetici isterse Claude anahtarı girebilir; o zaman hasta mesajları Anthropic'in sunucularına gider. Numaralar gizlenir, **ad ve şikâyet gizlenmez**. Sağlık verisi özel nitelikli olduğu için önce hukuk birimine sorulmalı.

**Kurumdaki herkes için** bir sunucuya Docker ile kurulur:

```bash
docker compose up -d
docker compose logs      # ilk kurulum adresi ve kodu burada yazar
```

Program yalnızca o makineden açılır. Hastaya açarken önüne https sağlayan nginx ya da Caddy koy, ayarları `.env.example` dosyasında. Parolanı unutursan: `python -m yonlendirici parola KULLANICI`.

## Nasıl çalışır

```mermaid
flowchart LR
  A[Hasta] --> B{Acil bir<br>durum var mı?}
  B -- evet --> C[112, mesaj<br>yazılamaz]
  B -- hayır --> D[Mesaj]
  D --> E{Acil sözler}
  E -- var --> F[En üste,<br>hastaya 112]
  E -- yok --> G{Model emin mi?}
  G -- evet --> H[İlgili birim]
  G -- hayır --> I[Danışma seçer,<br>program öğrenir]
  H --> J[15 dakikada bakılmazsa<br>öne çıkar]
```

| Dosya | Görevi |
| --- | --- |
| `acil.py` | Acil sözler. Modelden önce çalışır, model kararını değiştiremez |
| `siniflandirici.py`, `maskeleme.py` | Birime ayırma: yerel model ya da numaraları gizlenmiş metinle Claude |
| `akis.py`, `rehber.py` | Mesajın yolu ve çalışanın yapacağı iş |
| `pilot.py` | Hedefler, ölçüm, karar önerisi, çalışan görüşü, FHIR çıktısı |
| `depo.py`, `vt.py` | Mesajlar, geçmiş, süresi dolanı silme |
| `hesap.py`, `calistir.py` | Kurulum, giriş, birim yetkileri, başlatma |

**Kararlar ve nedenleri**

- **Güvenlik acil kuralına bırakılmadı.** Önce hastaya sorulur, 112 hep ekranda durur, bakılmayan her mesaj öne çıkar.
- **Hazır cevap.** Hastaya giden metni model yazmaz, uydurma tıbbi bilgi çıkmaz.
- **Emin değilse insan.** Güven 0,5'in altındaysa mesaj danışmaya gider.
- **Pilotu acil belirler.** Acil olabilecek mesaja geç bakılıyorsa diğer sonuçlar ne olursa olsun "Durdur ve düzelt" çıkar.
- **Az kayıtla sonuç söylenmez.** Yirmi mesajdan azıyla yüzde vermek yanıltır.
- **Süresi dolan silinir.** Kapanan mesaj, varsayılan olarak 90 gün sonra geçmişiyle birlikte silinir.

## Ölçüm

`python degerlendir.py` çıktısı.

**Acil kuralı.** Her set, kurallar bir öncekine göre düzeltildikten sonra yazıldı. "İlk bakışta" sütunu, kuralların o mesajları hiç görmeden yakaladığıdır:

| Set | İlk bakışta | Düzeltmeden sonra | Boş alarm |
| --- | --- | --- | --- |
| 1 | 15/18 | 18/18 | 0/15 |
| 2 | 10/12 | 12/12 | 0/8 |
| 3 | 1/12 | 12/12 | 0/8 |
| 4 | 3/12 | 12/12 | 0/8 |

Gerçek başarıyı ilk sütun gösterir: insanlar aynı şeyi sonsuz farklı biçimde söylüyor, kelime kuralı buna yetişemiyor. Bu ölçümden sonra program acil kuralına güvenmeyecek biçimde yeniden kuruldu.

**Birime ayırma.** 84 mesaj, 6 birim, çapraz doğrulama:

| Yöntem | Doğruluk |
| --- | --- |
| Kelime sayma | %58 |
| Küçük model (TF-IDF ve lojistik regresyon) | %57 |

0,5 eşiğinde mesajların %31'i kendiliğinden gidiyor ve bunların %82'si doğru; kalanı insana soruluyor. **Öğrenme** sayfası bu oranı kendi kurumunun mesajlarında gösterir.

## Sınırlar

- Klinik olarak doğrulanmadı, tıbbi cihaz değildir. Acil çağrı kanalı olarak kullanılamaz.
- Mesajların hepsi elle yazıldı, gerçek hasta verisi yok.
- Claude ile doğruluk ölçülmedi. `python degerlendir.py --claude` ile ölçülebilir.
- FHIR çıktısı gerçek bir hastane bilgi sistemiyle denenmedi.
- Demodaki pilot rakamları ve görüşler uydurma.
- Hastane bilgi sistemine ve WhatsApp'a kendisi bağlanmaz. Cevabı kendisi göndermez, çalışan gönderir.

## Geliştirme

```bash
pip install -r requirements-gelistirme.txt
pytest
```

Yazı tipi: Fira Sans (SIL Open Font License).
