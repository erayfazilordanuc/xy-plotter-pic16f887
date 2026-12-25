# XY Plotter: PIC16F887 tabanlı çizim makinesi

Kalemle kağıda, 200 × 200 mm'lik bir alana çizim yapan iki eksenli bir makine. Firmware CCS C ile, Windows
masaüstü uygulaması Python ile yazıldı. YTÜ Mekatronik Mühendisliği, MKT3811 Mikroişlemciler dersi projesi.

> **English summary.** A two-axis pen plotter that draws on paper in a 200 × 200 mm area, built for the
> Microprocessors course (MKT3811) at Yıldız Technical University. A PIC16F887 at 20 MHz
> runs firmware written in CCS C: it receives G-code over UART into an interrupt-driven
> ring buffer, steps two NEMA 17 motors through A4988 drivers from a Timer2 interrupt
> (Bresenham line drawing, acceleration ramps) and drives the SG90 pen servo with
> Timer1 + CCP1. A Windows desktop app (Python, PySide6) sends G-code and SVG files line
> by line, previews the job in 3D, has a virtual device that mimics the firmware, and
> takes photos or sketches from a phone through a QR code. The machine runs on a soldered
> perfboard; a two-layer KiCad PCB with Gerbers is included too. The docs are in Turkish.

## Demo

<p align="center">
  <a href="docs/media/xy_plotter_demo.mp4"><img src="docs/media/xy_plotter_demo.webp" width="75%" alt="Tanıtım videosundan kesitler: takım, uygulama ve makine yan yana, takım çizimi ve çizimin gerçek fotoğrafa dönüşmesi"></a>
  <br>
  <a href="docs/media/xy_plotter_demo.mp4">Videonun tamamı (1 dk 46 sn)</a>
</p>

<table>
  <tr>
    <td align="center"><img src="docs/media/plotter_front.jpg" width="420" alt="Makine: X rayı, kalem kolu, arkada kontrol kartı"><br><sub>Makine</sub></td>
    <td align="center"><img src="electronics/assembly/perfboard_photo_power_side.jpg" width="420" alt="Lehimli kontrol kartı: PIC16F887, iki A4988 sürücü, LM2596 regülatör"><br><sub>Kontrol kartı (pertinaks)</sub></td>
  </tr>
</table>

<table>
  <tr>
    <td align="center"><img src="software/desktop/docs/screenshots/phone-photo.png" width="170" alt="Telefon sayfası: Jüpiter fotoğrafı, arka plan silindi, kırmızı çizgiler kalemin geçeceği yerler"><br><sub>1. Telefon: fotoğraf çizgiye çevrilir</sub></td>
    <td align="center"><img src="software/desktop/docs/screenshots/phone-paper.png" width="170" alt="Telefon sayfası: Jüpiter çiziminin kağıttaki hali, süre ve çizgi uzunluğu"><br><sub>2. Telefon: kağıttaki son hali</sub></td>
    <td align="center"><img src="software/desktop/docs/screenshots/app-live.png" width="450" alt="Masaüstü uygulaması: telefondan gelen Jüpiter çizimi gönderiliyor, %40'ı çizildi, 3B canlı görünüm"><br><sub>3. Masaüstü: Jüpiter çiziliyor (%40), 3B canlı görünüm</sub></td>
  </tr>
</table>

<table>
  <tr>
    <td align="center"><img src="docs/media/solar_system_drawing.jpg" height="300" alt="Kağıttaki güneş sistemi çizimi"><br><sub>Güneş sistemi: <a href="docs/media/solar_system_drawing.mp4">çekim</a>, <a href="docs/media/solar_system_drawing_screen.mp4">ekran kaydı</a></sub></td>
    <td align="center"><img src="docs/media/team_drawing.jpg" height="300" alt="Kağıttaki takım ve YTÜ logosu çizimi"><br><sub>Takım ve YTÜ logosu: <a href="docs/media/team_drawing.mp4">çekim</a>, <a href="docs/media/team_drawing_screen.mp4">ekran kaydı</a></sub></td>
  </tr>
</table>

## Takım

