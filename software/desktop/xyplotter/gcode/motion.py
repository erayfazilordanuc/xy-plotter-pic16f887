"""
gcode/motion.py - bir komut çalışırken kalemin yeri: t. saniyede nerede?

Firmware konumu yalnızca hareket bittikten sonra bildirir (T=..., ok). Canlı
görünüm aradaki yeri bilmek zorunda; burada firmware'in hız profiliyle
(timing.Ramp: hızlan, sabit git, yavaşla) HESAPLANIR. Yani hareket sırasındaki
konum bir tahmindir; komutun "ok"u gelince kesin değere oturur (ui/live.py).

Aynı modül önizlemenin de kaynağı: dosyanın her satırı bir Motion olur,
çizilecek yol ve "oynat" animasyonu bunlardan çıkar.

Saf fonksiyonlardır: Qt'ye, saate ve seri porta bağlı değildir.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

from ..config import MachineConfig
from .machine import MachineState, apply, clamp_feed, in_area, target_of
from .parser import GCodeSyntaxError, GCommand, parse_line
from .program import Program
from .timing import Ramp, arc_length, arc_ramp, command_time, homing_axis_time, move_ramp

Point = tuple[float, float]

ARC_CHORD_MM = 1.0          # yayı çizerken kiriş boyu (firmware de ~1 mm'ye böler)


@dataclass(frozen=True)
class Motion:
    """Tek komutun hareketi."""

    duration: float                       # s
    points: tuple[Point, ...]             # yol; tek nokta = taşıyıcı yerinde
    pen_from: float = 0.0                 # 0 = yukarıda, 1 = kağıtta
    pen_to: float = 0.0
    #: Hareket birden çok parçaysa (G28: önce X sonra Y): (bitiş anı, bitiş noktası indeksi)
    legs: tuple[tuple[float, int], ...] = ()
    start_at: float = 0.0                 # yol bu saniyede başlar (G28 önce kalemi kaldırır)
    ramp: Optional[Ramp] = None
    outside: bool = False                 # hedef alan dışında: firmware ERR 4 verir, gitmez

    @property
    def draws(self) -> bool:
        """Kağıtta iz bırakır mı (kalem baştan sona aşağıda ve yol var)."""
        return self.pen_from >= 1.0 and self.pen_to >= 1.0 and len(self.points) > 1

    def _distance(self, t: float) -> float:
        """t anında points üzerinde gidilen yer, parça birimiyle: 2,25 = 2. parçanın
        (points[2]->points[3]) çeyreği."""
        n = len(self.points) - 1
        if n <= 0 or t >= self.duration:
            return float(max(n, 0))
        if self.legs:
            begin, first = self.start_at, 0
            for end, last in self.legs:
                if t < end:
                    k = max(0.0, t - begin) / max(end - begin, 1e-9)
                    return first + (last - first) * k
                begin, first = end, last
            return float(n)
        # Yol eşit boylu parçalardan oluşur (çizgi: 1 parça, yay: n eşit kiriş).
        return n * (self.ramp.fraction(t) if self.ramp else 1.0)

    def at(self, t: float) -> tuple[float, float, float]:
        """(x, y, kalem) t. saniyede."""
        d = self._distance(t)
        i = min(int(d), len(self.points) - 1)
        x, y = self.points[i]
        if i + 1 < len(self.points):
            k = d - i
            x2, y2 = self.points[i + 1]
            x, y = x + (x2 - x) * k, y + (y2 - y) * k
        servo = self.start_at or self.duration
        k = 1.0 if servo <= 0 else min(max(t / servo, 0.0), 1.0)
        return x, y, self.pen_from + (self.pen_to - self.pen_from) * k

    def drawn(self, t: float) -> list[Point]:
        """t. saniyeye kadar çizilen yol (kalem aşağıdaysa)."""
        if not self.draws:
            return []
        d = self._distance(t)
        pts = list(self.points[:int(d) + 1])
        if d > int(d):
            pts.append(self.at(t)[:2])
        return pts


def _arc_points(cmd: GCommand, state: MachineState, cfg: MachineConfig) -> list[Point]:
    cx, cy = state.x + cmd.params.get("I", 0.0), state.y + cmd.params.get("J", 0.0)
    r = math.hypot(state.x - cx, state.y - cy)
    tx, ty = target_of(cmd, state, cfg)
    length = arc_length(cmd, state, cfg)
    if r == 0 or length == 0:
        return [(state.x, state.y)]
    sweep = length / r * (1 if cmd.name == "G3" else -1)
    a0 = math.atan2(state.y - cy, state.x - cx)
    n = max(2, math.ceil(length / ARC_CHORD_MM))
    pts = [(cx + r * math.cos(a0 + sweep * k / n), cy + r * math.sin(a0 + sweep * k / n))
           for k in range(n)]
    pts[0] = (state.x, state.y)
    return pts + [(tx, ty)]


def motion_of(cmd: GCommand, state: MachineState, cfg: MachineConfig) -> Motion:
    """state durumundayken cmd çalışırsa kalem nasıl hareket eder."""
    here = (state.x, state.y)
    pen = 1.0 if state.pen_down else 0.0
    pen_to = 1.0 if apply(state, cmd, cfg).pen_down else 0.0
    feed = clamp_feed(cmd.params["F"], cfg) if "F" in cmd.params else state.feed
    duration = command_time(cmd, state, cfg)
    if cmd.name in ("G0", "G1"):
        to = target_of(cmd, state, cfg)
        ramp = move_ramp(to[0] - here[0], to[1] - here[1],
                         cfg.motion.feed_max if cmd.name == "G0" else feed, cfg)
        return Motion(duration, (here, to) if to != here else (here,), pen, pen, ramp=ramp,
                      outside=not in_area(*to, cfg))
    if cmd.name in ("G2", "G3"):
        return Motion(duration, tuple(_arc_points(cmd, state, cfg)), pen, pen,
                      ramp=arc_ramp(arc_length(cmd, state, cfg), feed, cfg),
                      outside=not in_area(*target_of(cmd, state, cfg), cfg))
    if cmd.name == "G28":
        wait = cfg.pen.servo_wait_s
        if not state.position_known:
            # Taşıyıcının gerçek yeri bilinmiyor: uydurma bir yol gösterme.
            return Motion(duration, (here,), pen, 0.0, start_at=wait)
        end_x = wait + homing_axis_time(cfg, state.x)      # önce X, sonra Y
        return Motion(duration, (here, (0.0, state.y), (0.0, 0.0)), pen, 0.0,
                      legs=((end_x, 1), (duration, 2)), start_at=wait)
    return Motion(duration, (here,), pen, pen_to)


def parse_motion(line: str, state: MachineState, cfg: MachineConfig) -> Motion:
    """Satır metninden Motion; okunamayan satır için hareketsiz."""
    try:
        cmd = parse_line(line)
    except GCodeSyntaxError:
        cmd = None
    if cmd is None:
        pen = 1.0 if state.pen_down else 0.0
        return Motion(0.0, ((state.x, state.y),), pen, pen)
    return motion_of(cmd, state, cfg)


def program_motions(program: Program, cfg: MachineConfig) -> list[Motion]:
    """Dosyanın her satırı için Motion (önizleme ve oynatma)."""
    return [parse_motion(line, state, cfg)
            for line, state in zip(program.lines, program.states)]


__all__ = ["Motion", "Point", "motion_of", "parse_motion", "program_motions"]
