# XY Plotter Kontrol: masaüstü uygulaması

PIC16F887 tabanlı XY plottera PC'den UART üzerinden komut ve çizim gönderen
Windows uygulaması. Python + PySide6 (Qt) + pyserial ile yazıldı.

Firmware ile konuştuğu dil [docs/protocol.md](../../docs/protocol.md) dosyasında
tanımlı (firmware sürümü **B12**).

## Durum

| Aşama | İçerik | Durum |
|---|---|---|
| 1 | Bağlantı, ham terminal, hızlı butonlar, elle hareket (jog), sanal cihaz | ✅ tamamlandı |
| 2 | G-code dosyası gönderme (ilerleme, süre, duraklat/durdur, hata, zaman aşımı) | ⏳ |
| 3 | Önizleme (yol planı, çalışma alanı, sınır uyarısı, süre) | ⏳ |
| 4 | Uygulama içinde çizim (serbest, çizgi, dikdörtgen, daire, yazı; RDP) | ⏳ |
| 5 | SVG içe aktarma (vpype + vpype-gcode) | ⏳ |
| 6 | Resimden G-code (sonraki sürüm; şimdilik DrawingBotV3 ile) | ⏳ |

## Ekran görüntüsü

![Ana pencere: sanal cihaza bağlı, G28 ve jog sonrası](docs/screenshots/stage1-main.png)

## Kurulum

