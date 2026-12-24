; Örnek 8 - kenar testi, KALEM KALKIK (~1 dk)
; Alan: X 200 x Y 200 mm (Makine ayarları > Hazır alan > Makinenin alanı).
; G28 YOK: (0, 0) sıfırlama köşesi. Önce Sıfırla (G28) yapın;
; konum bilinmiyorsa uygulama Gönder'de soruyor.
; Kalem hiç inmez: taşıyıcının alanın dört köşesine çarpmadan gittiğini
; görmek için. İlk gerçek denemede önce bunu çalıştırın.
M5
G1 X5 Y5 F1000
G1 X195 Y5
G1 X195 Y195
G1 X5 Y195
G1 X5 Y5
G1 X100 Y100   ; orta
G1 X0 Y0
