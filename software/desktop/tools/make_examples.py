"""
tools/make_examples.py - examples/ altındaki deneme G-code dosyalarını üretir.

Her dosya aşama 2'nin (dosya gönderme) bir davranışını denemek için:
docs/test-plan.md, "Aşama 2"; dosyaların listesi examples/README.md. Dosyalar
elle de okunabilsin diye yorumlu. Hepsi 420 x 360 mm alanın içinde. 01 ve 05
küçük (sol alt köşe); 06 yay bölmeyi denemek için bilerek X 415'e kadar gider.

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


def f(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


def kare_daire() -> str:
    return """\
; Örnek 1 - kare ve daire (~30 s, artı G28)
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
    cx, cy, ro, ri = 110.0, 220.0, 60.0, 24.0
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
        x0, y0, x1, y1 = 260 - half, 220 - half, 260 + half, 220 + half
        lines += [f"G0 X{x0} Y{y0}", "M3", f"G1 X{x1} Y{y0}", f"G1 X{x1} Y{y1}",
                  f"G1 X{x0} Y{y1}", f"G1 X{x0} Y{y0}", "M5"]
    lines.append("G0 X0 Y0")
    return "\n".join(lines) + "\n"


def spiral() -> str:
    cx, cy = 210.0, 180.0
    turns, r_max, step_mm = 8, 100.0, 2.5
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
G1 X123.456789 Y234.567891 F2999.99   ; fazla ondalık: uyarısız düzeltilir
G1 X130 Y240 E0.5            ; E: 3B yazıcı dosyası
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
G1 X450 Y90                  ; alan dışı (X en fazla 420): firmware ERR 4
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
G0 X395 Y200
M3 S1000
G2 X395 Y200 I10 J0  (X 395..415: firmware yay alanina sigmaz, parcalara bolunur)
M5
G4 P0.5
G0 X0 Y0
M2
%
"""


FILES = {
    "01_kare_daire.gcode": kare_daire,
    "02_yildiz.gcode": yildiz,
    "03_spiral_uzun.gcode": spiral,
    "04_hatali.gcode": hatali,
    "05_err_testi.gcode": err_testi,
    "06_baska_program.gcode": baska_program,
    "07_cicek.svg": svg_cicek,
}


def main() -> None:
    OUT.mkdir(exist_ok=True)
    for name, make in FILES.items():
        (OUT / name).write_text(make(), encoding="utf-8", newline="\n")
        print("yazıldı:", OUT / name)


if __name__ == "__main__":
    main()