Gerekenler: Windows 10/11, Python 3.11–3.13 (vpype 3.14'ü desteklemiyor).

```powershell
cd software\desktop
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
```

## Çalıştırma

```powershell
.venv\Scripts\python -m xyplotter
```

İlk açılışta makine ayarları `%APPDATA%\xyplotter\machine.toml` dosyasına
varsayılan değerlerle yazılır. Varsayılanlar firmware B12 ile aynıdır:
- çalışma alanı X 420 × Y 360 mm
- 9600 baud
- hızlar ve ivme

Dosyayı **Ayarlar → Makine ayar dosyasını aç** ile düzenleyebilirsiniz. Farklı
bir dosya kullanmak için: `python -m xyplotter --config yol\machine.toml`.

## Kullanım (aşama 1)

1. **Port** listesinden plotterın COM portunu seçin. Port görünmüyorsa
   **Yenile**'ye basın. Baud 9600 kalmalı. Ardından **Bağlan**'a basın.
   Uygulama bağlanınca `M114` ile firmware'in bildiği konumu okur.
2. **Terminal:** alttaki kutuya komut yazıp Enter'a basın (`G1 X10 Y20 F1500`).
   Yukarı/aşağı ok tuşları önceki komutları getirir. Renkler:

   | Renk | Anlamı |
   |---|---|
   | Mavi | Gönderilen satır |
   | Yeşil | `ok` |
   | Kırmızı | `ERR n` ve açıklaması |
   | Camgöbeği | Bilgi satırı (`T=`, konum) |
   | Mor (◆) | Karttan kendiliğinden gelen satır (buton, açılış mesajı) |
   | Turuncu | Uyarı |

   Echo varsayılan olarak gizlidir, **Echo'yu göster** ile açılır.
3. **Hızlı komutlar:** G28, M3, M5, M114, M119, M17, M18. Her butonun üzerinde
   açıklaması var.
4. **Elle hareket:** adım boyunu (0,1 / 1 / 10 / 50 mm) ve hızı seçip yön
   butonlarına basın.
   - Hedef çalışma alanının dışına düşerse kenara kırpılır.
   - Açılışta konum bilinmez ve firmware o noktayı (0, 0) sayar. Bu yüzden önce
     **G28** yapın ya da **Konumu tanımla** menüsünden G92 verin. Yoksa eksi
     yöne gidilemez (firmware ERR 4 verir).
5. Donanım yoksa port listesinden **Sanal cihaz**'ı seçin. Bilgisayarda firmware
   B12'yi taklit eden bir cihaz çalışır (aşağıda "Gerçek donanım olmadan").

### Uygulamanın uyguladığı protokol kuralları

Ayrıntılar [docs/protocol.md](../../docs/protocol.md) dosyasında.

- Aynı anda yalnızca **tek satır** gönderilir; `ok`/`ERR` gelmeden yenisi
  gitmez. Firmware'in alım tamponu yalnızca 31 bayt.
- Bir `ok`, ancak gönderilen satırın echo'su görüldükten sonra o satıra ait
  sayılır. Karttaki butonların ürettiği satırlar böylece karışmaz.
- Satırlar `\r` ile biter ve en fazla 30 karakterdir. Sayılar en fazla 2
  ondalıkla, üssüz yazılır.
- **Zaman aşımı satır başına hesaplanır:** tahmini süre × 1,5 + 2 s + seri hat
  süresi. M114 için ~2 s, uzun bir çizgi için birkaç saniye, G28 için ~150 s.
  Katsayılar `machine.toml` dosyasının `[stream]` bölümünde.

## Mimari

```mermaid
flowchart TB
    UI["ui (PySide6)<br/>ana pencere, terminal, jog, Hakkında"]
    C["controller (Qt köprüsü)<br/>thread → ana thread, makine durumu, jog hedefi, zaman aşımı"]
    S["streamer<br/>tek satırlık kuyruk, durum makinesi"]
    P["protocol<br/>satır biçimi, echo ayıklama, ok/ERR, hata kodları"]
    T["transport<br/>SerialTransport (pyserial, okuma/yazma thread'leri) · MockTransport"]
    G["gcode (saf fonksiyonlar)<br/>ayrıştırma, makine durumu, süre tahmini"]
    M["mock_device<br/>firmware B12 taklidi"]
    HW[("PIC16F887<br/>firmware B12")]

    UI --> C --> S --> P
    C --> T
    S -. "write(bytes)" .-> T
    T -- "seri port" --> HW
    T -- "sanal" --> M
    C --> G
    M --> G
```

| Modül | Görevi | Qt'ye bağlı mı |
|---|---|---|
| [xyplotter/protocol.py](xyplotter/protocol.py) | Firmware'e özgü her şey: satır biçimi, echo, cevaplar, hata kodları. Protokol değişirse yalnızca bu dosya değişir. | Hayır |
| [xyplotter/transport/](xyplotter/transport/) | Bayt taşıyan bağlantılar. Okuma ayrı thread'de yapılır. Bluetooth (HC-05) da bir COM portu olduğu için `SerialTransport` ile çalışır. HM-10 (BLE) için aynı arayüzle yeni bir sınıf yazılabilir. | Hayır |
| [xyplotter/streamer.py](xyplotter/streamer.py) | Gönderim kuyruğu ve durum makinesi: bağlı değil / hazır / çalışıyor / duraklatıldı / hata. | Hayır |
| [xyplotter/gcode/](xyplotter/gcode/) | Ayrıştırma, makine durumu, firmware'in hız profiliyle süre tahmini. | Hayır |
| [xyplotter/mock_device.py](xyplotter/mock_device.py) | Firmware B12 taklidi: echo, ok/ERR, sınırlar, 31 baytlık tampon, butonlar, demo. Süreler firmware'in tik döngüsüyle hesaplanır. | Hayır |
| [xyplotter/controller.py](xyplotter/controller.py) | Arayüz ile alt katmanlar arasındaki köprü. | Evet |
| [xyplotter/ui/](xyplotter/ui/) | PySide6 pencereleri. Görünüm (renkler, köşeler, oklar) tek yerde: [theme.py](xyplotter/ui/theme.py). | Evet |
| [xyplotter/config.py](xyplotter/config.py) | Makine ayarları (TOML). | Hayır |

Thread düzeni: seri port okuma ve yazma thread'lerinde çalışır. Gelen baytlar
bir Qt sinyaliyle ana thread'e taşınır. Satıra bölme, echo ayıklama ve kuyruk
yalnızca ana thread'de çalıştığı için kilit gerekmez. 9600 baud saniyede ~1 KB
demek; bu yük arayüzü yavaşlatmaz.

## Testler

```powershell
.venv\Scripts\python -m pytest
```

| Dosya | Ne sınanıyor |
|---|---|
| `tests/test_protocol.py` | Sayı yazımı, satır kontrolü, baytları satıra bölme, cevap ayrıştırma, echo/yabancı satır ayrımı |
| `tests/test_gcode.py` | Ayrıştırıcı, makine durumu, süre tahmini. Süre tahmini iki bağımsız kaynağa karşı sınanır: `simulation/plotter_sim.py` sonuçları ve firmware'in tik tik modeli. |
| `tests/test_mock_device.py` | Sahte cihazın firmware gibi davranması: hata kodları, uzun satır, sayı kesme, G28, yay sınırı, butonlar, demo |
| `tests/test_streamer.py` | Tek satır kuralı, butondan araya giren satırlar, iş akışı, ERR'de durma, zaman aşımı, duraklat/devam, durdur + M5 |
| `tests/test_controller.py` | Bağlanınca konum okuma, jog ve alan kırpma, hata metinleri, buton takibi, ana pencere duman testi (ekransız) |

## Gerçek donanım olmadan

### 1. Sanal cihaz (en hızlı yol)

Port listesindeki **Sanal cihaz** seçeneği, firmware B12'nin davranışını Python'da
taklit eder ([xyplotter/mock_device.py](xyplotter/mock_device.py)). Hareketler
gerçek süreleri kadar sürer. Testler de bu cihazla çalışır.

Sanal cihaz firmware'in **mantığını** taklit eder: hangi satıra hangi cevabın
geldiğini ve ne kadar süreceğini. PIC'in kendisini taklit etmez. Derlenmiş
hex'teki bir derleyici hatası, kesme zamanlaması, adım kaçırma ya da servo
davranışı sanal cihazda görünmez. Bunlar için Proteus ve gerçek donanım
gerekir.

### 2. Proteus + sanal COM port çifti (gerçek hex ile)

Proteus derlenmiş `main.cof`/`main.hex` dosyasını simüle edilmiş PIC'te
çalıştırır. Uygulama ona sanal bir COM port çifti üzerinden bağlanır:

```
[Uygulama] ⇄ COM11 ═══ com0com ═══ COM10 ⇄ [Proteus COMPIM] ⇄ [PIC RC6/RC7]
```

> Aşağıdaki adımlar Proteus ve com0com'un genel kullanımına göre yazıldı. Bu
> projenin Proteus dosyası repoda olmadığı için **doğrulanmadı**.

1. **com0com'u kurun.** Windows 10/11'de imzalı sürümü seçin (2.2.2.0
   "signed"). İmzasız sürümler Güvenli Önyükleme açıkken yüklenmeyebilir.
2. **Port çifti oluşturun.** Proteus COMPIM yalnızca `COMx` adlı portları
   görür. Yönetici olarak açılan com0com komut satırında (`setupc.exe`):
   ```
   install PortName=COM10 PortName=COM11
   ```
   Kullanılmayan iki numara seçin. Aygıt Yöneticisi'nde "com0com - serial port
   emulator" altında görünmeleri gerekir.
3. **Proteus'ta:**
   - Şemaya **COMPIM** ekleyin.
   - Bağlantılar: COMPIM'in **TXD** ucu → PIC **RC7/RX**; PIC **RC6/TX** →
     COMPIM'in **RXD** ucu. Simülasyonda MAX232 ya da USB-TTL gerekmez, COMPIM
     lojik seviyede çalışır.
   - COMPIM özellikleri: Physical Port = `COM10`, Physical Baud Rate = `9600`,
     Data Bits = 8, Parity = NONE, Stop Bits = 1, Virtual Baud Rate = `9600`.
   - PIC16F887 özellikleri: Program File =
     `firmware/firmware_css/ccs/main.cof` (ya da `main.hex`), Processor Clock
     Frequency = `20MHz`.
4. Simülasyonu başlatın. Uygulamada port olarak **COM11**'i seçip **Bağlan**'a
   basın.
   - Açılış mesajı (`XY Plotter B12 hazir`) simülasyonun başında gelir.
     Uygulama sonradan bağlandıysa görünmez; uygulama bağlanınca M114 gönderir.
5. Proteus ağır bir devrede gerçek zamandan yavaş çalışabilir. Firmware süreyi
   kendi saatiyle ölçer, uygulama ise duvar saatiyle bekler. Zaman aşımı
   uyarıları alırsanız `machine.toml` dosyasında `[stream] timeout_factor`
   değerini büyütün (örneğin 5).

## Kullanılan kütüphaneler ve lisansları

| Kütüphane | Ne için | Lisans |
|---|---|---|
| [PySide6-Essentials](https://pypi.org/project/PySide6-Essentials/) (Qt for Python) | Arayüz. Tam PySide6 yerine yalnızca temel modüller (QtCore, QtGui, QtWidgets); indirme ve exe daha küçük | LGPLv3 / GPLv2 / GPLv3 (biz LGPLv3 koşullarıyla kullanıyoruz) |
| [pyserial](https://github.com/pyserial/pyserial) | Seri port | BSD |
| [pytest](https://pytest.org) | Testler (yalnızca geliştirme) | MIT |

Sonraki aşamalarda eklenecekler: vpype (MIT), vpype-gcode (MIT), PyInstaller
(GPL, bootloader istisnasıyla; üretilen exe'nin lisansını etkilemez).
Bu projeye GPL lisanslı koddan parça alınmadı.

Fikir ve yapı için incelenen projeler (kod alınmadı; iki projenin de lisans
dosyası yok):
- [somebox/plotter](https://github.com/somebox/plotter): Marlin'e seri konsol, sınır kontrolü
- [DoESLiverpool/mcgraw](https://github.com/DoESLiverpool/mcgraw): vpype ile SVG → G-code, seri gönderici
