; Örnek 5 - firmware ERR'de durma denemesi
; Uygulama X450 satırındaki alan dışı hedefi önceden görür: Gönder kapalıdır,
; "Yine de gönder..." çıkar. Onaylarsanız önceki satırlar çalışır, firmware
; X450 satırında ERR 4 verir. Beklenen: gönderim durur, kalem kalkar (M5),
; kartta "Satır 11: ERR 4", sonraki satırlar gönderilmez.
G28
G0 X30 Y30
M3
G1 X90 Y30 F1500
G1 X90 Y90
G1 X450 Y90                  ; alan dışı: uygulamada X en fazla 200, firmware'de 420 -> ERR 4
G1 X30 Y90
G1 X30 Y30
M5
