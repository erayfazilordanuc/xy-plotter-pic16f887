"""
ui/scene3d.py - küçük bir 3B çizim katmanı: kamera ve plotterın modeli.

Neden OpenGL / Qt Quick 3D değil? Sahne küçük (yüz kadar yüzey); işlemci bunu
QPainter ile rahatça çizer. Ek bağımlılık, ekran kartı sürücüsü sorunu ve
(Qt Quick 3D'nin açık kaynak sürümünde) GPL koşulu gelmez, testlerde ekransız
da çalışır.

Koordinatlar makineninkiyle aynı, mm: X sağa, Y kağıdın derinliğine, Z yukarı.
Kağıt z = 0 düzleminde.

Modelin düzeni, örnek alınan makineden (DIY Machines, "Super Easy 3D Printed
Arduino CNC Drawing Machine" videosu): X rayı kağıdın arka kenarında, motoru
sağ uçta. Taşıyıcı rayda X yönünde gider. Y kolunun iki çubuğu taşıyıcının
İÇİNDEN kayar: kalem kolun ön ucunda, kol öne çıktıkça Y küçülür, geri
çekilince arkadan çıkar. Servo kolun arka ucunda.
Parça ölçüleri temsilîdir; çalışma alanı gerçek ölçüdedir. Kendi makinemiz
kurulunca yeri değişen parça olursa yalnızca aşağıdaki sabitler ve
machine_mesh() değişir.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF, QTransform

from ..config import MachineConfig

Vec = tuple[float, float, float]

EL_MIN, EL_MAX = 12.0, 90.0         # kamera kağıdın altına inmesin
ZOOM_MIN, ZOOM_MAX = 0.6, 8.0
NEAR = 20.0                         # kameraya bundan yakın yüzey çizilmez (mm)

# Temsilî ölçüler (mm)
RAIL_GAP = 70.0                     # X rayının kağıdın arka kenarına uzaklığı
RAIL_Z = (30.0, 40.0)
CARRIAGE = (34.0, 32.0)             # taşıyıcının yarı eni (X) ve yarı boyu (Y)
ARM_DX = 21.0                       # Y kolunun iki çubuğu
ARM_Z = 62.0
BOARD_FRONT, BOARD_BACK = 58.0, 128.0   # tablanın kağıttan taşması (ön, arka)
BOARD_SIDE = 78.0
PEN_LIFT = 9.0                      # kalem yukarıdayken uç yüksekliği (görünsün diye abartılı)
END_GAP = 40.0                      # kulelerin alandan uzaklığı


class Camera:
    """Hedef noktanın çevresinde dönen kamera."""

    def __init__(self, cfg: MachineConfig) -> None:
        self.cfg = cfg
        self.size = (640, 360)
        self.fit_dist = 1200.0
        self.offset = (0.0, 0.0)
        self.reset()

    def reset(self, top: bool = False) -> None:
        # Basık (yatay) pencerede daha alçaktan bak: makine daha büyük görünür.
        wide = self.size[0] > 2 * self.size[1]
        self.az, self.el = (0.0, 90.0) if top else (-18.0, 36.0 if wide else 46.0)
        self.zoom = 1.0
        self.top, self.touched = top, False      # kullanıcı açıyı değiştirdi mi
        a = self.cfg.area
        self.target = (a.width_mm / 2, a.height_mm / 2)
        self.fit()

    def key(self) -> tuple:
        return (self.az, self.el, self.zoom, self.target, self.size, self.fit_dist, self.offset)

    # ------------------------------------------------------------ hareket
    def orbit(self, daz: float, del_: float) -> None:
        self.az = (self.az + daz + 180) % 360 - 180
        self.el = min(max(self.el + del_, EL_MIN), EL_MAX)
        self.touched = True
        self.fit()                    # hangi açıdan bakılırsa bakılsın makine pencereye sığsın

    def zoom_by(self, factor: float) -> None:
        self.zoom = min(max(self.zoom * factor, ZOOM_MIN), ZOOM_MAX)
        self.touched = True
        self._update()

    def pan(self, dx_px: float, dy_px: float) -> None:
        """Kağıdı fareyle birlikte sürükle."""
        k = self.dist / self.focal
        dr, du = -dx_px * k, dy_px * k / max(math.sin(math.radians(self.el)), 0.3)
        az = math.radians(self.az)
        a = self.cfg.area
        x = self.target[0] + dr * math.cos(az) - du * math.sin(az)
        y = self.target[1] + dr * math.sin(az) + du * math.cos(az)
        self.target = (min(max(x, 0.0), a.width_mm), min(max(y, 0.0), a.height_mm))
        self.touched = True
        self._update()

    def resize(self, w: int, h: int) -> None:
        self.size = (max(w, 50), max(h, 50))
        if self.touched:
            self.fit()
        else:
            self.reset(self.top)

    # ------------------------------------------------------------ hesap
    def fit(self) -> None:
        """Makinenin tamamı pencereye sığacak uzaklığı bul (zoom 1 iken)."""
        zoom, target = self.zoom, self.target
        a = self.cfg.area
        self.zoom, self.target = 1.0, (a.width_mm / 2, a.height_mm / 2)
        w, h = self.size
        self.offset = (0.0, 0.0)
        # Kolun rayın arkasına taşan ucu hesaba katılmaz: katılsaydı kağıt
        # yarı yarıya küçülürdü. Y büyükken o uç pencereden taşabilir.
        corners = [(x, y, z)
                   for x in (-BOARD_SIDE, a.width_mm + BOARD_SIDE)
                   for y, z in ((-BOARD_FRONT, -12.0), (-10.0, 90.0),
                                (a.height_mm + BOARD_BACK, 0.0), (a.height_mm + RAIL_GAP, 90.0))]
        lo, hi = 300.0, 30000.0
        for _ in range(30):
            mid = (lo + hi) / 2
            self.fit_dist = mid
            self._update()
            pts = [self.project(c) for c in corners]
            if any(p is None for p in pts):
                lo = mid
                continue
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            if max(xs) - min(xs) > w - 20 or max(ys) - min(ys) > h - 16:
                lo = mid
            else:
                hi = mid
        self.fit_dist = hi
        self._update()
        pts = [self.project(c) for c in corners]
        xs, ys = [p[0] for p in pts if p], [p[1] for p in pts if p]
        self.offset = (w / 2 - (max(xs) + min(xs)) / 2, h / 2 - (max(ys) + min(ys)) / 2)
        self.zoom, self.target = zoom, target
        self._update()

    def _update(self) -> None:
        az, el = math.radians(self.az), math.radians(self.el)
        self.dist = self.fit_dist / self.zoom
        tx, ty = self.target
        ce, se = math.cos(el), math.sin(el)
        self.eye = (tx + self.dist * ce * math.sin(az), ty - self.dist * ce * math.cos(az),
                    self.dist * se)
        self.f = (-ce * math.sin(az), ce * math.cos(az), -se)          # ileri
        self.r = (math.cos(az), math.sin(az), 0.0)                     # sağ
        self.u = (-se * math.sin(az), se * math.cos(az), ce)           # yukarı
        self.focal = 3.0 * max(self.size[1], self.size[0] * 0.6)
        self.cx = self.size[0] / 2 + self.offset[0]
        self.cy = self.size[1] / 2 + self.offset[1]

    def depth(self, p: Vec) -> float:
        e, f = self.eye, self.f
        return (p[0] - e[0]) * f[0] + (p[1] - e[1]) * f[1] + (p[2] - e[2]) * f[2]

    def project(self, p: Vec) -> tuple[float, float, float] | None:
        """(ekran x, ekran y, derinlik); kameranın arkasındaysa None."""
        z = self.depth(p)
        if z < NEAR:
            return None
        e, r, u = self.eye, self.r, self.u
        dx, dy, dz = p[0] - e[0], p[1] - e[1], p[2] - e[2]
        k = self.focal / z
        return (self.cx + k * (dx * r[0] + dy * r[1] + dz * r[2]),
                self.cy - k * (dx * u[0] + dy * u[1] + dz * u[2]), z)

    def scale(self) -> float:
        """Hedef noktada 1 mm kaç piksel."""
        return self.focal / self.dist

    def plane(self, z: float = 0.0) -> QTransform:
        """z düzlemindeki (x, y) mm -> ekran dönüşümü. Düzlemin perspektifi bir
        homografi olduğu için binlerce nokta tek matrisle, Qt içinde (C++)
        dönüşür; Python'da nokta nokta hesap yapılmaz."""
        e, f, r, u, F = self.eye, self.f, self.r, self.u, self.focal
        dz = z - e[2]
        cz = -e[0] * f[0] - e[1] * f[1] + dz * f[2]
        cr = -e[0] * r[0] - e[1] * r[1] + dz * r[2]
        cu = -e[0] * u[0] - e[1] * u[1] + dz * u[2]
        return QTransform(
            self.cx * f[0] + F * r[0], self.cy * f[0] - F * u[0], f[0],
            self.cx * f[1] + F * r[1], self.cy * f[1] - F * u[1], f[1],
            self.cx * cz + F * cr, self.cy * cz - F * cu, cz)


