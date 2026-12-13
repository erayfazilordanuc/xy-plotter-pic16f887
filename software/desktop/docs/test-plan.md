# Test planı: her aşama için üç yol

Her aşama üç ayrı yoldan denenebilir. Uygulama üçünde de aynı komutları
gönderir ve aynı cevapları bekler:

| Yol | Ne gerekiyor | Neyi gösterir |
|---|---|---|
| **Sanal cihaz** | Hiçbir şey. Port listesinde "Sanal cihaz (donanımsız deneme)" | Uygulamanın mantığı, arayüz, hata durumları |
| **PIC** | PIC kartı + `firmware/firmware_css` (main.hex), USB-TTL | Asıl hedef |
| **Arduino** | Uno + `firmware/arduino_plotter`, USB kablosu | PIC yokken gerçek motor ve servo |

Proteus (COMPIM + com0com) PIC yolunun donanımsız hali: aynı hex, sanal seri
port.

Kartlar için önce donanımın kendisi doğrulanmalı. Motor yönü, 1 tur = 3200
adım ve servo değerleri `firmware/arduino_test` ile ölçülür
(`firmware/arduino_test/README.md`, "Test sırası"). Bunlar doğru değilse
uygulamadaki hatalar yanıltıcı olur.

## Limit anahtarları takılı değilse

PIC ve Arduino plotter firmware'leri anahtarları yalnızca G28 sırasında okur.
Anahtarsız da çalışılır:

1. **Sıfırla (G28) düğmesine ve karttaki BTN1'e basma.** Eksen anahtarı 450 mm
   boyunca arar, mekanik uca dayanır, sonunda `ERR 5` gelir.
2. Motorları serbest bırak (M18), taşıyıcıyı elle alanın ortasına it.
3. Makine kartında **Konumu tanımla → "Alanın ortasında: (210, 180)"** (G92).
4. Artık elle hareket ve G1 komutları iki yöne de çalışır. `G1 X250 F600`
   tam 40 mm = motor 1 tur.

## Aşama 1: bağlantı, terminal, hızlı düğmeler, elle hareket

Sanal cihazla şimdi, kartla donanım gelince aynı liste.

### Bağlantı

| Dene | Beklenen |
|---|---|
| Bağlan | Terminalde `XY Plotter B12 hazir`, durum "Hazır" |
| Bağlıyken Bağlantıyı kes, tekrar bağlan | Aynı; eski komutlar kalmaz |
| Yanlış baud (kartla: 115200) | Anlamsız karakter ya da hiç cevap yok. Uygulama zaman aşımıyla uyarır, donmaz |
| Kart bağlıyken USB kablosunu çek (kartla) | Bağlantı koptu uyarısı, uygulama donmaz, tekrar bağlanılabilir |
| Arduino: bağlanır bağlanmaz M114 | Kart resetlendiği için cevap gecikir; açılış mesajından sonra M114 tekrar gönderilir (terminalde not düşer) |

### Hızlı düğmeler

| Dene | Beklenen |
|---|---|
| Sıfırla (G28) | Kalem kalkar, X sonra Y anahtarı arar. Bitince konum 0,00 / 0,00, "Sıfır: G28" |
| Kalem aşağı / yukarı | Etiket değişir, `ok`. Aynı düğmeye iki kez basınca ikincisi beklemeden `ok` |
| Konumu sor (M114) | `X:.. Y:..` satırı, konum kartı güncellenir |
| Anahtarlar (M119) | `X_MIN:0 Y_MIN:0 ...`. Kartla: anahtara elle basıp tekrar sor, 1 olmalı |
| Motorları kilitle / Serbest bırak | Kartla: M17'de mil elle dönmez, M18'de döner |

### Elle hareket

