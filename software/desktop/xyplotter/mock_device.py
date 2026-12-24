"""
mock_device.py - firmware B12'yi bilgisayarda taklit eden sahte cihaz.

Gerçek donanım olmadan uygulamayı ve testleri çalıştırmak için. Davranış
firmware/firmware_ccs/src/gcode.c, motion.c ve servo.c'den birebir alındı:
  * her yazılabilir karakteri yansıtır; '\\r' gelince "\\r\\n" basar,
    '\\n' gelince basmaz, boş satıra cevap vermez
  * 31 baytlık alım tamponu: firmware meşgulken fazla gelen bayt düşer
  * sayıları firmware gibi okur (2 ondalık, fazlası kesilir)
  * hata kodları 1-6, çalışma alanı X 0..420 / Y 0..360 mm
  * G0/G1/G2/G3 "T=... ms" basar; M114, M119 bilgi satırı basar
  * G28: limit anahtarlarını "fiziksel konum" üzerinden taklit eder;
    450 mm içinde anahtar yoksa ERR 5
  * kart üzerindeki butonlar (press_button) ve M800 demosu: istenmeden
    gelen satırlar
  * gecikmeler: time_scale=1 gerçek süre, 0 anında (testlerde)

G0/G1 ve G28 süreleri firmware'in 100 us'lik tik döngüsü birebir tekrarlanarak
hesaplanır (firmware_move_ms; algoritma simulation/plotter_sim.py'den). Yani
"T=" değerleri firmware'in tam sayı hesabıyla aynıdır. Uygulamanın süre
tahmini (gcode/timing.py, kapalı formül) testlerde buna karşı sınanır.

Farklar (bilinçli olarak basitleştirildi):
  * Yay parçaları tek tek çizilmez; yalnızca sınır kontrolleri, bitiş noktası
    ve formülle hesaplanan süre taklit edilir.
  * Komut işleme süresi (PIC'in komut çözerken harcadığı birkaç ms) ve UART'ın
    karakter karakter gönderimi taklit edilmez.
  * Gerçek elektrik/mekanik davranış (adım kaçırma, parazit, servo) yoktur.
    Bunlar için Proteus (gerçek hex ile) ve sonunda gerçek donanım gerekir.
"""
from __future__ import annotations

import math
import threading
import time
from collections import deque
from typing import Callable, Optional

from .config import MachineConfig
from .protocol import FIRMWARE_AREA_MM
from .gcode.timing import arc_time

VERSION = "B12"
RX_CAPACITY = 31             # uart.c: 32 baytlık halka tampon, en fazla 31 dolu
LINE_MAX = 32                # gcode.c: LINE_MAX (31 karakter + 0)

# Hata kodları (gcode.c)
E_OK, E_KOMUT, E_SAYI, E_PARAM, E_SINIR, E_HOME, E_UZUN = range(7)

# program.c: EEPROM'daki demo çizimi
DEMO_LINES = [
    "G0 X5 Y5", "M3", "G1 X25 Y5 F900", "G1 X25 Y25", "G1 X5 Y25", "G1 X5 Y5", "M5",
    "G0 X30 Y5", "M3", "G1 X50 Y5", "G1 X40 Y22.32", "G1 X30 Y5", "M5",
    "G0 X55 Y15", "M3", "G2 I10 J0", "M5", "G0 X0 Y0",
]


