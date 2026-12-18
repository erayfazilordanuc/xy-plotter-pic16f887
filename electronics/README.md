# Elektronik

| Klasör | İçerik |
|---|---|
| [`hardware/`](hardware) | KiCad 9 şeması (Rev 0.2), [PDF çıktısı](hardware/xy_plotter.pdf) ve [parça listesi](hardware/bom.txt) |
| [`assembly/`](assembly) | Kurulum çizimleri (PDF + önizleme): Arduino breadboard, PIC breadboard, PIC pertinaks (1 ve 2 kart); eskiler [`archive/`](assembly/archive) |
| [`pic_simulation/`](pic_simulation) | Proteus projesi: PIC16F887, servo, LED'ler, butonlar, sanal terminal |

![KiCad devre şeması](hardware/xy_plotter_schematic.png)

PCB henüz yok; devre breadboard'da ve pertinaksta elle kuruluyor.

## Kurulum çizimleri

Her PDF'in 1. sayfası çizim, 2. sayfası taktıkça işaretlenen delik delik
bağlantı listesi. Resme tıklayınca PDF açılır.

| Çizim | Ne için |
|---|---|
| [Arduino breadboard](assembly/arduino_breadboard.pdf) | Uno + A4988 ile donanım testi ([`arduino_test`](../firmware/arduino_test), [`arduino_plotter`](../firmware/arduino_plotter)) |
| [PIC breadboard](assembly/pic_breadboard.pdf) | PIC16F887 devresi, 830 delikli breadboard |
| [PIC pertinaks, 2 kart](assembly/pic_perfboard_2board.pdf) | Kalıcı kart: 2 × ~8,5 × 6,5 cm pertinaks, jaktan motor uçlarına her şey kartta |
| [PIC pertinaks, 1 kart](assembly/pic_perfboard_1board.pdf) | Aynı devre tek kartta; daha sıkışık, 12 V jak ve anahtar kart dışında |

[![Arduino breadboard test düzeni](assembly/arduino_breadboard.png)](assembly/arduino_breadboard.pdf)

[![PIC16F887 breadboard bağlantı şeması](assembly/pic_breadboard.png)](assembly/pic_breadboard.pdf)

[![PIC16F887 iki pertinaks yerleşimi](assembly/pic_perfboard_2board.png)](assembly/pic_perfboard_2board.pdf)

Breadboard ve pertinaksta buton, HC-05 ve ICSP başlığı yok: makine PC'den
USB-TTL ile sürülür, PIC PICkit 3 ile ayrıca programlanıp yuvaya takılır.

## Pinler

Şemadaki bağlantılar firmware'deki tanımlarla
([`config.h`](../firmware/firmware_css/inc/config.h)) karşılaştırıldı, hepsi aynı:

| PIC pini | Sinyal | Bağlı olduğu yer |
|---|---|---|
| RD0 / RD1 | STEP_X / DIR_X | A4988 X |
| RD2 / RD3 | STEP_Y / DIR_Y | A4988 Y |
| RD4 | MOT_EN | İki A4988'in ENABLE ucu (0 = açık) |
| RC2 | SERVO_PWM | SG90, 330 Ω üzerinden |
| RB0 / RB1 | LIM_X / LIM_Y | Limit anahtarları, 10 kΩ pull-up + 100 nF (basılı = 0) |
| RB2 / RB4 | BTN1 / BTN2 | Butonlar, PIC'in dahili pull-up'ı (basılı = 0). Breadboard ve pertinaksta takılı değil; boştaki pin 1 okunur |
| RC6 / RC7 | PIC_TX / PIC_RX | USB-TTL. KiCad şemasında JP1 ile HC-05'e çevrilebilir; breadboard ve pertinaksta doğrudan USB-TTL |
| RD7 | LED_DRV | Durum LED'i, 330 Ω |

A4988'lerde MS1–MS3 = 5 V (1/16 mikro adım), RESET ve SLEEP = 5 V.

Küçük farklar:
- SW1 / SW2 şemada "Şekil seç" / "Başlat" yazıyor. Firmware'de BTN1 = sıfırla
  (1 s basılı: demo), BTN2 = kalem indir/kaldır.
- KiCad şeması (Rev 0.2) hâlâ butonları, HC-05/JP1'i ve ICSP başlığını gösteriyor;
  kurulan devrede bunlar yok. Parça listesi kurulan devreye göre güncel. Adaptör
  en az 12 V 2 A olmalı.

## Sonra eklenecek: ESP32 ile telefondan çizim

Henüz yapılmadı. Plan: telefon çizimi Wi-Fi ile ESP32'ye yükler, ESP32 dosyayı PIC'e
UART'tan satır satır gönderip her satırda `ok` bekler. Motor, servo ve anahtarlar yine
PIC'te; ESP32 yalnızca kablosuz köprü ve dosya deposu. PIC firmware'i değişmez,
[protokol](../docs/protocol.md) aynı.

**Neden yalnızca bir Bluetooth modülü (HC-05) değil?** HC-05 de PIC'e kod eklemeden
çalışır, ama yalnızca gelen baytı aktarır; çizimi bir yerde tutmak gerekir. PIC bunu
yapamaz: 368 bayt RAM'i var, alım tamponu 31 karakter, program belleğinin %98'i dolu.
HC-05 ile telefon çizim bitene kadar bağlı kalıp her satırı kendisi göndermek zorunda;
bağlantı koparsa çizim yarıda kalır. ESP32 dosyanın tamamını tutar, telefon kapansa da
çizim sürer. Telefona uygulama da gerekmez, tarayıcı yeter.

- Yeri hazır: J5 (HC-05 için ayrılan uç) ve JP1. Aynı anda ya USB-TTL ya ESP32 bağlı olur.
- PIC 5 V, ESP32 3,3 V: PIC_TX → ESP32 hattında R2/R3 bölücüsü var. ESP32 → PIC_RX
  hattına 74HCT125 gerekir (PIC'in RX ucu ~4 V ister).
- ESP32'nin GND'si kartla ortak olmalı.

## Proteus

B12 firmware'i 13.12.2026'da simülasyonda denendi: açılış mesajı, G1, M3/M5, G2
dairesi, alan dışı hedefte `ERR 4` ve M114 beklendiği gibi. Sağdaki sayaçlar STEP
darbelerini sayıyor: X 4798, Y 4796 (20 mm çizgi + 10 mm yarıçaplı daire için
beklenen ~4800). G28 ve butonlar da simülasyonda denendi, sorun çıkmadı.

![Proteus simülasyonu: B12 komutları ve adım sayaçları](pic_simulation/proteus_b12.png)


Proje PIC'e `firmware/firmware_css/ccs/main.hex` dosyasını yükler. Hex repoda
yok, önce CCS ile derlenmeli. Masaüstü uygulamasını simülasyona bağlamak için
şemaya COMPIM eklenmesi gerekir:
[adımlar](../software/desktop/README.md#2-proteus--sanal-com-port-çifti-gerçek-hex-ile).
