# Örnek G-code dosyaları

Dosya göndermeyi denemek için; her dosya bir davranışı sınar. Sırası:
[test listesi](../docs/test-plan.md).

Dosyalar [tools/make_examples.py](../tools/make_examples.py) ile üretilir;
değiştirmek için betiği düzenleyip yeniden çalıştırın:

```powershell
.venv\Scripts\python tools\make_examples.py
```

| Dosya | Ne sınar | Beklenen |
|---|---|---|
| `01_kare_daire.gcode` | İlk gönderim. G28 ile başlar, kare + tam daire (G2). 13 satır | "gönderilmeye hazır". Süre çipi "~26 s + G28" (G28'in süresi taşıyıcının yerine bağlı), sonunda "✓ Bitti" |
| `02_yildiz.gcode` | Konum bilinmeden gönderme. G28 **yok**. 42 satır | Bağlanır bağlanmaz Gönder'e basınca "Konum bilinmiyor" penceresi açılır; konum belirlenince gönderim başlar |
| `03_spiral_uzun.gcode` | Uzun dosya: ilerleme, kalan süre, Duraklat / Devam / Durdur. G28 ile başlar. 1011 satır | ~3–4 dk. Duraklatıp jog yapınca Devam kalemi ve konumu geri getirir; Durdur kalemi kaldırır |
| `04_hatali.gcode` | Gönderilemeyen dosya: G91, Z, E (3B yazıcı dosyası), alan dışı hedef | 4 hata, 1 uyarı. Gönder kapalı, "Yine de gönder" de yok |
| `05_err_testi.gcode` | Firmware'in ERR'inde durma. 11. satır X450 (alan dışı) | 1 hata. "Yine de gönder…" ile gönderilince 6 satır çalışır, firmware ERR 4 verir; gönderim durur, kalem kalkar (M5), kartta "Satır 11: ERR 4" |
| `06_baska_program.gcode` | Başka bir CAM programının dosyası: `%`, parantez yorumları, `G21 G90 G17`, `N` numaraları ve `*` sağlama toplamı, komutsuz satırlar, `M3 S1000`, G4, M2. G28 yok | Hata yok, 3 uyarı ve 5 bilgi satırı. X 395–415'teki daire firmware'in yay alanına sığmadığı için G1 parçalarına bölünür |
| `07_cicek.svg` | SVG açma: Bézier yapraklar, daireler, uç uca gelen ayrı çizgiler. 120 × 120 mm | Yerleşim penceresi açılır; 15 çizgi 13 yola iner, uyarı yok |
| `08_a4_kenar_testi.gcode` | A4 alanında **kalem hiç inmeden** kağıdın dört köşesini gezme: çarpma testi. G28 yok | Gönder'e basınca konum sorulur; kalem kağıdın sol alt köşesindeyken "Konumu tanımla" (0, 0). ~1,5 dk |
| `09_a4_cerceve.gcode` | A4'e 10 mm içeriden çerçeve ve ortada artı. G28 yok | Çerçeve cetvelle 190 × 277 mm çıkmalı (adım/mm doğru mu). ~50 s |
| `10_a4_test_sayfasi.gcode` | A4 test sayfası: çerçeve, 10 mm'lik cetvel, R30/60/90 daireler, köşegenler. G28 yok | Daireler yuvarlak, çizgiler köşelerde buluşmalı. ~3 dk |

## Kağıt ve alan

- 01 ve 05 küçük, alanın sol alt köşesinde (X ≤ 180, Y ≤ 100 mm).
- 02 ve 03 alanın ortasına uzanır: 300 × 280 mm'ye kadar.
- 06 bilerek X 415 mm'ye, alanın sağ kenarına kadar gider: yay bölmeyi
  denemek için.
- 08, 09 ve 10 A4 dikey (210 × 297 mm) alan için: Makine ayarları > Hazır
  alan > A4 dikey. Sıfır noktası limit anahtarı değil, kağıdın sol alt
  köşesidir; bu yüzden G28 yoktur. Kalemi o köşeye getirip "Konumu tanımla"
  verin. Göndermeden önce "Çerçeveyi gez" ile kalem kalkıkken çizimin
  sınırlarını gezdirin.

Gerçek makinede ilk deneme için 01'i (A4'te 08'i), kalemi takmadan ya da
kağıdı koymadan çalıştırın.

## Süre tahmini hakkında

Kartta görülen süre tahmini firmware'in hız ve ivme hesabından gelir. Seri hat
ve satır arası bekleme dahil değildir. Kalan süre, gönderim sırasında gerçek
hıza göre düzeltilir. Tahminin kartta ne kadar tuttuğu **doğrulanmadı**: henüz
gerçek donanımla ölçülmedi.
