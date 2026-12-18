# XY Plotter (PIC16F887)

Kalemle çizim yapan iki eksenli bir makine: PIC16F887 üzerinde çalışan kendi
firmware'i ve Windows için masaüstü uygulaması. Mikroişlemciler dersi projesi (MKT3811).

<!--
  GERÇEK MAKİNE (fotoğraf ve video). Hazır olunca:
  1) Dosyaları docs/media/ klasörüne koyun.
  2) Aşağıdaki satırları bu yorum bloğunun DIŞINA taşıyın.

## Çalışırken

![XY plotter çizim yaparken](docs/media/makine.jpg)

[▶ Çalışma videosu](YOUTUBE_BAGLANTISI)
-->

![Masaüstü uygulaması: dosya gönderilirken 3B canlı görünüm](software/desktop/docs/screenshots/app-live.png)

## Nasıl çalışır

```mermaid
flowchart LR
    PC["Uygulama<br/>Python + PySide6"] <-- "UART 9600<br/>G-code / ok, ERR" --> PIC["PIC16F887<br/>CCS C"] --> M["Motorlar ve kalem"]
```

Uygulama çizimi G-code satırlarına çevirip USB-TTL üzerinden gönderir, PIC her satırı
çizip `ok` döner. Kartta buton yok; makine PC'den sürülür.

## Elektronik

PIC16F887 (20 MHz), 2 × A4988, 2 × NEMA17, SG90 servo, 2 limit anahtarı, LM2596 ile
12 V → 5 V. [Pin tablosu ve parça listesi](electronics/README.md).

### Devre şeması

[![KiCad devre şeması](electronics/hardware/xy_plotter_schematic.png)](electronics/hardware/xy_plotter.pdf)

### PCB

Hazırlanıyor: 2 katman, 100 × 100 mm altı, JST-XH konnektörler, KiCad 9
([`electronics/hardware/`](electronics/hardware)).

<!--
  PCB HAZIR OLUNCA: görüntüyü ekleyip bu satırları yorumun DIŞINA taşıyın.
[![PCB, üstten 3B görünüm](electronics/hardware/xy_plotter_pcb.png)](electronics/hardware/xy_plotter_pcb.pdf)
-->

### Pertinaks

Kalıcı kurulum: 56 × 25 delik (~14,5 × 6,5 cm) pertinaks; DC jaktan motor uçlarına her şey
kartta, A4988'ler ve LM2596 dişi header'da.

[![PIC16F887 pertinaks yerleşimi](electronics/assembly/pic_perfboard.png)](electronics/assembly/pic_perfboard.pdf)

Resme tıklayınca PDF açılır: 1. sayfa yerleşim ve kablo renkleri, 2. sayfa delik delik
bağlantı listesi.

### Breadboard

| Arduino Uno ile deneme | PIC16F887 |
|---|---|
| [![Arduino Uno ile breadboard deneme düzeni](electronics/assembly/arduino_breadboard.png)](electronics/assembly/arduino_breadboard.pdf) | [![PIC16F887 breadboard bağlantı şeması](electronics/assembly/pic_breadboard.png)](electronics/assembly/pic_breadboard.pdf) |

### Simülasyon

[![Proteus simülasyonu: firmware komutlara cevap veriyor, sayaçlar adımları sayıyor](electronics/pic_simulation/proteus_b12.png)](electronics/README.md#proteus)

Firmware Proteus'ta denendi: hareket, yay, kalem, sınır hatası, G28 ve butonlar.

## Firmware

G0/G1 çizgi, G2/G3 yay, G28 sıfırlama, ivme rampası, alan sınırı ve hata kodları.
Program belleğinin %98'i dolu. [Ayrıntı](firmware/README.md) · [seri protokol](docs/protocol.md)

## Uygulama

G-code ve SVG açma, uygulama içinde çizim ve yazı, 3B önizleme, duraklat/durdur. Donanım
olmadan da denenebilir: firmware'i taklit eden bir sanal cihazı var.
[Kurulum, kullanım, mimari, testler](software/desktop/README.md).

Hemen denemek için (Windows, Python 3.11–3.13):

```powershell
cd software\desktop
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m xyplotter
```

Port listesinden **Sanal cihaz**'ı seçip **Bağlan**'a basın, sonra **Aç** ile
`examples/` klasöründen bir dosya gönderin.

## Mekanik

Mekaniği DIY Machines'in
[Super Easy 3D Printed Arduino CNC Drawing Machine](https://www.youtube.com/watch?v=XYqx5wg4oLU)
videosundan esinlenerek kurduk; 3B baskı parçaları onların tasarımı
([Printables](https://www.printables.com/model/94363), CC BY). Firmware, protokol,
elektronik ve uygulama bu projeye ait. Parçalar ve elektronik kutusu
[`mechanics/`](mechanics) klasöründe.

## Durum

Uygulama sanal cihazla, firmware Proteus'ta denendi; **gerçek makinede henüz denenmedi**
([test listesi](software/desktop/docs/test-plan.md)). Telefondan çizim
[sonra eklenecek](electronics/README.md#sonra-eklenecek-esp32-ile-telefondan-çizim) (ESP32).

## Lisans

[MIT](LICENSE). Mekanik parçalar tasarımcılarına aittir ([ayrıntı](mechanics/README.md));
kütüphane lisansları [uygulamanın README'sinde](software/desktop/README.md#kullanılan-kütüphaneler-ve-lisansları).
