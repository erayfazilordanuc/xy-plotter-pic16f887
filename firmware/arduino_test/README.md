# Arduino Uno donanım test firmware'i

PIC kartını bağlamadan önce mekaniği ve elektroniği parça parça denemek için:
- A4988 sürücüler ve step motorlar: yön, mikro adım, adım kaçırma
- SG90 kalem servosu: açılar, kalemin yukarı/aşağı değerleri
- Limit anahtarları: bağlantı, parazit, sıfırlama

Bulunan değerler (servo darbeleri, motor yönü, sıfırlama mesafesi) doğrudan PIC
firmware'ine (`firmware_css/inc/config.h`) taşınır. Bu yüzden sabitler PIC ile
aynı tutuldu.

Bu firmware yalnızca donanımı tek tek denemek içindir; masaüstü uygulamasıyla
konuşmaz. Uygulamayı Uno ile denemek için `../arduino_plotter` yüklenir (PIC'le
aynı protokol). Hangisi ne zaman: [`../README.md`](../README.md).

## Neden tek firmware + terminal komutları?

Üç yol vardı:

| Yol | Artısı | Eksisi |
|---|---|---|
| Her test için ayrı sketch | Basit | Her testte yeniden yükleme; ortak kod (motor sürme, pinler) kopyalanır |
| Tek PlatformIO projesi, test başına ayrı `env` | Ortak kod paylaşılır | Yine her testte yeniden yükleme |
| **Tek firmware, testler ayrı dosyalarda, seçim terminalden** | Bir kez yükle, testleri sırayla çalıştır; kod dosya dosya ayrı | Komut satırı kodu gerekiyor (küçük) |

Üçüncüsünü seçtim. Donanım hazırlarken testler arasında hep gidip gelinir.
Örneğin limit anahtarını düzelttikten sonra motoru tekrar denersin; her
seferinde kart yüklemek zaman kaybı. Kod da test grubuna göre ayrı dosyalarda:

```
arduino_test/
├── platformio.ini
├── include/config.h      teste özel hızlar (pinler: ../arduino_common/include/board.h)
└── src/
    ├── main.cpp          komut tablosu, ana döngü
    ├── cli.cpp/.h        satır okuma, sayı okuma
    ├── motion.cpp/.h     rampalı step sürme (ortak)
    ├── test_motor.cpp    en, rev, move, steps, sweep, square, pos, zero
    ├── test_servo.cpp    servo, servous, pen, pensweep
    └── test_limits.cpp   limits, watch, home
```

## Bağlantı

Pinler `../arduino_common/include/board.h` dosyasında; `arduino_plotter` de
aynı dosyayı kullanır, yani kablolama iki firmware için aynı. Varsayılanlar CNC
Shield V3 düzeniyle aynı. Breadboard'da da bu pinlerle bağlarsan hiçbir şey
değiştirmen gerekmez. Başka pin kullanırsan yalnızca `board.h`'yi değiştir.

[![Arduino Uno ile breadboard bağlantı şeması](../../electronics/assembly/arduino_breadboard.png)](../../electronics/assembly/arduino_breadboard.pdf)

Breadboard kurulumu: [`arduino_breadboard.pdf`](../../electronics/assembly/arduino_breadboard.pdf)
(2. sayfada delik delik bağlantı listesi).

| İşlev | Uno pini | Nereye |
|---|---|---|
| X STEP / DIR | D2 / D5 | X sürücüsünün STEP / DIR ucu |
| Y STEP / DIR | D3 / D6 | Y sürücüsünün STEP / DIR ucu |
| Sürücü ENABLE (LOW = açık) | D8 | İki sürücünün ENABLE ucu (ortak) |
| X limit anahtarı | D9 | Anahtarın bir ucu D9, öbürü GND |
| Y limit anahtarı | D10 | Anahtarın bir ucu D10, öbürü GND |
| Servo sinyali (turuncu kablo) | D11 | SG90 sinyal |
| BTN1 / BTN2 (isteğe bağlı) | A0 / A1 | Buton, öbür ucu GND. Yalnızca `arduino_plotter` kullanır |

### Breadboard'da A4988 bağlantısı (her sürücü için)

```
        A4988 (üstten, potansiyometre görünür)
 ENABLE ─┤1            16├─ VMOT ── 12 V (+), yanına 100 µF elektrolitik kondansatör
    MS1 ─┤2            15├─ GND  ── 12 V (−)
    MS2 ─┤3            14├─ 2B ┐
    MS3 ─┤4            13├─ 2A ┘ motor bobini 2
  RESET ─┤5            12├─ 1A ┐
  SLEEP ─┤6            11├─ 1B ┘ motor bobini 1
   STEP ─┤7            10├─ VDD  ── Uno 5V
    DIR ─┤8             9├─ GND  ── Uno GND
```

