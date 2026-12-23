"""
tools/make_examples.py - examples/ altındaki deneme G-code dosyalarını üretir.

Her dosya aşama 2'nin (dosya gönderme) bir davranışını denemek için:
docs/test-plan.md; dosyaların listesi examples/README.md. Dosyalar
elle de okunabilsin diye yorumlu. Hepsi A4 dikey alanın içinde: X 210 x Y 297
mm, kağıdın uzun kenarı Y'de. Kalem kağıttayken 20 mm kenar payının
içinde kalınır (config: area.margin_mm); kalem kalkıkken kenara gidilebilir.
Bilerek alan dışına çıkan satırlar yalnızca 04 ve 05'te. 01 ve 05 küçük (sol alt köşe).

Çalıştırma:  .venv\\Scripts\\python tools\\make_examples.py
"""
from __future__ import annotations

import math
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "examples"


def svg_cicek() -> str:
    """Örnek 7: SVG açma. Yapraklar (Bézier), daireler, uç uca gelen ayrı
    çizgiler (birleştirme görünsün) ve bir çerçeve. 120 x 120 mm."""
    parts = ['<rect x="2" y="2" width="116" height="116" rx="8"/>']
    for k in range(8):
        parts.append(f'<path transform="rotate({k * 45} 60 46)" '
                     'd="M60 38 C 50 26, 52 12, 60 10 C 68 12, 70 26, 60 38"/>')
    parts += ['<circle cx="60" cy="46" r="7"/>', '<circle cx="60" cy="46" r="3.5"/>']
    stem = [(60, 84), (61, 92), (60, 100), (58, 110)]
    parts += [f'<line x1="{a[0]}" y1="{a[1]}" x2="{b[0]}" y2="{b[1]}"/>'
              for a, b in zip(stem, stem[1:])]
    parts.append('<path d="M60 100 C 70 88, 84 88, 90 94 C 82 102, 70 104, 60 100"/>')
    body = "\n  ".join(parts)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<svg xmlns="http://www.w3.org/2000/svg" width="120mm" height="120mm" '
            'viewBox="0 0 120 120">\n'
            '  <!-- Örnek 7 - SVG açma denemesi (tools/make_examples.py üretir) -->\n'
            f'  <g fill="none" stroke="black" stroke-width="0.5">\n  {body}\n  </g>\n</svg>\n')


