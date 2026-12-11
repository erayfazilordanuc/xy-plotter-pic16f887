"""
gcode/machine.py - makinenin modal durumu ve bir komutun bu duruma etkisi.

Firmware'de konum, hız (F) ve kalem durumu komutlar arasında saklanır. PC de
aynı durumu takip eder. Bu durum süre tahmininde, sınır kontrolünde, elle
hareket (jog) hedefini hesaplamakta ve önizlemede kullanılır.

apply() saf bir fonksiyondur: eski durumu değiştirmez, yenisini döndürür.
Kurallar firmware B12'nin davranışını taklit eder (docs/protocol.md §6).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

from ..config import MachineConfig
from .parser import GCommand


@dataclass(frozen=True)
class MachineState:
    x: float = 0.0                 # mm
    y: float = 0.0                 # mm
    feed: float = 1500.0           # mm/dk, G1/G2/G3 hızı (F kalıcıdır)
    pen_down: bool = False
    pen_known: bool = True         # M280'den sonra kalemin yeri belirsiz
    homed: bool = False            # G28 başarıyla yapıldı mı
    position_known: bool = False   # G28 ya da G92 ile gerçek konum verildi mi

    @classmethod
    def power_on(cls, cfg: MachineConfig) -> "MachineState":
        """Firmware açıldığında / reset sonrası durum."""
        return cls(feed=cfg.motion.feed_default)


def quantize(mm: float, cfg: MachineConfig) -> float:
    """Koordinatı firmware'in tutabildiği değere yuvarla.

    Firmware sayıyı "mm x 100" tam sayısı olarak okur, sonra x 80 / 100 ile
    adıma çevirir ve sıfıra doğru keser (1 adım = 0,0125 mm).
    """
    mm100 = round(mm * 100)
    steps = math.trunc(mm100 * cfg.motion.steps_per_mm / 100)
    return steps / cfg.motion.steps_per_mm


def clamp_feed(f: float, cfg: MachineConfig) -> float:
    """Firmware F'yi tam sayıya keser ve [F_MIN, F_MAX] aralığına sıkıştırır."""
    f = float(math.trunc(f))
    return min(max(f, cfg.motion.feed_min), cfg.motion.feed_max)


def target_of(cmd: GCommand, state: MachineState, cfg: MachineConfig) -> tuple[float, float]:
    """Hareket komutunun hedefi. Verilmeyen eksen yerinde kalır."""
    x = quantize(cmd.params["X"], cfg) if "X" in cmd.params else state.x
    y = quantize(cmd.params["Y"], cfg) if "Y" in cmd.params else state.y
    return x, y


def apply(state: MachineState, cmd: GCommand, cfg: MachineConfig) -> MachineState:
    """cmd başarıyla çalıştıktan sonraki durumu döndür."""
    new = state
    if "F" in cmd.params:
        # Firmware F'yi ayrıştırma sırasında kaydeder (komut ne olursa olsun).
        new = replace(new, feed=clamp_feed(cmd.params["F"], cfg))

    name = cmd.name
    if name in ("G0", "G1", "G2", "G3"):
        x, y = target_of(cmd, new, cfg)
        new = replace(new, x=x, y=y)
    elif name == "G28":
        # Firmware önce kalemi kaldırır, sonra iki ekseni sıfırlar.
        new = replace(new, x=0.0, y=0.0, pen_down=False, pen_known=True,
                      homed=True, position_known=True)
    elif name == "G92":
        if "X" not in cmd.params and "Y" not in cmd.params:
            x, y = 0.0, 0.0
        else:
            x, y = target_of(cmd, new, cfg)
        new = replace(new, x=x, y=y, position_known=True)
    elif name == "M3":
        new = replace(new, pen_down=True, pen_known=True)
    elif name == "M5":
        new = replace(new, pen_down=False, pen_known=True)
    elif name == "M280":
        new = replace(new, pen_known=False)
    return new


def in_area(x: float, y: float, cfg: MachineConfig) -> bool:
    """Nokta firmware'in çalışma alanında mı (X 0..genişlik, Y 0..yükseklik)."""
    return 0.0 <= x <= cfg.area.width_mm and 0.0 <= y <= cfg.area.height_mm
