# XY Plotter (PIC16F887)

PIC16F887 ile kalemle çizim yapan iki eksenli bir makine. Firmware CCS C ile,
Windows masaüstü uygulaması Python ile yazıldı. Mikroişlemciler dersi (MKT3811) projesi.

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

Uygulama çizimi G-code satırlarına çevirir ve USB-TTL dönüştürücüyle PIC'e gönderir.
PIC her satırı çizdikten sonra `ok` cevabı verir. Makine tamamen bilgisayardan
kontrol edilir, kartta buton yoktur.

## Elektronik

Kartta PIC16F887 (20 MHz), iki A4988 sürücü, iki NEMA 17 step motor, kalem için SG90
servo ve iki limit anahtarı var. 12 V besleme LM2596 ile 5 V'a düşürülüyor. Pin tablosu
ve parça listesi [elektronik sayfasında](electronics/README.md).

### Devre şeması

[![KiCad devre şeması](electronics/hardware/xy_plotter_schematic.png)](electronics/hardware/xy_plotter.pdf)

### PCB

[![PCB, üstten 3B görünüm](electronics/hardware/xy_plotter_pcb.png)](electronics/hardware/xy_plotter_pcb.pdf)

97 × 80 mm, iki katmanlı kart. Motor ve limit kabloları JST-XH konnektörlere girer,
modüller ve PIC sökülebilir. KiCad 9 dosyaları ve Gerber
[`electronics/hardware/`](electronics/hardware) klasöründe,
[ayrıntılar](electronics/README.md#pcb).

### Pertinaks

Kalıcı devre 56 × 25 delikli (yaklaşık 14,5 × 6,5 cm) bir pertinaksa kuruluyor. DC
jaktan motor bağlantılarına kadar her şey kartın üzerinde. A4988'ler ve LM2596 modülü
dişi header'lara takılıyor.

[![PIC16F887 pertinaks yerleşimi](electronics/assembly/pic_perfboard.png)](electronics/assembly/pic_perfboard.pdf)

Görsele tıklayınca PDF açılır. İlk sayfada yerleşim ve kablo renkleri, ikinci sayfada
delik delik bağlantı listesi var.

### Breadboard

İlk denemeler breadboard'da yapıldı: önce Arduino Uno ile, sonra PIC16F887 ile.

| Arduino Uno | PIC16F887 |
|---|---|
| [![Arduino Uno ile breadboard deneme düzeni](electronics/assembly/arduino_breadboard.png)](electronics/assembly/arduino_breadboard.pdf) | [![PIC16F887 breadboard bağlantı şeması](electronics/assembly/pic_breadboard.png)](electronics/assembly/pic_breadboard.pdf) |

### Simülasyon

[![Proteus simülasyonu: firmware komutlara cevap veriyor, sayaçlar adımları sayıyor](electronics/pic_simulation/proteus_b12.png)](electronics/README.md#proteus)

Firmware Proteus'ta test edildi: hareket, yay, kalem, sınır hatası ve G28 sıfırlama.

## Firmware

Düz çizgi (G0/G1), yay (G2/G3), sıfırlama (G28), ivme rampası, çalışma alanı sınırı ve
hata kodları destekleniyor. Program belleğinin %98'i dolu.
[Ayrıntılar](firmware/README.md) · [Seri protokol](docs/protocol.md)

## Uygulama

Uygulama G-code ve SVG dosyalarını açar. İçinde çizim yapılabilir, yazı eklenebilir;
3B önizleme gösterir, gönderim duraklatılıp durdurulabilir. Firmware'i taklit eden sanal
cihaz sayesinde donanım olmadan da denenebilir. Kurulum, kullanım, mimari ve testler
[uygulama sayfasında](software/desktop/README.md).

Hemen denemek için (Windows, Python 3.11–3.13):

```powershell
cd software\desktop
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m xyplotter
```

Port listesinden **Sanal cihaz**'ı seçip **Bağlan**'a basın, ardından **Aç** ile
`examples/` klasöründen bir dosya gönderin.

## Mekanik

Mekanik, DIY Machines'in
[Super Easy 3D Printed Arduino CNC Drawing Machine](https://www.youtube.com/watch?v=XYqx5wg4oLU)
videosundan esinlenerek kuruldu. 3B baskı parçaları onların tasarımıdır
([Printables](https://www.printables.com/model/94363), CC BY). Firmware, protokol,
elektronik ve uygulama bu projeye aittir. Parçalar ve elektronik kutusu
[`mechanics/`](mechanics) klasöründe.

## Durum

Uygulama sanal cihazla, firmware Proteus'ta test edildi; **gerçek makinede henüz
denenmedi** ([test listesi](software/desktop/docs/test-plan.md)). Telefondan çizim (ESP32)
[ileride eklenecek](electronics/README.md#sonra-eklenecek-esp32-ile-telefondan-çizim).

## Lisans

[MIT](LICENSE). Mekanik parçalar tasarımcılarına aittir ([ayrıntı](mechanics/README.md)).
Kütüphane lisansları [uygulamanın README'sinde](software/desktop/README.md#kullanılan-kütüphaneler-ve-lisansları).