def svg_gul() -> str:
    """Örnek 11: gül. Yalnız çizgi (dolgu yok): kalem dolguyu çizemez. Sayfa
    100 x 150 mm, çizim ~71 x 129 mm; %100'de A4 dikeyde rahat sığar, "sığdır"
    ile ~142 x 257 mm olur."""
    p = []
    # göbek: iç içe kıvrılmış küçük taçyapraklar
    p += ["M47.5 34 C 49.5 31.5, 54.5 32.5, 54 36 C 53.5 39.5, 47.5 40, 46.5 36.8",
          "M44.5 35 C 43.5 29, 52 26.2, 57 30 C 61 33.5, 59.5 41.5, 52 44",
          "M42.5 40 C 39 33.5, 42.5 26.5, 50 25.2",
          "M58.5 44.5 C 53 49, 44 48, 40.5 42"]
    # ön taçyaprak: göbeği önden saran kadeh, üst kenarları kıvrık
    p += ["M36 33 C 33 46, 40 55.5, 50 55.5 C 60 55.5, 67 46, 64 33",
          "M36 33 C 37 29.5, 40.5 28.8, 42.5 31.5",
          "M64 33 C 63 29.5, 59.5 28.8, 57.5 31.5"]
    # arkadaki taçyapraklar (üstten görünen kenarlar)
    p += ["M40 26 C 41 18.5, 47.5 15.5, 52.5 19",
          "M52.5 19 C 57 14.5, 64.5 17.5, 63.5 26.5",
          "M44 21 C 46 17, 50 16.5, 52.5 19"]
    # yan dış taçyapraklar, uçları dışa kıvrık
    p += ["M36 30 C 26 30, 21.5 42, 26.5 52 C 30.5 59.5, 40 63.5, 50 63.5",
          "M36 30 C 33 26.5, 29.5 26.5, 28.5 30.5",
          "M64 30 C 74 30, 78.5 42, 73.5 52 C 69.5 59.5, 60 63.5, 50 63.5",
          "M64 30 C 67 26.5, 70.5 26.5, 71.5 30.5"]
    # en dıştaki alt taçyapraklar
    p += ["M26.5 52 C 21 58.5, 29 68.5, 41.5 68.5 C 45.5 68.5, 48 67.6, 50 66.5",
          "M73.5 52 C 79 58.5, 71 68.5, 58.5 68.5 C 54.5 68.5, 52 67.6, 50 66.5",
          "M29.5 41 C 27.5 46, 28.5 51, 31.5 54.5",
          "M70.5 41 C 72.5 46, 71.5 51, 68.5 54.5"]
    # çanak yaprakları
    p += ["M46 68.3 C 42 71.5, 38 75, 34.5 76.5 C 39.5 77.5, 44.5 74.5, 48.5 70.5",
          "M54 68.3 C 58 71.5, 62 75, 65.5 76.5 C 60.5 77.5, 55.5 74.5, 51.5 70.5",
          "M50 69 C 49 73, 49 76, 50 79"]
    # sap: iki paralel eğri, altta kapalı
    p.append("M49 71 C 46 95, 55 118, 50.5 146 L 52.3 146 C 56.8 118, 47.8 95, 50.8 71")
    # dikenler
    p += ["M50.4 92 L 46 89 L 49.6 95", "M53.2 108 L 57.6 106 L 53.6 111.5",
          "M52.6 128 L 48.4 126.5 L 52 131.5"]
    # sol yaprak + damarlar
    p += ["M49.8 100 C 40 90, 25 90, 16 97 C 26 106, 40 107, 49.8 100",
          "M49.8 100 C 39 98, 28 97, 18 97",
          "M41 99 L 36 93.5", "M34 98.5 L 29 93", "M41 99 L 37 104", "M34 98.5 L 29 103"]
    # sağ yaprak + damarlar
    p += ["M53.6 118 C 63 108, 78 108, 87 115 C 77 124, 63 125, 53.6 118",
          "M53.6 118 C 64 116, 75 115, 85 115",
          "M62 116.8 L 67 111", "M69 116 L 74 110.5", "M62 116.8 L 66 122", "M69 116 L 73.5 121.5"]
    body = "\n    ".join(f'<path d="{d}"/>' for d in p)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="150mm" viewBox="0 0 100 150">\n'
            '  <!-- Örnek 11 - gül: yalnız çizgi (dolgu yok), kalemle çizilmek için (tools/make_examples.py üretir) -->\n'
            '  <g fill="none" stroke="black" stroke-width="0.5" stroke-linecap="round" stroke-linejoin="round">\n'
            f'    {body}\n  </g>\n</svg>\n')


