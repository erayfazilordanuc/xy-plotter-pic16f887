# Örnek G-code dosyaları

Dosya göndermeyi denemek için; her dosya bir davranışı sınar. Sırası:
[test listesi](../docs/test-plan.md).

Dosyalar (`gul.svg`, `jupiter.jpg` ve telefon sayfasından gelen `11_jupiter.gcode`, `12_takim.gcode`, `13_ytu_logo.gcode` hariç)
[tools/make_examples.py](../tools/make_examples.py) ile üretilir;
değiştirmek için betiği düzenleyip yeniden çalıştırın:

```powershell
.venv\Scripts\python tools\make_examples.py
```

| Dosya | Ne sınar | Beklenen |
|---|---|---|
| `01_kare_daire.gcode` | İlk gönderim. G28 ile başlar, kare + tam daire (G2). 13 satır | "gönderilmeye hazır". Süre çipi "~26 s + G28" (G28'in süresi taşıyıcının yerine bağlı), sonunda "✓ Bitti" |
| `02_yildiz.gcode` | Konum bilinmeden gönderme. G28 **yok**. Yıldız ve iç içe kareler, 42 satır, ~1 dk 10 s | Bağlanır bağlanmaz Gönder'e basınca "Konum bilinmiyor" penceresi açılır; konum belirlenince gönderim başlar |
| `03_spiral_uzun.gcode` | Uzun dosya: ilerleme, kalan süre, Duraklat / Devam / Durdur. G28 ile başlar. 810 satır | ~1 dk 45 s. Duraklatıp jog yapınca Devam kalemi ve konumu geri getirir; Durdur kalemi kaldırır |
| `04_hatali.gcode` | Gönderilemeyen dosya: G91, Z, E (3B yazıcı dosyası), alan dışı hedef | 4 hata, 1 uyarı. Gönder kapalı, "Yine de gönder" de yok |
| `05_err_testi.gcode` | Firmware'in ERR'inde durma. 11. satır X450 (alan dışı) | 1 hata. "Yine de gönder…" ile gönderilince 6 satır çalışır, firmware ERR 4 verir; gönderim durur, kalem kalkar (M5), kartta "Satır 11: ERR 4" |
| `06_baska_program.gcode` | Başka bir CAM programının dosyası: `%`, parantez yorumları, `G21 G90 G17`, `N` numaraları ve `*` sağlama toplamı, komutsuz satırlar, `M3 S1000`, G4, M2. G28 yok | Hata yok, 2 uyarı ve 5 bilgi satırı. Daire (merkez 150, 140) G2 olarak gider |
| `07_cicek.svg` | SVG açma: Bézier yapraklar, daireler, uç uca gelen ayrı çizgiler. 120 × 120 mm | Yerleşim penceresi açılır; 15 çizgi 13 yola iner, uyarı yok |
| `08_kenar_testi.gcode` | **Kalem hiç inmeden** alanın dört köşesini (5 mm içeriden) gezme: çarpma testi. G28 yok | Gönder'e basınca konum sorulur: Sıfırla (G28). Taşıyıcı hiçbir uca dayanmamalı. ~1 dk |
| `09_cerceve.gcode` | Kenar payının sınırında (10 mm içeride) çerçeve ve ortada artı. G28 yok | Çerçeve cetvelle X 180 × Y 180 mm çıkmalı (adım/mm doğru mu). ~40 s |
| `10_test_sayfasi.gcode` | Test sayfası: çerçeve, 10 mm'lik cetvel, R30/50/70 daireler, köşegenler. G28 yok | Daireler yuvarlak, çizgiler köşelerde buluşmalı. ~2 dk |
| `11_jupiter.gcode` | Telefon sayfasında `jupiter.jpg` fotoğrafından üretilen çizim (216 çizgi, ~4,8 m). G28 yok | Gezegenin dış çemberi ve bantları; ~6,5 dk |
| `12_takim.gcode` | Takım fotoğrafı (dört kişi plotter ve kartla), telefon sayfasında Ayrıntılı ayar ve 10 dk sınırıyla çizgiye çevrildi (553 çizgi, ~4 m). Fotoğraf: [team.jpg](../../../docs/media/team.jpg). G28 yok | Dört kişinin yüz hatları, gözlük, makine; ~9,5 dk |
| `13_ytu_logo.gcode` | YTÜ logosu, telefon sayfasında Dengeli ayarla 120 mm çevrildi: yıldız, harfler ve halkalar dış hatlarıyla (59 çizgi, ~2,8 m). G28 yok | Aslına benzer, kavşaklarda ilmek yok; Yerleştir ile taşınabilir; ~3,5 dk |
| `gul.svg` | SVG açma ve yerleştirme: gül, yalnız çizgi. Çizim 54 × 99 mm | ~1 dk; "sığdır" ile büyür, süre uzar |

## Kağıt ve alan

Bütün dosyalar makinenin alanı için: **X 200 × Y 200 mm**, (0, 0) sıfırlama
(G28) köşesi. Uygulamada Makine ayarları > Hazır alan > Makinenin alanı. Kağıdı
(A4) bu alanı kaplayacak şekilde koyun. Bilerek alan dışına çıkan satırlar
yalnızca 04 ve 05'te.

Kalem kağıttayken **10 mm kenar payının** içinde kalınır: X ve Y 10–190 mm
(Makine ayarları > Kenar payı). Kalem kalkıkken kenara gidilebilir; dosya
sonundaki `G0 X0 Y0` bu yüzden hata değil. Kalem aşağıdayken kenar payına giren
satır hatadır ve "Yine de gönder" ile de gönderilmez.

- 01 ve 05 küçük, sol alt köşede (X ≤ 180, Y ≤ 100 mm).
- 02, 03, 06, 09, 10 ve 11 alanın çoğunu kaplar (X ve Y 10–190 mm).
- 05'teki X450 bilerek firmware'in sınırının (420) da dışında: firmware'in
  ERR 4 vermesi için.
- G28'li dosyalar (01, 03, 04, 05) sıfır noktasını kendisi bulur. G28'siz
  dosyalarda önce Sıfırla deyin; uygulama Gönder'de de soruyor.
- Göndermeden önce "Çerçeveyi gez" ile kalem kalkıkken çizimin sınırlarını
  gezdirin. Çizimin yerini ve boyunu Dosya kartındaki **Yerleştir** ile
  değiştirebilirsiniz.

Gerçek makinede ilk deneme için 08'i, kalemi takmadan çalıştırın.

## Süre tahmini hakkında

Kartta görülen süre tahmini firmware'in hız ve ivme hesabından gelir. Seri hat
ve satır arası bekleme dahil değildir. Kalan süre, gönderim sırasında gerçek
hıza göre düzeltilir. Tahminin kartta ne kadar tuttuğu **doğrulanmadı**: henüz
gerçek donanımla ölçülmedi.
