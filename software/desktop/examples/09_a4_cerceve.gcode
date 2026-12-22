; Örnek 9 - A4 çerçeve ve orta işareti (~1 dk)
; Alan: A4 dikey 210 x 297 mm (Makine ayarları > Hazır alan > A4 dikey).
; G28 YOK: (0, 0) kağıdın sol alt köşesi. Kalemi oraya getirip
; "Konumu tanımla" (G92) verin; uygulama Gönder'de de soruyor.
; Cetvelle ölçün: çerçeve 190 x 277 mm olmalı. Farklıysa
; adım/mm (STEPS_PER_MM) ya da kayış gerginliği yanlış.
M5
G0 X10 Y10
M3
G1 X200 Y10 F1500
G1 X200 Y287
G1 X10 Y287
G1 X10 Y10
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
