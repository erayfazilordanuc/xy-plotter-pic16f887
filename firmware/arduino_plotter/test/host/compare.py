"""
compare.py - arduino_plotter'ı donanımsız sınar.

Ne yapar: firmware'i (src/*.cpp) bilgisayar için g++ ile derler, Arduino
katmanı yerine stub/ altındaki taklitleri kullanır. Aynı komut dizisini hem
bu programa hem de masaüstü uygulamasının PIC sanal cihazına
(software/desktop/xyplotter/mock_device.py) verir ve iki çıktıyı bayt bayt
karşılaştırır. Sanal cihaz PIC firmware'inin (B12) hesaplarını birebir
taşıdığı için eşitlik "Uno firmware'i PIC ile aynı cevapları veriyor" demektir.

Neden: elde kart yokken Uno portundaki protokol, sınır, yay ve T= süre
hatalarını yakalamak. Sınırı: PC'de int 32 bit, AVR'de 16 bit olduğundan
16-bit taşma hatalarını bu test göremez; zamanlama (darbe genişliği, gerçek
adım hızı) da sınanmaz. Onlar için kartta deneme gerekir.

Kullanım (depo kökünden):
    software/desktop/.venv/Scripts/python firmware/arduino_plotter/test/host/compare.py
g++ PATH'te değilse --gpp ile yolu verilir. Çıkış kodu 0 = birebir aynı.
"""
from __future__ import annotations

import argparse
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLOTTER = HERE.parent.parent                    # firmware/arduino_plotter
REPO = PLOTTER.parent.parent
sys.path.insert(0, str(REPO / "software" / "desktop"))

from xyplotter.mock_device import MockDevice  # noqa: E402

# Her satır bir komut. Sınır, hata ve yay durumları bilerek karışık.
COMMANDS = [
    "M119",                       # açılış: anahtarlar basılı değil
    "G1 X10",                     # sıfırlamadan önce hareket -> izinli mi aynı mı
    "G28",                        # sıfırlama (anahtar -1 mm'de)
    "M119",
    "M114",
    "G0 X20 Y10",
    "G1 X40 Y10 F600",
    "G2 X60 Y10 I10 J0",
    "G3 X40 Y10 I-10 J0",
    "M114",
    "G1 X500",                    # alan dışı
    "G1 Y-1",
    "G1 X420 Y360 F3000",         # tam köşe
    "G1 X420.01",
    "G2 X400 Y180 I-200 J0",      # yarıçap sınırı (X 409.575)
    "G92 X210 Y180",
    "G1 X170 Y140 F1500",
    "M3",
    "M3",                         # zaten aşağıda
    "M5",
    "M280 S90",
    "M280 S181",
    "M17",
    "M18",
    "G7",                         # bilinmeyen G
    "M999",                       # bilinmeyen M
    "X10",                        # harf yok
    "G1 X1.234",                  # 3 basamak ondalık
    "G1 F5",                      # F sınır dışı
    "G1 X12345678901234567890123456789",   # 31+ karakter
    "",                           # boş satır
    "g1 x10 y10",                 # küçük harf
    "M114",
    "M800",                       # demo: kendi kendine birkaç satır
]


def build(gpp: str, exe: Path) -> None:
    srcs = sorted(str(p) for p in (PLOTTER / "src").glob("*.cpp"))
    cmd = [gpp, "-std=c++17", "-O2", "-Wall", "-Wextra",
           "-I", str(HERE / "stub"), "-I", str(PLOTTER / "include"),
           "-I", str(PLOTTER / "src"),
           "-I", str(PLOTTER.parent / "arduino_common" / "include"),
           str(HERE / "host_main.cpp"), *srcs, "-o", str(exe), "-pthread"]
    subprocess.run(cmd, check=True)


