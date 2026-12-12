"""
live.py - makinenin ŞU AN nerede olduğunun tahmini (canlı görünüm için).

Firmware hareket bitene kadar konum bildirmez. Satır gönderilince begin(),
cevabı gelince end() çağrılır; arada sample() hareketin neresinde olunduğunu
firmware'in hız profilinden hesaplar (gcode/motion.py). "ok" gelince konum
kesin değere oturur, yani hata birikmez.

Hız düzeltmesi: gerçek süre tahminden uzunsa (Proteus gerçek zamandan yavaş
çalışabilir) sonraki hareketler ölçülen orana göre yavaş oynatılır. Yoksa kalem
her satırda hedefe erken varıp beklerdi.

Qt'ye bağlı değildir; saat dışarıdan verilebilir (testler).
"""
from __future__ import annotations

import time
from typing import Callable, Optional

from .config import MachineConfig
from .gcode.machine import MachineState
from .gcode.motion import Motion, Point, parse_motion

MIN_MEASURE_S = 0.2              # daha kısa hareketlerde seri hat gecikmesi oranı bozar
SLOW_MIN, SLOW_MAX = 1.0, 50.0


class LiveTracker:
    def __init__(self, cfg: MachineConfig, clock: Callable[[], float] = time.monotonic) -> None:
        self.cfg = cfg
        self.clock = clock
        self.state = MachineState.power_on(cfg)
        self.motion: Optional[Motion] = None
        self.slowdown = 1.0                  # gerçek süre / tahmini süre
        self._t0 = 0.0

    @property
    def moving(self) -> bool:
        return self.motion is not None

    def begin(self, line: str, state: MachineState) -> None:
        """Satır gönderildi. state: satırdan önceki (firmware'in onayladığı) durum."""
        self.state = state
        motion = parse_motion(line, state, self.cfg)
        # Alan dışı hedefi firmware reddeder (ERR 4), makine kıpırdamaz.
        self.motion = None if motion.outside else motion
        self._t0 = self.clock()

    def end(self, ok: bool, state: MachineState) -> list[Point]:
        """Cevap geldi. Kağıtta kalan yeni izi döndürür (yoksa boş liste)."""
        motion, self.motion = self.motion, None
        self.state = state
        if motion is None or not ok:
            return []
        if motion.duration >= MIN_MEASURE_S and len(motion.points) > 1:
            ratio = (self.clock() - self._t0) / motion.duration
            ratio = min(max(ratio, SLOW_MIN), SLOW_MAX)
            self.slowdown += (ratio - self.slowdown) * 0.5
        return list(motion.points) if motion.draws else []

    def sync(self, state: MachineState) -> None:
        """Hareket dışı durum değişikliği (bağlanma, M114, karttaki buton, kopma)."""
        self.state = state
        self.motion = None

    def _t(self) -> float:
        return (self.clock() - self._t0) / self.slowdown

    def sample(self) -> tuple[float, float, float]:
        """Şu anki (x, y, kalem); kalem 0 = yukarıda, 1 = kağıtta."""
        if self.motion is None:
            return self.state.x, self.state.y, 1.0 if self.state.pen_down else 0.0
        return self.motion.at(self._t())

    def partial(self) -> list[Point]:
        """Süren hareketin şimdiye kadar çizdiği iz."""
        return self.motion.drawn(self._t()) if self.motion is not None else []


__all__ = ["LiveTracker"]
