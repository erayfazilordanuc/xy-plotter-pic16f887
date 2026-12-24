# Elektronik

| Klasör | İçerik |
|---|---|
| [`hardware/`](hardware) | KiCad 9 şeması (Rev 0.4) ve PCB, [şema PDF'i](hardware/xy_plotter.pdf), [parça listesi](hardware/bom.txt), [Gerber](hardware/fab/xy_plotter_gerber.zip) |
| [`assembly/`](assembly) | Kurulum çizimleri (PDF + önizleme): Arduino breadboard, PIC breadboard, PIC pertinaks; eskiler [`archive/`](assembly/archive) |
| [`pic_simulation/`](pic_simulation) | Proteus projesi: PIC16F887, servo, LED'ler, butonlar, sanal terminal |

![KiCad devre şeması](hardware/xy_plotter_schematic.png)

## PCB

| 3B görünüm | Yerleşim ve izler (PDF) |
|---|---|
| [![PCB, üstten 3B görünüm](hardware/xy_plotter_pcb.png)](hardware/xy_plotter_pcb.pdf) | [![PCB yerleşimi: iki katman, izler ve serigrafi](hardware/xy_plotter_pcb_layout.png)](hardware/xy_plotter_pcb.pdf) |

90 × 70 mm, iki katmanlı, köşelerinde dört M3 delik var. Motor, limit, servo ve
USB-TTL bağlantıları 2,54 mm erkek pin header: hepsine normal dişi jumper kablo takılır.
Kartın üstünde her pinin adı (1A/1B/2A/2B, SIG/GND, SIG/+5V/GND, GND/RXI/TXO) ve her
bloğun görevi (MOTOR X, LIM Y, SERVO, 12V DC IN, POWER, STATUS…) yazılı; A4988
yuvalarında VMOT/EN/DIR/GND işareti modülün ters takılmasını önler.
A4988'ler ve LM2596 modülü dişi header'lara, PIC 40 pinli
sokete takılır. İzler Freerouting ile döşendi: 12 V ve GND 1 mm, motor hatları ve 5 V
0,6 mm, sinyaller 0,3 mm. İki yüzde de GND dökümü var. Kristalin 22 pF'ları ve PIC'in
100 nF'ları pinlerin hemen yanında, limit RC filtreleri PIC girişinde. DRC (uyarılar
dahil) ve şema eşleşmesi temiz; yazılar en az 1 mm / 0,15 mm, en küçük delik 0,8 mm.

Sipariş için Gerber ve delik dosyaları:
[`hardware/fab/xy_plotter_gerber.zip`](hardware/fab/xy_plotter_gerber.zip).

Siparişten önce iki ölçü kumpasla kontrol edilmeli: LM2596 modülünün köşe pedleri
arası (38,1 × 17,78 mm varsayıldı) ve KCD1 rocker anahtarın iki yassı bacağının arası.
Bacaklar gövdenin uzun kenarı boyunca yan yana, her biri kısa kenara paralel; aralarının
~7,6 mm olduğu varsayıldı (yarık delikler 6,6–8,6 mm arasını kabul eder). İkisi
de projenin kendi footprint kütüphanesinde: [`xy_plotter.pretty`](hardware/xy_plotter.pretty).

## Kurulum çizimleri

Her PDF'in 1. sayfası çizim, 2. sayfası taktıkça işaretlenen delik delik
bağlantı listesi. Resme tıklayınca PDF açılır.

| Çizim | Ne için |
|---|---|
| [Arduino breadboard](assembly/arduino_breadboard.pdf) | Uno + A4988 ile donanım testi ([`arduino_test`](../firmware/arduino_test), [`arduino_plotter`](../firmware/arduino_plotter)) |
| [PIC breadboard](assembly/pic_breadboard.pdf) | PIC16F887 devresi, 830 delikli breadboard |
| [PIC pertinaks](assembly/pic_perfboard.pdf) | Kalıcı kart: 56 × 25 delik (~14,5 × 6,5 cm), jaktan motor uçlarına her şey kartta |

