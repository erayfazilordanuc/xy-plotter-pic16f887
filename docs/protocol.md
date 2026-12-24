# XY Plotter seri protokolü

Bu doküman PIC16F887 firmware'inin (CCS C, sürüm **B12**) seri port üzerinden
konuştuğu dili tanımlar. PC uygulaması (`software/desktop/`) ve ileride mobil
uygulama bu dokümana göre yazılır.

> **Kaynak:** Bu dokümandaki her bilgi `firmware/firmware_ccs/` altındaki kaynak
> koddan okunarak çıkarıldı. Her başlıkta ilgili dosya belirtildi.
> **Doğrulama durumu:** Davranışlar kaynak koddan çıkarıldı. B12, CCS 5.112 ile
> hatasız derlendi (ROM 8065/8192 kelime, yığın 6/8). Temel komutlar Proteus'ta
> denendi ([sonuç](../electronics/README.md#proteus)). Makine bu sürümle lehimli kartta
> çalışıyor: uygulamadan gönderilen G-code ve SVG çizimleri kağıda çiziliyor.
> Süre değerleri hesapla bulundu, gerçek donanımda ölçülmedi.

### Sürüm geçmişi

| Sürüm | Protokolü etkileyen değişiklik |
|---|---|
| B11 | Bu dokümanın ilk hâli. |
| B12 | Çalışma alanı X 0–420 mm, Y 0–360 mm oldu; negatif hedefler ERR 4 veriyor (B11: iki eksende ±375 mm). G28 arama mesafesi 300 mm'den 450 mm'ye çıktı. 31 karakterden uzun satır artık kesilip çalıştırılmıyor, yeni hata kodu **ERR 6** dönüyor. M280'den sonra M3/M5 servoyu her zaman hareket ettiriyor. Açılış mesajı `XY Plotter B12 hazir` oldu. |

---

## 1. Fiziksel katman

| Ayar | Değer | Kaynak |
|---|---|---|
| Hız | 9600 baud | `config.h`: `#use rs232(baud=9600, ...)` |
| Çerçeve | 8 veri biti, eşlik yok, 1 durma biti (8N1) | `config.h` |
| Akış kontrolü | Yok (RTS/CTS ve XON/XOFF kullanılmıyor) | `config.h` |
| Pinler | TX = RC6, RX = RC7 | `config.h` |
| Karakter kümesi | Yalnızca ASCII (0x20–0x7E) | `gcode.c: gcode_input` |

Bağlantı şimdilik USB-TTL dönüştürücüyle yapılıyor. HC-05 gibi klasik Bluetooth
SPP modülleri bilgisayarda yine bir COM portu olarak görünür. Bu modüllerle aynı
protokol değiştirilmeden kullanılabilir.

## 2. Satır biçimi

Komutlar satır satır gönderilir. Firmware gelen her karakteri tek tek işler
(`gcode.c: gcode_input`).

| Kural | Ayrıntı |
|---|---|
| Satır sonu | `\r` (0x0D) ya da `\n` (0x0A). İkisi de satırı bitirir. |
| **Önerilen satır sonu** | **Yalnızca `\r`.** Firmware yalnızca `\r` gelince echo'ya `\r\n` ekler. Satır `\n` ile biterse yeni satır basılmaz ve cevap echo'nun hemen arkasına yapışır (`M3ok`). `\r\n` göndermek de çalışır, çünkü fazladan gelen `\n` boş satır sayılır ve yok sayılır. |
| Boş satır | Cevap **gelmez**. `\r` ile biterse yalnızca `\r\n` basılır, `ok` gelmez. Gönderici boş satır göndermemelidir, yoksa `ok` beklerken takılır. |
| En uzun satır | `LINE_MAX = 32` → satır sonu hariç en fazla **31 karakter**. Fazla karakterler yansıtılmaz. Satır **çalıştırılmaz**, `ERR 6` döner (B12). B11'de satır kesilmiş hâliyle çalışıyordu. |
| Kabul edilen karakterler | 0x20–0x7E. Diğer kontrol karakterleri (TAB dahil) ve ASCII dışı baytlar yok sayılır. |
| Geri silme | 0x08 ya da 0x7F son karakteri siler, firmware `\b \b` yansıtır. |
| Büyük/küçük harf | Önemsiz (`g1 x10` = `G1 X10`). |
| Boşluk | Satır başında, komut kodundan sonra ve parametreler arasında isteğe bağlıdır. `G1X10Y5` de geçerlidir ve daha kısadır. Harf ile sayı arasında boşluk **olamaz** (`X 10` → ERR 2). |
| Yorum | **Desteklenmez.** `;` ve `(` hata verir. Yorumları gönderici ayıklamalıdır. |
| Satır numarası ve checksum | **Desteklenmez.** `N10 G1 ...` → ERR 1, `... *57` → ERR 3. |
| Bir satırda bir komut | Her satır tek bir `G` ya da `M` koduyla başlar. |

### Sayı biçimi (`gcode.c: parse_num`)

- İsteğe bağlı işaret (`+` / `-`), tam kısım, isteğe bağlı `.` ve ondalık kısım:
  `10`, `-3`, `12.5`, `.5`, `-0.25`.
- Ondalık kısımdan **yalnızca ilk 2 hane** okunur, gerisi **yuvarlanmadan atılır**:
  `1.999` → `1.99`. Gönderici sayıları kendisi 2 haneye yuvarlamalıdır.
- Üslü gösterim yoktur: `1e-3` → `1` okunur, sonra `e` bilinmeyen parametre sayılır → ERR 3.
- Hiç rakam yoksa (`X`, `X.`, `X-`) → ERR 2.
- Komut numarası da aynı fonksiyonla okunur ve tam kısmı alınır: `G01` = `G1`,
  `G1.5` → `G1`.
- Firmware sayıyı içeride "mm × 100" tam sayısına çevirir, sonra adıma çevirir.
  Çevirme sıfıra doğru keser: 0,01 mm × 0,8 = 0,008 adım → 0 adım. Gerçek
  çözünürlük 1 adım = **0,0125 mm**.

## 3. Echo (yansıtma)

Firmware her yazılabilir karakteri alır almaz geri gönderir (`putc(c)`).
`\r` gelince `\r\n` basar. Yani bir satırın cevabı **her zaman echo ile başlar**:

```
PC  → G1 X10 Y5 F600\r
PIC ← G1 X10 Y5 F600\r\n   (echo + yeni satır)
PIC ← T=1121 ms\r\n        (hareket bilgisi, yalnız G0/G1/G2/G3)
PIC ← ok\r\n               (sonuç)
```

Göndericinin uyması gereken kurallar:

1. Echo satırı cevap değildir. Gönderici echo'yu gönderdiği satırla karşılaştırır.
   Fark varsa (hat hatası, tampon taşması) bunu hata olarak göstermelidir.
2. Bir `ok`/`ERR` satırı, **ancak gönderilen satırın echo'su görüldükten sonra**
   o satırın cevabı sayılır. Bu kural, aşağıda anlatılan istenmeden gelen
   satırlarla (buton, demo) karışmayı önler.
3. Echo, komut çalışmaya başlamadan önce gelir. Hareket bitince sonuç gelir.
   Uzun bir harekette echo ile `ok` arasında saniyeler geçebilir.

## 4. Cevap biçimi

Her satırın sonunda **tek bir** sonuç satırı gelir:

| Satır | Anlamı |
|---|---|
| `ok` | Komut başarıyla çalıştı ve **bitti** (hareket tamamlandı, servo bekledi). |
| `ERR n` | Komut çalışmadı ya da yarıda kaldı. `n` hata kodudur (bölüm 5). **Açıklama metni yoktur.** Kaynaktaki yorum: "aciklama metni ROM'da yer tuttugu icin sadece numara yaziliyor". Metni gönderici koddan çevirir. |

Sonuç satırından önce bazı komutlar bilgi satırı basar:

| Komut | Bilgi satırı | Örnek |
|---|---|---|
| G0, G1, G2, G3 (başarılıysa) | `T=<ms> ms`: hareketin süresi, ms, 16 bit | `T=1121 ms` |
| M114 | `X:<mm> Y:<mm>`: konum, 2 ondalık | `X:10.00 Y:5.00` |
| M119 | `X_MIN:<0/1> Y_MIN:<0/1> BTN1:<0/1> BTN2:<0/1>`: 1 = basılı | `X_MIN:0 Y_MIN:1 BTN1:0 BTN2:0` |
| M800 | `DEMO` | `DEMO` |

`T=` değeri hareketin ISR'de saydığı ms'dir. Servo bekleme süresi ve seri hat
süresi buna dahil değildir. 16 bit olduğu için 65,5 s'den uzun düz hareketlerde
taşar. Yaylarda 65535'te sınırlanır.

### İstenmeden gelen satırlar

Gönderici hiçbir şey göndermese de firmware şu satırları basabilir:

| Ne zaman | Satırlar | Kaynak |
|---|---|---|
| Açılışta / reset sonrası | `XY Plotter B12 hazir` | `main.c` |
| BTN1 kısa basış | `G28`, sonra `ok` ya da `ERR 5` | `gcode_load_preset` |
| BTN2 kısa basış | `M3` ya da `M5`, sonra `ok` | `gcode_load_preset` |
| BTN1 1 s basılı | `M800`, `DEMO`, `ok`, ardından demo satırları | `gcode_load_preset` |
| Demo çalışırken | her demo satırı (`G0 X5 Y5`), `T=...`, `ok`; sonunda `DEMO son`, hatada `DEMO hata` | `program.c` |

Buton olayları yalnızca alım tamponu boşken ve yarım bir satır yokken işlenir.
Bu satırlar echo'ya benzer görünür. Gönderici bölüm 3'teki 2. kurala uyarsa
bunlar gönderilen satırın cevabıyla karışmaz. Yine de gönderim sırasında
butonlara basılmamalı ve M800 çalıştırılmamalıdır, çünkü kalemin konumu
gönderenin bildiğinden farklı olur.

## 5. Hata kodları (`gcode.c`)

| Kod | Sabit | Ne zaman |
|---|---|---|
| `ERR 1` | `E_KOMUT` | Satır `G`/`M` ile başlamıyor, kod 0–999 dışında ya da bilinmeyen bir kod (ör. `G4`, `G21`, `G90`, `M30`, `N10`). Yalnızca boşluktan oluşan satır da ERR 1 verir. |
| `ERR 2` | `E_SAYI` | Bir harften sonra sayı okunamadı (`G1 X`, `G`, `X 10`) ya da sayı çok büyük. |
| `ERR 3` | `E_PARAM` | Bilinmeyen parametre harfi (`Z`, `R`, `P`, `E`, `*`...), M280'de S yok ya da 0–180 dışında, G2/G3'te I ve J ikisi de 0 ya da 250 mm'den büyük, yay bitişi merkezden çok uzak. |
| `ERR 4` | `E_SINIR` | Hedef çalışma alanı dışında: X 0–420 mm, Y 0–360 mm (negatif değerler dahil). G2/G3'te tam daire X 0–409,57, Y 0–360 mm içine sığmıyor (bölüm 6). |
| `ERR 5` | `E_HOME` | G28: limit anahtarı 450 mm içinde bulunamadı ya da anahtar bırakılmıyor. |
| `ERR 6` | `E_UZUN` | Satır 31 karakteri aştı (B12). Satır çalıştırılmadı. Terminalde fazla yazıp geri silseniz de satır ERR 6 alır; satırı baştan yazın. |

Hata gelince durum LED'i (RD7) sürekli yanar. İlk doğru komutla normale döner.

Hata kodu satır **ayrıştırılırken** de verilebilir. Bu durumda hiçbir şey
çalışmaz. Bir istisna var: F parametresi ayrıştırılırken hemen kaydedilir. Satır
sonradan hata verse bile yeni hız geçerli kalır.

## 6. Komutlar

Parametre harfleri: `X Y I J F S`. Ayrıştırıcı her komutta bu altı harfin hepsini
kabul eder. Komutun kullanmadığı bir parametre yok sayılır, ama sınır
kontrolünden yine geçer: `M3 X999` → ERR 4.

| Komut | Parametre | Ne yapar | Cevap |
|---|---|---|---|
| `G0` | `[X] [Y]` | En yüksek hızla (F_MAX = 3000 mm/dk) düz çizgiyle git. Verilmeyen eksen yerinde kalır. Kalemin durumunu **değiştirmez**. | `T=..`, `ok` |
| `G1` | `[X] [Y] [F]` | F hızıyla düz çizgiyle git. F kalıcıdır, sonraki G1/G2/G3'te de geçerlidir. | `T=..`, `ok` |
| `G2` | `I J [X] [Y] [F]` | Saat yönünde yay. I, J: merkezin **başlangıca göre** konumu (mm). X ve Y verilmezse tam daire çizer. | `T=..`, `ok` |
| `G3` | `I J [X] [Y] [F]` | Saat yönünün tersine yay. | `T=..`, `ok` |
| `G28` | – | Önce kalemi kaldırır (M5). Sonra önce X'i, sonra Y'yi limit anahtarına götürür. Anahtardan 1 mm uzaktaki nokta (0, 0) olur. | `ok` ya da `ERR 5` |
| `G92` | `[X] [Y]` | Bulunulan noktaya verilen koordinatı ata. Parametre yoksa (0, 0) atanır. Yalnızca X verilirse Y değişmez. | `ok` |
| `M3` | – | Kalemi indir (PIC servo 1000 µs), 250 ms bekle. | `ok` |
| `M5` | – | Kalemi kaldır (PIC servo 1500 µs), 250 ms bekle. | `ok` |
| `M280` | `S<0–180>` | Servoyu açıya götür (1000 + açı × 50/9 µs), 250 ms bekle. | `ok` ya da `ERR 3` |
| `M17` | – | Motor sürücülerini aç (A4988 EN = 0). | `ok` |
| `M18` | – | Motor sürücülerini kapat. Not: herhangi bir hareket sürücüleri **kendiliğinden yeniden açar**. | `ok` |
| `M114` | – | Konumu yaz. | `X:.. Y:..`, `ok` |
| `M119` | – | Limit anahtarlarını ve butonları yaz. | `X_MIN:.. ...`, `ok` |
| `M800` | – | ROM'daki demo çizimini başlat (projeye özel, standart değil). | `DEMO`, `ok`, ... |

Desteklenmeyen ve yaygın G-code üreticilerinin kullandığı komutlar: `G4`
(bekleme), `G20`/`G21` (birim), `G90`/`G91` (mutlak/göreli), `M2`/`M30`
(program sonu), `M84`, `M105`, `M110`. Hepsi **ERR 1** verir. Firmware her zaman
**mm** ve **mutlak koordinat** kullanır.

### Komut ayrıntıları

**G0 / G1 (`motion.c: move_to`)**
- Hız eksenler boyunca dağıtılır: kalem çizgi boyunca F hızıyla gider.
- F, [10, 3000] mm/dk aralığına **hata vermeden** sıkıştırılır (`F5` → 10, `F9000` → 3000).
- Açılıştaki F = 1500 mm/dk.
- Her G0/G1 hareketi **durarak başlar ve durarak biter** (rampa yukarı + rampa aşağı).
  Satırlar arasında hız korunmaz (ileriye bakma yok).
- Hedef zaten bulunulan noktaysa hareket olmaz, `T=0 ms` basılır.

**G2 / G3 (`motion.c: arc_to`)**
- Derlemede `ARC_ENABLE` tanımlı (`config.h`) ve son derleme çıktısında
  (`ccs/main.STA`) `arc_to` fonksiyonu var. Yani G2/G3 **destekleniyor**.
- `R` biçimi (yarıçapla yay) **desteklenmez** → ERR 3.
- Yay yaklaşık 1–1,5 mm'lik düz parçalara bölünür. Tam dairede parça sayısı
  12 ile 384 arasındadır (ROM'daki tablo). Parçalar arasında durulmaz: yalnızca
  ilk parça hızlanır, son parça yavaşlar. Bu yüzden yay, aynı yayı göndericinin
  G1 parçalarına bölmesinden belirgin biçimde **daha akıcı ve hızlıdır**.
- Sınır kontrolü korumacıdır: yayın yalnızca bir kısmı çizilecek olsa bile **tam
  daire** alanın içinde kalmalıdır.
  - X'te sınır: 0–409,575 mm (32766 adım). Yay hesabı koordinatları 16 bitte
    tutuyor, X'in 409,6 mm'den sonrasına yay giremez.
  - Y'de sınır: 0–360 mm (eksenin kendisi).
  - Bu yüzden X'te üst kenara (420 mm) ~10 mm'den yakın yaylar **ERR 4** verir.
    Gönderici bu yayları G1 parçalarına bölmelidir.
- |I| ve |J| en fazla 250 mm. Bitiş noktası daireden biraz sapabilir: son parça
  kalemi tam olarak X, Y'ye götürür.

**G28 (`motion.c: home_axis`)**, her eksen için sırayla:
1. Anahtar zaten basılıysa + yönde 5 mm uzaklaş. Hâlâ basılıysa → ERR 5.
2. − yönde 10 mm/s hızla en fazla 450 mm git, anahtar basılınca dur.
   Bulunamazsa → ERR 5.
3. 2 mm geri çekil.
4. 1 mm/s ile en fazla 4 mm yaklaş (hassas nokta). Bulunamazsa → ERR 5.
5. 1 mm uzaklaş. Bu nokta eksenin sıfırıdır.

X hata verirse Y'ye hiç geçilmez. G28'den sonra hız (F) değişmez.

**M3 / M5 (`servo.c: pen_set`)**: kalem zaten istenen konumdaysa beklemeden `ok` döner.
M280'den sonraki ilk M3/M5 servoyu her zaman hareket ettirir ve 250 ms bekler (B12).
B11'de M280 kalemin durumunu güncellemiyordu: örneğin `M280 S90`'dan sonra gelen
`M5` servoyu kaldırmıyordu.

## 7. Koordinatlar, birimler ve sınırlar

| Değer | Firmware | Kaynak |
|---|---|---|
| Birim | mm (sabit) | `gcode.c` |
| Koordinat | mutlak (sabit) | `gcode.c` |
| Adım/mm | 80 (200 adım × 16 mikro adım / (20 diş × 2 mm)) | `config.h: MM(x)` |
| Çalışma alanı | X **0–420 mm**, Y **0–360 mm** | `config.h: X_MAX_MM, Y_MAX_MM` |
| Yay (G2/G3) alanı | X 0–409,575 mm, Y 0–360 mm | `config.h: ARC_X_HALF, ARC_Y_HALF` |
| G28 arama mesafesi | 450 mm | `config.h: HOME_MAX_MM` |
| Sıfır noktası | anahtardan +1 mm | `config.h: HOME_PULL_MM` |

Limit anahtarları eksenlerin eksi ucunda. (0, 0) noktası G28'de anahtarlardan
1 mm içeridedir. Negatif hedefler bu yüzden reddedilir, kalem anahtara çarpmaz.
Normal hareketlerde firmware anahtarları izlemez; alanı yalnızca hedef
koordinatlara bakarak korur.

Açılışta konum (0, 0) kabul edilir, yani taşıyıcının o anki yeri sıfır sayılır.
Gerçek sıfır için önce G28 yapılmalı. G28 yapmadan çalışmak gerekirse,
`G92 X.. Y..` ile o anki noktaya alan içinde bir koordinat verilmelidir. Aksi
hâlde eksi yöndeki her hareket ERR 4 verir.

Not: Yay parçaları yuvarlama yüzünden alanın kenarından 1 adım (0,0125 mm)
dışarı taşabilir. Bundan sonraki satırda verilmeyen eksen o anki konumdan
alınır ve sınır kontrolüne girer. Örneğin `G1 X10` satırında Y, o anki
konumdur. Bu yüzden gönderici her harekette **X ve Y'yi birlikte**
göndermelidir.

## 8. Zamanlama

### Hareket profili (`motion.c`, `config.h`)

- Temel tik: 100 µs (Timer2). Adımlar faz biriktiriciyle üretilir:
  her tikte `faz += artış`, faz taşınca bir adım atılır.
- Hız ve ivme **uzun eksene** (adım sayısı büyük olan eksen) göre hesaplanır:
  - Başlangıç/bitiş hızı: 5 mm/s (`START_INC`). Hedef hız bundan küçükse
    hedef hızla başlar.
  - İvme: 500 mm/s² (`ACC_DINC = 262`; her 1 ms'de artış 262 büyür).
  - Yavaşlama, kalan adım sayısı hızlanırken atılan adım sayısına düşünce başlar
    (üçgen ya da yamuk hız profili).
  - Uzun eksenin hızı = F × (uzun eksen yolu / çizgi boyu). En fazla
    5000 adım/s = 62,5 mm/s.
- Bir G0/G1 satırının süresi bu yamuk profilden hesaplanabilir. Göndericinin
  tahmini, firmware'in döndürdüğü `T=` değeriyle karşılaştırılabilir.

### Diğer süreler

| Olay | Süre |
|---|---|
| M3 / M5 (kalem durum değiştirirse) | 250 ms (`SERVO_WAIT_MS`) |
| M280 | her zaman 250 ms |
| G28 en kötü durum (hesap, ölçülmedi) | eksen başına ≈ 0,5 + 45 + 0,2 + 4 + 0,1 ≈ 50 s, iki eksen + kalem ≈ **100 s** |
| Seri hat | 9600 baud, 8N1 → karakter başına ≈ 1,04 ms. Echo gönderimle aynı anda gelir. Bir satırın gidip `ok`'unun gelmesi hat üzerinde ≈ (satır + cevap karakterleri) × 1,04 ms sürer. |

## 9. Akış kontrolü

- Firmware bir satırı çalıştırırken (hareket, servo bekleme) başka satır okumaz.
  Gelen baytlar 32 baytlık halka tamponda bekler. Tampon en fazla 31 bayt tutar,
  dolunca yeni baytlar **atılır**. 31 karakterlik bir satır, `\r` ile birlikte
  32 bayt eder. Firmware o sırada meşgulse (örneğin bir buton komutu çalışıyorsa)
  `\r` atılabilir. PC uygulaması bu yüzden satırları en fazla 30 karakterle
  sınırlar.
- Bu yüzden gönderici **bir seferde tek satır** göndermeli ve `ok`/`ERR`
  gelmeden yenisini göndermemelidir (ping-pong). GRBL'deki gibi tampon doldurarak
  gönderme bu firmware'de güvenli değildir.
- **Anlık komut yoktur.** Çalışan bir hareketi seri port üzerinden durdurmanın
  yolu yoktur (GRBL'deki `!` / Ctrl-X gibi bir karşılığı yok). Göndericinin
  "durdur" işlemi kuyruğu boşaltır, o an çalışan satırın bitmesini bekler, sonra
  `M5` gönderir. Acil durumda tek yol karttaki reset (MCLR) ya da güçtür.
- Durum sorgusu yoktur. M114 yalnızca bir önceki satır bittikten sonra çalışır.

## 10. Bilinen tuhaflıklar

B11'de bulunup B12'de düzeltilenler:

- M280 kalem durumunu güncellemiyordu (bölüm 6, M3/M5).
- Uzun satır kesilip çalıştırılıyordu (ERR 6).
- Sınır 420 mm'lik eksene sığmıyordu ve negatif koordinatlara izin veriyordu.
- G28 300 mm'den uzaktaki anahtarı bulamıyordu.

Hâlâ geçerli olanlar (ROM %98 dolu; davranış kabul edilebilir olduğu için
değiştirilmedi):

1. F parametresi satır hata verse bile kaydedilir (bölüm 5).
2. G0 kalemi kaldırmaz. Kalem aşağıdaysa G0 da çizer.
3. `T=` 16 bittir. 65,5 s'den uzun düz bir hareket olursa yanlış süre basılır.
   Bu yalnızca çok düşük F değerlerinde olur (örneğin F10 ile 11 mm'den uzun bir
   çizgi).
4. Yay parçaları kenardan 1 adım taşabilir (bölüm 7).

## 11. Örnek oturum

`→` PC'nin gönderdiği baytlar, `←` PIC'in gönderdiği satırlar. Örnekteki `T=`
değerleri `simulation/plotter_sim.py` ile hesaplandı. Bu betik firmware'in tam
sayı hareket hesabını Python'da tekrarlıyor. Değerler donanımda ölçülmedi.

```
← XY Plotter B12 hazir            (açılış; port açılınca gelmeyebilir)
→ G28\r
← G28                             (echo)
← ok                              (iki eksen sıfırlandı, kalem yukarıda)
→ G0 X20 Y10\r
← G0 X20 Y10
← T=518 ms                        (hesap)
← ok
→ M3\r
← M3
← ok                              (250 ms servo beklemesinden sonra)
→ G1 X40 Y10 F600\r
← G1 X40 Y10 F600
← T=2005 ms                       (hesap; 20 mm, 10 mm/s)
← ok
→ G2 X60 Y10 I10 J0\r
← G2 X60 Y10 I10 J0
← T=3125 ms                       (hesap; yarım daire, r = 10 mm, F600)
← ok
→ M5\r
← M5
← ok
→ M114\r
← M114
← X:60.00 Y:10.00
← ok
→ M119\r
← M119
← X_MIN:0 Y_MIN:0 BTN1:0 BTN2:0
← ok
→ G1 X500\r
← G1 X500
← ERR 4                           (X > 420 mm, hareket yok)
→ G1 X-5 Y10\r
← G1 X-5 Y10
← ERR 4                           (negatif hedef)
→ G1 X100.25 Y200.50 F1500 I12.5 J3.25\r          (36 karakter)
← G1 X100.25 Y200.50 F1500 I12.5    (ilk 31 karakter yansıtıldı, gerisi atıldı)
← ERR 6                           (satır çok uzun, çalıştırılmadı)
→ G1 Z5\r
← G1 Z5
← ERR 3                           (Z parametresi yok)
→ G21\r
← G21
← ERR 1                           (birim komutu desteklenmiyor)
```

## 12. Gönderici için özet kurallar

1. Satırı `\r` ile bitir. Boş satır gönderme.
2. Yorumları (`;`, `( )`), satır numaralarını ve checksum'ı çıkar.
3. Satır 30 karakteri geçmesin (firmware sınırı 31, bölüm 9). Sayıları en fazla
   2 ondalıkla, üssüz yaz.
   Gerekirse boşlukları kaldır (`G1X12.5Y3`).
4. Yalnızca bölüm 6'daki komutları ve `X Y I J F S` parametrelerini kullan.
5. Tek satır gönder. Echo'yu bekle ve karşılaştır, sonra `ok`/`ERR` bekle.
6. Echo'dan önce gelen `ok`/`ERR` satırları başka bir kaynağa aittir
   (buton, demo). Gönderilen satırın cevabı sayılmaz.
7. Zaman aşımını satırın tahmini süresine göre ver. Sabit bir süre kullanma:
   G28 yaklaşık 100 s sürebilir.
8. Her harekette X ve Y'yi birlikte gönder. Alanı (X 0–420, Y 0–360 mm) göndermeden
   önce kontrol et. Üst kenara yakın yayları G1'e böl.
