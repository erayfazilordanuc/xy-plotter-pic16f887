# Elektronik

| Klasör | İçerik |
|---|---|
| [`hardware/`](hardware) | KiCad 9 şeması (Rev 0.2), [PDF çıktısı](hardware/xy_plotter.pdf) ve parça listesi |
| [`pic_simulation/`](pic_simulation) | Proteus projesi: PIC16F887, servo, LED'ler, butonlar, sanal terminal |

PCB çizimi yok; kart önce breadboard'da, sonra delikli pertinaksta kurulacak.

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

## Kurmadan önce düzeltilecekler (Rev 0.2)

1. **D1 (1N5822) kısa devre edilmiş.** F1 kaldırılırken çekilen tel diyotun iki
   ucunu da aynı hatta bağlıyor; +12 V diyottan geçmiyor, ters kutup koruması
   çalışmaz. Diyotun altından geçen tel silinmeli.
2. **MCLR ICSP'ye bağlı değil.** J3'ün 1. ucundaki `MCLR` etiketinin PIC
   tarafında karşılığı yok; U1'in 1. bacağı yalnızca R1'e gidiyor. R1 ile U1
   arasındaki tele `MCLR` etiketi eklenmeli, yoksa PICkit karttaki PIC'i
   programlayamaz.

Küçük farklar:
- SW1 / SW2 şemada "Şekil seç" / "Başlat" yazıyor. Firmware'de BTN1 = sıfırla
  (1 s basılı: demo), BTN2 = kalem indir/kaldır.
- Parça listesi Rev 0.1'den kalma: 330 Ω artık iki tane (R4, R7), adaptör 12 V 2 A
  ve jak 5,5 × 2,5 mm.

## Proteus

Proje PIC'e `firmware/firmware_css/ccs/main.hex` dosyasını yükler. Hex repoda
yok, önce CCS ile derlenmeli. Masaüstü uygulamasını simülasyona bağlamak için
şemaya COMPIM eklenmesi gerekir:
[adımlar](../software/desktop/README.md#2-proteus--sanal-com-port-çifti-gerçek-hex-ile).
