# Arduino Uno plotter firmware'i (PIC B12 ile aynı protokol)

PIC firmware'inin (`../firmware_ccs`, sürüm B12) Arduino Uno karşılığı.
Masaüstü uygulaması aradaki farkı anlamaz: aynı açılış mesajı, aynı komutlar,
aynı `ok` / `ERR n` / `T=... ms` cevapları ([`docs/protocol.md`](../../docs/protocol.md)).

Neden var:
- PIC kartı hazır değilken uygulamanın bir aşamasını gerçek motorlarla denemek
- Bir sorunun PIC'ten mi yoksa mekanik ya da elektronikten mi geldiğini
  ayırmak: aynı mekanik, aynı komut, farklı kart

Donanımı parça parça denemek (motor yönü, servo açısı, anahtar) için bu değil
`../arduino_test` kullanılır. Hangisinin ne zaman kullanıldığı:
[`../README.md`](../README.md).

## Kod nasıl yazıldı

PIC kaynağından satır satır taşındı. Aynı tam sayı hesapları kullanıldı
(faz biriktirici, Bresenham, Q14 yay tablosu) ve aynı zamanlama:

| | PIC16F887 | Uno |
|---|---|---|
| 100 us tik (adım) | Timer2 kesmesi | Timer2 kesmesi (CTC, 10 kHz) |
| 1 ms tik (ivme, buton, LED) | 10 tikte bir | 10 tikte bir |
| Servo darbesi | Timer1 + CCP, kendi kodu | Arduino Servo kütüphanesi (Timer1) |
| Komut satırı, demo | `gcode.c`, EEPROM | `gcode.cpp`, PROGMEM |

```
arduino_plotter/
├── platformio.ini
├── include/plotter.h     protokol ve hareket sabitleri (PIC config.h / gcode.c ile aynı)
├── src/
│   ├── main.cpp          Timer2 zaman tabanı, ana döngü (PIC main.c)
│   ├── gcode.cpp/.h      satır toplama, ayrıştırma, G/M komutları, demo
│   ├── motion.cpp/.h     adım kesmesi, rampa, G28, yaylar (PIC motion.c)
│   ├── pen.cpp/.h        kalem servosu (PIC servo.c)
│   ├── ui.cpp/.h         butonlar ve LED (PIC ui.c)
│   └── mathx.h           16/32 bit yardımcılar (PIC mathx.c)
└── test/host/            donanımsız test (aşağıda)
```

