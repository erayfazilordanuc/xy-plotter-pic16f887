# Test listesi

Üç bölüm var, sırayla yapın. Bir adım tutmazsa orada durun; sonrakiler onun üstüne
kurulu.

> **Limit anahtarları takılı değilse G28 yapmayın** (Sıfırla düğmesi, karttaki BTN1,
> `01`, `03` ve `05` örnekleri). Makine anahtarı ararken uca dayanır. Onun yerine
> taşıyıcıyı elle ortaya itip **Konumu tanımla → Alanın ortasında** deyin.

## 1. Kartsız (10 dakika)

Port: **Sanal cihaz**.

| # | Yap | Olması gereken |
|---|---|---|
| 1 | Bağlan → Sıfırla → birkaç yön oku | 3B görünümde makine hareket eder |
| 2 | Aç → `01_kare_daire` → Gönder | "✓ Bitti" |
| 3 | `03_spiral_uzun` → Gönder → Duraklat → yön oku → Devam → Durdur | Kaldığı yerden sürer; durunca kalem kalkar |
| 4 | `05_err_testi` → Yine de gönder | 11. satırda ERR 4 ile durur, kalem kalkar |
| 5 | Aç → `07_cicek.svg` → Dosya kartına aç → ▶ | Çiçek önizlemede çizilir |
| 6 | Çizim sayfası → bir şekil ve yazı → Gönderime hazırla → Gönder | Çizdiğin şey 3B'de çıkar |

## 2. Kart, kalemsiz

Motor kablolarını enerji varken takıp çıkarmayın.

| # | Yap | Olması gereken |
|---|---|---|
| 1 | Enerji ver, 5 V hattını ölç | 5,0 V; hiçbir şey ısınmıyor |
| 2 | USB-TTL'yi tak → portu seç → Bağlan | Terminalde M114 ve konum |
| 3 | Kalem aşağı / Kalem yukarı | Servo iki yöne gider |
| 4 | Anahtarlar düğmesi; her anahtarı elle basılı tutup yeniden sor | Basılan X ya da Y dolu daire olur |
| 5 | Konumu tanımla → Alanın ortasında → X+ 10 mm, Y+ 10 mm | Ekrandaki yönle aynı. Tersse motorun bir bobin çiftini çevir (enerji kapalıyken) |
| 6 | X+ 50 mm, cetvelle ölç; aynısı Y için | 50 mm (yarısı ya da iki katıysa MS1–MS3 bağlantısı) |
| 7 | Sıfırla, eliniz güç anahtarında | Önce X, sonra Y anahtarını bulur, (0, 0)'da durur. Anahtardan uzaklaşıyorsa gücü kesin |

## 3. Kalemle

| # | Yap | Olması gereken |
|---|---|---|
| 1 | `01_kare_daire` | Kare 60 × 60 mm, daire Ø 60 mm |
| 2 | `03_spiral_uzun`, ortada Duraklat → yön oku → Devam | İz kaldığı yerden, kaymadan sürer |
| 3 | `05_err_testi` → Yine de gönder | Kalem gerçekten kalkar |
| 4 | `07_cicek.svg`, %100 | Çerçeve 116 × 116 mm |
| 5 | Gönderirken USB'yi çek | Uygulama donmaz, "bağlantı koptu" der. Kart son satırı bitirip durur |

Kart yoksa 2. ve 3. bölüm Arduino Uno ile de yapılır
([`firmware/arduino_plotter`](../../../firmware/arduino_plotter)). Motoru, servoyu ve
anahtarları tek tek denemek için [`arduino_test`](../../../firmware/arduino_test).

## Sonuçlar

| Bölüm | Tarih | Sonuç |
|---|---|---|
| 1. Kartsız | 13.12.2026 | Geçti (sanal cihaz ve otomatik testler) |
| 2. Kart, kalemsiz | Aralık 2026 | Geçti (1–7 hepsi, lehimli pertinaks kartla) |
| 3. Kalemle | Aralık 2026 | 1–4 geçti; 5 (gönderirken USB'yi çekme) denenmedi. Jüpiter dahil G-code ve SVG çizimleri kağıda çizildi ([demo](../../../docs/media/jupiter_drawing_demo.mp4)) |
