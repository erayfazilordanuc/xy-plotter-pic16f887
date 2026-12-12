# Test planı: her aşama için üç yol

Her aşama üç ayrı yoldan denenebilir. Uygulama üçünde de aynı komutları
gönderir ve aynı cevapları bekler:

| Yol | Ne gerekiyor | Neyi gösterir |
|---|---|---|
| **Sanal cihaz** | Hiçbir şey. Port listesinde "Sanal cihaz (donanımsız deneme)" | Uygulamanın mantığı, arayüz, hata durumları |
| **PIC** | PIC kartı + `firmware/firmware_css` (main.hex), USB-TTL | Asıl hedef |
| **Arduino** | Uno + `firmware/arduino_plotter`, USB kablosu | PIC yokken gerçek motor ve servo |

Proteus (COMPIM + com0com) PIC yolunun donanımsız hali: aynı hex, sanal seri
port.

Kartlar için önce donanımın kendisi doğrulanmalı. Motor yönü, 1 tur = 3200
adım ve servo değerleri `firmware/arduino_test` ile ölçülür
(`firmware/arduino_test/README.md`, "Test sırası"). Bunlar doğru değilse
uygulamadaki hatalar yanıltıcı olur.

## Limit anahtarları takılı değilse

PIC ve Arduino plotter firmware'leri anahtarları yalnızca G28 sırasında okur.
Anahtarsız da çalışılır:

1. **Sıfırla (G28) düğmesine ve karttaki BTN1'e basma.** Eksen anahtarı 450 mm
   boyunca arar, mekanik uca dayanır, sonunda `ERR 5` gelir.
2. Motorları serbest bırak (M18), taşıyıcıyı elle alanın ortasına it.
3. Konum kartındaki ⌖ menüsünden **"Burası alanın ortası (210, 180) — G92"**.
4. Artık elle hareket ve G1 komutları iki yöne de çalışır. `G1 X250 F600`
   tam 40 mm = motor 1 tur.

## Aşama 1: bağlantı, terminal, hızlı düğmeler, elle hareket

Sanal cihazla şimdi, kartla donanım gelince aynı liste.

### Bağlantı

| Dene | Beklenen |
|---|---|
| Bağlan | Terminalde `XY Plotter B12 hazir`, durum "Hazır" |
| Bağlıyken Bağlantıyı kes, tekrar bağlan | Aynı; eski komutlar kalmaz |
| Yanlış baud (kartla: 115200) | Anlamsız karakter ya da hiç cevap yok. Uygulama zaman aşımıyla uyarır, donmaz |
| Kart bağlıyken USB kablosunu çek (kartla) | Bağlantı koptu uyarısı, uygulama donmaz, tekrar bağlanılabilir |
| Arduino: bağlanır bağlanmaz M114 | Kart resetlendiği için cevap gecikir; açılış mesajından sonra M114 tekrar gönderilir (terminalde not düşer) |

### Hızlı düğmeler

| Dene | Beklenen |
|---|---|
| Sıfırla (G28) | Kalem kalkar, X sonra Y anahtarı arar. Bitince konum 0,00 / 0,00, "Sıfır: G28" |
| Kalem aşağı / yukarı | Etiket değişir, `ok`. Aynı düğmeye iki kez basınca ikincisi beklemeden `ok` |
| Konumu sor (M114) | `X:.. Y:..` satırı, konum kartı güncellenir |
| Anahtarlar (M119) | `X_MIN:0 Y_MIN:0 ...`. Kartla: anahtara elle basıp tekrar sor, 1 olmalı |
| Motorları kilitle / Serbest bırak | Kartla: M17'de mil elle dönmez, M18'de döner |

### Elle hareket

| Dene | Beklenen |
|---|---|
| Adım 10, X+ | 10 mm gider; terminalde `T=... ms`, konum güncellenir |
| 0,1 / 1 / 10 / 100 mm adımları | Her biri kendi kadar. Kartla cetvelle 100 mm ölç |
| Sıfır yokken X− | Uyarı (konum bilinmiyor), alan dışına çıkmaz |
| Kenardayken dışarı doğru | "Kenardasınız" uyarısı ya da hedef kenara kırpılır; `ERR 4` gelmez |
| Hız kutusunu 300 ve 3000 yap, 100 mm git | `T=` süresi değişir (300'de ~20 s, 3000'de ~2 s) |
| Hareket sürerken birkaç kez daha bas | En fazla bir jog sıraya girer, fazlası için "Önceki hareket bitmedi" uyarısı; uyarı tekrarlanırsa tek satırda (×N) |
| G28 sürerken jog'a bas | "Sıfırlama (G28) sürüyor" uyarısı; G28 bitince hiçbir hareket kendiliğinden çalışmaz |
| G28 beklerken terminal | Satırın yanında noktalar gidip gelir (. .. ... ..), 1 s'den sonra geçen süre artar |
| Ayarlar → Koyu temaya geç (ya da sağ üstteki ay ikonu) | Bütün pencere koyu olur; uygulama kapatılıp açılınca koyu kalır |
| ⌖ menüsü → (0, 0) / alanın ortası | Konum o değere geçer, "Sıfır: G92" |

### Terminal

| Dene | Beklenen |
|---|---|
| `G1 X100 Y50 F1500` | Basit görünümde satırın yanında "… → ✓ N ms" |
| `G1 X500` | ✗ ERR 4 (alan dışı) |
| `G7`, `M999` | ✗ ERR 1 |
| `G1 X12345678901234567890123456789` (31 karakterden uzun) | Uygulama göndermeden uyarır |
| `g1 x10 y10` (küçük harf) | Çalışır |
| ↑ / ↓ tuşları | Komut geçmişi |
| Görünüm: Basit / Ayrıntılı / Ham | Aynı kayıt üç biçimde; Ham'da cihazdan gelen her şey olduğu gibi |
| `G2 X60 Y10 I10 J0` (X40 Y10'dan) | Yarım daire, ✓ |
| `M800` | Demo: birkaç satır kendiliğinden gelir, "DEMO son" |

## Aşama 2: dosya gönderimi (henüz yazılmadı)

Planlanan denemeler (üç yolda da aynı):
- Küçük bir G-code dosyası (kare + daire), ilerleme çubuğu, kalan süre
- Duraklat / devam et; Durdur → kuyruk temizlenir, kalem kalkar (M5)
- Dosyanın ortasında hatalı satır → gönderim durur, satır numarası gösterilir
- Uzun dosya (birkaç bin satır), kopmadan biter
- Kartla: gönderim sürerken kabloyu çek → uygulama durur, donmaz

## Sonraki aşamalar

3 (önizleme), 4 (uygulamada çizim) ve 5 (SVG) aynı dosya gönderimini
kullanır. Kartla denemeleri aşama 2'nin listesiyle aynıdır, ek olarak çizimin
kağıtta ölçüsü kontrol edilir.
