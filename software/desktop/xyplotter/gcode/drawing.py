"""
gcode/drawing.py - uygulamada çizilen şekiller ve onlardan G-code üretimi.

Şekiller doğrudan mm ve makine koordinatında tutulur (X sağa, Y yukarı), yani
ekranda görülen yer kağıttaki yerdir. Şekiller değişmez (frozen) nesnelerdir:
taşıma ve ölçekleme yeni nesne döndürür, "geri al" eski listeyi saklamaktan
ibaret olur.

generate() adımları:
  1. her şekli kalem yollarına (Path) çevir; daire, firmware'in yay alanına
     sığıyorsa tek G2 satırı, yoksa toleransa göre doğru parçaları
  2. noktaları RDP ile seyrelt (simplify.py)
  3. yolları sırala: kalem yukarıdayken gidilen yol kısalsın diye her adımda
     en yakın yola geç, gerekiyorsa onu tersten çiz
  4. G0 / M3 / G1 / M5 satırlarını yaz; bir yol öncekinin bittiği yerde
     başlıyorsa kalemi kaldırma

Üretilen metin, dosyadan açılmış gibi load_program()'dan geçer: sınır kontrolü
ve süre hesabı tek yerde kalır.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace
from functools import cached_property
from typing import Iterable, Optional, Union

from .. import protocol
from ..config import MachineConfig
from .program import ARC_IJ_MAX_MM
from .simplify import Point, rdp, segment_distance
from .strokefont import text_strokes

Box = tuple[float, float, float, float]
JOIN_MM = 0.05               # bundan yakın uçlarda kalem kaldırılmaz
MIN_RADIUS_MM = 0.2
GRID_ORDER_MIN = 64          # bundan çok yolda ızgaralı sıralama


@dataclass(frozen=True)
class Path:
    """Kalemin kaldırılmadan çizdiği tek yol."""

    points: tuple[Point, ...]
    circle: Optional[tuple[float, float, float]] = None    # (cx, cy, r): tam daire


def circle_points(cx: float, cy: float, r: float, tolerance: float = 0.05) -> tuple[Point, ...]:
    """Dairenin doğru parçaları. Parça sayısı, kirişin yaydan en çok
    'tolerance' kadar uzaklaşacağı şekilde seçilir (kiriş yüksekliği)."""
    tolerance = min(max(tolerance, 0.01), r / 2)
    n = max(12, math.ceil(math.pi / math.acos(1 - tolerance / r)))
    pts = [(cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n))
           for k in range(n)]
    return tuple(pts + pts[:1])


class _Shape:
    @cached_property
    def outline(self) -> tuple[tuple[Point, ...], ...]:
        """Ekranda çizmek ve seçmek için noktalar."""
        return tuple(p.points for p in self.paths())

    @cached_property
    def bounds(self) -> Optional[Box]:
        pts = [p for line in self.outline for p in line]
        if not pts:
            return None
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return min(xs), min(ys), max(xs), max(ys)

    def thinned(self, tolerance: float) -> list[list[Point]]:
        """outline'ın seyreltilmiş hali. Şekil değişmediği için sonuç saklanır:
        yeni bir çizgi eklenince eskileri baştan hesaplanmaz."""
        saved = self.__dict__.get("_thinned")
        if saved is None or saved[0] != tolerance:
            saved = (tolerance, [rdp(line, tolerance) for line in self.outline])
            self.__dict__["_thinned"] = saved
        return saved[1]

    def distance(self, p: Point) -> float:
        """Noktanın şeklin çizgilerine uzaklığı (tıklayınca seçmek için)."""
        return min((segment_distance(p, a, b) for line in self.outline
                    for a, b in zip(line, line[1:])), default=math.inf)


@dataclass(frozen=True)
class Polyline(_Shape):
    """Serbest çizim, çizgi, dikdörtgen."""

    points: tuple[Point, ...]
    kind: str = "free"                  # "free" | "line" | "rect"

    def paths(self) -> list[Path]:
        return [Path(self.points)] if len(self.points) > 1 else []

    def moved(self, dx: float, dy: float) -> "Polyline":
        return replace(self, points=tuple((x + dx, y + dy) for x, y in self.points))

    def scaled(self, k: float, ox: float, oy: float) -> "Polyline":
        return replace(self, points=tuple((ox + (x - ox) * k, oy + (y - oy) * k)
                                          for x, y in self.points))


@dataclass(frozen=True)
class Circle(_Shape):
    cx: float
    cy: float
    r: float

    def paths(self) -> list[Path]:
        if self.r < MIN_RADIUS_MM:
            return []
        return [Path(circle_points(self.cx, self.cy, self.r), (self.cx, self.cy, self.r))]

    @cached_property
    def bounds(self) -> Box:
        return self.cx - self.r, self.cy - self.r, self.cx + self.r, self.cy + self.r

    def moved(self, dx: float, dy: float) -> "Circle":
        return replace(self, cx=self.cx + dx, cy=self.cy + dy)

    def scaled(self, k: float, ox: float, oy: float) -> "Circle":
        return Circle(ox + (self.cx - ox) * k, oy + (self.cy - oy) * k, self.r * k)


@dataclass(frozen=True)
class Text(_Shape):
    text: str
    x: float                            # sol kenar
    y: float                            # taban çizgisi
    height: float                       # büyük harf yüksekliği (mm)

    def paths(self) -> list[Path]:
        return [Path(tuple(s)) for s in text_strokes(self.text, self.x, self.y, self.height)]

    def moved(self, dx: float, dy: float) -> "Text":
        return replace(self, x=self.x + dx, y=self.y + dy)

    def scaled(self, k: float, ox: float, oy: float) -> "Text":
        return replace(self, x=ox + (self.x - ox) * k, y=oy + (self.y - oy) * k,
                       height=self.height * k)


@dataclass(frozen=True)
class Group(_Shape):
    """Birlikte taşınan çok sayıda yol: telefondan gelen fotoğraf çizimi gibi."""

    parts: tuple[tuple[Point, ...], ...]
    name: str = "grup"

    def paths(self) -> list[Path]:
        return [Path(p) for p in self.parts if len(p) > 1]

    def moved(self, dx: float, dy: float) -> "Group":
        return replace(self, parts=tuple(tuple((x + dx, y + dy) for x, y in p)
                                         for p in self.parts))

    def scaled(self, k: float, ox: float, oy: float) -> "Group":
        return replace(self, parts=tuple(tuple((ox + (x - ox) * k, oy + (y - oy) * k)
                                               for x, y in p) for p in self.parts))


Shape = Union[Polyline, Circle, Text, Group]


def rectangle(a: Point, b: Point) -> Polyline:
    (x0, y0), (x1, y1) = a, b
    return Polyline(((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)), "rect")


def bounds_of(shapes: Iterable[Shape]) -> Optional[Box]:
    boxes = [b for b in (s.bounds for s in shapes) if b is not None]
    if not boxes:
        return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes))


def fits(shape: Shape, cfg: MachineConfig) -> bool:
    """Şekil kalemin değebileceği alanda mı (kağıt eksi kenar payı)."""
    b = shape.bounds
    e = 1e-6
    x0, y0, x1, y1 = cfg.area.drawable()
    return b is None or (b[0] >= x0 - e and b[1] >= y0 - e and b[2] <= x1 + e and b[3] <= y1 + e)


def keep_inside(shape: Shape, cfg: MachineConfig) -> Shape:
    """Kenar payına taşan şekli içeri kaydır (sığmayacak kadar büyükse sol alta)."""
    b = shape.bounds
    if b is None or fits(shape, cfg):
        return shape
    x0, y0, x1, y1 = cfg.area.drawable()
    dx = max(x0 - b[0], min(0.0, x1 - b[2]))
    dy = max(y0 - b[1], min(0.0, y1 - b[3]))
    return shape.moved(dx, dy)


def fit_to_area(shapes: list[Shape], cfg: MachineConfig, pad: float = 0.0) -> list[Shape]:
    """Çizimin tamamını oranını bozmadan çizilebilir alana (kenar payının
    içine, istenirse pad kadar daha içeri) sığdır ve ortala."""
    b = bounds_of(shapes)
    if b is None:
        return shapes
    x0, y0, x1, y1 = cfg.area.drawable()
    w, h = max(b[2] - b[0], 1e-6), max(b[3] - b[1], 1e-6)
    k = min((x1 - x0 - 2 * pad) / w, (y1 - y0 - 2 * pad) / h)
    dx = (x0 + x1) / 2 - (b[0] + w * k / 2)
    dy = (y0 + y1) / 2 - (b[1] + h * k / 2)
    return [s.scaled(k, b[0], b[1]).moved(dx, dy) for s in shapes]


# ------------------------------------------------------------------ üretim
@dataclass
class Generated:
    text: str                    # G-code (yorumlu)
    points_before: int           # seyreltmeden önceki nokta sayısı
    points_after: int
    paths: int


def _arc_ok(circle: tuple[float, float, float], cfg: MachineConfig) -> bool:
    """Firmware tam daireyi tek G2 ile çizebilir mi (program.py'deki sınırla aynı)."""
    cx, cy, r = circle
    xmax, ymax = cfg.area.arc_limits()
    return (cfg.stream.arc_mode != "segments" and r <= ARC_IJ_MAX_MM
            and cx - r >= 0.02 and cy - r >= 0.02 and cx + r <= xmax - 0.02
            and cy + r <= ymax - 0.02)


def _starts(path: Path) -> list[Point]:
    """Yola başlanabilecek noktalar: iki uç; tek G2'lik dairede dört çeyrek nokta."""
    if path.circle:
        cx, cy, r = path.circle
        return [(cx + r, cy), (cx, cy + r), (cx - r, cy), (cx, cy - r)]
    return [path.points[0], path.points[-1]]


def order_paths(paths: list[Path], start: Point = (0.0, 0.0)) -> list[tuple[Path, int]]:
    """En yakın komşu sırası: [(yol, _starts() içindeki başlangıç)].

    Çok yolda (fotoğraf çizimi) ızgaralı arama kullanılır; sonuç aynıdır."""
    if len(paths) > GRID_ORDER_MIN:
        return _order_grid(paths, start)
    left = [(p, _starts(p)) for p in paths]
    out: list[tuple[Path, int]] = []
    x, y = start
    while left:
        _, i, k = min((math.hypot(sx - x, sy - y), i, k)
                      for i, (_p, starts) in enumerate(left) for k, (sx, sy) in enumerate(starts))
        path, starts = left.pop(i)
        out.append((path, k))
        x, y = starts[k] if path.circle else starts[1 - k]
    return out


def _order_grid(paths: list[Path], start: Point) -> list[tuple[Path, int]]:
    """order_paths ile aynı seçim (en küçük (uzaklık, sıra, uç)), ama adaylar
    ızgara hücrelerinde halka halka aranır: O(n²) yerine yaklaşık O(n·√n)."""
    starts = [_starts(p) for p in paths]
    pts = [(i, k, sx, sy) for i, st in enumerate(starts) for k, (sx, sy) in enumerate(st)]
    xs = [p[2] for p in pts]
    ys = [p[3] for p in pts]
    x0, y0 = min(xs), min(ys)
    span = max(max(xs) - x0, max(ys) - y0, 1e-6)
    cell = max(span / math.sqrt(len(paths) / 2), 1e-6)
    grid: dict[tuple[int, int], list[tuple[int, int, float, float]]] = {}
    for p in pts:
        grid.setdefault((int((p[2] - x0) // cell), int((p[3] - y0) // cell)), []).append(p)
    gx_max = max(c[0] for c in grid)
    gy_max = max(c[1] for c in grid)

    def ring(cx: int, cy: int, r: int):
        if r == 0:
            yield cx, cy
            return
        for dx in range(-r, r + 1):
            yield cx + dx, cy - r
            yield cx + dx, cy + r
        for dy in range(-r + 1, r):
            yield cx - r, cy + dy
            yield cx + r, cy + dy

    out: list[tuple[Path, int]] = []
    x, y = start
    for _ in range(len(paths)):
        cx, cy = int((x - x0) // cell), int((y - y0) // cell)
        r_max = max(cx, gx_max - cx, cy, gy_max - cy, 0)
        best: Optional[tuple[float, int, int]] = None
        for r in range(r_max + 1):
            for key in ring(cx, cy, r):
                for i, k, sx, sy in grid.get(key, ()):
                    cand = (math.hypot(sx - x, sy - y), i, k)
                    if best is None or cand < best:
                        best = cand
            # Daha dış halkadaki her nokta en az r*cell uzakta: eşitlikte sıra
            # numarası karışmasın diye kesin küçüklük aranıyor.
            if best is not None and best[0] < r * cell:
                break
        assert best is not None
        _, i, k = best
        for sx, sy in starts[i]:
            bucket = grid[(int((sx - x0) // cell), int((sy - y0) // cell))]
            bucket[:] = [p for p in bucket if p[0] != i]
        out.append((paths[i], k))
        x, y = starts[i][k] if paths[i].circle else starts[i][1 - k]
    return out


def generate(shapes: Iterable[Shape], cfg: MachineConfig, feed: Optional[float] = None,
             tolerance: float = 0.2, home: bool = False, name: str = "çizim") -> Generated:
    feed = feed or cfg.motion.feed_default
    before = after = 0
    paths: list[Path] = []
    for shape in shapes:
        # Küçük yazıda genel tolerans harfi köşeli yapar: harf boyuna göre kıs.
        tol = min(tolerance, shape.height * 0.02) if isinstance(shape, Text) else tolerance
        for p, thin in zip(shape.paths(), shape.thinned(tol)):
            if p.circle and _arc_ok(p.circle, cfg):
                before += 1
                after += 1
                paths.append(p)
                continue
            if p.circle:
                pts = circle_points(*p.circle, tolerance=tol)
                before += len(pts)
            else:
                before += len(p.points)
                pts = tuple(thin)
            after += len(pts)
            paths.append(Path(pts))

    line = protocol.build_line
    out = [f"; {name} - XY Plotter Kontrol ile çizildi",
           f"; {len(paths)} yol, {after} nokta (seyreltmeden önce {before}, "
           f"tolerans {tolerance:g} mm)"]
    if home:
        out.append("G28")
    out += ["M5", line("G1", F=feed)]
    at: Optional[Point] = None               # kalemin kağıtta durduğu yer (kalkıksa None)
    for path, k in order_paths(paths):
        sx, sy = _starts(path)[k]
        if at is None or math.hypot(sx - at[0], sy - at[1]) > JOIN_MM:
            if at is not None:
                out.append("M5")
            out += [line("G0", X=sx, Y=sy), "M3"]
        if path.circle:
            cx, cy, _r = path.circle
            # X/Y yazılmazsa hedef = bulunulan nokta, yani tam daire.
            out.append(line("G2", I=round(cx - sx, 2), J=round(cy - sy, 2)))
            at = (sx, sy)
            continue
        pts = path.points if k == 0 else path.points[::-1]
        out += [line("G1", X=x, Y=y) for x, y in pts[1:]]
        at = pts[-1]
    if at is not None:
        out.append("M5")
    out.append("G0 X0 Y0")
    return Generated("\n".join(out) + "\n", before, after, len(paths))


__all__ = ["Circle", "Generated", "Group", "Path", "Polyline", "Shape", "Text", "bounds_of",
           "circle_points", "fit_to_area", "fits", "generate", "keep_inside", "order_paths",
           "rectangle"]
