; Örnek 4 - gönderilemeyen dosya (doğrulama denemesi)
; Beklenen: kırmızı hatalar, Gönder kapalı, "Yine de gönder" de YOK
; (bu hataları firmware güvenle reddedemez: G91, Z, E). Uyarılar da var.
G28
G91                          ; göreli koordinat: desteklenmiyor
G1 X10 Y10 F1000
G1 Z-1                       ; Z ekseni yok: kalem M3/M5 ile
G1 X123.456789 Y234.567891 F2999.99   ; fazla ondalık: uyarısız düzeltilir
G1 X130 Y240 E0.5            ; E: 3B yazıcı dosyası
M3 S255                      ; S: atılır (uyarı)
G1 X500 Y10                  ; alan dışı
M5
