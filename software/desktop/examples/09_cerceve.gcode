; Örnek 9 - çerçeve ve orta işareti (~40 s)
; Alan: X 200 x Y 200 mm (Makine ayarları > Hazır alan > Makinenin alanı).
; G28 YOK: (0, 0) sıfırlama köşesi. Önce Sıfırla (G28) yapın;
; konum bilinmiyorsa uygulama Gönder'de soruyor.
; Cetvelle ölçün: çerçeve 180 x 180 mm olmalı. Farklıysa
; adım/mm (STEPS_PER_MM) ya da kayış gerginliği yanlış.
M5
G0 X10 Y10
M3
G1 X190 Y10 F1500
G1 X190 Y190
G1 X10 Y190
G1 X10 Y10
M5
G0 X90 Y100
M3
G1 X110 Y100
M5
G0 X100 Y90
M3
G1 X100 Y110
M5
G0 X0 Y0