def f(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


def kare_daire() -> str:
    return """\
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
"""


def yildiz() -> str:
    cx, cy, ro, ri = 105.0, 85.0, 60.0, 24.0    # A4 dikeyde, 20 mm kenar payının içinde
    lines = ["; Örnek 2 - yıldız ve iç içe kareler (~1 dk)",
             "; G28 YOK: önce Sıfırla (G28) ya da 'Konumu tanımla' yapın.",
             "; Konum bilinmiyorsa Gönder önce taşıyıcının yerini sorar (beklenen davranış).",
             "G0 X" + f(cx) + " Y" + f(cy + ro)]
    lines.append("M3")
    pts = []
    for k in range(10):
        a = math.pi / 2 + k * math.pi / 5
        r = ro if k % 2 == 0 else ri
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    pts.append(pts[0])
    lines.append(f"G1 X{f(pts[1][0])} Y{f(pts[1][1])} F1200")
    lines += [f"G1 X{f(x)} Y{f(y)}" for x, y in pts[2:]]
    lines.append("M5")
    for half in (40, 30, 20, 10):
        x0, y0, x1, y1 = 105 - half, 220 - half, 105 + half, 220 + half
        lines += [f"G0 X{x0} Y{y0}", "M3", f"G1 X{x1} Y{y0}", f"G1 X{x1} Y{y1}",
                  f"G1 X{x0} Y{y1}", f"G1 X{x0} Y{y0}", "M5"]
    lines.append("G0 X0 Y0")
    return "\n".join(lines) + "\n"


def spiral() -> str:
    cx, cy = 105.0, 148.5                     # A4'ün ortası
    turns, r_max, step_mm = 8, 80.0, 2.5     # X 25..185: kenar payının içinde
    lines = ["; Örnek 3 - uzun spiral (~1000 satır, ~3 dk)",
             "; Duraklat / Devam / Durdur, ilerleme ve kalan süre denemesi için.",
             "; Duraklatınca jog yapın ya da kalemi kaldırın: Devam'da uygulama kalemi",
             "; ve konumu kaldığı yere geri getirmeli (terminalde 'Devam: ...' satırı).",
             "G28", f"G0 X{f(cx)} Y{f(cy)}", "M3", "G1 F1800"]
    theta_max = turns * 2 * math.pi
    b = r_max / theta_max                     # r = b * theta (Arşimet spirali)
    theta = 0.0
    while theta < theta_max:
        r = b * theta
        theta += step_mm / max(r, step_mm)    # yaklaşık eşit uzunlukta parçalar
        r = b * theta
        lines.append(f"G1 X{f(cx + r * math.cos(theta))} Y{f(cy + r * math.sin(theta))}")
    lines += ["M5", "G0 X0 Y0"]
    return "\n".join(lines) + "\n"


def hatali() -> str:
    return """\
; Örnek 4 - gönderilemeyen dosya (doğrulama denemesi)
; Beklenen: kırmızı hatalar, Gönder kapalı, "Yine de gönder" de YOK
; (bu hataları firmware güvenle reddedemez: G91, Z, E). Uyarılar da var.
G28
G91                          ; göreli koordinat: desteklenmiyor
G1 X10 Y10 F1000
G1 Z-1                       ; Z ekseni yok: kalem M3/M5 ile
G1 X123.456789 Y134.567891 F2999.99   ; fazla ondalık: uyarısız düzeltilir
G1 X130 Y140 E0.5            ; E: 3B yazıcı dosyası
M3 S255                      ; S: atılır (uyarı)
G1 X500 Y10                  ; alan dışı
M5
"""


def err_testi() -> str:
    return """\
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
G1 X450 Y90                  ; alan dışı: A4'te X en fazla 210, firmware'de 420 -> ERR 4
G1 X30 Y90
G1 X30 Y30
M5
"""


def baska_program() -> str:
    return """\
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
G0 X170 Y200
M3 S1000
G2 X170 Y200 I-20 J0  (tam daire: merkez 150,200, yaricap 20)
M5
G4 P0.5
G0 X0 Y0
M2
%
"""


A4_W, A4_H = 210.0, 297.0          # A4 dikey: uzun kenar Y'de
M = 20.0                           # kenar payı: kalem kağıttayken kenardan uzaklık
A4_HEAD = """\
; Alan: A4 dikey, X 210 x Y 297 mm (Makine ayarları > Hazır alan > A4 dikey).
; G28 YOK: (0, 0) kağıdın sol alt köşesi. Kalemi oraya getirip
; "Konumu tanımla" (G92) verin; uygulama Gönder'de de soruyor.
"""


def a4_kenar() -> str:
    """Örnek 8: kalem hiç inmeden A4'ün köşelerini gez (çarpma testi)."""
    m = 5.0
    pts = [(m, m), (A4_W - m, m), (A4_W - m, A4_H - m), (m, A4_H - m), (m, m)]
    body = "\n".join(f"G1 X{f(x)} Y{f(y)}" + (" F1000" if i == 0 else "")
                     for i, (x, y) in enumerate(pts))
    return ("; Örnek 8 - A4 kenar testi, KALEM KALKIK (~1,5 dk)\n" + A4_HEAD +
            "; Kalem hiç inmez: taşıyıcının kağıdın dört köşesine çarpmadan gittiğini\n"
            "; görmek için. İlk gerçek denemede önce bunu çalıştırın.\n"
            f"M5\n{body}\nG1 X{f(A4_W / 2)} Y{f(A4_H / 2)}   ; orta\nG1 X0 Y0\n")


def a4_cerceve() -> str:
    """Örnek 9: kenar payının sınırında (20 mm içeride) çerçeve ve ortada artı."""
    m, cx, cy = M, A4_W / 2, A4_H / 2
    return f"""\
; Örnek 9 - A4 çerçeve ve orta işareti (~1 dk)
{A4_HEAD}; Cetvelle ölçün: çerçeve {f(A4_W - 2 * m)} x {f(A4_H - 2 * m)} mm olmalı. Farklıysa
; adım/mm (STEPS_PER_MM) ya da kayış gerginliği yanlış.
M5
G0 X{f(m)} Y{f(m)}
M3
G1 X{f(A4_W - m)} Y{f(m)} F1500
G1 X{f(A4_W - m)} Y{f(A4_H - m)}
G1 X{f(m)} Y{f(A4_H - m)}
G1 X{f(m)} Y{f(m)}
M5
G0 X{f(cx - 10)} Y{f(cy)}
M3
G1 X{f(cx + 10)} Y{f(cy)}
M5
G0 X{f(cx)} Y{f(cy - 10)}
M3
G1 X{f(cx)} Y{f(cy + 10)}
M5
G0 X0 Y0
"""


def a4_test_sayfasi() -> str:
    """Örnek 10: A4 test sayfası: çerçeve, cetvel çizgileri, iç içe daireler,
    köşegenler. Doğruluk (ölçü), daire yuvarlaklığı ve kalem inip kalkması."""
    m, cx, cy = M, A4_W / 2, A4_H / 2
    out = ["; Örnek 10 - A4 test sayfası (~3 dk)", A4_HEAD.rstrip("\n"),
           "; Çerçeve (20 mm kenar payında), alt kenarda 10 mm'lik cetvel, ortada",
           "; R30/50/70 daireler, köşegenler. Daireler yuvarlak değilse X ve Y",
           "; adım/mm'si farklı.",
           "M5", f"G0 X{f(m)} Y{f(m)}", "M3", f"G1 X{f(A4_W - m)} Y{f(m)} F1500",
           f"G1 X{f(A4_W - m)} Y{f(A4_H - m)}", f"G1 X{f(m)} Y{f(A4_H - m)}",
           f"G1 X{f(m)} Y{f(m)}", "M5"]
    for k, x in enumerate(range(int(m) + 10, int(A4_W - m), 10)):
        tall = 8.0 if x % 50 == 0 else 4.0
        y0, y1 = (m, m + tall) if k % 2 == 0 else (m + tall, m)   # zikzak: boşta az yol
        out += [f"G0 X{x} Y{f(y0)}", "M3", f"G1 X{x} Y{f(y1)}", "M5"]
    for r in (30.0, 50.0, 70.0):
        out += [f"G0 X{f(cx + r)} Y{f(cy)}", "M3", f"G2 I{f(-r)} J0", "M5"]
    out += [f"G0 X{f(m)} Y{f(m + 20)}", "M3", f"G1 X{f(A4_W - m)} Y{f(A4_H - m)}", "M5",
            f"G0 X{f(A4_W - m)} Y{f(m + 20)}", "M3", f"G1 X{f(m)} Y{f(A4_H - m)}", "M5",
            "G0 X0 Y0"]
    return "\n".join(out) + "\n"


FILES = {
    "01_kare_daire.gcode": kare_daire,
    "02_yildiz.gcode": yildiz,
    "03_spiral_uzun.gcode": spiral,
    "04_hatali.gcode": hatali,
    "05_err_testi.gcode": err_testi,
    "06_baska_program.gcode": baska_program,
    "07_cicek.svg": svg_cicek,
    "11_gul.svg": svg_gul,
    "08_a4_kenar_testi.gcode": a4_kenar,
    "09_a4_cerceve.gcode": a4_cerceve,
    "10_a4_test_sayfasi.gcode": a4_test_sayfasi,
}


def main() -> None:
    OUT.mkdir(exist_ok=True)
    for name, make in FILES.items():
        (OUT / name).write_text(make(), encoding="utf-8", newline="\n")
        print("yazıldı:", OUT / name)


if __name__ == "__main__":
    main()
