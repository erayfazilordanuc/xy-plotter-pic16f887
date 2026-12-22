; Örnek 9 - A4 çerçeve ve orta işareti (~1 dk)
; Alan: A4, X 297 x Y 210 mm, uzun kenar X'te (Makine ayarları > Hazır alan > A4).
; G28 YOK: (0, 0) kağıdın sol alt köşesi. Kalemi oraya getirip
; "Konumu tanımla" (G92) verin; uygulama Gönder'de de soruyor.
; Cetvelle ölçün: çerçeve 277 x 190 mm olmalı. Farklıysa
; adım/mm (STEPS_PER_MM) ya da kayış gerginliği yanlış.
M5
G0 X10 Y10
M3
G1 X287 Y10 F1500
G1 X287 Y200
G1 X10 Y200
G1 X10 Y10
M5
G0 X138.5 Y105
M3
G1 X158.5 Y105
M5
G0 X148.5 Y95
M3
G1 X148.5 Y115
M5
G0 X0 Y0
