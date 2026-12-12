"""
gcode/timing.py - komut sürelerinin tahmini (saf fonksiyonlar).

Firmware'in hareket profilini taklit eder (docs/protocol.md §8, motion.c):
  * Hız ve ivme uzun eksen (adım sayısı büyük olan) üzerinden hesaplanır.
  * Her G0/G1 durarak başlar ve durarak biter: başlangıç hızından (5 mm/s)
    sabit ivmeyle (500 mm/s²) hedef hıza çıkar, sonda aynı ivmeyle yavaşlar.
  * Hızlar firmware'deki tam sayı "faz artışı" biriminde hesaplanır, böylece
    yuvarlamalar da aynı olur.

Bu tahmin üç yerde kullanılır: zaman aşımı, kalan süre ve canlı görünüm (kalemin
hareket sırasındaki yeri, motion.py). Firmware'in tik tik modeliyle karşılaştırıldı (tests/test_gcode.py,
mock_device.firmware_move_ms):
  * dokümandaki örneklerde fark 1 ms'nin altında
  * birkaç mm'lik hızlı hareketlerde ±10 ms'ye kadar: firmware hızı her 1 ms'de
    bir basamakla artırıyor, formül sürekli ivme varsayıyor. Fark iki yönde de
    çıktığı için toplam süreyi kaydırmıyor.
Tik tik modeli her harekette yüz binlerce adım sayabildiği için tahminde
kullanılmadı: büyük bir dosyanın süresini hesaplamak saniyeler sürerdi.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from ..config import MachineConfig
from .machine import MachineState, target_of
from .parser import GCommand

# Firmware'deki tam sayı birimleri (motion.c):
#   tik = 100 us; her tikte faz += artış; faz 16 biti taşınca bir adım.
#   adım/s = artış x 10000 / 65536
TICK_HZ = 10000
PHASE_FULL = 65536
INC_MAX = 32768          # en fazla iki tikte bir adım (5000 adım/s)


def _inc_to_rate(inc: float) -> float:
    return inc * TICK_HZ / PHASE_FULL


def _ramp_constants(cfg: MachineConfig) -> tuple[int, int]:
    """config.h'deki ACC_DINC ve START_INC'i ayarlardan aynı formülle hesapla."""
    spm = cfg.motion.steps_per_mm
    k = PHASE_FULL / TICK_HZ                       # 6,5536
    acc_dinc = int(cfg.motion.accel_mm_s2 * spm * 0.001 * k)   # 500 -> 262
    start_inc = int(cfg.motion.start_speed_mm_s * spm * k)     # 5 -> 2621
    return acc_dinc, start_inc


@dataclass(frozen=True)
class Ramp:
    """Yamuk (ya da kısa harekette üçgen) hız profili: v0 hızıyla başla, a
    ivmesiyle v1'e çık, sonda aynı ivmeyle yavaşla. Birim adım ya da mm olabilir."""

    s: float                 # toplam yol
    v0: float = 1.0          # başlangıç hızı (birim/s)
    v1: float = 1.0          # hedef hız
    a: float = 0.0           # ivme (birim/s²)

    def _peak(self) -> tuple[float, float]:
        """(ulaşılan en yüksek hız, hızlanırken gidilen yol)"""
        s_acc = (self.v1 ** 2 - self.v0 ** 2) / (2 * self.a)
        if 2 * s_acc <= self.s:                              # yamuk: tam hıza çıkabiliyor
            return self.v1, s_acc
        return math.sqrt(self.v0 ** 2 + self.a * self.s), self.s / 2    # üçgen

    @property
    def duration(self) -> float:
        if self.s <= 0:
            return 0.0
        if self.v1 <= self.v0 or self.a <= 0:
            return self.s / self.v1
        v, s_acc = self._peak()
        return 2 * (v - self.v0) / self.a + (self.s - 2 * s_acc) / v

    def fraction(self, t: float) -> float:
        """t saniye sonra yolun ne kadarı gidildi (0..1). Canlı görünüm için."""
        total = self.duration
        if t >= total:
            return 1.0
        if t <= 0:
            return 0.0
        if self.v1 <= self.v0 or self.a <= 0:
            return t / total
        v, s_acc = self._peak()
        t_acc = (v - self.v0) / self.a
        if t < t_acc:
            d = self.v0 * t + self.a * t * t / 2
        elif t > total - t_acc:
            r = total - t                                    # sondan geriye: simetrik
            d = self.s - (self.v0 * r + self.a * r * r / 2)
        else:
            d = s_acc + v * (t - t_acc)
        return min(max(d / self.s, 0.0), 1.0)