| Dene | Beklenen |
|---|---|
| Adım 10, X+ | 10 mm gider; terminalde `T=... ms`, konum güncellenir |
| 0,1 / 1 / 10 / 100 mm adımları | Her biri kendi kadar. Kartla cetvelle 100 mm ölç |
| Sıfır yokken X− | Uyarı (konum bilinmiyor), alan dışına çıkmaz |
| Kenardayken dışarı doğru | "Kenardasınız" uyarısı ya da hedef kenara kırpılır; `ERR 4` gelmez |
| Hız kutusunu 300 ve 3000 yap, 100 mm git | `T=` süresi değişir (300'de ~20 s, 3000'de ~2 s) |
| Hareket sürerken birkaç kez daha bas | En fazla bir jog sıraya girer, fazlası için "Önceki hareket bitmedi" uyarısı; uyarı tekrarlanırsa tek satırda (×N) |
| G28 sürerken jog'a bas | "Sıfırlama (G28) sürüyor" uyarısı; G28 bitince hiçbir hareket kendiliğinden çalışmaz |
| G28 beklerken terminal | Satırın yanında noktalar gidip gelir (. .. ... ..), 1 s'den sonra geçen süre artar |
| Görünüm → Koyu temaya geç (ya da sağ üstteki ay ikonu) | Bütün pencere koyu olur; uygulama kapatılıp açılınca koyu kalır |
| Konumu tanımla → (0, 0) / alanın ortası | Konum o değere geçer, "Sıfır: G92" |

### Terminal

