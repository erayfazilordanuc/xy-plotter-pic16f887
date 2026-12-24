%
(Ornek 6 - baska bir CAM programinin yazacagi gibi bir dosya)
(Uygulama bunu firmware bicimine cevirir; uyarilar listede gorunur.)
(G28 yok: once Sifirla ya da Konumu tanimla.)
G21 G90 G17
G94
N10 G0 X20.0000 Y20.0000*55
N20 M3 S1000
N30 G1 X80.0000 Y20.0000 F1200.0
X80.0000 Y60.0000
X20.0000 Y60.0000
X20.0000 Y20.0000
N70 M5
G0 X170 Y140
M3 S1000
G2 X170 Y140 I-20 J0  (tam daire: merkez 150,140, yaricap 20)
M5
G4 P0.5
G0 X0 Y0
M2
%