def move_ramp(dx_mm: float, dy_mm: float, feed_mm_min: float, cfg: MachineConfig) -> Ramp:
    """Düz hareketin (G0/G1) hız profili, uzun eksenin adımlarıyla.
    motion.c: move_to ile aynı hesap."""
    spm = cfg.motion.steps_per_mm
    ax, ay = abs(round(dx_mm * spm)), abs(round(dy_mm * spm))
    major = max(ax, ay)
    if major == 0:
        return Ramp(0)
    length = max(math.isqrt(ax * ax + ay * ay), major)   # çizgi boyu (adım)
    v = int(feed_mm_min * spm / 60)                        # tek eksen adım/s (f x 4 / 3)
    base = v * PHASE_FULL // TICK_HZ
    # Kalem çizgi boyunca F ile gitsin: uzun eksenin hızı F x major / length.
    inc = max(1, min(base * major // length, INC_MAX))
    acc_dinc, start_inc = _ramp_constants(cfg)
    return Ramp(major,
                _inc_to_rate(min(inc, start_inc)),         # hedef yavaşsa direkt onunla başla
                _inc_to_rate(inc),
                _inc_to_rate(acc_dinc) * 1000)             # her 1 ms'de artış ACC_DINC büyür


def move_time(dx_mm: float, dy_mm: float, feed_mm_min: float, cfg: MachineConfig) -> float:
    """Düz bir hareketin (G0/G1) süresi, saniye."""
    return move_ramp(dx_mm, dy_mm, feed_mm_min, cfg).duration


def arc_length(cmd: GCommand, state: MachineState, cfg: MachineConfig) -> float:
    """G2/G3 yayının uzunluğu (mm). X/Y verilmezse tam daire."""
    cx = state.x + (cmd.get("I") or 0.0)
    cy = state.y + (cmd.get("J") or 0.0)
    r = math.hypot(state.x - cx, state.y - cy)
    if r == 0:
        return 0.0
    tx, ty = target_of(cmd, state, cfg)
    a0 = math.atan2(state.y - cy, state.x - cx)
    a1 = math.atan2(ty - cy, tx - cx)
    if cmd.name == "G3":                           # saat yönünün tersi: açı artar
        sweep = (a1 - a0) % (2 * math.pi)
    else:                                          # G2, saat yönü: açı azalır
        sweep = (a0 - a1) % (2 * math.pi)
    if sweep < 1e-9:
        sweep = 2 * math.pi                        # başlangıç = bitiş: tam daire
    return r * sweep


def arc_ramp(length_mm: float, feed_mm_min: float, cfg: MachineConfig) -> Ramp:
    """Yayın hız profili (mm). Firmware yayı ~1 mm'lik parçalara böler ve parçalar
    arasında durmaz: yalnızca ilk parça hızlanır, son parça yavaşlar. Bu yüzden
    yayı tek bir uzun hareket gibi (yol boyunca hız F) hesaplıyoruz."""
    v = min(feed_mm_min / 60, cfg.motion.max_step_rate / cfg.motion.steps_per_mm)
    return Ramp(max(length_mm, 0.0), min(cfg.motion.start_speed_mm_s, v), v,
                cfg.motion.accel_mm_s2)


def arc_time(length_mm: float, feed_mm_min: float, cfg: MachineConfig) -> float:
    """Yay süresi, saniye."""
    return arc_ramp(length_mm, feed_mm_min, cfg).duration


def homing_axis_time(cfg: MachineConfig, dist: float | None = None) -> float:
    """Tek eksenin sıfırlanması (motion.c: home_axis). dist: anahtara uzaklık."""
    h = cfg.homing
    search = h.max_mm if dist is None else min(dist + h.pull_mm, h.max_mm)
    t = move_time(search, 0, h.fast_mm_min, cfg)           # 2) hızlı ara
    t += move_time(h.back_mm, 0, h.fast_mm_min, cfg)       # 3) geri çekil
    t += move_time(2 * h.back_mm, 0, h.slow_mm_min, cfg)   # 4) yavaş yaklaş (en kötü)
    t += move_time(h.pull_mm, 0, h.fast_mm_min, cfg)       # 5) 1 mm uzaklaş
    if dist is None:
        t += move_time(5, 0, h.fast_mm_min, cfg)           # 1) anahtar basılıysa 5 mm uzaklaş
    return t


def homing_time(cfg: MachineConfig, x_mm: float | None = None,
                y_mm: float | None = None) -> float:
    """G28 süresi. x_mm / y_mm verilmezse en kötü durum: anahtar en uzakta ve
    başlangıçta basılı (motion.c: home_axis'in beş adımının hepsi)."""
    return (cfg.pen.servo_wait_s + homing_axis_time(cfg, x_mm)
            + homing_axis_time(cfg, y_mm))


def command_time(cmd: GCommand, state: MachineState, cfg: MachineConfig,
                 worst_case: bool = False) -> float:
    """Bir komutun firmware'de çalışma süresi (s), seri hat hariç.

    worst_case=True: belirsiz durumlarda en kötüsünü varsay (zaman aşımı için).
    """
    name = cmd.name
    feed = state.feed
    if "F" in cmd.params:
        feed = min(max(float(math.trunc(cmd.params["F"])), cfg.motion.feed_min),
                   cfg.motion.feed_max)
    if name in ("G0", "G1"):
        tx, ty = target_of(cmd, state, cfg)
        f = cfg.motion.feed_max if name == "G0" else feed
        return move_time(tx - state.x, ty - state.y, f, cfg)
    if name in ("G2", "G3"):
        return arc_time(arc_length(cmd, state, cfg), feed, cfg)
    if name == "G28":
        if worst_case or not state.position_known:
            return homing_time(cfg)
        return homing_time(cfg, state.x, state.y)
    if name in ("M3", "M5"):
        want_down = name == "M3"
        if worst_case or not state.pen_known or state.pen_down != want_down:
            return cfg.pen.servo_wait_s
        return 0.0
    if name == "M280":
        return cfg.pen.servo_wait_s
    return 0.0


def serial_time(n_chars: int, baud: int) -> float:
    """UART'ta n karakterin süresi: 8N1'de karakter başına 10 bit."""
    return n_chars * 10 / baud
