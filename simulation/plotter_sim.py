"""
XY Plotter firmware simulatoru (B12 ile ayni hesap: ivme rampasi ve yay tablosu dahil)

Firmware'deki Bresenham + faz biriktirici + mm/adim donusumunu birebir
tekrarlar; G2/G3 yaylari da firmware'deki tam sayi algoritmasiyla
parcalara bolunur. M800 firmware'deki demo cizimini calistirir. Kalemin gectigi yolu gercek zamanli canlandirir ve kalem
hizini zamana gore cizer. Kalem asagidayken (M3) cizilen yol duz, yukaridayken
(M5) noktali gosterilir. G28 burada anahtar olmadigi icin (0, 0)'a hizli gidis
olarak taklit edilir.

Kullanim:
    python plotter_sim.py                  -> ornek G-code, gercek hizda
    python plotter_sim.py cizim.gcode      -> dosyadaki G-code, gercek hizda
    python plotter_sim.py cizim.gcode 4    -> 4 kat hizli canlandir
    python plotter_sim.py cizim.gcode 0    -> canlandirma yok, sadece sonuc
    python plotter_sim.py - 4              -> ornek G-code, 4 kat hizli

Gerekenler: pip install matplotlib
"""
import sys
import time
import math
import bisect
import matplotlib.pyplot as plt

F_MIN, F_MAX, F_DEFAULT = 10, 3000, 1500
# Calisma alani (config.h, B12): X 0..420 mm, Y 0..360 mm (adim = mm x 80).
# B11'de iki eksende +-30000 adim (+-375 mm) idi.
X_MAX, Y_MAX = 420 * 80, 360 * 80
# Yay: 16 bit hesap yuzunden tam daire her eksende en fazla 0..32766 adim
# (config.h ARC_X_HALF = 16383, ARC_Y_HALF = Y_HALF = 14400).
ARC_X_HALF, ARC_Y_HALF = 16383, Y_MAX // 2
LINE_MAX = 31                    # B12: daha uzun satir ERR 6 (calistirilmaz)

PEN_WAIT = 0.25                  # s, firmware'deki SERVO_WAIT_MS

# Ivme (config.h ile ayni): 500 mm/s^2, baslangic 5 mm/s
ACC_DINC, START_INC = 262, 2621
RAMP_UP, RAMP_DN = 1, 2

# Yay: parca acisinin cos/sin tablosu (motion.c ile ayni). ARC_TAYLOR = True
# yapilirsa eski Taylor yontemi kullanilir (firmware'de config.h ARC_TAYLOR).
ARC_TAYLOR = False
ARC_TAB_N = [12, 16, 24, 32, 48, 64, 96, 128, 192, 256, 384]
ARC_TAB_C = [14189, 15137, 15826, 16069, 16244, 16305, 16349, 16364, 16375, 16379, 16382]
ARC_TAB_S = [8192, 6270, 4240, 3196, 2139, 1606, 1072, 804, 536, 402, 268]

# Firmware'deki M800 demosu (program.c ile ayni satirlar)
DEMO_LINES = [
    "G0 X5 Y5", "M3", "G1 X25 Y5 F900", "G1 X25 Y25", "G1 X5 Y25", "G1 X5 Y5", "M5",
    "G0 X30 Y5", "M3", "G1 X50 Y5", "G1 X40 Y22.32", "G1 X30 Y5", "M5",
    "G0 X55 Y15", "M3", "G2 I10 J0", "M5", "G0 X0 Y0",
]
DEMO = "G92\nM800\nM114\n"



