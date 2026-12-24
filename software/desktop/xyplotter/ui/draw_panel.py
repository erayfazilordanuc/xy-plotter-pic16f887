"""
ui/draw_panel.py - "Çizim" sayfası: fareyle çizim ve basit şekiller.

Tuval çalışma alanının kendisidir: ekrandaki 1 mm kağıttaki 1 mm'dir, sol alt
köşe makinenin (0, 0)'ı. Çizgiler hep alanın içinde kalır.

Şekiller, G-code üretimi ve nokta seyreltme gcode/drawing.py'de; burada
yalnızca fare, klavye ve görünüm var. "Gönderime hazırla" üretilen G-code'u
dosya açılmış gibi Dosya kartına verir: kontrol, 3B önizleme ve gönderim
orada, tek yoldan yapılır.

Geri al: şekil listesi değişmez bir demet (tuple) olduğu için her adımda eski
liste saklanır, başka bir şey gerekmez.

Dosya ekle: G-code ve SVG dosyaları (birden çok da olur) ayrı birer parça olarak
kağıda konur; telefondan / tarayıcıdan gelen çizimler de öyle. Böylece birkaç
dosya üst üste yerleştirilir, her biri seçilip taşınır, boyutlandırılır, silinir.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFont, QKeySequence, QPainter, QPainterPath, QPen, QPixmap,
                           QPolygonF, QShortcut, QTransform)
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QDoubleSpinBox, QFileDialog, QFrame,
                               QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
                               QSizePolicy, QSpinBox, QToolButton, QVBoxLayout, QWidget)

from ..config import MachineConfig
from ..gcode import load_program
from ..gcode.drawing import (Circle, Generated, Group, Polyline, Shape, Text, bounds_of,
                             fit_to_area, fits, generate, keep_inside, rectangle)
from ..gcode.program import ink_paths
from ..gcode.simplify import Point, smooth
from ..gcode.strokefont import missing
from . import theme
from .icons import ON_ACCENT, bind_icon
from .theme import set_role

SELECT, FREE, LINE, RECT, CIRCLE, TEXT = "select", "free", "line", "rect", "circle", "text"
TOOLS = (
    (SELECT, "mouse-pointer-2", "Seç ve taşı (V)\nKöşedeki kareden çekerek boyutlandır", "V"),
    (FREE, "pencil", "Serbest çizim (P)", "P"),
    (LINE, "slash", "Çizgi (L)\nShift: 45° adımlar", "L"),
    (RECT, "rectangle-horizontal", "Dikdörtgen (R)\nShift: kare", "R"),
    (CIRCLE, "circle", "Daire (C)\nMerkezden dışarı çekin", "C"),
    (TEXT, "type", "Yazı (T)\nYazıyı alttaki kutuya yazın, sonra yerine tıklayın", "T"),
)
GRID_MM = 5.0                    # ızgaraya yapışma adımı
PICK_PX = 8                      # seçerken çizgiye en çok bu kadar uzak tıklanabilir
HANDLE_PX = 9
MIN_MOVE_MM = 0.15               # serbest çizimde bundan yakın fare noktaları atlanır
MIN_SHAPE_MM = 0.5               # yanlışlıkla tıklamada nokta kadar şekil oluşmasın
UNDO_MAX = 200


class DrawCanvas(QWidget):
    """Kağıt. Şekilleri gösterir, fareyle yenisini çizdirir."""

    changed = Signal()                       # şekiller değişti
    selection_changed = Signal()
    cursor_moved = Signal(object)            # (x, y) mm ya da None

    def __init__(self, cfg: MachineConfig, parent=None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.shapes: tuple[Shape, ...] = ()
        self.selected: Optional[int] = None
        self.tool = FREE
        self.snap = False
        self.text, self.text_height = "", 15.0
        self._undo: list[tuple[Shape, ...]] = []
        self._redo: list[tuple[Shape, ...]] = []
        self._new: Optional[Shape] = None         # çizilmekte olan şekil
        self._start: Optional[Point] = None
        self._free: list[Point] = []
        self._drag: Optional[str] = None          # "draw" | "move" | "scale" | "pan"
        self._before: tuple[Shape, ...] = ()      # sürüklemeden önceki şekiller
        self._hover: Optional[Point] = None
        self._last_px = QPointF()
        self._layer: Optional[QPixmap] = None     # kağıt + duran şekiller
        self._layer_key: tuple = ()
        self.zoom, self.center = 1.0, (cfg.area.width_mm / 2, cfg.area.height_mm / 2)
        self.setMinimumSize(280, 200)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.ClickFocus)
        self.set_tool(FREE)
        theme.signals.changed.connect(lambda *_: self.update())

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt adı)
        return QSize(700, 520)

    # ------------------------------------------------------------ dönüşüm
    def scale(self) -> float:
        """1 mm kaç piksel."""
        a = self.cfg.area
        fit = min((self.width() - 64) / a.width_mm, (self.height() - 46) / a.height_mm)
        return max(fit, 0.1) * self.zoom

    def view(self) -> QTransform:
        """mm -> piksel; Y yukarı."""
        k = self.scale()
        return QTransform(k, 0, 0, -k, self.width() / 2 + 12 - self.center[0] * k,
                          self.height() / 2 - 9 + self.center[1] * k)

    def to_mm(self, p: QPointF) -> Point:
        inv, _ok = self.view().inverted()
        q = inv.map(p)
        return q.x(), q.y()

    def _point(self, p: QPointF, snap: bool = True) -> Point:
        """Fare konumu, mm: kenar payının içine kırpılmış ve istenirse ızgaraya oturtulmuş."""
        x, y = self.to_mm(p)
        if self.snap and snap:
            x, y = round(x / GRID_MM) * GRID_MM, round(y / GRID_MM) * GRID_MM
        x0, y0, x1, y1 = self.cfg.area.drawable()
        return (min(max(x, x0), x1), min(max(y, y0), y1))

    def reset_view(self) -> None:
        self.zoom = 1.0
        self.center = (self.cfg.area.width_mm / 2, self.cfg.area.height_mm / 2)
        self.update()

    # ------------------------------------------------------------ düzenleme
    def _commit(self, shapes: tuple[Shape, ...], before: Optional[tuple[Shape, ...]] = None) -> None:
        """Yeni listeyi geçerli yap, eskisini geri al yığınına koy."""
        old = self.shapes if before is None else before
        if shapes == old:
            return
        self._undo.append(old)
        del self._undo[:-UNDO_MAX]
        self._redo.clear()
        self._set(shapes)

    def _set(self, shapes: tuple[Shape, ...]) -> None:
        self.shapes = shapes
        if self.selected is not None and self.selected >= len(shapes):
            self.select(None)
        self.update()
        self.changed.emit()

    def select(self, index: Optional[int]) -> None:
        self.selected = index
        self.update()
        self.selection_changed.emit()

    def add(self, shape: Shape) -> None:
        self._commit(self.shapes + (shape,))

    def undo(self) -> None:
        if self._undo and self._drag is None:
            self._redo.append(self.shapes)
            self.select(None)
            self._set(self._undo.pop())

    def redo(self) -> None:
        if self._redo and self._drag is None:
            self._undo.append(self.shapes)
            self.select(None)
            self._set(self._redo.pop())

    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    def delete_selected(self) -> None:
        if self.selected is not None and self._drag is None:
            i = self.selected
            self.select(None)
            self._commit(self.shapes[:i] + self.shapes[i + 1:])

    def clear(self) -> None:
        if self._drag is None:
            self.select(None)
            self._commit(())

    def fit(self) -> None:
        if self._drag is None:
            self._commit(tuple(fit_to_area(list(self.shapes), self.cfg)))

    def set_tool(self, tool: str) -> None:
        self.tool = tool
        if tool != SELECT and self.selected is not None:
            self.select(None)
        self.setCursor(Qt.ArrowCursor if tool == SELECT else Qt.CrossCursor)
        self.update()

    # ------------------------------------------------------------ fare
    def _pick(self, p: Point) -> Optional[int]:
        """Tıklanan yere en yakın şekil (üstteki öncelikli)."""
        best, best_d = None, PICK_PX / self.scale()
        for i in reversed(range(len(self.shapes))):
            d = self.shapes[i].distance(p)
            if d < best_d:
                best, best_d = i, d
        return best

    def _handle(self) -> Optional[QRectF]:
        """Seçili şeklin boyutlandırma tutamacı (sağ üst köşe), piksel."""
        if self.selected is None or self.shapes[self.selected].bounds is None:
            return None
        b = self.shapes[self.selected].bounds
        c = self.view().map(QPointF(b[2], b[3]))
        s = HANDLE_PX
        return QRectF(c.x() + 2, c.y() - s - 2, s, s)

    def mousePressEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        pos = event.position()
        self._last_px = pos
        if self._drag is not None:
            return                                    # ikinci tuş: süren işi bozma
        if event.button() in (Qt.RightButton, Qt.MiddleButton):
            self._drag = "pan"
            self.setCursor(Qt.ClosedHandCursor)
            return
        if event.button() != Qt.LeftButton:
            return
        self._before = self.shapes
        if self.tool == SELECT:
            handle = self._handle()
            if handle is not None and handle.adjusted(-4, -4, 4, 4).contains(pos):
                self._drag = "scale"
                return
            p = self.to_mm(pos)
            self.select(self._pick(p))
            if self.selected is not None:
                self._drag, self._start = "move", p
            return
        p = self._point(pos, snap=self.tool != FREE)
        if self.tool == TEXT:
            if self.text.strip():
                self.add(keep_inside(Text(self.text, p[0], p[1], self.text_height), self.cfg))
            return
        self._drag, self._start = "draw", p
        self._free = [p]

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        pos = event.position()
        self._hover = self.to_mm(pos)
        self.cursor_moved.emit(self._point(pos, snap=self.tool not in (FREE, SELECT)))
        if self._drag == "pan":
            k = self.scale()
            d = pos - self._last_px
            self._last_px = pos
            a = self.cfg.area
            self.center = (min(max(self.center[0] - d.x() / k, 0.0), a.width_mm),
                           min(max(self.center[1] + d.y() / k, 0.0), a.height_mm))
        elif self._drag == "draw":
            self._new = self._shape_to(pos, bool(event.modifiers() & Qt.ShiftModifier))
        elif self._drag in ("move", "scale"):
            self._edit(pos)
        self.update()

    def _shape_to(self, pos: QPointF, shift: bool) -> Optional[Shape]:
        """Başlangıçtan fareye kadar çizilen şekil."""
        a = self._start
        assert a is not None
        if self.tool == FREE:
            p = self._point(pos, snap=False)
            if math.dist(p, self._free[-1]) >= MIN_MOVE_MM:
                self._free.append(p)
            return Polyline(tuple(self._free))
        b = self._point(pos)
        dx, dy = b[0] - a[0], b[1] - a[1]
        x0, y0, x1, y1 = self.cfg.area.drawable()     # kalem kenar payına girmez
        if self.tool == LINE:
            if shift:
                ang = round(math.atan2(dy, dx) / (math.pi / 4)) * math.pi / 4
                d = dx * math.cos(ang) + dy * math.sin(ang)
                b = (a[0] + d * math.cos(ang), a[1] + d * math.sin(ang))
                if not self.cfg.area.in_drawable(*b):
                    return self._new                  # 45°'ye oturunca alandan taştı: sonuncuyu koru
            return Polyline((a, b), "line")
        if self.tool == RECT:
            if shift:
                side = min(max(abs(dx), abs(dy)), x1 - a[0] if dx >= 0 else a[0] - x0,
                           y1 - a[1] if dy >= 0 else a[1] - y0)
                b = (a[0] + math.copysign(side, dx), a[1] + math.copysign(side, dy))
            return rectangle(a, b)
        r = min(math.hypot(dx, dy), a[0] - x0, a[1] - y0, x1 - a[0], y1 - a[1])   # daire alana sığsın
        return Circle(a[0], a[1], r)

    def _edit(self, pos: QPointF) -> None:
        """Seçili şekli taşı ya da boyutlandır (hep sürüklemeden önceki halinden)."""
        if self.selected is None:
            return
        shape = self._before[self.selected]
        x, y = self.to_mm(pos)
        if self._drag == "move":
            assert self._start is not None
            dx, dy = x - self._start[0], y - self._start[1]
            if self.snap:
                dx, dy = round(dx / GRID_MM) * GRID_MM, round(dy / GRID_MM) * GRID_MM
            new = keep_inside(shape.moved(dx, dy), self.cfg)
        else:
            b = shape.bounds
            assert b is not None
            w, h = b[2] - b[0], b[3] - b[1]
            # Sol alt köşe sabit, oran korunur; alanın dışına büyümez.
            k = ((x - b[0]) * w + (y - b[1]) * h) / max(w * w + h * h, 1e-9)
            limits = [(self.cfg.area.width_mm - b[0]) / w] if w > 1e-6 else []
            limits += [(self.cfg.area.height_mm - b[1]) / h] if h > 1e-6 else []
            k = min([max(k, 1.0 / max(w, h, 1.0)), *limits])
            new = shape.scaled(k, b[0], b[1])
        i = self.selected
        self.shapes = self._before[:i] + (new,) + self._before[i + 1:]

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        drag = self._drag
        pan_button = event.button() in (Qt.RightButton, Qt.MiddleButton)
        if drag is None or (drag == "pan") != pan_button:
            return
        self._drag = None
        if drag == "pan":
            self.set_tool(self.tool)                  # imleci geri getir
        elif drag == "draw":
            new, self._new = self._new, None
            if self.tool == FREE and new is not None:
                # Farenin piksel basamaklarını sil (simplify.smooth).
                new = Polyline(tuple(smooth(new.points, 1 / self.scale())))
            if new is not None and new.bounds is not None:
                b = new.bounds
                if max(b[2] - b[0], b[3] - b[1]) >= MIN_SHAPE_MM:
                    self.add(new)
        else:
            self._commit(self.shapes, self._before)
        self.update()

    def cancel(self) -> None:
        """Esc: çizilmekte olan şekli bırak, seçimi kaldır."""
        if self._drag in ("move", "scale"):
            self.shapes = self._before
        self._drag = self._new = None
        self.set_tool(self.tool)
        self.select(None)

    def leaveEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        self._hover = None
        self.cursor_moved.emit(None)
        self.update()

    def wheelEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        """Farenin altındaki nokta yerinde kalacak biçimde yakınlaştır."""
        x, y = self.to_mm(event.position())
        old = self.zoom
        self.zoom = min(max(self.zoom * 1.0015 ** event.angleDelta().y(), 1.0), 20.0)
        k = old / self.zoom
        if self.zoom == 1.0:
            self.reset_view()
        else:
            self.center = (x + (self.center[0] - x) * k, y + (self.center[1] - y) * k)
        self.update()
        event.accept()

    # ------------------------------------------------------------ çizim
    def _static_layer(self, t: QTransform, rest: tuple[Shape, ...], width: float) -> QPixmap:
        """Kağıt ve seçili olmayan şekiller tek resimde. Fare her kıpırdadığında
        hepsini yeniden çizmek yoğun çizimde 150 ms sürüyordu; fare olayları
        birikip serbest çizgi köşeli çıkıyordu."""
        dpr = self.devicePixelRatioF()
        key = (rest, t, self.size(), dpr, theme.current_name(), self.cfg.area.drawable())
        if self._layer is None or key != self._layer_key:
            pm = QPixmap(round(self.width() * dpr), round(self.height() * dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            self._draw_paper(p, t)
            for s in rest:
                self._draw_shape(p, t, s, "#1e3a8a" if fits(s, self.cfg) else "#dc2626", width)
            p.end()
            self._layer, self._layer_key = pm, key
        return self._layer

    def _draw_paper(self, p: QPainter, t: QTransform) -> None:
        c = theme.current()
        dark = theme.current_name() == theme.DARK
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(c.bg))
        p.drawRoundedRect(self.rect(), 8, 8)
        k = self.scale()
        w, h = self.cfg.area.width_mm, self.cfg.area.height_mm
        paper = t.mapRect(QRectF(0, 0, w, h))
        # Kağıt 3B görünümdekiyle aynı renkte (koyu temada biraz kısık)
        p.setBrush(QColor("#dfe3ea" if dark else "#ffffff"))
        p.setPen(QPen(QColor("#8b95a5" if dark else "#b9c0cc"), 1))
        p.drawRect(paper)
        self._draw_margin(p, t, w, h, dark)
        p.setRenderHint(QPainter.Antialiasing, False)
        for step, color in ((GRID_MM, "#d7dbe3" if dark else "#f0f2f6"),
                            (50.0, "#bac2ce" if dark else "#d5dbe4")):
            if step * k < 5:
                continue
            p.setPen(QPen(QColor(color), 1))
            for i in range(1, int(w / step) + 1):
                x = paper.left() + i * step * k
                p.drawLine(QPointF(x, paper.top()), QPointF(x, paper.bottom()))
            for i in range(1, int(h / step) + 1):
                y = paper.bottom() - i * step * k
                p.drawLine(QPointF(paper.left(), y), QPointF(paper.right(), y))
        p.setRenderHint(QPainter.Antialiasing)
        self._draw_scale(p, paper, k, c)

    def _draw_margin(self, p: QPainter, t: QTransform, w: float, h: float, dark: bool) -> None:
        """Kenar payı: kalemin girmediği şerit soluk, sınırı kesikli çizgi."""
        x0, y0, x1, y1 = self.cfg.area.drawable()
        if x0 <= 0 and y0 <= 0:
            return
        band = QPainterPath()
        band.addRect(t.mapRect(QRectF(0, 0, w, h)))
        inner = t.mapRect(QRectF(x0, y0, x1 - x0, y1 - y0))
        band.addRect(inner)                            # iki dikdörtgen: arası (şerit) dolar
        p.fillPath(band, QColor(148, 163, 184, 60 if dark else 45))
        pen = QPen(QColor("#94a3b8"), 1, Qt.DashLine)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawRect(inner)

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        t, width = self.view(), max(self.cfg.pen.width_mm * self.scale(), 1.6)   # kalem kalınlığı
        w, h = self.cfg.area.width_mm, self.cfg.area.height_mm
        i = self.selected
        rest = self.shapes if i is None else self.shapes[:i] + self.shapes[i + 1:]
        layer = self._static_layer(t, rest, width)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.drawPixmap(0, 0, layer)
        if i is not None:
            s = self.shapes[i]
            self._draw_shape(p, t, s, "#ea580c" if fits(s, self.cfg) else "#dc2626", width)
        if self._new is not None:
            self._draw_shape(p, t, self._new, "#2563eb", width)
        elif self.tool == TEXT and self._hover is not None and self.text.strip():
            # Yazı tıklayınca nereye düşecekse orada soluk göster.
            x, y = self._hover
            if self.snap:
                x, y = round(x / GRID_MM) * GRID_MM, round(y / GRID_MM) * GRID_MM
            ghost = keep_inside(Text(self.text, min(max(x, 0.0), w), min(max(y, 0.0), h),
                                     self.text_height), self.cfg)
            self._draw_shape(p, t, ghost, "#93a7d8", width)
        self._draw_selection(p, t)
        if not self.shapes and self._new is None and self.tool != TEXT:
            p.setPen(QColor("#6b7280"))
            p.setFont(QFont("Segoe UI", 11))
            p.drawText(t.mapRect(QRectF(0, 0, w, h)), Qt.AlignCenter, "Fareyle çizmeye başlayın")
        p.end()

    def _draw_scale(self, p: QPainter, paper: QRectF, k: float, c) -> None:
        p.setFont(QFont("Segoe UI", 8))
        p.setPen(QColor(c.muted))
        step = next((s for s in (10, 20, 50, 100, 200) if s * k >= 42), 400)
        for v in range(0, int(self.cfg.area.width_mm) + 1, step):
            x = paper.left() + v * k
            p.drawText(QRectF(x - 25, min(paper.bottom(), self.height() - 18) + 2, 50, 15),
                       Qt.AlignCenter, str(v))
        for v in range(0, int(self.cfg.area.height_mm) + 1, step):
            y = paper.bottom() - v * k
            p.drawText(QRectF(max(paper.left(), 32) - 34, y - 8, 30, 16),
                       Qt.AlignRight | Qt.AlignVCenter, str(v))

    @staticmethod
    def _draw_shape(p: QPainter, t: QTransform, s: Shape, color: str, width: float) -> None:
        p.setPen(QPen(QColor(color), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        for line in s.outline:
            p.drawPolyline(t.map(QPolygonF([QPointF(x, y) for x, y in line])))

    def _draw_selection(self, p: QPainter, t: QTransform) -> None:
        handle = self._handle()
        if handle is None:
            return
        b = self.shapes[self.selected].bounds
        box = t.mapRect(QRectF(b[0], b[1], b[2] - b[0], b[3] - b[1])).adjusted(-5, -5, 5, 5)
        p.setPen(QPen(QColor("#ea580c"), 1, Qt.DashLine))
        p.setBrush(Qt.NoBrush)
        p.drawRect(box)
        p.setPen(QPen(QColor("#ffffff"), 1))
        p.setBrush(QColor("#ea580c"))
        p.drawRect(handle)


class DrawPanel(QWidget):
    """Sayfa: araçlar, tuval, seçenekler."""

    ready = Signal(str, str)                 # (G-code metni, ad): Dosya kartına
    image_requested = Signal(object)         # Path: resim, tarayıcıda çizgiye çevrilecek

    def __init__(self, cfg: MachineConfig, parent=None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self._made: Optional[Generated] = None

        card = QFrame()
        card.setObjectName("card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 8, 12, 12)
        lay.setSpacing(8)
        self.canvas = DrawCanvas(cfg)

        # --- araçlar
        bar = QHBoxLayout()
        bar.setSpacing(2)
        title = QLabel("ÇİZİM")
        set_role(title, "section")
        bar.addWidget(title)
        bar.addSpacing(8)
        self.tools = QButtonGroup(self)
        self.tool_buttons: dict[str, QToolButton] = {}
        for tool, icon_name, tip, key in TOOLS:
            b = self._button(icon_name, tip, lambda t=tool: self.set_tool(t))
            b.setCheckable(True)
            self.tools.addButton(b)
            self.tool_buttons[tool] = b
            bar.addWidget(b)
            self._shortcut(key, lambda t=tool: self.set_tool(t))
        bar.addSpacing(8)
        self.btn_add = self._button("file-plus", "Dosya ekle (Ctrl+Shift+O)\nG-code, SVG ya da "
                                    "resim; birden çok da seçilebilir. Her dosya ayrı bir parça "
                                    "olur: seçip taşıyın, köşesinden boyutlandırın, Delete ile "
                                    "silin. Dosyaları buraya sürükleyip bırakmak da olur.",
                                    self.open_files)
        bar.addWidget(self.btn_add)
        bar.addStretch(1)
        self.btn_snap = self._button("magnet", f"Izgaraya yapış ({GRID_MM:g} mm)", self._toggle_snap)
        self.btn_snap.setCheckable(True)
        self.btn_fit = self._button("maximize", "Çizimi çalışma alanına sığdır ve ortala",
                                    self.canvas.fit)
        self.btn_undo = self._button("undo-2", "Geri al (Ctrl+Z)", self.canvas.undo)
        self.btn_redo = self._button("redo-2", "Yinele (Ctrl+Y)", self.canvas.redo)
        self.btn_delete = self._button("trash-2", "Seçileni sil (Delete)",
                                       self.canvas.delete_selected)
        self.btn_clear = self._button("eraser", "Hepsini sil (geri alınabilir)", self.canvas.clear)
        for b in (self.btn_snap, self.btn_fit, self.btn_undo, self.btn_redo, self.btn_delete,
                  self.btn_clear):
            bar.addWidget(b)
        lay.addLayout(bar)
        for key, slot in ((QKeySequence.Undo, self.canvas.undo), ("Ctrl+Y", self.canvas.redo),
                          ("Ctrl+Shift+Z", self.canvas.redo),
                          (QKeySequence.Delete, self.canvas.delete_selected),
                          ("Esc", self.canvas.cancel)):
            self._shortcut(key, slot)

        # --- yazı seçenekleri (yalnızca Yazı aracında)
        self.text_row = QWidget()
        row = QHBoxLayout(self.text_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.text_edit = QLineEdit()
        self.text_edit.setPlaceholderText("Yazıyı buraya yazın, sonra kağıtta yerine tıklayın")
        self.text_edit.textChanged.connect(self._on_text)
        row.addWidget(self.text_edit, 1)
        self.lbl_missing = QLabel()
        set_role(self.lbl_missing, "chip-warn")
        self.lbl_missing.hide()
        row.addWidget(self.lbl_missing)
        row.addWidget(QLabel("Yükseklik"))
        self.text_height = QSpinBox()
        self.text_height.setRange(3, 200)
        self.text_height.setValue(15)
        self.text_height.setSuffix(" mm")
        self.text_height.valueChanged.connect(self._on_text)
        row.addWidget(self.text_height)
        lay.addWidget(self.text_row)

        lay.addWidget(self.canvas, 1)

        # --- üretim seçenekleri
        opts = QHBoxLayout()
        opts.setSpacing(8)
        self.lbl_info = QLabel()
        set_role(self.lbl_info, "muted")
        self.lbl_info.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.lbl_info.setToolTip("Nokta sayısı: fareden gelen → seyreltmeden sonra kalan (RDP)")
        opts.addWidget(self.lbl_info, 1)
        opts.addWidget(QLabel("Sadeleştirme"))
        self.tolerance = QDoubleSpinBox()
        self.tolerance.setRange(0.0, 5.0)
        self.tolerance.setSingleStep(0.1)
        self.tolerance.setDecimals(2)
        self.tolerance.setValue(cfg.draw.tolerance_mm)
        self.tolerance.setSuffix(" mm")
        self.tolerance.setToolTip("Çizgi en çok bu kadar sapabilir (Ramer–Douglas–Peucker).\n"
                                  "Büyük değer: daha az nokta, daha hızlı ve akıcı çizim.\n"
                                  "0: hiçbir nokta atılmaz.")
        opts.addWidget(self.tolerance)
        opts.addWidget(QLabel("Hız"))
        self.feed = QSpinBox()
        self.feed.setRange(int(cfg.motion.feed_min), int(cfg.motion.feed_max))
        self.feed.setSingleStep(100)
        self.feed.setValue(int(cfg.motion.feed_default))
        self.feed.setSuffix(" mm/dk")
        opts.addWidget(self.feed)
        lay.addLayout(opts)

        # --- çıkış
        last = QHBoxLayout()
        last.setSpacing(8)
        self.home = QCheckBox("Başta sıfırla (G28)")
        self.home.setToolTip("Limit anahtarları takılı değilse kapalı bırakın ve konumu elle "
                             "tanımlayın")
        last.addWidget(self.home)
        self.lbl_cursor = QLabel()
        set_role(self.lbl_cursor, "muted")
        last.addWidget(self.lbl_cursor)
        last.addStretch(1)
        self.btn_save = QPushButton("Kaydet…")
        self.btn_save.setToolTip("G-code dosyası olarak kaydet")
        bind_icon(self.btn_save, "save", 18)
        self.btn_save.setIconSize(QSize(18, 18))
        self.btn_save.clicked.connect(lambda: self.save())
        last.addWidget(self.btn_save)
        self.btn_ready = QPushButton("Gönderime hazırla")
        self.btn_ready.setObjectName("draw_ready")
        self.btn_ready.setToolTip("G-code üret, Dosya kartına aç: önizleme ve gönderim orada")
        bind_icon(self.btn_ready, "send-horizontal", 18, ON_ACCENT)
        self.btn_ready.setIconSize(QSize(18, 18))
        set_role(self.btn_ready, "primary")
        self.btn_ready.clicked.connect(self.make_ready)
        last.addWidget(self.btn_ready)
        lay.addLayout(last)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 12, 12, 12)
        outer.addWidget(card)

        # Her değişiklikte hemen değil, kısa bir duraksamada hesapla: uzun
        # çizimde kutuyu kaydırırken arayüz takılmasın.
        self._later = QTimer(self)
        self._later.setSingleShot(True)
        self._later.setInterval(120)
        self._later.timeout.connect(self._update_info)
        self._busy = False

        self.canvas.changed.connect(self._on_changed)
        self.canvas.selection_changed.connect(self._update_buttons)
        self.canvas.cursor_moved.connect(self._show_cursor)
        for w in (self.tolerance, self.feed):
            w.valueChanged.connect(self._on_changed)
        self.home.toggled.connect(self._on_changed)
        self.setAcceptDrops(True)
        self.set_tool(FREE)
        self._update_info()

    # ------------------------------------------------------------ kurulum
    def _button(self, icon_name: str, tip: str, slot) -> QToolButton:
        b = QToolButton()
        bind_icon(b, icon_name, 18)
        b.setIconSize(QSize(18, 18))
        b.setToolTip(tip)
        b.setFocusPolicy(Qt.NoFocus)
        set_role(b, "icon")
        b.clicked.connect(lambda *_: slot())
        return b

    def _shortcut(self, key, slot) -> None:
        # Yalnızca bu sayfadayken; yazı kutusunda tuşlar kutunundur (Qt önce
        # odaktaki kutuya sorar), yani "L" yazmak çizgi aracını seçmez.
        sc = QShortcut(QKeySequence(key), self)
        sc.setContext(Qt.WidgetWithChildrenShortcut)
        sc.activated.connect(slot)

    # ------------------------------------------------------------ araçlar
    def set_tool(self, tool: str) -> None:
        self.tool_buttons[tool].setChecked(True)
        self.canvas.set_tool(tool)
        self.text_row.setVisible(tool == TEXT)
        if tool == TEXT:
            self.text_edit.setFocus()
        self._update_buttons()

    def _toggle_snap(self) -> None:
        self.canvas.snap = self.btn_snap.isChecked()

    def _on_text(self, *_args) -> None:
        self.canvas.text = self.text_edit.text()
        self.canvas.text_height = float(self.text_height.value())
        gone = missing(self.canvas.text)
        self.lbl_missing.setText(f"çizilemeyen: {gone}")
        self.lbl_missing.setToolTip("Bu karakterler yazı tipinde yok, atlanır")
        self.lbl_missing.setVisible(bool(gone))
        self.canvas.update()

    def _show_cursor(self, p: Optional[Point]) -> None:
        self.lbl_cursor.setText("" if p is None else f"X {p[0]:.1f}  Y {p[1]:.1f}")

    # ------------------------------------------------------------ dosya ekleme
    def add_shape(self, shape: Shape) -> None:
        """Hazır parçayı kağıda koy (kenar payına taşıyorsa içeri al, sığmıyorsa
        küçült) ve seçili bırak: hemen taşınıp boyutlandırılabilsin."""
        shape = keep_inside(shape, self.cfg)
        if not fits(shape, self.cfg):
            shape = fit_to_area([shape], self.cfg)[0]
        self.set_tool(SELECT)
        self.canvas.add(shape)
        self.canvas.select(len(self.canvas.shapes) - 1)

    def add_text(self, text: str, name: str, offset: tuple[float, float] = (0.0, 0.0),
                 scale: float = 1.0) -> bool:
        """G-code'un kalemle çizilen yollarını tek parça olarak ekle."""
        parts = ink_paths(text, self.cfg, offset, scale)
        if not parts:
            QMessageBox.information(self, "Çizilecek yol yok",
                                    f"{name}: dosyada kalemin kağıda değdiği bir yol yok.")
            return False
        self.add_shape(Group(tuple(parts), name))
        return True

    def add_files(self, paths: list[Path]) -> int:
        """Dosyaları parça olarak ekle; eklenen sayısını döndür. SVG ayar
        penceresinden geçer, resim tarayıcıdaki dönüştürme sayfasına gider
        (çizimi bitince yine buraya gelir)."""
        from .job_panel import IMAGE_EXTS           # döngüsel içe aktarma olmasın
        added = 0
        for path in paths:
            ext = path.suffix.lower()
            if ext in IMAGE_EXTS:
                self.image_requested.emit(path)
                continue
            if ext == ".svg":
                from .svg_dialog import open_svg  # yalnızca gerekince yükle
                text = open_svg(path, self.cfg, self.window())
                if text is None:
                    continue
            else:
                try:
                    text = path.read_bytes().decode("utf-8", errors="replace")
                except OSError as exc:
                    QMessageBox.warning(self, "Dosya açılamadı", f"{path}\n\n{exc}")
                    continue
            added += self.add_text(text, path.name)
        return added

    def open_files(self) -> None:
        from .job_panel import EXAMPLES_DIR, FILE_FILTER
        settings = theme.app_settings()
        start = str(settings.value("job/last_dir", ""))
        if not Path(start).is_dir():
            start = str(EXAMPLES_DIR) if EXAMPLES_DIR.is_dir() else ""
        names, _ = QFileDialog.getOpenFileNames(self, "Çizime dosya ekle", start, FILE_FILTER)
        if names:
            settings.setValue("job/last_dir", str(Path(names[0]).parent))
            self.add_files([Path(n) for n in names])

    def dragEnterEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        urls = event.mimeData().urls()
        if urls and all(u.isLocalFile() for u in urls):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        paths = [Path(u.toLocalFile()) for u in event.mimeData().urls()]
        event.acceptProposedAction()
        # Pencereler sürükle-bırak bittikten sonra açılsın (Dosya Gezgini kilitlenmesin)
        QTimer.singleShot(0, lambda: self.add_files(paths))

    # ------------------------------------------------------------ üretim
    def set_job_running(self, running: bool) -> None:
        """Gönderim sürerken Dosya kartındaki dosya değiştirilemez; çizim serbest."""
        self._busy = running
        self._update_buttons()

    def _on_changed(self, *_args) -> None:
        self._made = None
        self._update_buttons()
        self._later.start()

    def generated(self) -> Generated:
        if self._made is None:
            self._made = generate(self.canvas.shapes, self.cfg, float(self.feed.value()),
                                  self.tolerance.value(), self.home.isChecked())
        return self._made

    def _update_info(self) -> None:
        shapes = self.canvas.shapes
        if not shapes:
            self.lbl_info.setText("Boş kağıt")
            return
        g = self.generated()
        program = load_program(g.text, self.cfg)
        b = bounds_of(shapes)
        size = f"{b[2] - b[0]:.0f} × {b[3] - b[1]:.0f} mm  ·  " if b else ""
        self.lbl_info.setText(f"{size}{g.points_before} → {g.points_after} nokta  ·  "
                              f"~{program.describe_total()}")

    def _update_buttons(self) -> None:
        c = self.canvas
        some = bool(c.shapes)
        self.btn_undo.setEnabled(c.can_undo)
        self.btn_redo.setEnabled(c.can_redo)
        self.btn_delete.setEnabled(c.selected is not None)
        self.btn_clear.setEnabled(some)
        self.btn_fit.setEnabled(some)
        self.btn_save.setEnabled(some)
        self.btn_ready.setEnabled(some and not self._busy)

    def make_ready(self) -> None:
        if self.canvas.shapes and not self._busy:
            self.ready.emit(self.generated().text, "Çizim")

    def save(self, path: Optional[str] = None) -> bool:
        if not self.canvas.shapes:
            return False
        if path is None:
            settings = theme.app_settings()
            folder = settings.value("job/last_dir", "") or str(Path.home())
            path, _ = QFileDialog.getSaveFileName(self, "Çizimi G-code olarak kaydet",
                                                  str(Path(folder) / "cizim.gcode"),
                                                  "G-code (*.gcode)")
            if not path:
                return False
            settings.setValue("job/last_dir", str(Path(path).parent))
        try:
            Path(path).write_text(self.generated().text, encoding="utf-8")
        except OSError as exc:
            QMessageBox.warning(self, "Kaydedilemedi", f"{path}\n\n{exc}")
            return False
        return True


__all__ = ["DrawCanvas", "DrawPanel"]