[![Arduino breadboard test düzeni](assembly/arduino_breadboard.png)](assembly/arduino_breadboard.pdf)

[![PIC16F887 breadboard bağlantı şeması](assembly/pic_breadboard.png)](assembly/pic_breadboard.pdf)

[![PIC16F887 pertinaks yerleşimi](assembly/pic_perfboard.png)](assembly/pic_perfboard.pdf)

Lehimlenmiş pertinaks kart:

| | |
|---|---|
| ![Pertinaks kart, güç tarafı: jak, anahtar, LM2596, A4988'ler](assembly/perfboard_photo_power_side.jpg) | ![Pertinaks kart, PIC tarafı: PIC16F887, kristal, LED, bağlantı başlıkları](assembly/perfboard_photo_pic_side.jpg) |

Breadboard ve pertinaksta buton, HC-05 ve ICSP başlığı yok: makine PC'den
USB-TTL ile sürülür, PIC PICkit 3 ile ayrıca programlanıp yuvaya takılır.

## Pinler

Şemadaki bağlantılar firmware'deki tanımlarla
([`config.h`](../firmware/firmware_ccs/inc/config.h)) karşılaştırıldı, hepsi aynı:

| PIC pini | Sinyal | Bağlı olduğu yer |
|---|---|---|
| RD0 / RD1 | STEP_X / DIR_X | A4988 X |
| RD2 / RD3 | STEP_Y / DIR_Y | A4988 Y |
| RD4 | MOT_EN | İki A4988'in ENABLE ucu (0 = açık) |
| RC2 | SERVO_PWM | SG90, 330 Ω üzerinden |
| RB0 / RB1 | LIM_X / LIM_Y | Limit anahtarları, 10 kΩ pull-up + 100 nF (basılı = 0) |
| RB2 / RB4 | BTN1 / BTN2 | Firmware'de var, kartta buton yok. Dahili pull-up sayesinde boştaki pin 1 okunur |
| RC6 / RC7 | PIC_TX / PIC_RX | USB-TTL (J4), doğrudan bağlı |
| RD7 | LED_DRV | Durum LED'i, 330 Ω |

A4988'lerde MS1–MS3 = 5 V (1/16 mikro adım), RESET ve SLEEP = 5 V.

Şema Rev 0.3'te butonlar, ICSP başlığı ve HC-05 yolu çıkarıldı; şema, PCB,
pertinaks ve parça listesi artık aynı devreyi gösteriyor. Adaptör en az 12 V 2 A olmalı.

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

- ESP32, USB-TTL'in yerine J4'e bağlanır; aynı anda ikisi bağlı olmaz.
- PIC 5 V, ESP32 3,3 V: PIC_TX → ESP32 hattına gerilim bölücü, ESP32 → PIC_RX
  hattına 74HCT125 gerekir (PIC'in RX ucu ~4 V ister). Rev 0.4 kartta bunların yeri yok,
  ESP32 eklenince ara kart ya da yeni revizyon gerekir.
- ESP32'nin GND'si kartla ortak olmalı.

## Proteus

B12 firmware'i 13.12.2026'da simülasyonda denendi: açılış mesajı, G1, M3/M5, G2
dairesi, alan dışı hedefte `ERR 4` ve M114 beklendiği gibi. Sağdaki sayaçlar STEP
darbelerini sayıyor: X 4798, Y 4796 (20 mm çizgi + 10 mm yarıçaplı daire için
beklenen ~4800). G28 ve butonlar da simülasyonda denendi, sorun çıkmadı.

![Proteus simülasyonu: B12 komutları ve adım sayaçları](pic_simulation/proteus_b12.png)


Proje PIC'e `firmware/firmware_ccs/ccs/main.hex` dosyasını yükler. Hex repoda
yok, önce CCS ile derlenmeli. Masaüstü uygulamasını simülasyona bağlamak için
şemaya COMPIM eklenmesi gerekir:
[adımlar](../software/desktop/README.md#2-proteus--sanal-com-port-çifti-gerçek-hex-ile).
