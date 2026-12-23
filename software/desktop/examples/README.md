# Örnek G-code dosyaları

Dosya göndermeyi denemek için; her dosya bir davranışı sınar. Sırası:
[test listesi](../docs/test-plan.md).

Dosyalar (`11_gul.svg` hariç, o hazır bir çizimden alındı) [tools/make_examples.py](../tools/make_examples.py) ile üretilir;
değiştirmek için betiği düzenleyip yeniden çalıştırın:

```powershell
.venv\Scripts\python tools\make_examples.py
```

| Dosya | Ne sınar | Beklenen |
|---|---|---|
| `01_kare_daire.gcode` | İlk gönderim. G28 ile başlar, kare + tam daire (G2). 13 satır | "gönderilmeye hazır". Süre çipi "~26 s + G28" (G28'in süresi taşıyıcının yerine bağlı), sonunda "✓ Bitti" |
| `02_yildiz.gcode` | Konum bilinmeden gönderme. G28 **yok**. 42 satır | Bağlanır bağlanmaz Gönder'e basınca "Konum bilinmiyor" penceresi açılır; konum belirlenince gönderim başlar |
| `03_spiral_uzun.gcode` | Uzun dosya: ilerleme, kalan süre, Duraklat / Devam / Durdur. G28 ile başlar. 910 satır | ~2,5 dk. Duraklatıp jog yapınca Devam kalemi ve konumu geri getirir; Durdur kalemi kaldırır |
| `04_hatali.gcode` | Gönderilemeyen dosya: G91, Z, E (3B yazıcı dosyası), alan dışı hedef | 4 hata, 1 uyarı. Gönder kapalı, "Yine de gönder" de yok |
| `05_err_testi.gcode` | Firmware'in ERR'inde durma. 11. satır X450 (alan dışı) | 1 hata. "Yine de gönder…" ile gönderilince 6 satır çalışır, firmware ERR 4 verir; gönderim durur, kalem kalkar (M5), kartta "Satır 11: ERR 4" |
| `06_baska_program.gcode` | Başka bir CAM programının dosyası: `%`, parantez yorumları, `G21 G90 G17`, `N` numaraları ve `*` sağlama toplamı, komutsuz satırlar, `M3 S1000`, G4, M2. G28 yok | Hata yok, 2 uyarı ve 5 bilgi satırı. Daire (merkez 230, 150) G2 olarak gider |
| `07_cicek.svg` | SVG açma: Bézier yapraklar, daireler, uç uca gelen ayrı çizgiler. 120 × 120 mm | Yerleşim penceresi açılır; 15 çizgi 13 yola iner, uyarı yok |
| `08_a4_kenar_testi.gcode` | A4 alanında **kalem hiç inmeden** kağıdın dört köşesini gezme: çarpma testi. G28 yok | Gönder'e basınca konum sorulur; kalem kağıdın sol alt köşesindeyken "Konumu tanımla" (0, 0). ~1,5 dk |
| `09_a4_cerceve.gcode` | Kenar payının sınırında (20 mm içeride) çerçeve ve ortada artı. G28 yok | Çerçeve cetvelle X 170 × Y 257 mm çıkmalı (adım/mm doğru mu). ~50 s |
| `10_a4_test_sayfasi.gcode` | A4 test sayfası: çerçeve, 10 mm'lik cetvel, R30/50/70 daireler, köşegenler. G28 yok | Daireler yuvarlak, çizgiler köşelerde buluşmalı. ~3 dk |
| `11_gul.svg` | SVG açma ve yerleştirme: gravür tarzı gül, yalnız çizgi; koyu gölgeler taramayla. 135 × 214 mm. Kaynak: OpenClipart "Vintage Rose Line Art" (kamu malı, CC0), kalem için düzenlendi | %100'de ~17 dk; "sığdır" ile ~162 × 257 mm, ~20 dk. Konum düğmeleriyle ya da sürükleyerek kağıtta yeri seçilir |

## Kağıt ve alan

Bütün dosyalar **A4 dikey** için: X 210 × Y 297 mm, kağıdın uzun kenarı Y'de.
Uygulamada Makine ayarları > Hazır alan > A4 dikey. Bilerek alan
dışına çıkan satırlar yalnızca 04 ve 05'te.

Kalem kağıttayken **20 mm kenar payının** içinde kalınır: X 20–190, Y 20–277
mm (Makine ayarları > Kenar payı). Kalem kalkıkken kenara gidilebilir; köşede
"Konumu tanımla" ve dosya sonundaki `G0 X0 Y0` bu yüzden hata değil. Kalem
aşağıdayken kenar payına giren satır hatadır ve "Yine de gönder" ile de
gönderilmez.

- 01 ve 05 küçük, sol alt köşede (X ≤ 180, Y ≤ 100 mm).
- 02, 03 ve 06 kağıdın ortasına uzanır (X ≤ 185, Y ≤ 260 mm).
- 05'teki X450 bilerek firmware'in sınırının (420) da dışında: firmware'in
  ERR 4 vermesi için.
- Sıfır noktası kağıdın sol alt köşesi. G28'li dosyalarda (01, 03, 04, 05)
  kağıdın köşesini sıfırlama noktasına koyun. G28'siz dosyalarda kalemi
  kağıdın köşesine getirip "Konumu tanımla" verin.
- Göndermeden önce "Çerçeveyi gez" ile kalem kalkıkken çizimin sınırlarını
  gezdirin.

Gerçek makinede ilk deneme için 01'i (A4'te 08'i), kalemi takmadan ya da
kağıdı koymadan çalıştırın.

## Süre tahmini hakkında

Kartta görülen süre tahmini firmware'in hız ve ivme hesabından gelir. Seri hat
ve satır arası bekleme dahil değildir. Kalan süre, gönderim sırasında gerçek
hıza göre düzeltilir. Tahminin kartta ne kadar tuttuğu **doğrulanmadı**: henüz
gerçek donanımla ölçülmedi.