[Eray Fazıl Ordanuç](https://github.com/erayfazilordanuc) ·
[Eren Tecimoglu](https://github.com/ErenTecimoglu) ·
[Hasan Bilir](https://github.com/HasanBilirr) ·
[Alperen Oktay](https://github.com/Alper2929)

## Nasıl çalışır

```mermaid
flowchart LR
    PC["Uygulama<br/>Python + PySide6"] <-- "UART 9600<br/>G-code / ok, ERR" --> PIC["PIC16F887<br/>CCS C"] --> M["Motorlar ve kalem"]
```

Uygulama çizimi G-code satırlarına çevirir ve USB-TTL dönüştürücüyle PIC'e gönderir.
PIC her satırı çizdikten sonra `ok` cevabı verir. Makine tamamen bilgisayardan
kontrol edilir, kartta buton yoktur.

## Firmware

PIC16F887 (20 MHz) için CCS C ile yazıldı: [`firmware/firmware_ccs/`](firmware/firmware_ccs).
Mikroişlemcinin birimleri şöyle kullanılıyor:

- **UART kesmesi:** gelen karakterler halka tampona alınır, motor dönerken veri kaçmaz.
- **Timer2 kesmesi (100 µs):** step motor adımları. İki eksen Bresenham ile birlikte
  yürür, adım kaçırmamak için hızlanma ve yavaşlama rampası var.
- **Timer1 + CCP1:** kalem servosu için 50 Hz, 1–2 ms darbe.

Düz çizgi (G0/G1), yay (G2/G3), sıfırlama (G28), çalışma alanı sınırı ve hata kodları
destekleniyor. Program belleğinin %98'i dolu.
[Ayrıntılar](firmware/README.md) · [Seri protokol](docs/protocol.md)

## Elektronik

Kartta PIC16F887 (20 MHz), iki A4988 sürücü, iki NEMA 17 step motor, kalem için SG90
servo ve iki limit anahtarı var. 12 V besleme LM2596 ile 5 V'a düşürülüyor. Pin tablosu
ve parça listesi [elektronik sayfasında](electronics/README.md).

[Devre şeması (PDF)](electronics/hardware/xy_plotter.pdf)

<table>
  <tr>
    <td colspan="2" align="center"><a href="electronics/assembly/pic_perfboard.pdf"><img src="electronics/assembly/pic_perfboard.png" width="830" alt="PIC16F887 pertinaks yerleşimi: parçalar ve kablolar"></a><br><sub>Pertinaks yerleşimi: makine bu kartla çalışıyor (tıklayınca PDF)</sub></td>
  </tr>
  <tr>
    <td rowspan="2" align="center"><a href="electronics/assembly/pic_breadboard.pdf"><img src="electronics/assembly/pic_breadboard.png" width="560" alt="PIC16F887 breadboard bağlantı şeması"></a><br><sub>Breadboard bağlantı şeması (PDF)</sub></td>
    <td align="center"><a href="electronics/hardware/xy_plotter_pcb.pdf"><img src="electronics/hardware/xy_plotter_pcb.png" width="250" alt="PCB, üstten 3B görünüm"></a><br><sub>PCB, 3B görünüm</sub></td>
  </tr>
  <tr>
    <td align="center"><a href="electronics/hardware/xy_plotter_pcb.pdf"><img src="electronics/hardware/xy_plotter_pcb_layout.png" width="250" alt="PCB yerleşimi: iki katman, izler ve serigrafi"></a><br><sub>PCB izleri: kırmızı üst, mavi alt katman; üstteki GND dolgusu okunsun diye çizilmedi (tam hali PDF'te)</sub></td>
  </tr>
</table>

İlk denemeler breadboard'da yapıldı: önce
[Arduino Uno ile](electronics/assembly/arduino_breadboard.pdf), sonra PIC16F887 ile.
Makine şu an lehimli pertinaks kartla çalışıyor; aynı devre iki küçük karta bölünmüş
olarak da [çizildi](electronics/assembly/pic_perfboard_2board.pdf).

PCB 90 × 70 mm, iki katmanlı. Motor, limit, servo ve USB-TTL bağlantıları normal jumper
kabloya uyan 2,54 mm pin header; her pinin adı kartın üstünde yazılı. Modüller ve PIC
sökülebilir. KiCad 9 dosyaları ve Gerber
[`electronics/hardware/`](electronics/hardware) klasöründe,
[ayrıntılar](electronics/README.md#pcb).

### Simülasyon

[![Proteus simülasyonu: firmware komutlara cevap veriyor, sayaçlar adımları sayıyor](electronics/pic_simulation/proteus_b12.png)](electronics/README.md#proteus)

Firmware Proteus'ta test edildi: hareket, yay, kalem, sınır hatası ve G28 sıfırlama.

## Uygulama

Uygulama G-code ve SVG dosyalarını açar. İçinde çizim yapılabilir, yazı eklenebilir;
3B önizleme gösterir, gönderim duraklatılıp durdurulabilir. Firmware'i taklit eden sanal
cihaz sayesinde donanım olmadan da denenebilir. Kurulum, kullanım, mimari ve testler
[uygulama sayfasında](software/desktop/README.md).

**Telefondan çizim:** aynı Wi-Fi'daki bir telefon, uygulamanın gösterdiği QR kodu okutup
fotoğraf ya da elle çizim gönderebilir; telefona uygulama kurmak gerekmez. Fotoğraf
telefonda tek kalem çizgisine çevrilir. Arka plan elle ya da otomatik silinebilir,
**Otomatik yap** seçilen süreye göre ayarı bulur; logolar vektöre çevrilir (ince çizgi tek çizgi, kalın şekil dış hattıyla). Gelen çizim masaüstünde
Çizim sayfasına eklenir, makineye gönderme yine masaüstünden başlatılır. Telefon
olmadan da olur: **Aç** ile seçilen resim aynı sayfada, bilgisayarın tarayıcısında açılır.
[Adım adım anlatım](software/desktop/README.md#telefondan-gönderme-aşama-7).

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

Makine lehimli kartla çalışıyor: uygulamadan gönderilen G-code ve SVG dosyalarını
kağıda çiziyor. Firmware ayrıca Proteus'ta, uygulama sanal cihazla test edildi
([test listesi](software/desktop/docs/test-plan.md)). Telefondan fotoğraf ya da elle çizim
bilgisayar üzerinden gönderiliyor; bilgisayarsız, ESP32 ile doğrudan gönderim
[ileride eklenecek](electronics/README.md#sonra-eklenecek-esp32-ile-telefondan-çizim).

## Lisans

[MIT](LICENSE). Mekanik parçalar tasarımcılarına aittir ([ayrıntı](mechanics/README.md)).
Kütüphane lisansları [uygulamanın README'sinde](software/desktop/README.md#kullanılan-kütüphaneler-ve-lisansları).
