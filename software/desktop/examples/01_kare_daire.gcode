; Örnek 1 - kare ve daire (~30 s, artı G28). A4 dikey: X 210 x Y 297 mm
; İlk gönderim denemesi. G28 ile başladığı için konum bilinmese de çalışır.
; Beklenen: hata/uyarı yok, "gönderilmeye hazır".
G28
G0 X40 Y40
M3
G1 X100 Y40 F1500
G1 X100 Y100
G1 X40 Y100
G1 X40 Y40
M5
G0 X180 Y70
M3
G2 X180 Y70 I-30 J0   ; tam daire: merkez (150, 70), yarıçap 30 mm
M5
G0 X0 Y0