# ---------------------------------------------------------------- yüzeyler
@dataclass(frozen=True)
class Colors:
    metal: str
    metal_hi: str
    body: str
    servo: str
    pen: str
    belt: str


LIGHT_COLORS = Colors("#9aa5b4", "#e5eaf1", "#4b5b73", "#2f7de1", "#f59e0b", "#1f2530")
DARK_COLORS = Colors("#8592a6", "#d5dde8", "#5d6f8c", "#3b82f6", "#fbbf24", "#10141b")

_SUN = (-0.42, -0.55, 0.72)          # ışığın geldiği yön (yaklaşık birim vektör)
_FACES = (((1, 0, 0), (1, 3, 7, 5)), ((-1, 0, 0), (0, 4, 6, 2)),
          ((0, 1, 0), (2, 6, 7, 3)), ((0, -1, 0), (0, 1, 5, 4)),
          ((0, 0, 1), (4, 5, 7, 6)), ((0, 0, -1), (0, 2, 3, 1)))


def _shade(color: str, n: Vec) -> QColor:
    k = n[0] * _SUN[0] + n[1] * _SUN[1] + n[2] * _SUN[2]
    c = QColor(color)
    return c.lighter(int(100 + 38 * k)) if k > 0 else c.darker(int(100 - 45 * k))


