# XY Plotter Kontrol: masaüstü uygulaması

PIC16F887 tabanlı XY plottera PC'den UART üzerinden komut ve çizim gönderen
Windows uygulaması. Python + PySide6 (Qt) + pyserial ile yazıldı.

Firmware ile konuştuğu dil [docs/protocol.md](../../docs/protocol.md) dosyasında
tanımlı (firmware sürümü **B12**).

## Durum

| Aşama | İçerik | Durum |
|---|---|---|
| 1 | Bağlantı, ham terminal, hızlı butonlar, elle hareket (jog), sanal cihaz | Tamamlandı, makinede kullanılıyor |
| 2 | G-code dosyası gönderme (kontrol, ilerleme, süre, duraklat/devam/durdur, ERR'de durma) | Makinede denendi |
| 3 | 3B canlı görünüm ve önizleme (yol planı, çalışma alanı, alan dışı satırlar, oynatma) | Makinede denendi |
| 4 | Uygulama içinde çizim (serbest, çizgi, dikdörtgen, daire, yazı; RDP) | Sanal cihazla test edildi |
| 5 | SVG içe aktarma (vpype + vpype-gcode) | Makinede denendi |
| 6 | Resimden çizim: [DrawingBotV3 ile](#resimden-çizim-aşama-6-drawingbotv3-ile) | Anlatım |
| 7 | [Telefondan gönderme](#telefondan-gönderme-aşama-7): QR kod, fotoğraftan çizgi, elle çizim | Telefondan bilgisayara gönderim denendi |

## Ekran görüntüleri

Telefondan gelen Jüpiter çizimi ([`examples/11_jupiter.gcode`](examples/11_jupiter.gcode)) gönderilirken,
%40'ı çizilmiş: ilerleme, 3B canlı görünüm ve terminal (sanal cihazla). Telefon sayfasının
görüntüleri [aşama 7](#telefondan-gönderme-aşama-7) bölümünde.

![Uygulama çalışırken: 11_jupiter.gcode gönderiliyor, 3B görünümde plotter Jüpiter'i çiziyor](docs/screenshots/app-live.png)

Açık tema:

![Ana pencere, açık tema](docs/screenshots/stage1-main.png)

Başka bir programın dosyası açıldığında uyarılar, firmware'in ERR'inde durma:

![Dosya açıldı: özet ve uyarılar](docs/screenshots/stage2-load.png)
![Hatalı satırda ERR 4, gönderim durdu, kalem kalktı](docs/screenshots/stage2-err.png)

## Kurulum

Yalnızca kullanmak için Python gerekmez: [Paketleme](#paketleme-tek-dosyalık-exe) bölümündeki
`XYPlotter.exe` tek başına çalışır. Geliştirmek için:

Gerekenler: Windows 10/11, Python 3.11–3.13 (vpype 3.14'ü desteklemiyor).

```powershell
cd software\desktop
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
```

## Çalıştırma

```powershell
.venv\Scripts\python -m xyplotter
```

İlk açılışta makine ayarları `%APPDATA%\xyplotter\machine.toml` dosyasına
varsayılan değerlerle yazılır. Çalışma alanı makinenin gerçekten gidebildiği
**X 200 × Y 200 mm**, (0, 0) sıfırlama (G28) köşesi; kağıt bu alanı kaplayacak
şekilde konur. Makine ayarları'ndan değiştirilir; 200 mm'den büyük bir değer
girilirse pencere uyarır (firmware'in kendi sınırı X 420 × Y 360 mm). Kalem
kağıttayken kenarlardan **10 mm** içeride kalınır (Makine ayarları → Kenar payı):
elle çizim, jog, SVG ve dosyalar bu şeride kalem indirmez; kalem kalkıkken
kenara gidilebilir. Öteki varsayılanlar firmware B12 ile aynıdır:
- 9600 baud
- hızlar ve ivme

Dosyayı **Ayarlar → Makine ayar dosyasını aç** ile düzenleyebilirsiniz. Farklı
bir dosya kullanmak için: `python -m xyplotter --config yol\machine.toml`.

### Makine ayarları: alan ve kalem

**Ayarlar → Makine ayarları** penceresinden üç değer girilir. Kaydedince dosyaya yazılır
ve uygulamada hemen geçerli olur: çizim sayfası, 3B görünüm, açık dosyanın kontrolü,
telefon sayfası.

- **X uzunluğu**, **Y uzunluğu:** makine kurulunca kalemin gerçekten gidebildiği mesafeyi
  ölçüp yazın.
- **Kalem kalınlığı:** firmware bu değeri bilmez. Uygulama onu önizlemelerde çizgi
  kalınlığı olarak, telefon sayfası da tarama aralığının alt sınırı olarak kullanır.

Firmware'in kendi sınırı ayrıdır: `config.h`'deki `X_MAX_MM` = 420, `Y_MAX_MM` = 360.
- **Alan bundan küçükse** firmware'e dokunmak gerekmez. Uygulama hiçbir komutu ayarlardaki
  alanın dışına göndermez: dosya kontrolü, jog ve çizim hep bu alana göre yapılır.
  Terminalden elle yazılan komutları ise yalnızca firmware'in sınırı durdurur.
- **Alan bundan büyükse** kart o hedeflerde ERR 4 verir. `X_MAX_MM`/`Y_MAX_MM`'yi ve
  `ARC_X_HALF`/`ARC_Y_HALF` satırlarını değiştirip firmware'i yeniden derlemek gerekir.
  Eksen 450 mm'yi geçerse `HOME_MAX_MM` de büyütülmeli. Pencere bu durumda uyarır.

## Kullanım (aşama 1)

Ekran üç bölümden oluşuyor: üstte bağlantı çubuğu, solda kontrol paneli,
sağda terminal. Sağdaki rozet makinenin durumunu gösterir: Bağlı değil,
Hazır, Çalışıyor, Duraklatıldı, Hata.

**Açık / koyu tema:** menü satırının sağ üst köşesindeki ay / güneş ikonu,
**Görünüm** menüsü ya da `Ctrl+Shift+T`. Seçim hatırlanır; hiç seçilmediyse
Windows'un açık/koyu ayarına uyulur.

1. **Bağlantı:** **Port** listesinden plotterın COM portunu seçin. Port
   görünmüyorsa yanındaki yenile ikonuna basın. Baud 9600 kalmalı. Ardından
   **Bağlan**'a basın. Uygulama bağlanınca `M114` ile firmware'in bildiği
   konumu okur.
2. **Konum (sol üst):** X ve Y büyük rakamlarla gösterilir. Altındaki çipler
   kalemin durumunu, sıfır noktasının nasıl bulunduğunu (G28 / G92) ve hızı
   gösterir. Turuncu **Sıfır yok** çipi konumun henüz bilinmediği anlamına
   gelir. Anahtarların durumu **Anahtarlar** butonundan (M119) sonra görünür.
3. **Elle hareket:**
   - Adım boyunu çiplerden seçin (0,1 / 1 / 10 / 50 mm), sonra yön oklarına basın.
   - Ortadaki hedef ikonu ve Makine kartındaki **Konumu tanımla** aynı pencereyi
     açar: sıfırla (G28), burası (0, 0) ya da burası alanın ortası (G92).
   - Hedef çalışma alanının dışına düşerse kenara kırpılır.
   - Hareket sürerken en fazla bir jog sıraya girer, fazlası uyarıyla
     reddedilir; G28 sürerken jog yapılamaz. Böylece uzun bir komut sırasında
     basılan düğmeler birikip sonradan arka arkaya çalışmaz.
   - Açılışta konum bilinmez ve firmware o noktayı (0, 0) sayar. Bu yüzden önce
     **Sıfırla** (G28) yapın ya da konumu tanımlayın. Yoksa eksi yöne
     gidilemez (firmware ERR 4 verir).
4. **Makine:** Sıfırla (G28), Kalem aşağı / yukarı (M3 / M5), Konumu sor
   (M114), Anahtarlar (M119), Motorları kilitle / Serbest bırak (M17 / M18).
   Butonun G-code karşılığı ve ne yaptığı üzerine gelince yazar.
5. **Terminal:** alttaki kutuya komut yazıp Enter'a basın (`G1 X10 Y20 F1500`).
   Yukarı/aşağı ok tuşları önceki komutları getirir. Sağ üstteki seçiciyle
   görünüm değişir:

   | Görünüm | Ne gösterir |
   |---|---|
   | Sade (varsayılan) | Her komut tek satır: `→ G1 X10 Y0 F1500   ✓ 436 ms`. Cevap beklenirken yanında noktalar gidip gelir (`. .. ... ..`), 1 s'yi geçen komutlarda geçen süre de yazar (G28 ~30 s sürebilir). Hata olursa kırmızı `✗ ERR 4: Çalışma alanı dışında`. Bilgi satırları (M114, M119) altında girintili. |
   | Ayrıntılı | Cihazdan gelen her satır ayrı ve renkli: mavi gönderilen, yeşil `ok`, kırmızı `ERR`, camgöbeği bilgi, mor (◆) karttan kendiliğinden gelen satır, turuncu uyarı. |
   | Ham | Ayrıntılı + firmware'in karakter karakter geri yansıttığı echo (hata ayıklamak için). |

6. Donanım yoksa port listesinden **Sanal cihaz**'ı seçin. Bilgisayarda firmware
   B12'yi taklit eden bir cihaz çalışır (aşağıda "Gerçek donanım olmadan").

## Kullanım (aşama 2): G-code dosyası gönderme

Sağ üstteki **Dosya** kartı. Örnek dosyalar `examples/` klasöründe; her birinin
neyi denediği [examples/README.md](examples/README.md) içinde.

1. **Aç** (ya da `Ctrl+O`, ya da dosyayı karta sürükleyin). Uygulama dosyayı
   okur, firmware'in anlayacağı biçime çevirir ve kontrol eder. Çipler satır
   sayısını, tahmini süreyi, kapladığı alanı ve kalem aşağıdayken gidilen yolu
   gösterir.
2. **Sorun listesi** üç renkte:
   - kırmızı **hata**: gönderilmez (alan dışı hedef, G91 göreli koordinat, Z
     ekseni, E parametresi gibi);
   - turuncu **uyarı**: satır değiştirildi ya da atlandı (G4, anlamsız
     parametre, firmware'in yay alanına sığmayan yayın G1 parçalarına
     bölünmesi);
   - gri **bilgi**: zararsız atlamalar (G21, G90, G17, M2…).
3. **Gönder**: dosya satır satır gider. Dosyanın koordinatları mutlaktır, bu
   yüzden dosya G28 ile başlamıyorsa makinenin konumu bilinmeli. Bilinmiyorsa
   uygulama sorar (sıfırla / burası (0, 0) / burası alanın ortası), ardından
   gönderimi kendisi başlatır. Terminalin altındaki ok düğmesi dosyayı değil,
   kutuya yazılan komutu gönderir.
4. Gönderim sürerken: ilerleme çubuğu, sıradaki satır (dosyadaki satır
   numarasıyla), geçen ve kalan süre. Kalan süre gerçek hıza göre düzeltilir.
   Elle komut ve jog bu sırada kapalıdır.
5. **Duraklat**: çalışan satır bitince durur. Duraklatınca elle komut ve jog
   serbest. **Devam**: uygulama önce kalemi kaldırır, dosyanın kaldığı yere
   gider, kalem aşağıdaysa indirir, sonra devam eder.
6. **Durdur**: kalan satırlar silinir, çalışan satır bitince kalem kalkar (M5).
7. Firmware bir satıra `ERR` verirse gönderim durur, kalem kalkar ve kartta
   hatanın dosyadaki satır numarası yazar. Firmware'in de reddedeceği hatalar
   (alan dışı, bilinmeyen komut) varsa **Yine de gönder…** çıkar: ERR'de
   durmayı denemek için.
8. Dosyayı başka bir programda değiştirdiyseniz ↻ ile yeniden okuyun.
9. **Yerleştir**: çizimin kağıttaki yeri ve boyu. 9 hazır konum, X/Y kutuları ya da
   önizlemede sürükleme; **Boyut %** büyütüp küçültür (yaylar da orantılı),
   **Alana sığdır** kenar payına sığan en büyük boyu seçip ortalar. Dosya değişmez:
   kartta "kaydırıldı" ve "boyut %…" çipleri çıkar, çizim öyle gönderilir.
10. **✕ Kapat** dosyayı karttan kaldırır (diskteki dosya silinmez).
11. **Çizime ekle** (katman ikonu) dosyayı, Yerleştir'deki yeri ve boyuyla, Çizim
    sayfasına parça olarak koyar. Birkaç dosyayı üst üste koymanın yolu bu: karta
    birden çok dosya bırakılırsa da hepsi Çizim sayfasına gider.

Dosyadan firmware'e yapılan çeviriler:

| Dosyada | Firmware'e giden |
|---|---|
| `N10 G1 X10.0000 Y5 F1200.5*47` | `G1 X10 Y5 F1200` (satır numarası, sağlama toplamı, F'nin küsuratı atılır) |
| `X20 Y30` (komutsuz satır) | Önceki hareket komutuyla: `G1 X20 Y30` |
| `G0 X1 Y2 M3` gibi tek satırda birden çok komut | Ayrı satırlar |
| `M84`, `M4` | `M18`, `M3` |
| `G21`, `G90`, `G17`, `G94`, `M2`, `M30`, `%`, yorumlar `;` ve `( )` | Atlanır |
| `G4` | Atlanır (uyarı): firmware'de yok |
| Yayın tam dairesi X 409,575 mm'yi aşıyorsa | G1 parçaları (uyarı). Firmware'in yay hesabı 16 bit olduğu için |
| Dosya kalem aşağıda biterse | Sona `M5` eklenir |

## Kullanım (aşama 3): 3B görünüm

![Dosyanın önizlemesi](docs/screenshots/stage3-preview-dark.png)

Dosya kartının altındaki **3B görünüm** kartı. Sağ üstteki küp ikonu, Görünüm
menüsü ya da `Ctrl+3` ile açılıp kapanır; seçim hatırlanır. Kapalıyken çizim
yapılmaz. Yatık pencerede terminalle yan yana, dar pencerede alt altadır.

- **CANLI:** gönderilen her hareket (dosya, elle hareket, terminal) süresi
  boyunca oynatılır, kalemin kağıtta bıraktığı iz görünür. Firmware konumu
  yalnızca hareket bitince bildirdiği için aradaki yer, firmware'in hız ve ivme
  hesabından **tahmindir**; her satırın `ok`'uyla kesin değere oturur.
- **Konum bilinmiyor:** G28 ya da G92'den önce makine soluk çizilir.
- **Önizleme:** dosya açıkken alttaki ▶ dosyayı makineye hiçbir şey göndermeden
  oynatır (1×, 5×, 20×). Kaydırıcıyla istenen ana gidilir. Makineye bir komut
  gidince görünüm canlıya döner.
- **Kağıttaki çizgiler:** soluk mavi = dosyanın planı, kesikli = kalem yukarıda
  gidiş, kırmızı = alan dışı satır, koyu mavi = çizilen iz,
  turuncu = o an çizilen satır.
- **Fare:** sürükle = döndür, sağ tuşla sürükle = kaydır, tekerlek =
  yakınlaştır, çift tık = başa dön. Başlıktaki düğmeler: kağıdı temizle, üstten
  bak, 3B açı, kapat.

Çalışma alanı gerçek ölçüdedir (420 × 360 mm), parça ölçüleri temsilîdir. Düzen,
örnek alınan makineden ([DIY Machines](https://www.youtube.com/watch?v=XYqx5wg4oLU)): X rayı kağıdın arkasında, motoru sağda; kalem, taşıyıcının içinden kayan
kolun ön ucunda. Makine kurulunca doğrulanacak.

## Kullanım (aşama 4): çizim

![Çizim sayfası](docs/screenshots/stage4-draw-dark.png)

Sağ üstteki **Çizim** düğmesi (ya da `Ctrl+2`); **Makine** (`Ctrl+1`) ile geri
dönülür. Tuval çalışma alanının kendisidir: ekrandaki 1 mm kağıttaki 1 mm'dir, sol
alt köşe makinenin (0, 0)'ı. Çizgiler alanın dışına taşmaz.

| Araç | Tuş | Nasıl |
|---|---|---|
| Seç | `V` | Tıkla seç, sürükle taşı, köşedeki turuncu kareden çekerek boyutlandır, `Delete` ile sil |
| Serbest çizim | `P` | Basılı tutup çiz |
| Çizgi | `L` | `Shift`: 45° adımlar |
| Dikdörtgen | `R` | `Shift`: kare |
| Daire | `C` | Merkezden dışarı çek |
| Yazı | `T` | Yazıyı ve yüksekliğini üstteki kutuya gir, yerine tıkla. Türkçe harfler var |

Sağdaki düğmeler: ızgaraya yapış (5 mm), alana sığdır ve ortala, geri al (`Ctrl+Z`),
yinele (`Ctrl+Y`), sil, hepsini sil. Tekerlek yakınlaştırır, sağ tuşla sürükleme
kaydırır, `Esc` çizilmekte olan şekli bırakır.

**Dosya ekle** (`Ctrl+Shift+O`, sayfaya sürükleyip bırakmak da olur): G-code ve SVG
dosyaları, birden çok da seçilebilir, her biri ayrı bir parça olarak kağıda konur.
Son eklenen seçili gelir: sürükleyip taşıyın, köşesinden boyutlandırın, `Delete` ile
silin, geri alın. Parçalar ve elle çizilenler üst üste durur, **Gönderime hazırla**
hepsini tek iş yapar. Resim seçilirse tarayıcıdaki dönüştürme sayfası açılır, çizim
bitince yine buraya gelir.

**Gönderime hazırla** G-code üretir ve Dosya kartına açar; kontrol, 3B önizleme ve
gönderim dosyayla aynı yoldan yapılır. Çizim sayfada kalır, düzenleyip yeniden
hazırlayabilirsiniz. **Kaydet…** `.gcode` dosyası yazar. Çizimin kendisi
(şekiller) uygulama kapanınca saklanmaz.

G-code üretilirken:

1. **Yumuşatma:** fare tam piksellerle ilerler (1 piksel ~0,8 mm); serbest
   çizimdeki bu basamaklar silinir.
2. **Seyreltme (Ramer–Douglas–Peucker):** çizgiyi **Sadeleştirme** kutusundaki
   değerden (0,2 mm) fazla saptırmayan noktalar atılır. Her nokta ayrı bir G1
   satırı, yani 9600 baud'da bekleme ve durup kalkma demek. Altta "683 → 241 nokta"
   biçiminde sonucu yazar. Varsayılan değer `machine.toml`, `[draw]` bölümünde.
3. **Sıralama:** her adımda en yakın yola geçilir, gerekirse ters yönden çizilir.
   Uç uca gelen çizgilerde kalem kaldırılmaz.
4. **Daire** firmware'in yay alanına sığıyorsa tek `G2` satırıdır, sığmıyorsa G1
   parçaları.

Yazı tipi tek çizgilidir (kalemin izlediği yol) ve bu proje için çizildi: hazır
tek çizgili fontlarda (Hershey) ğ, ş, ı, İ yok.

## Kullanım (aşama 5): SVG açma

![SVG açma penceresi](docs/screenshots/stage5-svg-dark.png)

Dosya kartındaki **Aç** (`Ctrl+O`) `.svg` dosyasını da açar; sürükleyip bırakmak da
olur. Önce yerleşim penceresi gelir, her değişiklik kağıt üzerinde hemen görünür:

- **Boyut:** çalışma alanına sığdır ya da dosyadaki gerçek boyutun katı (%100 =
  SVG'deki mm).
- **Yerleşim:** ortala ya da sol alta yasla, kenar boşluğu, 90° döndür.
- **Çizim:** sadeleştirme toleransı, hız, başta sıfırlama (G28).

**Dosya kartına aç** deyince çizim Dosya kartına gelir; kontrol, 3B önizleme ve
gönderim G-code dosyasıyla aynıdır.

Arka planda [vpype](https://github.com/abey79/vpype) çalışır: uçları 0,1 mm'den yakın
çizgileri birleştirir (`linemerge`), kalemin boşta gideceği yolu kısaltacak sıraya
koyar (`linesort`), fazla noktaları atar (`linesimplify`) ve G-code'u bizim
[gwrite profilimizle](xyplotter/gcode/gwrite_xyplotter.toml) yazar: G0 yalnızca kalem
yukarıyken, G1 kalem aşağıyken, M3/M5, mm, mutlak koordinat.

Bilinmesi gerekenler:
- Yalnızca **çizgiler** çizilir. Dolu şekillerin dış hattı çıkar, içi taranmaz.
- Yazılar (`<text>`) ve gömülü resimler çizilmez; pencere bunu uyarır. Inkscape'te
  yazıyı seçip **Yol → Nesneyi Yola Dönüştür** deyin.
- Renkler ve katmanlar ayrılmaz, hepsi tek kalemle çizilir.
- SVG yayları ve daireleri kısa G1 parçalarına döner (G2/G3 değil).

## Resimden çizim (aşama 6): DrawingBotV3 ile

Fotoğrafı çizgiye çevirme bu sürümde uygulamanın içinde yok. Bunun için ücretsiz
[DrawingBotV3](https://github.com/SonarSonic/DrawingBotV3) kullanılır: resmi
çizgilere çevirip SVG verir, SVG'yi de uygulama açar. Ayrı bir programdır; koduna
(GPLv3) dayanmıyoruz, yalnızca ürettiği dosyayı okuyoruz.

1. [Releases](https://github.com/SonarSonic/DrawingBotV3/releases) sayfasından
   adında **free** geçen sürümü indirip kurun.
2. **File → Import** ile resmi açın. Açık zemin üstünde belirgin, kontrastı yüksek
   resimler daha iyi sonuç verir.
3. **Drawing Area** panelinde genişlik ve yüksekliği mm olarak girin. Makinenin
   alanı X 200 × Y 200 mm; 10 mm kenar payıyla en çok **180 × 180**.
4. **Rescale to Pen Width**'i açıp kalem ucunuzun kalınlığını yazın (ince keçeli
   kalemde ~0,4 mm). Çizgi aralığı buna göre ayarlanır; yanlışsa çizgiler üst üste
   biner.
5. **Path Finding Controls**'ten bir çizim biçimi seçip **Start Plotting** deyin.
6. **File** menüsünden **per/drawing** ve **Export SVG** ile kaydedin.
7. Uygulamada **Aç** ile bu SVG'yi seçin. Boyutu 3. adımda verdiyseniz "Dosyadaki
   boyutun katı" %100, vermediyseniz "Çalışma alanına sığdır".
8. Penceredeki satır sayısına ve süreye bakın. Fotoğraflar on binlerce satır
   tutabilir. Çoksa DrawingBotV3'te çizgi sayısını azaltın ya da sadeleştirmeyi
   0,3–0,5 mm yapın.

Adımlar DrawingBotV3'ün kendi
[belgesinden](https://drawingbotv3.readthedocs.io/en/latest/quickstart.html) alındı;
programla birlikte baştan sona **denenmedi (doğrulanmadı)**.

## Telefondan gönderme (aşama 7)

Aynı Wi-Fi ağındaki bir telefon, uygulamanın açtığı web sayfasından fotoğraf ya da elle
çizim gönderebilir. Telefona uygulama kurmak gerekmez.

Örnek: [`examples/jupiter.jpg`](examples/jupiter.jpg) telefondan gönderildi; arka planı **Konuyu bul**
sildi, ayarı **Otomatik yap** seçti. Masaüstüne gelen çizim [`examples/11_jupiter.gcode`](examples/11_jupiter.gcode) olarak kaydedildi.

| 1. QR kodu okut | 2. Fotoğrafı düzenle | 3. Kağıtta kontrol et |
|:---:|:---:|:---:|
| <img src="docs/screenshots/phone-dialog.png" width="240" alt="Telefondan gönder penceresi: QR kod ve adres"> | <img src="docs/screenshots/phone-photo.png" width="240" alt="Telefon sayfası, Fotoğraf görünümü: Jüpiter fotoğrafı, Konuyu bul arka planı (yıldızlı uzay) sildi, kırmızı çizgiler kalemin geçeceği yerler"> | <img src="docs/screenshots/phone-paper.png" width="240" alt="Telefon sayfası, Kağıt görünümü: Jüpiter çiziminin kağıt üstündeki hali, süre ve çizgi uzunluğu"> |

1. **Dosya → Telefondan gönder** (Ctrl+M) ya da sağ üstteki telefon ikonu. Pencerede
   bir QR kod ve adres çıkar. Windows güvenlik duvarı sorarsa **özel ağa** izin verin.
2. Telefonun kamerasıyla QR kodu okutun. Sayfanın iki sekmesi var: **Fotoğraf** ve
   **Elle çiz**.
3. **Fotoğraf:** galeriden seçin ya da fotoğraf çekin. Resmin kenarları telefonda tek
   kalem çizgisine çevrilir.
   - **Otomatik yap** süre sınırına (5, 10, 20 dk ya da sınırsız) göre ayar seçer:
     ince bir ayar alır, sınıra en silik çizgileri atarak iner (yüz hatları bütün kalır).
     Çözünürlüğü kağıt boyuna göre seçer. Resmi kırpmaz, arka plana dokunmaz.
   - **Süre sınırı** aşılırsa önce gölge seyreltilir / kaldırılır, sonra en silik
     çizgiler atılır. Göz, ağız gibi kısa ama koyu çizgiler kalır.
   - **Logo ve çizimler** (ara tonu az resimler) ayrı işlenir: koyu şekiller vektöre
     çevrilir. Kağıtta 1,5 mm'den ince çizgi tek çizgi, kalın şekil (harf, kalın çizgi) dış hattıyla çizilir.
   - **Arka planı silme:** Fotoğraf görünümünde **Konuyu bul** konuyu bulup gerisini
     otomatik siler. Elle: **Çevresini çiz** ile tutmak
     istediğiniz yerin çevresini parmakla çizin; dışı silinir. **Sil** ve **Geri ekle**
     fırçayla düzeltir, **Hepsini geri** baştan alır. Kalan kısım kırpılıp işlendiği
     için aynı sürede daha fazla ayrıntı çıkar.
   - **Hazır ayar** (Sade, Dengeli, Ayrıntılı) ve sürgüler: hassasiyet, sadelik,
     çözünürlük, kırıntı temizleme (kağıtta mm), boyut. Her sürgü tek yönde etki eder,
     aynı değere dönünce çizim de birebir aynı olur. Sürgü çekilirken önizleme hemen
     yenilenir; yanlarındaki − / + düğmeleri basılı tutulunca art arda değiştirir.
   - **Kenardaki parçaları temizle** yalnız resmin kenarına değen küçük parçaları siler;
     alttan kesik bir insan gövdesi gibi büyük parçalar kalır.
   - **Gölge:** koyu yerler çizgilerle taranır. Daha canlı durur ama süreyi uzatır;
     süre sınırı aşılırsa önce seyreltilir, sonra kaldırılır.
   - Her değişiklik **geri al / yinele** ile geri alınabilir.
   - **Kağıt** görünümü çizimin kağıt üstündeki halini, tahmini süreyi ve çizgi
     uzunluğunu gösterir; **Fotoğraf** görünümü çizgileri fotoğrafın üstünde kırmızıyla
     gösterir.
4. **Elle çiz:** parmakla kağıda çizin. Kağıt, çalışma alanıyla aynı orandadır.
5. **Masaüstüne gönder.** Çizim uygulamanın **Çizim** sayfasına tek parça olarak eklenir.
   Orada taşınıp büyütülebilir. **Gönderime hazırla** ile her zamanki gibi makineye gider.

Sayfa telefonun açık / koyu temasına uyar; sağ üstteki düğmeyle elle de seçilebilir.

### Bilgisayardan resim

Telefon gerekmez: **Aç** (Ctrl+O) resim dosyalarını da kabul eder (PNG, JPG, BMP, WEBP,
GIF); resmi Dosya kartına sürükleyip bırakmak da olur. Uygulama aynı sayfayı bu
bilgisayarın tarayıcısında, resim yüklenmiş olarak açar (`127.0.0.1`). Ayarlar,
Otomatik yap ve arka plan silme telefondakiyle aynıdır. **Masaüstüne gönder** deyince
çizim yine **Çizim** sayfasına gelir. Sayfa açıkken başka bir resim, tarayıcıdaki sayfaya
sürüklenip bırakılarak da yüklenebilir.

Güvenlik:
- Adres rastgele bir anahtar taşır. Anahtarsız istek reddedilir.
- **Yeni adres** eski QR'ı geçersiz kılar.
- Telefon makineyi doğrudan çalıştıramaz: başlatma her zaman masaüstünden yapılır.
- Sunucu yalnızca Telefondan gönder penceresi ya da bir resim ilk açıldığında başlar
  ve uygulama kapanınca durur.

Görüntü işleme telefonun tarayıcısında, sayfayı kilitlememek için ayrı bir iş
parçacığında (Web Worker) yapılır; bilgisayara sadece mm cinsinden yollar gelir. Bu
yüzden masaüstüne OpenCV gibi büyük bir kütüphane eklenmedi. Kenarlar XDoG (genişletilmiş
Gauss farkı) ile bulunur, tek piksel kalınlığa inceltilip (*thinning*) çizgiye çevrilir
ve RDP ile sadeleştirilir; böylece her kenar çift değil tek kalem çizgisi olur. Sürenin büyük
kısmı kalemin inip kalkmasıdır (her seferinde 2 × 0,25 s). Bu yüzden tarama çizgileri
satırdan satıra, koyu bölgenin içinde kalarak kalem kaldırılmadan zikzakla bağlanır.
Telefonun tahmini, firmware'in ivmeli hareketini ve masaüstündeki yol sırasını taklit
eder. Denemelerde kesin hesaptan en çok %2 saptı.

### Uygulamanın uyguladığı protokol kuralları

Ayrıntılar [docs/protocol.md](../../docs/protocol.md) dosyasında.

- Aynı anda yalnızca **tek satır** gönderilir; `ok`/`ERR` gelmeden yenisi
  gitmez. Firmware'in alım tamponu yalnızca 31 bayt.
- Bir `ok`, ancak gönderilen satırın echo'su görüldükten sonra o satıra ait
  sayılır. Karttaki butonların ürettiği satırlar böylece karışmaz.
- Satırlar `\r` ile biter ve en fazla 30 karakterdir. Sayılar en fazla 2
  ondalıkla, üssüz yazılır.
- **Zaman aşımı satır başına hesaplanır:** tahmini süre × 1,5 + 2 s + seri hat
  süresi. M114 için ~2 s, uzun bir çizgi için birkaç saniye, G28 için ~150 s.
  Katsayılar `machine.toml` dosyasının `[stream]` bölümünde.

## Mimari

```mermaid
flowchart TB
    UI["ui (PySide6)<br/>ana pencere, konum, jog, dosya kartı, 3B görünüm, çizim, terminal, tema, ikonlar"]
    C["controller (Qt köprüsü)<br/>thread → ana thread, makine durumu, jog hedefi, zaman aşımı"]
    S["streamer<br/>tek satırlık kuyruk, durum makinesi"]
    P["protocol<br/>satır biçimi, echo ayıklama, ok/ERR, hata kodları"]
    T["transport<br/>SerialTransport (pyserial, okuma/yazma thread'leri) · MockTransport"]
    G["gcode (saf fonksiyonlar)<br/>ayrıştırma, makine durumu, süre tahmini, dosya kontrolü"]
    M["mock_device<br/>firmware B12 taklidi"]
    HW[("PIC16F887<br/>firmware B12")]

    UI --> C --> S --> P
    C --> T
    S -. "write(bytes)" .-> T
    T -- "seri port" --> HW
    T -- "sanal" --> M
    C --> G
    M --> G
```

| Modül | Görevi | Qt'ye bağlı mı |
|---|---|---|
| [xyplotter/protocol.py](xyplotter/protocol.py) | Firmware'e özgü her şey: satır biçimi, echo, cevaplar, hata kodları. Protokol değişirse yalnızca bu dosya değişir. | Hayır |
| [xyplotter/transport/](xyplotter/transport/) | Bayt taşıyan bağlantılar. Okuma ayrı thread'de yapılır. Bluetooth (HC-05) da bir COM portu olduğu için `SerialTransport` ile çalışır. HM-10 (BLE) için aynı arayüzle yeni bir sınıf yazılabilir. | Hayır |
| [xyplotter/streamer.py](xyplotter/streamer.py) | Gönderim kuyruğu ve durum makinesi: bağlı değil / hazır / çalışıyor / duraklatıldı / hata. | Hayır |
| [xyplotter/gcode/](xyplotter/gcode/) | Ayrıştırma, makine durumu, firmware'in hız profiliyle süre tahmini. [program.py](xyplotter/gcode/program.py): dosyayı firmware biçimine çevirme, kontrol, devam satırları. [motion.py](xyplotter/gcode/motion.py): bir komut çalışırken kalem t. saniyede nerede. [drawing.py](xyplotter/gcode/drawing.py): şekiller ve G-code üretimi, [simplify.py](xyplotter/gcode/simplify.py): yumuşatma ve RDP, [strokefont.py](xyplotter/gcode/strokefont.py): tek çizgili yazı tipi. [svg_import.py](xyplotter/gcode/svg_import.py): SVG'den G-code (vpype). | Hayır |
| [xyplotter/live.py](xyplotter/live.py) | Canlı takip: gönderilen satırın neresinde olunduğunu tahmin eder, yavaş bağlantıda (Proteus) kendini ölçülen hıza ayarlar. | Hayır |
| [xyplotter/mock_device.py](xyplotter/mock_device.py) | Firmware B12 taklidi: echo, ok/ERR, sınırlar, 31 baytlık tampon, butonlar, demo. Süreler firmware'in tik döngüsüyle hesaplanır. | Hayır |
| [xyplotter/controller.py](xyplotter/controller.py) | Arayüz ile alt katmanlar arasındaki köprü. | Evet |
| [xyplotter/ui/](xyplotter/ui/) | PySide6 pencereleri. Görünüm (renkler, köşeler, kaydırma çubukları) tek yerde: [theme.py](xyplotter/ui/theme.py). İkonlar: [icons.py](xyplotter/ui/icons.py) + `icons/` klasörü. 3B görünüm: [live_view.py](xyplotter/ui/live_view.py) + [scene3d.py](xyplotter/ui/scene3d.py); OpenGL yok, QPainter ile çizilir (ek bağımlılık ve ekran kartı sorunu olmasın diye). Çizim sayfası: [draw_panel.py](xyplotter/ui/draw_panel.py). SVG penceresi: [svg_dialog.py](xyplotter/ui/svg_dialog.py). | Evet |
| [xyplotter/remote/](xyplotter/remote/) | Telefondan gönderme: Python'un kendi `http.server`'ıyla ayrı thread'de küçük web sunucusu, anahtar kontrolü, gelen yolların doğrulanması. Telefon sayfası tek dosya: [static/index.html](xyplotter/remote/static/index.html) (görüntü işleme JS ile). QR penceresi: [ui/remote_dialog.py](xyplotter/ui/remote_dialog.py). | Sinyaller için |
| [xyplotter/config.py](xyplotter/config.py) | Makine ayarları (TOML). | Hayır |

Thread düzeni: seri port okuma ve yazma thread'lerinde çalışır. Gelen baytlar
bir Qt sinyaliyle ana thread'e taşınır. Satıra bölme, echo ayıklama ve kuyruk
yalnızca ana thread'de çalıştığı için kilit gerekmez. 9600 baud saniyede ~1 KB
demek; bu yük arayüzü yavaşlatmaz.

## Testler

```powershell
.venv\Scripts\python -m pytest
```

| Dosya | Ne sınanıyor |
|---|---|
| `tests/test_protocol.py` | Sayı yazımı, satır kontrolü, baytları satıra bölme, cevap ayrıştırma, echo/yabancı satır ayrımı |
| `tests/test_gcode.py` | Ayrıştırıcı, makine durumu, süre tahmini. Süre tahmini iki bağımsız kaynağa karşı sınanır: `simulation/plotter_sim.py` sonuçları ve firmware'in tik tik modeli. |
| `tests/test_mock_device.py` | Sahte cihazın firmware gibi davranması: hata kodları, uzun satır, sayı kesme, G28, yay sınırı, butonlar, demo |
| `tests/test_streamer.py` | Tek satır kuralı, butondan araya giren satırlar, iş akışı, ERR'de durma, zaman aşımı, duraklat/devam, durdur + M5 |
| `tests/test_program.py` | Dosya çevirisi ve kontrolü: komutsuz satırlar, N/sağlama toplamı, alan dışı (tek hata, sonraki satırlara taşmaz), yay bölme, I/J yuvarlama, desteklenmeyenler, devam satırları; örnek dosyalar açıklamalarına uyuyor ve temizler sanal cihazda ERR'siz çalışıyor |
| `tests/test_job.py` | Dosya gönderimi uçtan uca: sonuna kadar gönderme, konum bilinmezken reddetme, ERR'de durma + kalem kaldırma + doğru satır numarası, gönderim sırasında elle komut engeli, duraklat → jog → devam (konum ve kalem geri gelir), durdur, dosya kartı |
| `tests/test_live.py` | Hareket modeli (hız profili, yay, G28 sırası), canlı takip, kamera izdüşümü, 3B kart: yalnızca çizilen iz, makineye dokunmayan önizleme, kapalıyken iş yapmama, cevap kaybolunca durma; G28'siz süre tahmini |
| `tests/test_drawing.py` | RDP (sapma toleransı aşmaz), yumuşatma, yazı tipi, şekiller, sıralama; üretilen her satır sanal cihazda ERR'siz çalışır ve çizilen yol şekle uyar |
| `tests/test_draw_panel.py` | Çizim sayfası gerçek fare/klavye olaylarıyla: araçlar, ızgara, taşıma, boyutlandırma, geri al; çizimin Dosya kartına geçip gönderilmesi |
| `tests/test_position.py` | Konumu tanımla penceresi; konum bilinmezken Gönder'in sorması ve sonra kendiliğinden başlaması |
| `tests/test_svg.py` | SVG: gerçek boyut, yön, döndürme, birleştirme, küçük ikonun yuvarlak kalması, bozuk dosyalar; çıktı sanal cihazda ERR'siz çalışır; pencere |
| `tests/test_controller.py` | Bağlanınca konum okuma, jog ve alan kırpma, hata metinleri, buton takibi, terminal görünümleri (Sade satır birleştirme, görünüm değiştirme), tema, ana pencere duman testi (ekransız) |
| `tests/test_layers.py` | Birkaç dosyanın Çizim sayfasında ayrı parça olması (seçme, silme, geri alma, tek G-code), dosyanın yeri ve boyuyla Çizim'e geçmesi, Dosya kartında Kapat |

## Paketleme: tek dosyalık exe

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build.ps1
```

`dist\XYPlotter.exe` oluşur (~83 MB). Python kurulu olmayan bir Windows'ta da çalışmak
üzere her şeyi içerir; başka bilgisayarda **denenmedi**. Betik sırayla:

1. `tools/make_icon.py` ile exe ikonunu üretir,
2. önceki exe'yi `dist\previous\XYPlotter_<tarih>.exe` olarak saklar (yalnız bir
   kopya; uygulama açıkken de çalışır, Windows açık exe'nin adını değiştirmeye izin verir),
3. [packaging/xyplotter.spec](packaging/xyplotter.spec) tarifiyle PyInstaller'ı
   çalıştırır,
4. exe'yi `--selftest` ile dener: ikonlar, Türkçe düğmeler, örnek dosyanın sanal
   cihaza gönderilmesi, SVG çevirme. Biri kalırsa betik hata verir.

Exe açılırken içindekileri geçici bir klasöre çıkarır, bu yüzden ilk pencere
birkaç saniye sonra gelir. İmzasız olduğu için Windows SmartScreen "bilinmeyen
yayımcı" uyarısı gösterebilir (Ek bilgi → Yine de çalıştır).

## Gerçek donanım olmadan

### 1. Sanal cihaz (en hızlı yol)

Port listesindeki **Sanal cihaz** seçeneği, firmware B12'nin davranışını Python'da
taklit eder ([xyplotter/mock_device.py](xyplotter/mock_device.py)). Hareketler
gerçek süreleri kadar sürer. Testler de bu cihazla çalışır.

Sanal cihaz firmware'in **mantığını** taklit eder: hangi satıra hangi cevabın
geldiğini ve ne kadar süreceğini. PIC'in kendisini taklit etmez. Derlenmiş
hex'teki bir derleyici hatası, kesme zamanlaması, adım kaçırma ya da servo
davranışı sanal cihazda görünmez. Bunlar için Proteus ve gerçek donanım
gerekir.

### 2. Proteus + sanal COM port çifti (gerçek hex ile)

Proteus derlenmiş `main.cof`/`main.hex` dosyasını simüle edilmiş PIC'te
çalıştırır. Uygulama ona sanal bir COM port çifti üzerinden bağlanır:

```
[Uygulama] ⇄ COM11 ═══ com0com ═══ COM10 ⇄ [Proteus COMPIM] ⇄ [PIC RC6/RC7]
```

> Proteus projesi: [`electronics/pic_simulation/`](../../electronics/pic_simulation).
> İçinde henüz COMPIM yok, 3. adımda eklenir. Adımlar Proteus ve com0com'un genel
> kullanımına göre yazıldı, bu projeyle denenmedi (**doğrulanmadı**).

1. **com0com'u kurun.** Windows 10/11'de imzalı sürümü seçin (2.2.2.0
   "signed"). İmzasız sürümler Güvenli Önyükleme açıkken yüklenmeyebilir.
2. **Port çifti oluşturun.** Proteus COMPIM yalnızca `COMx` adlı portları
   görür. Yönetici olarak açılan com0com komut satırında (`setupc.exe`):
   ```
   install PortName=COM10 PortName=COM11
   ```
   Kullanılmayan iki numara seçin. Aygıt Yöneticisi'nde "com0com - serial port
   emulator" altında görünmeleri gerekir.
3. **Proteus'ta:**
   - Şemaya **COMPIM** ekleyin.
   - Bağlantılar: COMPIM'in **TXD** ucu → PIC **RC7/RX**; PIC **RC6/TX** →
     COMPIM'in **RXD** ucu. Simülasyonda MAX232 ya da USB-TTL gerekmez, COMPIM
     lojik seviyede çalışır.
   - COMPIM özellikleri: Physical Port = `COM10`, Physical Baud Rate = `9600`,
     Data Bits = 8, Parity = NONE, Stop Bits = 1, Virtual Baud Rate = `9600`.
   - PIC16F887 özellikleri: Program File =
     `firmware/firmware_ccs/ccs/main.cof` (ya da `main.hex`), Processor Clock
     Frequency = `20MHz`.
4. Simülasyonu başlatın. Uygulamada port olarak **COM11**'i seçip **Bağlan**'a
   basın.
   - Açılış mesajı (`XY Plotter B12 hazir`) simülasyonun başında gelir.
     Uygulama sonradan bağlandıysa görünmez; uygulama bağlanınca M114 gönderir.
5. Proteus ağır bir devrede gerçek zamandan yavaş çalışabilir. Firmware süreyi
   kendi saatiyle ölçer, uygulama ise duvar saatiyle bekler. Zaman aşımı
   uyarıları alırsanız `machine.toml` dosyasında `[stream] timeout_factor`
   değerini büyütün (örneğin 5).

### 3. PIC yoksa Arduino Uno

`firmware/arduino_plotter` PIC firmware'inin Uno'ya taşınmış hali. Protokol
aynı, uygulama farkı anlamaz: Uno'nun portunu seçip 9600 ile bağlanın. Hangi
firmware'in ne zaman kullanıldığı: [firmware/README.md](../../firmware/README.md).

Kartla neyin hangi sırayla deneneceği: [test listesi](docs/test-plan.md).

## Kullanılan kütüphaneler ve lisansları

Bu projenin kendi kodu [MIT lisansıyla](../../LICENSE) yayımlanıyor. Kullandığı
kütüphanelerin lisansları ayrı:

| Kütüphane | Ne için | Lisans |
|---|---|---|
| [PySide6-Essentials](https://pypi.org/project/PySide6-Essentials/) (Qt for Python) | Arayüz. Tam PySide6 yerine yalnızca temel modüller (QtCore, QtGui, QtWidgets); indirme ve exe daha küçük | LGPLv3 / GPLv2 / GPLv3 (biz LGPLv3 koşullarıyla kullanıyoruz) |
| [pyserial](https://github.com/pyserial/pyserial) | Seri port | BSD |
| [Lucide](https://lucide.dev) ikonları (lucide-static 1.90.0) | Buton ikonları. Yalnızca kullanılan SVG dosyaları [xyplotter/ui/icons/](xyplotter/ui/icons/) klasörüne kopyalandı; bağımlılık değil. | ISC (bazı ikonlar Feather'dan, MIT). Metin: [LICENSE-lucide.txt](xyplotter/ui/icons/LICENSE-lucide.txt) |
| [vpype](https://github.com/abey79/vpype) 1.15 | SVG okuma, yol birleştirme, sıralama, sadeleştirme | MIT |
| [vpype-gcode](https://github.com/plottertools/vpype-gcode) | Kendi profilimizle G-code yazma (`gwrite`) | MIT |
| vpype ile gelenler: numpy, scipy, shapely, click, svgelements, svgwrite, asteval, cachetools, multiprocess, dill, tomli | vpype'ın bağımlılıkları | BSD / MIT |
| vpype ile gelenler: pnoise | vpype'ın bağımlılığı | LGPLv2.1 |
| vpype ile gelenler: pyphen | vpype'ın bağımlılığı | GPLv2+ / LGPLv2+ / MPL 1.1 (biz LGPL ya da MPL koşullarıyla) |
| [segno](https://github.com/heuer/segno) | Telefondan gönderme penceresindeki QR kod | BSD |
| [pytest](https://pytest.org) | Testler (yalnızca geliştirme) | MIT |
| [PyInstaller](https://pyinstaller.org) | Exe üretimi (yalnızca geliştirme) | GPL, bootloader istisnasıyla: üretilen exe'nin lisansını etkilemez |

Lisanslar paketlerin kendi bilgilerinden okundu. Bu projeye GPL lisanslı koddan
parça alınmadı. LGPL'li parçalar (Qt, pnoise) değiştirilmeden kullanılıyor; exe'yi
dağıtırken kaynak kodu ve `packaging/` tarifini de paylaşın ki kullanıcı bu parçaları
değiştirip exe'yi yeniden üretebilsin.

Fikir ve yapı için incelenen projeler (kod alınmadı; iki projenin de lisans
dosyası yok):
- [somebox/plotter](https://github.com/somebox/plotter): Marlin'e seri konsol, sınır kontrolü
- [DoESLiverpool/mcgraw](https://github.com/DoESLiverpool/mcgraw): vpype ile SVG → G-code, seri gönderici
