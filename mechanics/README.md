# Mekanik

Makinenin düzeni ve basılan parçaları DIY Machines'in
[Super Easy 3D Printed Arduino CNC Drawing Machine](https://www.youtube.com/watch?v=XYqx5wg4oLU)
projesinden alındı. Elektronik kutusu bu proje için çizildi: oradaki kutu Arduino
içindir, PIC kartımız sığmıyor.

| Klasör | İçerik | Kaynak ve lisans |
|---|---|---|
| [`printed_parts/`](printed_parts) | Basılacak 8 parça (STL) ve hepsi bir arada `all_parts.3mf` | [DIY Machines, Printables](https://www.printables.com/model/94363), **CC BY** |
| [`alternative_pen_end/`](alternative_pen_end) | İsteğe bağlı raylı kalem ucu (3MF) | HugoLM, [Drawing Machine using PIC16F877A](https://www.rs-online.com/designspark/drawing-machine-using-pic16f877a) (DesignSpark). Lisansı belirtilmemiş; hakları tasarımcısında |
| [`enclosure/`](enclosure) | Elektronik kutusu ve kapağı: SolidWorks makrosu, ölçü çizimi | Bu proje, MIT |

## Basılacak parçalar

| Dosya | Parça | Adet | Ölçü (mm) |
|---|---|---|---|
| `BaseEnd-Idle.stl` | X avara kulesi | 1 | 100 × 55,9 × 25 |
| `BaseEnd-Powered.stl` | X motor kulesi | 1 | 73 × 50 × 60 |
| `RaftMount.stl` | Taşıyıcı | 1 | 83 × 55,4 × 72,4 |
| `Y-Servo-Housing.stl` | Servo yuvası (kolun arka ucu) | 1 | 71 × 35 × 25 |
| `Y-Pen-End.stl` | Kolun ön ucu | 1 | 67 × 20 × 64 |
| `PenSlider.stl` | Kalem kızağı | 1 | 40 × 53 × 41,2 |
| `ServoArm.stl` | Servo kolu | 1 | 9 × 10 × 19,5 |
| `FingerDial.stl` | Parmak vidası | 2 | 14 × 13,4 × 5,5 |

Baskı: PLA (daha dayanıklısı PETG), katman 0,15–0,2 mm, 3 duvar, doluluk %30–40, brim.
Parçaların yönünü değiştirmeyin; destek gerekirse yalnızca tablaya değen destek. Toplam
~142 g (tahmin). `all_parts.3mf` içinde parmak vidası zaten iki adet.

## Elektronik kutusu

165 × 90 × 50 mm; 70 × 90 mm pertinaks, LM2596 ve USB-TTL için. Kutunun STL'i repoda
yok: `enclosure.bas` SolidWorks'te çalıştırılınca kutu ve kapak (SLDPRT + STL)
oluşur. Çalıştırmadan önce pertinaks ve LM2596 delik aralıklarını kumpasla ölçüp
makronun başındaki `KART_DX`, `KART_DZ`, `LM_DX`, `LM_DZ` değerlerini düzeltin.

Makro ve çizimin başlığında PIC16F877A yazıyor; kart PIC16F887 kullanıyor. İkisi de
40 bacaklı DIP olduğu için kutuyu etkilemez.

## Alternatif kalem ucu

[`alternative_pen_end/`](alternative_pen_end): kalemi küçük bir ray üzerinde kaldıran uç.
Basılırsa `Y-Pen-End` ve `PenSlider` gerekmez. İki parça `all_parts.3mf` içinde birlikte:
`Final_eje_y_V1.3mf` (67 × 29 × 125 mm) ve `SoporteBoliV1.3mf` (28 × 32 × 56 mm), ~38 g.

- Ek malzeme: 90 mm MGN9 ray + MGN9C araba, 2 × M3 vida ve tırtıllı somun, ip.
- Dilimleyicide "otomatik yönlendir" ve destek açık olsun.