def _cdiv(a: int, b: int) -> int:
    """C'deki gibi sıfıra doğru yuvarlayan tam sayı bölme (Python // aşağı yuvarlar)."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


def _out_of(v: int, lim: int) -> bool:
    """mathx.c: out_of - v, -lim..+lim dışında mı."""
    return v > lim or v < -lim


def firmware_move_ms(ax: int, ay: int, f: int, cfg: MachineConfig) -> int:
    """motion.c: move_to + run_motion + tick_isr'in tik tik tekrarı.

    ax, ay: eksenlerdeki adım sayısı (mutlak), f: mm/dk. Firmware'in saydığı
    move_ms'i (ve "T=" ile bastığı değeri) döndürür. Durarak başlayan ve
    durarak biten hareket (RAMP_UP | RAMP_DN) içindir: G0, G1 ve G28 adımları.
    """
    major = max(ax, ay)
    if major == 0:
        return 0
    a, b, sh = ax, ay, 0
    while a > 32767 or b > 32767:                 # 32 bite sığsın diye küçült
        a >>= 1
        b >>= 1
        sh += 1
    length = max(math.isqrt(a * a + b * b) << sh, major)
    spm = int(cfg.motion.steps_per_mm)
    v = f * spm // 60                              # adım/s (80 adım/mm'de f x 4 / 3)
    base = v * 65536 // 10000                      # tek eksen faz artışı
    inc = min(max(base * major // length, 1), 32768)
    k = 65536 / 10000
    acc_dinc = int(cfg.motion.accel_mm_s2 * spm * 0.001 * k)    # 262
    start_inc = int(cfg.motion.start_speed_mm_s * spm * k)       # 2621
    min_inc = inc if inc < start_inc else start_inc
    cur = min_inc
    decel = False
    acc_steps = 0
    phase = 0
    left = major
    ticks = 0
    ms = 0
    while left:
        ticks += 1                                 # motion_isr_step (her 100 us)
        phase += cur
        if phase >= 65536:                         # faz taştı: bir adım
            phase -= 65536
            left -= 1
            if left == 0:
                break
            if not decel:
                if cur < inc:
                    acc_steps += 1                 # hızlanırken atılan adım
                if left <= acc_steps:
                    decel = True                   # yavaşlama zamanı
        if ticks % 10 == 0:                        # motion_isr_ms (her 1 ms)
            ms += 1
            if decel:
                cur = cur - acc_dinc if cur >= min_inc + acc_dinc else min_inc
            elif cur < inc:
                cur = min(cur + acc_dinc, inc)
    return ms


class MockDevice:
    def __init__(self, cfg: Optional[MachineConfig] = None, time_scale: float = 0.0,
                 physical_start_mm: tuple[float, float] = (120.0, 150.0)) -> None:
        self.cfg = cfg or MachineConfig()
        self.time_scale = time_scale
        self.on_output: Optional[Callable[[bytes], None]] = None
        self.sleep = time.sleep
        #: Taşıyıcının gerçek yeri (mm, G28'den sonraki koordinat sistemiyle).
        #: Limit anahtarı -HOME_PULL_MM'de (sıfırın 1 mm gerisinde).
        self.physical_start_mm = physical_start_mm
        # Hata enjeksiyonu (testler için)
        self.mute_results = False       # echo var, ok/ERR yok -> zaman aşımı
        # Kilit yalnızca iki thread'in paylaştığı kuyrukları korur: alım tamponu
        # (taşıyıcı thread'i yazar) ve buton olayları. Firmware durumuna (konum,
        # satır...) yalnızca cihazın kendi thread'i dokunur.
        self._lock = threading.Lock()
        self.power_on(emit=False)

    # ------------------------------------------------------------------ durum
    def power_on(self, emit: bool = True) -> None:
        """Açılış / reset: her şey sıfırlanır, açılış mesajı basılır."""
        with self._lock:
            spm = self.cfg.motion.steps_per_mm
            self.rx: deque[int] = deque()
            self.rx_dropped = 0
            self.line: list[str] = []
            self.line_ovf = False
            self.pos = [0, 0]                         # adım (firmware'in sandığı)
            self.phys = [self.physical_start_mm[0] * spm, self.physical_start_mm[1] * spm]
            self.feed = int(self.cfg.motion.feed_default)
            self.pen_down = False
            self.pen_known = True
            self.motors_on = False
            self.err_led = False
            self.demo_active = False
            self.demo_idx = 0
            self.buttons_held = {"BTN1": False, "BTN2": False}
            self._btn_events: deque[str] = deque()
            self.executed: list[tuple[str, int]] = []    # (satır, hata kodu) geçmişi
            self.virtual_time = 0.0                      # toplam hareket/bekleme süresi (s)
        if emit:
            self._emit(f"XY Plotter {VERSION} hazir\r\n")

    @property
    def position_mm(self) -> tuple[float, float]:
        spm = self.cfg.motion.steps_per_mm
        return self.pos[0] / spm, self.pos[1] / spm

    # --------------------------------------------------- "donanım" girişleri
    def rx_isr(self, data: bytes) -> None:
        """uart.c: rda_isr - gelen baytları halka tampona koy, doluysa at."""
        with self._lock:
            for b in data:
                if len(self.rx) < RX_CAPACITY:
                    self.rx.append(b)
                else:
                    self.rx_dropped += 1

    def press_button(self, which: str) -> None:
        """Kart üzerindeki buton: 'home' (BTN1 kısa), 'home_long' (BTN1 1 s),
        'pen' (BTN2 kısa). Ana döngü alım tamponu boşken işler."""
        with self._lock:
            self._btn_events.append(which)

    def has_work(self) -> bool:
        with self._lock:
            pending = bool(self.rx or self._btn_events)
        return pending or (self.demo_active and not self.line)

    # ------------------------------------------------------------ ana döngü
    def step(self) -> bool:
        """main.c'deki while döngüsünün bir turu. İş yaptıysa True."""
        with self._lock:
            c = self.rx.popleft() if self.rx else None
            event = self._btn_events.popleft() if (c is None and self._btn_events) else None
        ready = False
        did = False
        if c is not None:                       # önce seri porttan gelen karakter
            ready = self._input_char(c)
            did = True
        else:
            if event is not None:               # sonra butonlar
                ready = self._load_preset(event)
                did = True
            if not ready and self.demo_active:  # en son demo
                was_active = True
                ready = self._demo_load_next()
                did = did or ready or (was_active and not self.demo_active)
        if ready:
            err = self._execute()
            if err != E_OK:
                self._demo_stop()
        return did

    def run_until_idle(self, max_steps: int = 100000) -> None:
        for _ in range(max_steps):
            if not self.step():
                return

    # --------------------------------------------------------- satır toplama
    def _input_char(self, c: int) -> bool:
        """gcode.c: gcode_input."""
        if c in (0x0D, 0x0A):
            if c == 0x0D:
                self._emit("\r\n")
            return len(self.line) != 0
        if c in (0x08, 0x7F):
            if self.line:
                self.line.pop()
                self._emit("\b \b")
        elif 0x20 <= c <= 0x7E:
            if len(self.line) < LINE_MAX - 1:
                self.line.append(chr(c))
                self._emit(chr(c))
            else:
                self.line_ovf = True          # B12: satır ERR 6 alacak
        return False

    def _load_preset(self, which: str) -> bool:
        """gcode.c: gcode_load_preset - buton komutunu satıra yaz ve göster."""
        if self.line:
            return False
        if which == "home":
            text = "G28"
        elif which == "pen":
            text = "M5" if self.pen_down else "M3"
        elif which == "home_long":
            text = "M800"
        else:
            return False
        self.line = list(text)
        self._emit(text + "\r\n")
        return True

    def _demo_load_next(self) -> bool:
        """program.c: demo_load_next."""
        if self.line:
            return False
        if self.demo_idx >= len(DEMO_LINES):
            self.demo_active = False
            self._emit("DEMO son\r\n")
            return False
        text = DEMO_LINES[self.demo_idx]
        self.demo_idx += 1
        self.line = list(text)
        self._emit(text + "\r\n")
        return True

    def _demo_stop(self) -> None:
        if self.demo_active:
            self.demo_active = False
            self._emit("DEMO hata\r\n")

    # ---------------------------------------------------------- çalıştırma
    def _execute(self) -> int:
        """gcode.c: gcode_execute."""
        text = "".join(self.line)
        self._s = text + "\0"                # C dizisi gibi sonda 0 olsun
        err = self._parse_line()
        if err == E_OK:
            err = self._exec_g() if self._cmd == "G" else self._exec_m()
        self.err_led = err != E_OK
        self.executed.append((text, err))
        self.line = []
        if not self.mute_results:
            self._emit("ok\r\n" if err == E_OK else f"ERR {err}\r\n")
        return err

    def _parse_num(self) -> tuple[int, bool]:
        """gcode.c: parse_num - sayıyı 'mm x 100' tam sayısı olarak oku."""
        s, i = self._s, self._pi
        neg = False
        if s[i] == "-":
            neg, i = True, i + 1
        elif s[i] == "+":
            i += 1
        v, nd = 0, 0
        while "0" <= s[i] <= "9":
            if v > 100000:
                self._pi = i
                return 0, False                     # çok büyük sayı
            v = v * 10 + (ord(s[i]) - 48)
            i += 1
            nd += 1
        v *= 100
        if s[i] == ".":
            i += 1
            if "0" <= s[i] <= "9":
                v += (ord(s[i]) - 48) * 10
                i += 1
                nd += 1
                if "0" <= s[i] <= "9":
                    v += ord(s[i]) - 48
                    i += 1
                while "0" <= s[i] <= "9":          # fazla haneler atılır (yuvarlanmaz)
                    i += 1
        self._pi = i
        if nd == 0:
            return 0, False
        return (-v if neg else v), True

    def _parse_line(self) -> int:
        """gcode.c: parse_line (B12)."""
        if self.line_ovf:
            self.line_ovf = False
            return E_UZUN
        s = self._s
        self._pi = 0
        while s[self._pi] == " ":
            self._pi += 1
        self._cmd = s[self._pi].upper()
        self._pi += 1
        if self._cmd not in ("G", "M"):
            return E_KOMUT
        v, ok = self._parse_num()
        if not ok:
            return E_SAYI
        v = _cdiv(v, 100)
        if v < 0 or v > 999:
            return E_KOMUT
        self._code = v
        self._tx, self._ty = self.pos
        self._ci = self._cj = 0
        self._sv = -1
        self._hasx = self._hasy = False
        f_min, f_max = int(self.cfg.motion.feed_min), int(self.cfg.motion.feed_max)
        while True:
            while s[self._pi] == " ":
                self._pi += 1
            if s[self._pi] == "\0":
                break
            p = s[self._pi].upper()
            self._pi += 1
            v, ok = self._parse_num()
            if not ok:
                return E_SAYI
            if p in "XYIJ":
                steps = _cdiv(v * 4, 5)              # mm x 100 -> adım (x 80 / 100)
                if p == "X":
                    self._tx, self._hasx = steps, True
                elif p == "Y":
                    self._ty, self._hasy = steps, True
                elif p == "I":
                    self._ci = steps
                else:
                    self._cj = steps
            elif p == "S":
                self._sv = _cdiv(v, 100)
            elif p == "F":
                self.feed = min(max(_cdiv(v, 100), f_min), f_max)   # hata olsa da kalır
            else:
                return E_PARAM
        xh, yh = self._half_steps()
        if _out_of(self._tx - xh, xh) or _out_of(self._ty - yh, yh):
            return E_SINIR
        return E_OK

    def _half_steps(self) -> tuple[int, int]:
        # Firmware'in sınırı (config.h), uygulamanın alanı değil: uygulama 200 x 200'e
        # kısıtlasa da kart 420 x 360'a kadar kabul eder.
        spm = self.cfg.motion.steps_per_mm
        fx, fy = FIRMWARE_AREA_MM
        return (int(fx * spm) // 2, int(fy * spm) // 2)

    def _exec_g(self) -> int:
        code = self._code
        spm = self.cfg.motion.steps_per_mm
        if code in (0, 1):
            f = int(self.cfg.motion.feed_max) if code == 0 else self.feed
            dx, dy = self._tx - self.pos[0], self._ty - self.pos[1]
            ms = firmware_move_ms(abs(dx), abs(dy), f, self.cfg)
            self._move_to(self._tx, self._ty, ms / 1000)
            self._emit(f"T={ms & 0xFFFF} ms\r\n")               # move_ms 16 bit, taşabilir
            return E_OK
        if code in (2, 3):
            return self._arc(ccw=code == 3)
        if code == 28:
            self._pen_set(False)
            for axis in (0, 1):
                if not self._home_axis(axis):
                    return E_HOME
            return E_OK
        if code == 92:
            if not self._hasx and not self._hasy:
                self._tx = self._ty = 0
            self.pos = [self._tx, self._ty]
            return E_OK
        return E_KOMUT

    def _arc(self, ccw: bool) -> int:
        """motion.c: arc_prepare'in kontrolleri + süre."""
        ci, cj = self._ci, self._cj
        if ci == 0 and cj == 0:
            return E_PARAM
        if _out_of(ci, 20000) or _out_of(cj, 20000):    # ARC_IJ_MAX: 250 mm
            return E_PARAM
        rad = math.isqrt(ci * ci + cj * cj)
        cx, cy = self.pos[0] + ci, self.pos[1] + cj
        # config.h: ARC_X_HALF / ARC_Y_HALF. 16 bitlik yay hesabı yüzünden her
        # eksende en fazla 16383; kısa eksende eksenin kendi yarısı.
        xh, yh = self._half_steps()
        axh, ayh = min(xh, 16383), min(yh, 16383)
        if _out_of(cx - axh, axh - rad) or _out_of(cy - ayh, ayh - rad):
            return E_SINIR
        ex, ey = self._tx - cx, self._ty - cy
        if _out_of(ex, 32767) or _out_of(ey, 32767):
            return E_PARAM
        spm = self.cfg.motion.steps_per_mm
        a0 = math.atan2(self.pos[1] - cy, self.pos[0] - cx)
        a1 = math.atan2(ey, ex)
        sweep = ((a1 - a0) if ccw else (a0 - a1)) % (2 * math.pi)
        if sweep < 1e-9:
            sweep = 2 * math.pi
        t = arc_time(rad / spm * sweep, self.feed, self.cfg)
        self._move_to(self._tx, self._ty, t)
        self._emit(f"T={min(int(t * 1000), 65535)} ms\r\n")
        return E_OK

    def _home_axis(self, axis: int) -> bool:
        """motion.c: home_axis - anahtar 'fiziksel' konumda -pull_mm'de."""
        h, spm = self.cfg.homing, self.cfg.motion.steps_per_mm
        switch = -h.pull_mm * spm
        dist = (self.phys[axis] - switch) / spm         # anahtara olan uzaklık (mm)
        fast, slow = int(h.fast_mm_min), int(h.slow_mm_min)

        def jog_s(mm: float, f: int) -> float:       # motion.c: jog (tek eksen)
            return firmware_move_ms(int(round(mm * spm)), 0, f, self.cfg) / 1000

        if dist > h.max_mm:
            self._delay(jog_s(h.max_mm, fast))
            self.phys[axis] -= h.max_mm * spm
            return False
        self._delay(jog_s(dist, fast) + jog_s(h.back_mm, fast)
                    + jog_s(h.back_mm, slow) + jog_s(h.pull_mm, fast))
        self.phys[axis] = 0
        self.pos[axis] = 0
        self.motors_on = True
        return True

    def _move_to(self, tx: int, ty: int, seconds: float) -> None:
        self.motors_on = True                            # run_motion sürücüleri açar
        self.phys[0] += tx - self.pos[0]
        self.phys[1] += ty - self.pos[1]
        self.pos = [tx, ty]
        self._delay(seconds)

    def _exec_m(self) -> int:
        code = self._code
        if code == 3:
            self._pen_set(True)
        elif code == 5:
            self._pen_set(False)
        elif code == 17:
            self.motors_on = True
        elif code == 18:
            self.motors_on = False
        elif code == 114:
            self._emit(f"X:{self._print_mm(self.pos[0])} Y:{self._print_mm(self.pos[1])}\r\n")
        elif code == 119:
            spm = self.cfg.motion.steps_per_mm
            sw = -self.cfg.homing.pull_mm * spm
            xm = int(self.phys[0] <= sw)
            ym = int(self.phys[1] <= sw)
            b1, b2 = int(self.buttons_held["BTN1"]), int(self.buttons_held["BTN2"])
            self._emit(f"X_MIN:{xm} Y_MIN:{ym} BTN1:{b1} BTN2:{b2}\r\n")
        elif code == 280:
            if self._sv < 0 or self._sv > 180:
                return E_PARAM
            self.pen_known = False                       # B12
            self._delay(self.cfg.pen.servo_wait_s)
        elif code == 800:
            if not self.demo_active:
                self.demo_active = True
                self.demo_idx = 0
                self._emit("DEMO\r\n")
        else:
            return E_KOMUT
        return E_OK

    def _pen_set(self, down: bool) -> None:
        """servo.c: pen_set (B12)."""
        if self.pen_known and down == self.pen_down:
            return
        self.pen_down = down
        self.pen_known = True
        self._delay(self.cfg.pen.servo_wait_s)

    @staticmethod
    def _print_mm(steps: int) -> str:
        """gcode.c: print_mm - adımı '12.34' biçiminde mm olarak yaz (16 bit hesap)."""
        sign = "-" if steps < 0 else ""
        a = min(abs(steps), 52000)
        v = a + a // 4
        return f"{sign}{v // 100}.{v % 100:02d}"

    # ----------------------------------------------------------- yardımcılar
    def _delay(self, seconds: float) -> None:
        # Bekleme sırasında kilit tutulmuyor: taşıyıcı thread'i rx_isr ile
        # tampona bayt koymaya devam eder (firmware'de de UART kesmesi hareket
        # sırasında çalışır ve tampon dolunca bayt düşer).
        self.virtual_time += seconds
        if self.time_scale > 0 and seconds > 0:
            self.sleep(seconds * self.time_scale)

    def _emit(self, text: str) -> None:
        if self.on_output:
            self.on_output(text.encode("ascii"))