- **MS1, MS2, MS3 → VDD (5 V).** Üçü birden HIGH = 1/16 mikro adım. Boşta
  kalırlarsa sürücü tam adımda çalışır ve `rev x 1` komutunda motor 16 tur atar.
- **RESET ile SLEEP'i birbirine köprüle.** RESET boşta kalırsa sürücü
  rastgele resetlenir ve motor hiç dönmeyebilir.
- **ENABLE → D8.** İki sürücünün ENABLE'ı aynı pine bağlanabilir.
- **GND'ler ortak:** 12 V kaynağın (−) ucu, Uno GND ve servo kaynağının GND'si
  birleşmeli. Yoksa STEP sinyali sürücüye ulaşmaz.
- **100 µF kondansatör** VMOT–GND arasına, sürücüye yakın. Güç verilirken
  oluşan gerilim sıçraması A4988'i yakabilir.
- **Bobin çiftleri:** motorun 4 kablosundan aynı bobine ait olanlar arasında
  multimetre birkaç ohm gösterir. Bir çifti 1A/1B'ye, öbürünü 2A/2B'ye bağla.
  Motor ters dönerse bir bobinin iki ucunu yer değiştir. (`board.h`'deki
  `X_DIR_PLUS_LEVEL` / `Y_DIR_PLUS_LEVEL` de çevrilebilir ama PIC firmware'i
  "+ yön = DIR yüksek" varsayar; PIC'e geçince yine ters gider.)
- **Akım ayarı (Vref):** `Vref = motor akımı × 8 × Rsense`. Rsense, karttaki
  küçük dirençlerin üzerinde yazar: "R100" = 0,1 Ω, "R068" = 0,068 Ω.
  Örneğin 1 A ve R100 için Vref = 0,8 V. Vref, potansiyometrenin metal kısmı
  ile GND arasında ölçülür. Motorun anma akımı etiketinde ya da datasheet'inde
  yazar. Isınma olursa biraz düşür. (Bu formül Pololu A4988 kartı içindir;
  klonlarda dirence bakmak şart, doğrulanmadı.)
- **Motor gücü (12–24 V) açıkken motor kablosunu takıp çıkarma.** A4988 yanar.

### Limit anahtarları ve servo

- **Limit anahtarı (NO):** COM ucu GND'ye, NO ucu pine. Basılı değilken pin
  dahili pull-up ile HIGH, basılıyken LOW. NC kullanırsan `board.h`'deki
  `LIMIT_PRESSED_LEVEL` değerini `HIGH` yap.
- **Servo beslemesi:** SG90'ın kırmızı kablosunu Uno'nun 5V'una değil, ayrı
  bir 5V kaynağa bağla (kahverengi = GND, ortak). Servo hareket ederken
  çektiği akım Uno'yu resetleyebilir.

## Derleme ve yükleme

En kolayı VS Code'daki **PlatformIO IDE** eklentisi (bu bilgisayarda kurulu):
1. VS Code'da `firmware/arduino_test` klasörünü aç. Eklenti ilk açılışta
   PlatformIO Core'u kendisi indirir.
2. Alttaki çubukta **✓ (Build)**, sonra **→ (Upload)**, sonra **Serial Monitor**
   (fiş simgesi).

Komut satırından:

```powershell
cd firmware\arduino_test
pio run                 # derle
pio run -t upload       # Uno'ya yükle (port kendiliğinden bulunur)
pio device monitor      # terminal: 115200 baud, Enter ile gönderir
```

PlatformIO'nun terminali yerine Arduino IDE'nin seri monitörü de olur:
115200 baud, satır sonu "Newline".

## Test sırası

Her komut `ok` ya da `ERR <neden>` ile biter. Uzun bir testi durdurmak için
Enter'a bas. `help` bütün komutları listeler.

### 1. Sürücüler ve motorlar (kayış takmadan da olur)

| Komut | Beklenen | Değilse |
|---|---|---|
| `en on` | Motor milleri elle dönmez | EN bağlantısı, sürücü beslemesi |
| `en off` | Elle döner | – |
| `rev x 1` | Kasnak tam **1 tur** döner (3200 adım, ~2 s) | 16 tur: MS jumper'ları yok. Titriyor ama dönmüyor: bobin çiftleri yanlış eşleşmiş |
| `rev y 1` | Aynısı Y için | |

### 2. Yön ve adım/mm (kayış takılı)

| Komut | Beklenen | Değilse |
|---|---|---|
| `move x 50` | Taşıyıcı limit anahtarından **uzaklaşır** | Motorun bir bobin çiftini ters bağla (A+ ↔ A−). Yazılımda çevirme: PIC firmware'i de "+ yön = DIR yüksek" varsayıyor |
| `move x 100` | Cetvelde tam 100 mm | 80 adım/mm tutmuyor: kasnak diş sayısı ya da kayış adımı farklı |
| `move y 50`, `move y 100` | Aynısı Y için | |

### 3. Adım kaçırma ve hız

| Komut | Beklenen |
|---|---|
| `sweep x 100 10` | Başlangıç noktasına kalemle işaret koy. 10 kez ileri geri gidip tam işarete dönmeli |
| `sweep x 100 10 50` | Aynı test 50 mm/s ile. PIC'in en yüksek hızı G0'da 50 mm/s |
| `steps x 4000 3000` | Rampasız 3000 adım/s: kalkışta takılıp ses yapabilir. Bu, rampanın neden gerektiğini gösterir |

Kayma varsa: hızı düşür, Vref'i kontrol et, kayışı ger.

### 4. Kalem servosu

| Komut | Ne için |
|---|---|
| `servo 0`, `servo 90`, `servo 180` | Servo üç konuma gidiyor mu |
| `servous 1000` … `servous 1600` | Kalemin tam kalktığı ve kağıda hafifçe değdiği darbeleri bul (10–20 us adımlarla) |
| `pen down`, `pen up` | PIC'teki değerler: aşağı 1500 us, yukarı 1000 us |
| `pensweep 20` | 20 kez indir/kaldır: her seferinde değmeli ve kalkmalı |

Bulduğun değerleri PIC'te `config.h` dosyasındaki `SERVO_UP_US` ve
`SERVO_DOWN_US`'a, Arduino tarafında da `../arduino_common/include/board.h`'ye yaz. PIC firmware'i
yalnızca 1000–2000 us üretebilir.

### 5. Limit anahtarları

| Komut | Beklenen | Değilse |
|---|---|---|
| `limits` | İkisi de 0; anahtara basarken 1 | Hep 1: anahtar NC bağlanmış ya da kablo GND'ye kısa. Hep 0: kablo kopuk |
| `watch` | Her basışta tek "basildi", her bırakışta tek "birakildi" | "20 ms'den kısa" uyarısı: temas sekmesi. PIC 20 ms'lik süzme yalnızca butonlarda var |
| `watch move` | Motor çalışırken anahtara dokunmadan **hiç** değişim olmamalı | Değişim varsa kablo parazit topluyor: harici 10k pull-up + 100 nF, kabloyu motor kablosundan uzaklaştır ya da PIC'te `LIMIT_FILTER`'ı aç |
| `home x` | Anahtarı bulur, 1 mm geri çekilir; bulduğu mesafeyi ve hızlı/yavaş yaklaşma farkını yazar | "bulunamadi": anahtar bağlı değil ya da motor ters dönüyor (2. adım) |
| `home all` | Önce kalem kalkar, sonra X ve Y sıfırlanır (PIC'teki G28 ile aynı adımlar) | |

`home x`'i birkaç kez çalıştır. Hızlı/yavaş yaklaşma farkı her seferinde
aynıysa anahtar tekrarlanabilir demektir.

### 6. İlk çizim

```
home all
move x 50
move y 50
square 40
```

40 mm'lik kare kapanmalı ve köşeleri dik olmalı.

## Sınırlamalar

- Hareketler tek eksenlidir. Çapraz çizgi (iki eksen birlikte) PIC firmware'inde
  test edilir.
- Hareket bloklayan bir döngüyle üretilir: her adımın zamanı `micros()` ile
  beklenir. PIC'te ise Timer2 kesmesiyle faz biriktirici kullanılıyor.
  Hız/ivme profili aynı, zamanlamanın titreşimi farklı olabilir.
- Yazılımsal alan sınırı yok: `move x 500` taşıyıcıyı mekanik uca çarpabilir.
  Eksi yönde ise limit anahtarına değince durur.

## Kullanılan kütüphane

- [Servo](https://github.com/arduino-libraries/Servo): LGPL-2.1. PlatformIO
  kendisi indirir. Uno'da Timer1'i kullanır, bu yüzden D9 ve D10'da PWM olmaz.
  Bu pinler burada yalnızca giriş (limit anahtarı), sorun değil.
- Step üretimi kütüphanesiz yazıldı. AccelStepper GPL lisanslı olduğu için
  kullanılmadı.