| Dene | Beklenen |
|---|---|
| `G1 X100 Y50 F1500` | Basit görünümde satırın yanında "… → ✓ N ms" |
| `G1 X500` | ✗ ERR 4 (alan dışı) |
| `G7`, `M999` | ✗ ERR 1 |
| `G1 X12345678901234567890123456789` (31 karakterden uzun) | Uygulama göndermeden uyarır |
| `g1 x10 y10` (küçük harf) | Çalışır |
| ↑ / ↓ tuşları | Komut geçmişi |
| Görünüm: Basit / Ayrıntılı / Ham | Aynı kayıt üç biçimde; Ham'da cihazdan gelen her şey olduğu gibi |
| `G2 X60 Y10 I10 J0` (X40 Y10'dan) | Yarım daire, ✓ |
| `M800` | Demo: birkaç satır kendiliğinden gelir, "DEMO son" |

## Aşama 2: dosya gönderimi

Dosyalar `software/desktop/examples/` klasöründe; her birinin neyi sınadığı
[examples/README.md](../examples/README.md) içinde. **Aç** düğmesi (ya da
`Ctrl+O`) bu klasörde açılır; dosyayı karta sürüklemek de olur.

### Sanal cihazla (şimdi)

Port: "Sanal cihaz", Bağlan. Sanal cihaz her hareketi firmware'in hesapladığı
süre kadar bekleyerek yapar (G28 dahil). Bu yüzden ilerleme, kalan süre ve
Duraklat / Devam / Durdur kartsız da denenir. Kağıttaki sonuç (iz kopuyor mu,
ölçü doğru mu) yalnızca kartla görülür.

| # | Ne yapılır | Beklenen |
|---|---|---|
| 1 | Bağlanmadan `01_kare_daire` aç | Özet çipleri (13 satır, süre, alan, çizgi boyu), yeşil "gönderilmeye hazır". Gönder soluk, üzerine gelince "Önce bağlanın" |
| 2 | Bağlan, Gönder | Terminalde "Gönderim başladı…", satırlar ✓ ile akar, kartta "✓ Bitti". Konum kartı X 0 Y 0'da (dosya başa döner), kalem yukarı |
| 3 | Bağlantıyı kes, yeniden bağlan (konum bilinmez). `02_yildiz` aç, Gönder | "Konum bilinmiyor" penceresi açılır. Vazgeç: hiçbir şey gitmez |
| 4 | Yine Gönder, bu kez "Bilmiyorum, sıfırla (G28)" | G28 biter, gönderim kendiliğinden başlar ve biter |
| 5 | `04_hatali` aç | 4 kırmızı hata (G91, Z, E, X500), 1 uyarı. Gönder kapalı, "Yine de gönder" yok |
| 6 | `05_err_testi` aç | 1 hata (satır 11, X450). Gönder kapalı, mavi "Yine de gönder…" var |
| 7 | "Yine de gönder…" → Evet | 6 satır çalışır. Terminalde `G1 X450 Y90 ✗ ERR 4`, "Gönderim durdu: dosyanın 11. satırı", ardından `M5 ✓`. Kartta kırmızı "Satır 11: ERR 4 — gönderim durdu, kalem kalktı". Satır 12 ve sonrası gönderilmez |
| 8 | ERR'den sonra bir jog düğmesi | Çalışır (ERR durumu yeni komutla temizlenir) |
| 9 | `06_baska_program` aç | Hata yok, 3 uyarı (M3 S, yay bölündü, G4), gri bilgi satırları (G21, G90, G17, G94, M2 atlandı). G28 yoksa önce Sıfırla, sonra Gönder → biter |
| 10 | `03_spiral_uzun` aç, Gönder | İlerleme çubuğu ve alttaki satır: "n / 1011 satır · sıradaki: … (dosyada k. satır) · geçen · kalan" |
| 11 | Gönderim sürerken terminale komut yazmak ya da jog | Reddedilir: "Dosya gönderiliyor; komut göndermek için önce duraklatın" / "…elle hareket yapılamaz…" |
| 12 | **Duraklat** | Çalışan satır bitince durur; rozet "Duraklatıldı", düğme "Devam" olur, geçen süre durur |
| 13 | Duraklatılmışken 10 mm jog ve Kalem yukarı | İkisi de çalışır |
| 14 | **Devam** | Terminalde "Devam: kalem ve konum dosyanın kaldığı yere getiriliyor (M5, G0 X.. Y.., M3)", sonra dosya sürer |
| 15 | **Durdur** | Kalan satırlar silinir, çalışan satır bitince `M5`; kartta "■ Durduruldu (n/1011)" |
| 16 | Açık bir dosyayı not defterinde değiştir, kaydet, ↻ (yeniden oku) | Özet yeni içeriğe göre değişir |
| 17 | Koyu temaya geç | Kart, çipler ve sorun listesi okunur kalır; sonuç yazısının rengi temaya uyar |

### Kartla (PIC ya da Arduino) / Proteus

Önce aşama 1 listesi geçmiş olmalı (motor yönü, G28 ya da anahtarsız G92).
**Anahtar takılı değilse** dosyaları G28'siz (02, 06) kullanın. 01 ve 03
G28 ile başlıyor: anahtarsız makinede G28 450 mm arar ve ERR 5 ile biter.
Onları denemek için baştaki `G28` satırını silin ve önce
"Burası alanın ortası" ile konum verin. Bu durumda çizimler alanın ortasından
sayılır (01 sağa, 03 sağ üste uzar): kağıdı ona göre koyun.

| # | Ne yapılır | Beklenen |
|---|---|---|
| K1 | `01_kare_daire`, kalem kağıtta | Kare 60 × 60 mm, daire Ø 60 mm (cetvelle ölçün). Süre kartta tahminden çok sapmamalı |
| K2 | `03_spiral_uzun`: Duraklat → jog → Devam (12–14. adımlar) | Kalem kaldığı yere gider, iner; spiral kağıtta kesintisiz sürer (iz kopmamalı, kaymamalı) |
| K3 | Birkaç saniye sonra **Durdur** | Kalem gerçekten kalkar, motorlar durur |
| K4 | `05_err_testi` → Yine de gönder | 7. adımla aynı; kalem gerçekten kalkmalı, makine X450'ye gitmemeli |
| K5 | Gönderim sürerken USB kablosunu çek | Uygulama donmaz; "Gönderim yarıda kaldı: bağlantı koptu", rozet "Bağlı değil" |
| K6 | Gönderim sürerken karttaki reset (PIC: MCLR, Uno: RESET) | "Gönderim yarıda kaldı: kart yeniden başladı". Konum bilinmez olur, yeniden G28 / G92 gerekir |
| K7 | Proteus ile 03 | Proteus gerçek zamandan yavaş çalışabilir; kalan süre gerçek hıza göre düzeltilmeli (zaman aşımı olmamalı) |

Kartla yapılan denemelerin hiçbiri henüz yapılmadı (donanım yok).
Süre tahmininin kartta ne kadar tuttuğu ve K5'te pyserial'ın kopmayı ne kadar
sürede fark ettiği **doğrulanmadı**.

## Aşama 3: 3B görünüm ve önizleme

### Sanal cihazla (şimdi)

| # | Ne yapılır | Beklenen |
|---|---|---|
| 1 | Sağ üstteki küp ikonuna, sonra kartın **x**'ine, sonra `Ctrl+3`'e bas | Kart açılır / kapanır; terminal boşalan yeri alır. Uygulamayı kapatıp açınca son hali hatırlanır |
| 2 | Bağlanmadan `02_yildiz` aç, ▶ | "ÖNİZLEME" yazar, makine yıldızı ve kareleri çizer. Terminale hiçbir satır düşmez |
| 3 | Hızı 5× ve 20× yap; kaydırıcıyı ileri geri sürükle | Hız değişir; geri sarınca iz de geri gider |
| 4 | Bağlan | Makine soluk, "konum bilinmiyor" |
| 5 | Sıfırla (G28) | "sıfırlanıyor…", bitince makine (0, 0)'da net, "CANLI" |
| 6 | Elle hareket X+ / Y+ (50 mm) | X'te taşıyıcı rayda gider; Y'de kolun tamamı taşıyıcının içinden kayar, kalem ön ucunda |
| 7 | Kalem aşağı, birkaç jog, Kalem yukarı | Kalem iner, jog'lar kağıtta koyu iz bırakır |
| 8 | `01_kare_daire` gönder | İz planın üstünden gider; daire yuvarlak. Süre çipi "~26 s + G28" |
| 9 | `03_spiral_uzun` gönder, **Duraklat**, jog, **Devam** | Duraklatınca kalem durur, jog'u izler, Devam'da kaldığı yere dönüp sürer |
| 10 | `05_err_testi` aç, "Yine de gönder…" → **Evet** | X450 satırı planda kırmızı; makine oraya gitmez, kalem kalkar. Düğmeler "Evet / Hayır" |
| 11 | Sürükle, sağ tuşla sürükle, tekerlek, çift tık; "üstten bak" | Döner, kayar, yakınlaşır, başa döner |
| 12 | Pencereyi genişlet / daralt, temayı değiştir | Genişte terminalle yan yana, darda alt alta; iki temada da okunur |

### Kartla (PIC ya da Arduino) / Proteus

| # | Ne yapılır | Beklenen |
|---|---|---|
| L1 | Makineye ve ekrana aynı anda bakarak 50 mm jog | Yönler aynı: ekranda X+ giderken gerçek taşıyıcı da X+ gider |
| L2 | `01_kare_daire` | Ekrandaki kalem gerçeğiyle yaklaşık birlikte başlar ve biter |
| L3 | Proteus ile `01` | İlk bir iki hareketten sonra animasyon Proteus'un hızına uyar |

Kartla hiçbiri denenmedi. Ekranla makine arasındaki zaman farkı ölçülmedi:
**doğrulanmadı**.

## Aşama 4: çizim

### Sanal cihazla (şimdi)

| # | Ne yapılır | Beklenen |
|---|---|---|
| 1 | Sağ üstte **Çizim** (`Ctrl+2`) | Kağıt 420 × 360 mm, sol altta 0, 0; kalem aracı seçili |
| 2 | Fareyle yavaş ve hızlı birkaç eğri çiz | Çizgi fareyi izler, bırakınca biraz yumuşar. Altta "n → m nokta", m belirgin biçimde küçük |
| 3 | Sadeleştirme'yi 0, 0,2, 2 mm yap | Nokta sayısı ve süre değişir; 0'da seyreltme yok |
| 4 | Çizgi, dikdörtgen, daire; Shift ile çizgi ve dikdörtgen | 45° çizgi, kare. Daire alanın dışına büyümez |
| 5 | Yazı aracı: adını yaz, yüksekliği değiştir, kağıda tıkla | Soluk örnek fareyi izler, tıklayınca yerleşir. ğ ü ş ı ö ç İ doğru |
| 6 | Seç aracı: bir şekli taşı, köşeden büyüt, `Delete`, `Ctrl+Z`, `Ctrl+Y` | Alan dışına çıkmaz, oran korunur; geri al ve yinele çalışır |
| 7 | Mıknatıs açıkken dikdörtgen çiz | Köşeler 5 mm'nin katlarında |
| 8 | Alana sığdır | Çizim oranı bozulmadan büyür ve ortalanır; `Ctrl+Z` geri alır |
| 9 | **Gönderime hazırla** | Makine sayfasına geçer; Dosya kartında "Çizim", 3B'de plan. ▶ ile oynat |
| 10 | Bağlan, Gönder, açılan pencerede bir konum seç | Çizim 3B'de aynı biçimde çıkar, "✓ Bitti" |
| 11 | Gönderim sürerken Çizim sayfasına geç, çizmeye devam et | Çizilebilir; "Gönderime hazırla" gönderim bitene kadar kapalı |
| 12 | **Kaydet…**, sonra dosyayı Makine sayfasında aç | Aynı çizim |

### Kartla (PIC ya da Arduino)

| # | Ne yapılır | Beklenen |
|---|---|---|
| D1 | 100 × 100 mm kare (mıknatısla) ve Ø 100 mm daire | Cetvelle ölç: 100 mm |
| D2 | 10 ve 20 mm yazı | Harfler okunur; kalem harf aralarında kalkar |
| D3 | Aynı serbest çizim, sadeleştirme 0 ve 0,2 | 0,2'de daha hızlı ve daha az titrek |

Kartla hiçbiri denenmedi. 0,2 mm'nin kağıtta en iyi değer olduğu **doğrulanmadı**.

## Aşama 5: SVG

### Sanal cihazla (şimdi)

| # | Ne yapılır | Beklenen |
|---|---|---|
| 1 | Aç → `examples/07_cicek.svg` | "SVG aç" penceresi; ilk açılışta 1–2 s "SVG okunuyor…", sonra çiçek |
| 2 | 90° döndür, kenar boşluğu, ortala kapalı | Önizleme hemen değişir |
| 3 | "Dosyadaki boyutun katı" %100, sonra %500 | %100'de 116 mm; %500'de turuncu "sığmıyor" uyarısı ve düğme pasif |
| 4 | **Dosya kartına aç** | Dosya kartında `07_cicek.svg`, 3B'de plan; ▶ ile oynat, sonra Gönder |
| 5 | SVG'yi Dosya Gezgini'nden pencereye sürükle | Aynı pencere açılır |
| 6 | Kendi SVG'ni aç (Inkscape vb.) | Çizgiler doğru yönde (ayna değil). Yazı varsa uyarı |
| 7 | Vazgeç | Önceden açık olan dosya değişmez |

### Kartla (PIC ya da Arduino)

| # | Ne yapılır | Beklenen |
|---|---|---|
| S1 | `07_cicek.svg`, %100 | Çerçeve cetvelle 116 × 116 mm |
| S2 | Aynı çizim sadeleştirme 0,1 ve 0,5 mm ile | 0,5'te daha hızlı; eğriler gözle köşeli mi bak |

## Aşama 6: resimden çizim

README, "Resimden çizim": DrawingBotV3 ile bir resmi SVG'ye çevir, aşama 5'teki gibi aç.
Henüz denenmedi.

## Exe

| # | Ne yapılır | Beklenen |
|---|---|---|
| E1 | `packaging\build.ps1` | "hepsi geçti" ve "XYPlotter.exe hazır" |
| E2 | `dist\XYPlotter.exe`'yi çift tıkla, sanal cihazla 01'i gönder | Python'dan çalıştırılınca nasılsa öyle |
| E3 | Exe'yi Python kurulu olmayan bir bilgisayarda aç | Açılır (denenmedi) |
