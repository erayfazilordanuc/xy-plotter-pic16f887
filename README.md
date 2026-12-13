# XY Plotter (PIC16F887)

Kalemle çizim yapan iki eksenli bir makine: PIC16F887 üzerinde çalışan kendi
firmware'i, onun seri protokolü ve Windows için masaüstü uygulaması.
Mikroişlemciler dersi projesi (MKT3811).

![Masaüstü uygulaması: dosya gönderilirken 3B canlı görünüm](software/desktop/docs/screenshots/app-live.png)

```mermaid
flowchart LR
    PC["Masaüstü uygulaması<br/>Python + PySide6"] <-- "UART 9600<br/>G-code satırı / ok, ERR" --> PIC["PIC16F887, 20 MHz<br/>CCS C"]
    PIC -- "STEP / DIR" --> DRV["2 × A4988<br/>1/16 mikro adım"] --> M["2 × NEMA17<br/>GT2 kayış, 80 adım/mm"]
    PIC -- "PWM" --> S["SG90<br/>kalem"]
    L["2 limit anahtarı<br/>2 buton"] --> PIC
```

## Neler yapıyor

**Firmware:** G0/G1 çizgi, G2/G3 yay, G28 sıfırlama, hızlanma ve yavaşlama rampası,
servo ile kalem, çalışma alanı sınırı (420 × 360 mm), hata kodları. ROM'un %98'i dolu
(8065 / 8192 kelime).

**Masaüstü uygulaması:** G-code ve SVG açma, uygulama içinde çizim ve yazı, 3B
önizleme ve canlı görünüm, duraklat/devam/durdur, elle hareket. Donanım olmadan
denemek için firmware'i taklit eden bir sanal cihazı var.

## Durum

| Bölüm | Durum |
|---|---|
| Masaüstü uygulaması | Tamamlandı. Otomatik testleri geçiyor, sanal cihazla denendi; **gerçek kartla denenmedi** |
| PIC firmware'i (B12) | Derleniyor. Bir önceki sürüm (B11) Proteus'ta denendi; **gerçek kartta denenmedi** |
| Elektronik | Şema Rev 0.2; kurulmadan önce [iki düzeltme](electronics/README.md#kurmadan-önce-düzeltilecekler-rev-02) gerekiyor |
| Mekanik | Yapım aşamasında, dosyaları henüz repoda değil |

## Klasörler

| Klasör | İçerik |
|---|---|
| [`software/desktop/`](software/desktop) | Masaüstü uygulaması: kurulum, kullanım, mimari, testler, exe üretimi |
| [`firmware/`](firmware) | PIC firmware'i (CCS C); Arduino Uno'ya taşınmış hali ve donanım deneme menüsü |
| [`docs/protocol.md`](docs/protocol.md) | Seri protokol: komutlar, cevaplar, hata kodları, sınırlar |
| [`electronics/`](electronics) | KiCad şeması, parça listesi, Proteus projesi |
| [`simulation/`](simulation) | Hareket hesabının Python ve MATLAB modeli |

## Hemen denemek için

Donanım gerekmez (Windows, Python 3.11–3.13):

```powershell
cd software\desktop
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m xyplotter
```

Port listesinden **Sanal cihaz**'ı seçip **Bağlan**'a basın, sonra **Aç** ile
`examples/` klasöründen bir dosya gönderin. Python'suz tek dosyalık sürümün nasıl
üretildiği [uygulamanın README'sinde](software/desktop/README.md#paketleme-tek-dosyalık-exe).

Kartı bağlamadan önce: [deneme planı](software/desktop/docs/test-plan.md).

## Lisans

[MIT](LICENSE). Uygulamanın kullandığı kütüphanelerin lisansları
[ayrıca listelendi](software/desktop/README.md#kullanılan-kütüphaneler-ve-lisansları).
Makinenin düzeni için DIY Machines'in "Super Easy 3D Printed Arduino CNC Drawing
Machine" videosu örnek alınıyor; firmware ve uygulama sıfırdan yazıldı.
