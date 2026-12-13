# Elektronik

| Klasör | İçerik |
|---|---|
| [`hardware/`](hardware) | KiCad 9 şeması (Rev 0.2), [PDF çıktısı](hardware/xy_plotter.pdf) ve [parça listesi](hardware/bom.txt) |
| [`pic_simulation/`](pic_simulation) | Proteus projesi: PIC16F887, servo, LED'ler, butonlar, sanal terminal |

PCB çizimi yok; devre elle kuruldu.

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
| RB2 / RB4 | BTN1 / BTN2 | Butonlar, PIC'in dahili pull-up'ı (basılı = 0) |
| RC6 / RC7 | PIC_TX / PIC_RX | USB-TTL; JP1 ile HC-05'e çevrilebilir |
| RD7 | LED_DRV | Durum LED'i, 330 Ω |

A4988'lerde MS1–MS3 = 5 V (1/16 mikro adım), RESET ve SLEEP = 5 V.

## Şemada düzeltilecekler (Rev 0.2)

İkisi de çizim hatası olabilir; devrede nasıl bağlandığını da kontrol edin.

1. **D1 (1N5822) kısa devre edilmiş.** F1 kaldırılırken çekilen tel diyotun iki
   ucunu da aynı hatta bağlıyor; +12 V diyottan geçmiyor, ters kutup koruması
   çalışmaz. Diyotun altından geçen tel silinmeli.
   *Devrede kontrol:* enerji varken D1'in iki ucu arasını ölçün. ~0,2–0,5 V ise diyot
   gerçekten hatta, 0 V ise kısa devre.
2. **MCLR ICSP'ye bağlı değil.** J3'ün 1. ucundaki `MCLR` etiketinin PIC
   tarafında karşılığı yok; U1'in 1. bacağı yalnızca R1'e gidiyor. R1 ile U1
   arasındaki tele `MCLR` etiketi eklenmeli, yoksa PICkit karttaki PIC'i
   programlayamaz.
   *Devrede kontrol:* enerji kapalıyken J3'ün 1. ucu ile PIC'in 1. bacağı arasında
   süreklilik olmalı.

Küçük farklar:
- SW1 / SW2 şemada "Şekil seç" / "Başlat" yazıyor. Firmware'de BTN1 = sıfırla
  (1 s basılı: demo), BTN2 = kalem indir/kaldır.
- Parça listesi Rev 0.1'den kalma: 330 Ω artık iki tane (R4, R7), adaptör 12 V 2 A
  ve jak 5,5 × 2,5 mm.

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
beklenen ~4800). G28, butonlar ve M800 bu denemede yoktu.

![Proteus simülasyonu: B12 komutları ve adım sayaçları](pic_simulation/proteus_b12.png)


Proje PIC'e `firmware/firmware_css/ccs/main.hex` dosyasını yükler. Hex repoda
yok, önce CCS ile derlenmeli. Masaüstü uygulamasını simülasyona bağlamak için
şemaya COMPIM eklenmesi gerekir:
[adımlar](../software/desktop/README.md#2-proteus--sanal-com-port-çifti-gerçek-hex-ile).
