; Örnek 8 - A4 kenar testi, KALEM KALKIK (~1,5 dk)
; Alan: A4 dikey, X 210 x Y 297 mm (Makine ayarları > Hazır alan > A4 dikey).
; G28 YOK: (0, 0) kağıdın sol alt köşesi. Kalemi oraya getirip
; "Konumu tanımla" (G92) verin; uygulama Gönder'de de soruyor.
; Kalem hiç inmez: taşıyıcının kağıdın dört köşesine çarpmadan gittiğini
; görmek için. İlk gerçek denemede önce bunu çalıştırın.
M5
G1 X5 Y5 F1000
G1 X205 Y5
G1 X205 Y292
G1 X5 Y292
G1 X5 Y5
G1 X105 Y148.5   ; orta
G1 X0 Y0
