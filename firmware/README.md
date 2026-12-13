# firmware/

Asıl hedef PIC16F887 kartıdır. Arduino Uno klasörleri yedek ve test
amaçlıdır: PIC kartı yanında değilken ya da bir sorunun karttan mı yoksa
mekanikten mi geldiğini ayırmak için.

| Klasör | Kart | Ne için | Seri hat |
|---|---|---|---|
| [`firmware_css/`](firmware_css) | PIC16F887, 20 MHz | **Asıl firmware** (CCS C, sürüm B12). Proteus'ta B11 sürümü test edildi | 9600 8N1, [protokol](../docs/protocol.md) |
| `firmware_mplab/` | PIC16F887 | XC8 ile yazılmış ilk adım (LED + UART yansıtma). Yalnızca tarihçe, repoya eklenmedi | 9600 |
| [`arduino_common/`](arduino_common/include/board.h) | Uno | İki Arduino firmware'inin ortak pinleri ve mekanik sabitleri (`board.h`) | – |
| [`arduino_test/`](arduino_test) | Uno | Donanımı parça parça deneme menüsü: motor, yön, adım/mm, servo açıları, limit anahtarları | 115200, kendi komutları |
| [`arduino_plotter/`](arduino_plotter) | Uno | PIC B12'nin Uno'ya taşınmış hali: **aynı protokol**, masaüstü uygulaması fark etmez | 9600 8N1, [protokol](../docs/protocol.md) |

## Hangisini ne zaman?

```
Donanım yeni kuruldu, kablolar şüpheli?
  └─ arduino_test  (motor 1 tur dönüyor mu, + yön doğru mu, servo değerleri, anahtarlar)

Uygulamanın bir aşamasını gerçek motorlarla denemek istiyorum:
  ├─ PIC kartı hazır  → firmware_css (main.hex)
  └─ PIC kartı yok    → arduino_plotter (aynı komutlar, aynı cevaplar)

Hiç kart yok:
  └─ uygulamanın "Sanal cihaz" portu (PIC B12'yi taklit eder)
```

Aşama aşama ne denenecek: [`software/desktop/docs/test-plan.md`](../software/desktop/docs/test-plan.md).

## Limit anahtarları takılı değilken

İki plotter firmware'inde de (PIC ve `arduino_plotter`) anahtarlar yalnızca
**G28** sırasında okunur. Motor ve servo testi anahtarsız yapılabilir; ayrı bir
firmware gerekmez:
- G28 gönderme, BTN1'e basma (eksen 450 mm boyunca anahtar arar, uca dayanır).
- Taşıyıcıyı elle ortaya getirip `G92 X210 Y180` ile konumu ver.
- `G1 X250 F600` = 40 mm = motor 1 tur; `M3`/`M5` kalem; `M280 S<açı>` servo.

## Değerler nerede tutuluyor

PIC ile Arduino'nun sabitleri aynı tutuluyor. Biri değişirse öbürü de
değişmeli:

| Değer | PIC | Arduino |
|---|---|---|
| Alan (420 × 360 mm), adım/mm, sıfırlama | `firmware_css/inc/config.h` | `arduino_common/include/board.h` |
| Hız, ivme, protokol sabitleri | `firmware_css/inc/config.h`, `src/gcode.c` | `arduino_plotter/include/plotter.h` |
| Servo darbeleri | `firmware_css/inc/config.h` | `arduino_common/include/board.h` |
| Pinler | şema (RD4 EN, RB0/RB1 anahtar, ...) | `arduino_common/include/board.h` |

## Derleme

- **PIC:** CCS C ile `firmware_css/ccs/main.ccspjt`; komut satırından
  `ccsc.exe +FM +DF main.c` (`firmware_css/ccs` içinde). Çıktı `main.hex`
  (git'e eklenmez).
- **Arduino:** PlatformIO. İlgili klasörde `pio run -t upload`.
  `arduino_plotter` için bilgisayarda donanımsız bir karşılaştırma testi de
  var: [`arduino_plotter/README.md`](arduino_plotter/README.md#donanımsız-test).