def run_mock(commands: list[str]) -> tuple[bytes, tuple[int, int]]:
    """Bayt bayt besler: gerçek kartta ana döngü 9600 baud'da her baytı
    gelir gelmez alır; sanal PIC'in 31 baytlık tamponuna hepsini birden
    vermek gerçekte olmayan bir taşma yaratır."""
    dev = MockDevice()
    out = bytearray()
    dev.on_output = out.extend
    dev.power_on()
    for b in "".join(c + "\r" for c in commands).encode("ascii"):
        dev.rx_isr(bytes([b]))
        dev.run_until_idle(max_steps=10**6)
    return bytes(out), (round(dev.phys[0]), round(dev.phys[1]))


T_RE = re.compile(r"^T=(\d+) ms$")


def compare(pic: str, uno: str) -> list[str]:
    """Satır satır karşılaştırır. "T=" satırlarında %2 (en az 1 ms) tolerans
    var, diğer her satır birebir aynı olmalı. Dönen liste: farklar.

    Neden tolerans: 1 ms'lik sayaç tikinin hareketin başladığı ana göre fazı
    rastgele. Sanal cihaz fazı hep sıfır varsayar. Faz, yavaşlamanın
    başladığı adımı bir kaydırabildiği için aynı hareket PIC'te de iki farklı
    süre basabilir: G0 25 mm faz 0-1'de 590 ms, faz 2-9'da 581 ms. Yaylarda
    ayrıca sanal cihaz süreyi bilerek formülle hesaplar (mock_device.py,
    "Farklar")."""
    a, b = pic.split("\r\n"), uno.split("\r\n")
    if len(a) != len(b):
        return [f"satır sayısı farklı: pic {len(a)}, uno {len(b)}"]
    problems, last_cmd = [], ""
    for n, (x, y) in enumerate(zip(a, b), 1):
        mx, my = T_RE.match(x), T_RE.match(y)
        if mx and my:
            tx, ty = int(mx[1]), int(my[1])
            tol = max(1, math.ceil(tx * 0.02))
            if abs(tx - ty) > tol:
                problems.append(f"{n}: {last_cmd!r}: pic {tx} ms, uno {ty} ms (tolerans {tol})")
        elif x != y:
            problems.append(f"{n}: pic {x!r} / uno {y!r}")
        if x and not mx and not x.startswith(("ok", "ERR", "X:", "X_MIN", "DEMO")):
            last_cmd = x
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--gpp", default=shutil.which("g++") or "g++")
    ap.add_argument("-v", "--verbose", action="store_true", help="Uno çıktısını da bas")
    args = ap.parse_args()

    data = "".join(c + "\r" for c in COMMANDS).encode("ascii")
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "plotter_host.exe"
        build(args.gpp, exe)
        res = subprocess.run([str(exe)], input=data, capture_output=True,
                             check=True, timeout=300)
    uno = res.stdout.decode("ascii")
    m = re.search(r"PHYS (-?\d+) (-?\d+)", res.stderr.decode("ascii"))
    uno_phys = (int(m[1]), int(m[2]))
    pic_b, pic_phys = run_mock(COMMANDS)
    pic = pic_b.decode("ascii")
    if args.verbose:
        print(uno.replace("\r\n", "\n"))

    problems = compare(pic, uno)
    # Uno tarafında yer STEP darbeleri ve DIR pininden sayıldı: eşitlik yön
    # ve adım sayısının (kaçan/fazla adım yok) doğru olduğunu gösterir.
    if uno_phys != pic_phys:
        problems.append(f"taşıyıcının gerçek yeri (adım): pic {pic_phys}, uno {uno_phys}")
    if problems:
        print("FARK VAR:")
        print("\n".join("  " + p for p in problems))
        return 1
    n_t = len([ln for ln in pic.split("\r\n") if T_RE.match(ln)])
    print(f"AYNI: {len(COMMANDS)} komut + demo, {pic.count('ok' + chr(13))} ok, "
          f"{pic.count('ERR ')} ERR, {n_t} T= satırı (toleranslı), kalan her satır birebir; "
          f"son gerçek yer {uno_phys} adım iki tarafta aynı")
    return 0


if __name__ == "__main__":
    sys.exit(main())