Pinler `../arduino_common/include/board.h` dosyasında. `arduino_test` de aynı
dosyayı kullanır, yani kablolamayı bir kez yaparsın. Bağlantı şeması ve A4988
ayarları için: [`../arduino_test/README.md`](../arduino_test/README.md#bağlantı).
Breadboard çizimi: [`arduino_breadboard.pdf`](../../electronics/assembly/arduino_breadboard.pdf).

| İşlev | Uno pini |
|---|---|
| X STEP / DIR | D2 / D5 |
| Y STEP / DIR | D3 / D6 |
| Sürücü ENABLE (LOW = açık) | D8 |
| X / Y limit anahtarı (NO, öbür ucu GND) | D9 / D10 |
| Servo sinyali | D11 |
| BTN1 (kısa: G28, 1 s: demo) / BTN2 (kalem) | A0 / A1 (isteğe bağlı, öbür ucu GND) |
| Durum LED'i | D13 (kart üstündeki) |

## Derleme, yükleme, kullanım

```powershell
cd firmware\arduino_plotter
pio run -t upload       # derle ve yükle
pio device monitor      # elle denemek için: 9600 baud, Enter = \r
```

Sonra masaüstü uygulamasında Uno'nun COM portunu seçip 9600 baud ile bağlan.

**Uno bağlanınca resetlenir.** Port açılırken DTR hattı kartı yeniden
başlatır; açılış mesajı bootloader beklemesinden sonra, birkaç yüz ms ile 2 s
arasında gelir (süre karta göre değişir, ölçülmedi). Uygulama bunu biliyor:
ilk saniyelerde zaman aşımı uzatılır, açılış mesajı gelince kaybolan
`M114`/`M119` sorgusu tekrar gönderilir. Hareket komutu yarıda kaldıysa
tekrar gönderilmez, uyarı yazılır.

## Anahtarsız deneme (yalnızca motor ve servo)

Limit anahtarları yalnızca G28 sırasında okunur. Takılı değilken de çalışır:
- **G28 gönderme ve BTN1'e basma.** Takılı olmayan anahtar dahili pull-up
  yüzünden "basılmamış" okunur. Eksen 450 mm boyunca anahtarı arar, mekanik
  uca dayanır ve sonunda `ERR 5` döner.
- Konumu elle ver: taşıyıcıyı elle ortaya getir, `G92 X210 Y180` gönder.
  Böylece iki yöne de 180 mm'den fazla hareket edebilirsin.
- `G1 X250 F600` = 40 mm = motor 1 tur. `M3` / `M5` kalemi indirir/kaldırır,
  `M280 S90` servoyu 90 dereceye götürür.

## PIC'ten farkları

- Seri tampon: Uno'da 64 bayt, PIC'te 31. Uygulama zaten her satırda `ok`
  bekliyor, fark etmez.
- Limit anahtarında PIC kartında 10 kΩ harici pull-up var, Uno'da dahili
  (~35 kΩ). Kablo uzunsa parazit için harici direnç ekle.
- Servo darbesi PIC'te kendi koduyla, Uno'da Servo kütüphanesiyle üretiliyor.
  İkisi de 1000–2000 us; çözünürlük farklı olabilir (doğrulanmadı).
- Demo çizimi PIC'te EEPROM'da, burada program belleğinde; içerik aynı.
- `T=` süreleri iki kartta da 1 ms'lik tikin faz farkı yüzünden aynı hareket
  için birkaç ms farklı çıkabilir (aşağıya bakın).

## Donanımsız test

`test/host/` firmware'i bilgisayar için g++ ile derler. Arduino katmanı yerine
`stub/` altındaki taklitler kullanılır; Timer2 kesmesi ayrı bir thread'de
çalışır, STEP darbeleri sayılarak taşıyıcının yeri ve limit anahtarları
canlandırılır. Aynı komut dizisi uygulamanın PIC sanal cihazına
(`software/desktop/xyplotter/mock_device.py`) da verilip çıktılar
karşılaştırılır:

```powershell
# depo kökünden; g++ PATH'te olmalı (ya da --gpp ile yolu ver)
software\desktop\.venv\Scripts\python firmware\arduino_plotter\test\host\compare.py
```

Beklenen çıktı:

```
AYNI: 34 komut + demo, 43 ok, 8 ERR, 23 T= satırı (toleranslı), kalan her satır birebir; son gerçek yer (16800, 14400) adım iki tarafta aynı
```

- Yansıtma, `ok`/`ERR`, `M114`/`M119` satırları ve demo birebir aynı olmalı.
- `T=` satırlarında %2 tolerans var. 1 ms'lik sayacın hareket başına göre fazı
  rastgele, ve bu faz yavaşlamanın başladığı adımı bir kaydırabiliyor. Örneğin
  25 mm'lik G0, PIC'te de faza göre 581 ya da 590 ms basar. Yaylarda sanal
  cihaz süreyi zaten formülle hesaplıyor.
- STEP/DIR'den sayılan son fiziksel yer sanal cihazınkiyle aynı olmalı. Bu
  kontrol yön ve adım sayısı hatalarını yakalar.

Bu testin göremedikleri:
- AVR'de `int` 16 bit, PC'de 32 bit. 16 bit taşma hataları görünmez.
- Gerçek zamanlama: darbe genişliği, kesme süresi, gerçek adım hızı.

Durum: derleniyor (RAM %23, Flash %34), donanımsız test geçiyor. **Kartta
denenmedi.**

## Kütüphane

- [Servo](https://github.com/arduino-libraries/Servo): LGPL-2.1, PlatformIO
  kendisi indirir. Başka kütüphane yok; adım üretimi PIC kodundan taşındı.