class Mesh:
    """Bir karede çizilecek parçalar; uzaktan yakına sıralanıp çizilir
    (ressam algoritması). Uzun çubuklar parçalara bölünür ki taşıyıcının önünde
    ve arkasında kalan kısımları doğru sıralansın."""

    def __init__(self, cam: Camera) -> None:
        self.cam = cam
        self.items: list[tuple[float, str, tuple]] = []

    def box(self, x0: float, x1: float, y0: float, y1: float, z0: float, z1: float,
            color: str) -> None:
        cam, e = self.cam, self.cam.eye
        pts = [cam.project((x, y, z)) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
        if any(p is None for p in pts):
            return
        center = ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
        half = ((x1 - x0) / 2, (y1 - y0) / 2, (z1 - z0) / 2)
        depth = cam.depth(center)
        for n, idx in _FACES:
            face = (center[0] + n[0] * half[0], center[1] + n[1] * half[1],
                    center[2] + n[2] * half[2])
            if sum(n[k] * (e[k] - face[k]) for k in range(3)) <= 0:
                continue                                  # arkası dönük yüzey
            poly = QPolygonF([QPointF(pts[i][0], pts[i][1]) for i in idx])
            self.items.append((depth, "face", (poly, _shade(color, n))))

    def rod(self, a: Vec, b: Vec, dia: float, color: str, hi: str, step: float = 30.0) -> None:
        cam = self.cam
        n = max(1, math.ceil(math.dist(a, b) / step))
        prev = cam.project(a)
        for i in range(1, n + 1):
            k = i / n
            p = (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k)
            cur = cam.project(p)
            if prev is not None and cur is not None:
                z = (prev[2] + cur[2]) / 2
                self.items.append((z, "rod", (QPointF(prev[0], prev[1]), QPointF(cur[0], cur[1]),
                                              dia * cam.focal / z, color, hi)))
            prev = cur

    def paint(self, p: QPainter) -> None:
        for _z, kind, d in sorted(self.items, key=lambda it: -it[0]):
            if kind == "face":
                poly, color = d
                p.setPen(QPen(color, 0.6))                # komşu yüzeyler arasında çizgi kalmasın
                p.setBrush(color)
                p.drawPolygon(poly)
            else:
                a, b, w, color, hi = d
                length = math.hypot(b.x() - a.x(), b.y() - a.y())
                if length < 1e-3:
                    continue                              # tam ucundan bakılıyor
                t = (b - a) / length
                b = b + t * 0.8                           # parçalar arasında boşluk kalmasın
                p.setPen(QPen(QColor(color), w, Qt.SolidLine, Qt.FlatCap))
                p.drawLine(a, b)
                # Işık çizgisi: çubuğun üst kenarına yakın, çubuğa paralel
                side = QPointF(t.y(), -t.x()) * (w * 0.2)
                if side.y() > 0 or (side.y() == 0 and side.x() > 0):
                    side = -side
                p.setPen(QPen(QColor(hi), w * 0.28, Qt.SolidLine, Qt.FlatCap))
                p.drawLine(a + side, b + side)


def arm_length(cfg: MachineConfig) -> float:
    """Kol, kalem Y = 0'dayken bile (en öne çıkmış) taşıyıcıdan kurtulmayacak boyda."""
    return cfg.area.height_mm + RAIL_GAP + CARRIAGE[1] + 14


def machine_mesh(cam: Camera, cfg: MachineConfig, x: float, y: float, pen: float,
                 c: Colors) -> Mesh:
    """Plotter, kalem ucu (x, y)'de. pen: 0 = yukarıda, 1 = kağıtta."""
    m = Mesh(cam)
    w = cfg.area.width_mm
    ry = cfg.area.height_mm + RAIL_GAP
    cx, cy = CARRIAGE
    xa, xb = -END_GAP, w + END_GAP

    # X ekseni: avara ayağı (sol), motor ayağı ve motor (sağ), ray, kayış
    m.box(xa - 16, xa, ry - 24, ry + 24, 0, 46, c.body)
    m.box(xb, xb + 14, ry - 26, ry + 26, 0, 46, c.body)
    m.box(xb + 14, xb + 34, ry - 26, ry + 16, 3, 45, c.metal)
    # Taşıyıcının içinde kalan kısımlar çizilmez: derinlik sıralaması orada
    # rayı ya da çubuğu kutunun üstüne çizebiliyordu.
    for a, b in ((xa, x - cx), (x + cx, xb)):
        n = max(1, math.ceil((b - a) / 60))
        for i in range(n):
            m.box(a + (b - a) * i / n, a + (b - a) * (i + 1) / n, ry - 6, ry + 6, *RAIL_Z, c.metal)
        for z in (13.0, 22.0):
            m.rod((a, ry - 9, z), (b, ry - 9, z), 2.5, c.belt, c.belt, 60)

    # Taşıyıcı ve üstündeki Y kasnağı
    m.box(x - cx, x + cx, ry - cy, ry + cy, 24, 78, c.body)
    m.box(x - 8, x + 8, ry - 8, ry + 8, 78, 86, c.metal)

    # Y kolu: taşıyıcının önünde ve arkasında kalan kısımlar
    rear = y + arm_length(cfg)
    for a, b in ((y + 42, ry - cy), (ry + cy, rear)):
        if b - a < 1:
            continue
        for dx in (-ARM_DX, ARM_DX):
            m.rod((x + dx, a, ARM_Z), (x + dx, b, ARM_Z), 8, c.metal, c.metal_hi, 18)
        m.rod((x - 5, a, ARM_Z + 6), (x - 5, b, ARM_Z + 6), 5, c.belt, c.belt, 18)
    m.box(x - 34, x + 34, rear, rear + 18, ARM_Z - 13, ARM_Z + 13, c.body)
    m.box(x - 6, x + 18, rear + 3, rear + 15, ARM_Z + 13, ARM_Z + 30, c.servo)

    # Kolun ön ucu, kalem tutucu, kalem
    tip = PEN_LIFT * (1 - pen)
    m.box(x - 34, x + 34, y + 16, y + 42, ARM_Z - 14, ARM_Z + 13, c.body)
    m.box(x - 15, x + 15, y + 7, y + 16, tip + 16, tip + 74, c.body)
    m.rod((x, y, tip + 14), (x, y, tip + 84), 11, c.pen, "#fff3cf", 14)
    m.rod((x, y, tip + 84), (x, y, tip + 124), 12, c.belt, c.metal, 14)
    m.rod((x, y, tip), (x, y, tip + 14), 3.4, "#1f2937", "#6b7280", 14)
    return m


def shadow_polys(cfg: MachineConfig, x: float, y: float, pen: float) -> list[QPolygonF]:
    """Kolun, ön ucun ve kalemin kağıda düşen gölgesi (z = 0 düzleminde, mm)."""
    k = 0.42                                       # yükseklik başına kayma
    s = ARM_Z * k
    back = cfg.area.height_mm + BOARD_BACK         # gölge tablanın dışına düşmez
    arm_end = min(y + arm_length(cfg) + s, back)

    def rect(x0: float, x1: float, y0: float, y1: float) -> QPolygonF:
        return QPolygonF([QPointF(x0, y0), QPointF(x1, y0), QPointF(x1, y1), QPointF(x0, y1)])

    tip = PEN_LIFT * (1 - pen)
    t0, t1 = tip * k, (tip + 60) * k
    return [rect(x - ARM_DX - 4 + s, x - ARM_DX + 4 + s, y + 42 + s, arm_end),
            rect(x + ARM_DX - 4 + s, x + ARM_DX + 4 + s, y + 42 + s, arm_end),
            rect(x - 34 + s, x + 34 + s, y + 16 + s, min(y + 42 + s, back)),
            QPolygonF([QPointF(x + t0 - 1, y + t0), QPointF(x + t0 + 1, y + t0),
                       QPointF(x + t1 + 5, y + t1), QPointF(x + t1 - 5, y + t1)])]
