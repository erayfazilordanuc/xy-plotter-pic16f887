; Örnek 9 - A4 çerçeve ve orta işareti (~1 dk)
; Alan: A4 dikey, X 210 x Y 297 mm (Makine ayarları > Hazır alan > A4 dikey).
; G28 YOK: (0, 0) kağıdın sol alt köşesi. Kalemi oraya getirip
; "Konumu tanımla" (G92) verin; uygulama Gönder'de de soruyor.
; Cetvelle ölçün: çerçeve 170 x 257 mm olmalı. Farklıysa
; adım/mm (STEPS_PER_MM) ya da kayış gerginliği yanlış.
M5
G0 X20 Y20
M3
G1 X190 Y20 F1500
G1 X190 Y277
G1 X20 Y277
G1 X20 Y20
M5
G0 X95 Y148.5
M3
G1 X115 Y148.5
M5
G0 X105 Y138.5
M3
G1 X105 Y158.5
M5
G0 X0 Y0