def cdiv(a, b):
    """C'deki gibi sifira dogru yuvarlayan tam sayi bolme."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


def isqrt32(n):
    r, b = 0, 0x40000000
    while b > n:
        b >>= 2
    while b:
        if n >= r + b:
            n -= r + b
            r = (r >> 1) + b
        else:
            r >>= 1
        b >>= 2
    return r


def parse_num(s):
    """'12.5' -> 1250 (firmware gibi: mm x 100, en fazla 2 ondalik)."""
    neg = s.startswith("-")
    s = s.lstrip("+-")
    whole, _, frac = s.partition(".")
    if not whole and not frac:
        raise ValueError
    v = int(whole or 0) * 100 + int((frac + "00")[:2] or 0)
    return -v if neg else v


Q14, TWO_PI_Q14 = 16384, 102944


class Plotter:
    def __init__(self):
        self.x = self.y = 0          # adim
        self.feed = F_DEFAULT
        self.cur_inc = 0             # firmware'deki cur_inc: hareketler arasi korunur
        self.segments = []           # (adim noktalari, zamanlar (s), kalem yukarida mi)
        self.t = 0.0                 # toplam gecen zaman (s)
        self.pen_down = False

    def move_to(self, tx, ty, f, flags=RAMP_UP | RAMP_DN):
        """Firmware'deki move_to + run_motion + tick_isr'in aynisi (tik tik)."""
        dx, dy = tx - self.x, ty - self.y
        if dx == 0 and dy == 0:
            return 0, [], []
        sx, sy = (1 if dx >= 0 else -1), (1 if dy >= 0 else -1)
        ax, ay = abs(dx), abs(dy)
        x_major = ax >= ay
        major, minor = (ax, ay) if x_major else (ay, ax)

        a, b, sh = ax, ay, 0
        while a > 32767 or b > 32767:
            a >>= 1
            b >>= 1
            sh += 1
        length = max(isqrt32(a * a + b * b) << sh, major)

        v = cdiv(f * 4, 3)
        base = cdiv(v * 65536, 10000)
        inc = min(max(cdiv(base * major, length), 1), 32768)

        # run_motion
        min_inc = inc if inc < START_INC else START_INC
        cur = self.cur_inc
        if (flags & RAMP_UP) or cur < min_inc:
            cur = min_inc
        if cur > inc:
            cur = inc
        decel, dec_on, acc_steps = False, bool(flags & RAMP_DN), 0
        if dec_on and not (flags & RAMP_UP):
            n = (cur - min_inc) // ACC_DINC
            acc_steps = cdiv(n * (cur + min_inc) * 5, 65536)

        diff, acc, phase, left, ticks, ms = major - minor, major // 2, 0, major, 0, 0
        x, y = self.x, self.y
        pts = [(x, y)]
        times = [0.0]
        while left:
            ticks += 1
            phase += cur                      # motion_isr_step
            if phase >= 65536:
                phase -= 65536
                minor_step = acc >= diff
                acc = acc - diff if minor_step else acc + minor
                if x_major:
                    x += sx
                    y += sy if minor_step else 0
                else:
                    y += sy
                    x += sx if minor_step else 0
                pts.append((x, y))
                times.append(ticks * 1e-4)   # 1 tik = 100 us
                left -= 1
                if left == 0:
                    break
                if not decel:
                    if cur < inc:
                        acc_steps += 1
                    if dec_on and left <= acc_steps:
                        decel = True
            if ticks % 10 == 0:               # motion_isr_ms (1 ms)
                ms += 1
                if decel:
                    cur = cur - ACC_DINC if cur >= min_inc + ACC_DINC else min_inc
                elif cur < inc:
                    cur = min(cur + ACC_DINC, inc)
        self.cur_inc = cur
        self.x, self.y = tx, ty
        return ms, pts, times

    def move_ms(self, tx, ty, f, flags=RAMP_UP | RAMP_DN):
        ms, pts, times = self.move_to(tx, ty, f, flags)
        if pts:
            self.segments.append((pts, [self.t + t for t in times], not self.pen_down))
            self.t += times[-1]
        return ms

    def move(self, tx, ty, f):
        return f"T={self.move_ms(tx, ty, f)} ms"

    def arc(self, tx, ty, ci, cj, ccw):
        """Firmware'deki arc_to'nun aynisi. Toplam sureyi (ms) dondurur."""
        if (ci == 0 and cj == 0) or abs(ci) > 20000 or abs(cj) > 20000:
            raise ValueError
        r0x, r0y = -ci, -cj
        rad = isqrt32(r0x * r0x + r0y * r0y)
        cx, cy = self.x + ci, self.y + cj
        if abs(cx - ARC_X_HALF) > ARC_X_HALF - rad or abs(cy - ARC_Y_HALF) > ARC_Y_HALF - rad:
            raise ValueError
        rex, rey = tx - cx, ty - cy
        if abs(rex) > 32767 or abs(rey) > 32767:
            raise ValueError
        ideal = cdiv(rad * 157, 2000)
        if ARC_TAYLOR:
            n = min(max(ideal, 12), 400)
            a = cdiv(TWO_PI_Q14, n)
            a2 = cdiv(a * a, Q14); a3 = cdiv(a2 * a, Q14); a4 = cdiv(a3 * a, Q14); a5 = cdiv(a4 * a, Q14)
            sstep = a - cdiv(a3, 6) + cdiv(a5, 120)
            cstep = Q14 - cdiv(a2, 2) + cdiv(a4, 24)
        else:
            i = len(ARC_TAB_N) - 1
            while i > 0 and ARC_TAB_N[i] > ideal:
                i -= 1
            n, cstep, sstep = ARC_TAB_N[i], ARC_TAB_C[i], ARC_TAB_S[i]
        if not ccw:
            sstep = -sstep
        cosk, sink = Q14, 0
        cr_prev = r0x * rey - r0y * rex
        total = 0
        fl = RAMP_UP
        for k in range(1, n + 5):
            tmp = cdiv(cosk * cstep - sink * sstep, Q14)
            sink = cdiv(sink * cstep + cosk * sstep, Q14)
            cosk = tmp
            if k % 16 == 0:
                mag = isqrt32(cosk * cosk + sink * sink)
                cosk, sink = cdiv(cosk * Q14, mag), cdiv(sink * Q14, mag)
            rx = cdiv(r0x * cosk - r0y * sink, Q14)
            ry = cdiv(r0x * sink + r0y * cosk, Q14)
            cr_now = rx * rey - ry * rex
            dot = rx * rex + ry * rey
            if dot > 0 and ((ccw and cr_prev > 0 and cr_now <= 0) or (not ccw and cr_prev < 0 and cr_now >= 0)):
                break
            total += self.move_ms(cx + rx, cy + ry, self.feed, fl)
            fl = 0
            cr_prev = cr_now
        total += self.move_ms(tx, ty, self.feed, fl | RAMP_DN)
        return total

    def pen(self, down):
        if down != self.pen_down:
            self.pen_down = down
            self.t += PEN_WAIT           # servo yerine otursun diye bekleme

    def run(self, line):
        if len(line.rstrip("\r\n")) > LINE_MAX:       # B12: ERR 6
            raise ValueError
        line = line.split(";")[0].strip().upper()
        if not line:
            return None
        words = line.split()
        cmd, code = words[0][0], cdiv(parse_num(words[0][1:]), 100)
        tx, ty, has_x, has_y, sval = self.x, self.y, False, False, None
        ci = cj = 0
        for w in words[1:]:
            p, v = w[0], parse_num(w[1:])
            if p == "S":
                sval = cdiv(v, 100)
            elif p == "X":
                tx, has_x = cdiv(v * 4, 5), True
            elif p == "Y":
                ty, has_y = cdiv(v * 4, 5), True
            elif p == "I":
                ci = cdiv(v * 4, 5)
            elif p == "J":
                cj = cdiv(v * 4, 5)
            elif p == "F":
                self.feed = min(max(cdiv(v, 100), F_MIN), F_MAX)
            else:
                raise ValueError
        if not (0 <= tx <= X_MAX and 0 <= ty <= Y_MAX):   # B12: negatif hedef de ERR 4
            raise ValueError

        if cmd == "G" and code in (0, 1):
            return self.move(tx, ty, F_MAX if code == 0 else self.feed)
        if cmd == "G" and code in (2, 3):
            return f"T={self.arc(tx, ty, ci, cj, code == 3)} ms"
        if cmd == "M" and code == 800:
            out = []
            for dl in DEMO_LINES:
                r = self.run(dl)
                out.append(f"\n   {dl:<22} {r or ''}  ok")
            return "DEMO" + "".join(out) + "\n   DEMO bitti"
        if cmd == "G" and code == 28:
            self.pen(False)
            self.move(0, 0, F_MAX)
            return "(sim: anahtar yok, (0,0)'a gidildi)"
        if cmd == "M" and code in (3, 5):
            self.pen(code == 3)
            return None
        if cmd == "M" and code == 280:
            if sval is None or not 0 <= sval <= 180:
                raise ValueError
            self.t += PEN_WAIT
            return None
        if cmd == "G" and code == 92:
            if not has_x and not has_y:
                tx = ty = 0
            self.x, self.y = tx, ty
            return None
        if cmd == "M" and code == 114:
            return f"X:{cdiv(self.x * 5, 4) / 100:.2f} Y:{cdiv(self.y * 5, 4) / 100:.2f}"
        if cmd == "M" and code in (17, 18):
            return None
        raise ValueError


def place_window(fig, w_px=1100, h_px=680):
    """Pencereyi ekranin ortasina, ekrana sigacak boyutta koy (TkAgg ve Qt)."""
    mgr = plt.get_current_fig_manager()
    try:                                            # TkAgg (Windows varsayilani)
        win = mgr.window
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        w, h = min(w_px, sw - 80), min(h_px, sh - 140)   # gorev cubugu payi
        win.wm_geometry(f"{w}x{h}+{(sw - w) // 2}+{max(10, (sh - h) // 2 - 40)}")
        return
    except Exception:
        pass
    try:                                            # Qt
        win = mgr.window
        geo = win.screen().availableGeometry()
        w, h = min(w_px, geo.width() - 40), min(h_px, geo.height() - 40)
        win.setGeometry(geo.x() + (geo.width() - w) // 2, geo.y() + (geo.height() - h) // 2, w, h)
    except Exception:
        pass


def main():
    text = open(sys.argv[1]).read() if len(sys.argv) > 1 and sys.argv[1] != "-" else DEMO
    speed = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0
    p = Plotter()
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            out = p.run(line)
            print(f"{line.strip():<24} {out or ''}  ok")
        except (ValueError, IndexError):
            print(f"{line.strip():<24} ERR")
    if not p.segments:
        return

    BLUE, GRAY = "tab:blue", "0.6"
    segs = []
    for pts, ts, rapid in p.segments:
        length = math.hypot(pts[-1][0] - pts[0][0], pts[-1][1] - pts[0][1]) / 80   # mm
        segs.append({
            "x": [q[0] / 80 for q in pts], "y": [q[1] / 80 for q in pts], "t": ts,
            "rapid": rapid, "v": length / (ts[-1] - ts[0]),
        })

    fig = plt.figure("XY Plotter simulasyonu", figsize=(11, 6.8))
    gs = fig.add_gridspec(2, 1, height_ratios=[3, 1.2])
    ax1 = fig.add_subplot(gs[0])
    ax2 = fig.add_subplot(gs[1])

    # Alt grafik: kalem hizi - zaman (her hareketin ortalamasi)
    for sg in segs:
        ax2.plot([sg["t"][0], sg["t"][-1]], [sg["v"], sg["v"]], ":" if sg["rapid"] else "-",
                 color=GRAY if sg["rapid"] else BLUE, lw=2)
    ax2.set_xlim(0, p.t)
    ax2.set_ylim(0, max(sg["v"] for sg in segs) * 1.15)
    ax2.set_xlabel("Zaman (s)")
    ax2.set_ylabel("Kalem hizi (mm/s)")
    ax2.grid(True, alpha=0.3)
    now_line = ax2.axvline(0, color="r")

    # Ust grafik: yol
    allx = [v for sg in segs for v in sg["x"]]
    ally = [v for sg in segs for v in sg["y"]]
    ax1.set_xlim(min(allx) - 2, max(allx) + 2)
    ax1.set_ylim(min(ally) - 2, max(ally) + 2)
    ax1.set_aspect("equal")
    ax1.set_xlabel("X (mm)")
    ax1.set_ylabel("Y (mm)")
    ax1.grid(True, alpha=0.3)
    ax1.set_title("XY Plotter simulasyonu (80 adim/mm)")
    ax1.plot([], [], "-", color=BLUE, label="Kalem asagi (M3)")
    ax1.plot([], [], ":", color=GRAY, label="Kalem yukari (M5)")
    ax1.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0))
    pen, = ax1.plot([], [], "ro")
    info = ax1.text(1.01, 0.0, "", transform=ax1.transAxes, va="bottom", family="monospace")
    for sg in segs:
        sg["line"], = ax1.plot([], [], ":" if sg["rapid"] else "-",
                               color=GRAY if sg["rapid"] else BLUE, lw=1 if sg["rapid"] else 1.5)
    fig.tight_layout()
    place_window(fig)

    def draw_until(tnow):
        """tnow anina kadar atilan adimlari ciz."""
        last = None
        for sg in segs:
            if sg["t"][0] > tnow:
                break
            n = bisect.bisect_right(sg["t"], tnow)          # tnow'a kadar kac nokta
            sg["line"].set_data(sg["x"][:n], sg["y"][:n])
            last = sg, n
        if last:
            sg, n = last
            pen.set_data([sg["x"][n - 1]], [sg["y"][n - 1]])
            moving = n < len(sg["t"])
            v_txt = f"{sg['v']:5.1f} mm/s" if moving else "   dur"
            info.set_text(f"t = {tnow:5.2f} s\nv = {v_txt}")
        now_line.set_xdata([tnow, tnow])

    if speed <= 0:
        draw_until(p.t)
        plt.show()
        return

    # Canlandirma duvar saatine bagli: cizim ne kadar yavas olursa olsun
    # kalem her an gercek zamanda olmasi gereken yerde gosterilir.
    plt.ion()
    plt.show()
    start = time.perf_counter()
    while plt.fignum_exists(fig.number):
        tnow = min((time.perf_counter() - start) * speed, p.t)
        draw_until(tnow)
        plt.pause(1 / 30)                                   # ~30 kare/s
        if tnow >= p.t:
            break
    plt.ioff()
    if plt.fignum_exists(fig.number):
        plt.show()


if __name__ == "__main__":
    main()
