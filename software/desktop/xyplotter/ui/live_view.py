"""
ui/live_view.py - "Canlı görünüm" kartı: plotterın 3B canlandırması.

İki kaynaktan beslenir:
  CANLI     bağlı makine. Gönderilen her satır (dosya, jog, terminal) hareket
            süresince oynatılır; "ok" gelince konum kesinleşir (live.LiveTracker).
  ÖNİZLEME  açık dosya, makineye hiçbir şey göndermeden. Oynat / kaydırıcı ile
            istenen ana gidilir. Makineye bir satır gidince canlıya dönülür.

Kağıtta: soluk çizgi = dosyanın planı, kesikli = kalem yukarıda gidiş,
kırmızı = alan dışı satır, koyu çizgi = çizilen iz, turuncu = o an çizilen
satır.

Yük: kağıt ve plan bir resme, iz başka bir resme çizilip saklanır; her karede
yalnızca makine ve izin yeni parçası çizilir. Zamanlayıcı yalnızca bir şey
hareket ederken çalışır. Kart kapalıyken çizim yapılmaz, zamanlayıcı durur.
"""
from __future__ import annotations

import time
from bisect import bisect_right
from itertools import accumulate
from typing import Iterable, Optional

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLabel, QSizePolicy, QSlider,
                               QToolButton, QVBoxLayout, QWidget)

from ..config import MachineConfig
from ..controller import PlotterController
from ..gcode.motion import Motion, Point, program_motions
from ..gcode.program import Program
from ..live import LiveTracker
from . import theme
from .icons import bind_icon
from .scene3d import (BOARD_BACK, BOARD_FRONT, BOARD_SIDE, DARK_COLORS, LIGHT_COLORS, Camera,
                      machine_mesh, shadow_polys)
from .theme import set_role

FRAME_MS = 33                        # ~30 kare/s
CHUNK = 600                          # tek çoklu çizgideki en çok nokta
PEN_WIDTH_MM = 0.7
SPEEDS = (1, 5, 20)
UNKNOWN_HOME_S = 1.0                 # önizlemede süresi bilinmeyen G28 bu kadar sürsün


def _poly(points: Iterable[Point]) -> QPolygonF:
    return QPolygonF([QPointF(x, y) for x, y in points])


class Ink:
    """Birbirine eklenen çizgiler. Ucu ucuna gelenler tek çoklu çizgide
    birleşir: binlerce kısa parça yerine birkaç uzun çizgi çizilir."""

    def __init__(self) -> None:
        self.chunks: list[list[Point]] = []

    def add(self, points: list[Point]) -> None:
        if len(points) < 2:
            return
        if self.chunks:
            last = self.chunks[-1]
            if last[-1] == points[0] and len(last) < CHUNK:
                last.extend(points[1:])
                return
        self.chunks.append(list(points))

    def clear(self) -> None:
        self.chunks.clear()

    def __bool__(self) -> bool:
        return bool(self.chunks)


class LiveCanvas(QWidget):
    """Sahneyi çizer; neyin nerede olduğunu dışarıdan alır."""

    def __init__(self, cfg: MachineConfig, parent=None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.cam = Camera(cfg)
        self.setMinimumSize(260, 100)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setCursor(Qt.OpenHandCursor)
        self.draw_plan, self.travel_plan, self.bad_plan = Ink(), Ink(), Ink()
        self.ink = Ink()
        self.partial: list[Point] = []
        self.tool = (0.0, 0.0, 0.0)                 # x, y, kalem (0..1)
        self.known = False                          # konum biliniyor mu (bilinmiyorsa soluk)
        self._paper: Optional[QPixmap] = None
        self._ink_layer: Optional[QPixmap] = None
        self._ink_new: list[list[Point]] = []       # katmana henüz çizilmemiş izler
        self._key: tuple = ()
        self._drag: Optional[QPointF] = None
        theme.signals.changed.connect(self._on_theme)

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt adı)
        return QSize(640, 320)

    # ------------------------------------------------------------ içerik
    def set_plan(self, motions: list[Motion]) -> None:
        self.draw_plan, self.travel_plan, self.bad_plan = Ink(), Ink(), Ink()
        for m in motions:
            (self.bad_plan if m.outside else
             self.draw_plan if m.draws else self.travel_plan).add(list(m.points))
        self._paper = None
        self.update()

    def add_ink(self, points: list[Point]) -> None:
        if len(points) > 1:
            self.ink.add(points)
            self._ink_new.append(points)
            self.update()

    def set_ink(self, ink: Ink) -> None:
        self.ink = ink
        self.partial = []
        self._ink_layer = None
        self.update()

    def set_tool(self, x: float, y: float, pen: float, partial: list[Point]) -> None:
        self.tool, self.partial = (x, y, pen), partial
        self.update()

    def _on_theme(self, *_args) -> None:
        self._paper = self._ink_layer = None
        self.update()

    # ------------------------------------------------------------ kamera
    def look(self, top: bool) -> None:
        self.cam.reset(top)
        self.update()

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        self.cam.resize(self.width(), self.height())

    def mousePressEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        self._drag = event.position()
        self.setCursor(Qt.ClosedHandCursor)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        self._drag = None
        self.setCursor(Qt.OpenHandCursor)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        if self._drag is None:
            return
        d = event.position() - self._drag
        self._drag = event.position()
        if event.buttons() & Qt.LeftButton:
            self.cam.orbit(-d.x() * 0.35, d.y() * 0.3)
        else:
            self.cam.pan(d.x(), d.y())
        self.update()

    def wheelEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        self.cam.zoom_by(1.0015 ** event.angleDelta().y())
        self.update()
        event.accept()

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        self.look(top=False)

    # ------------------------------------------------------------ çizim
    def _new_layer(self) -> QPixmap:
        dpr = self.devicePixelRatioF()
        pm = QPixmap(round(self.width() * dpr), round(self.height() * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.transparent)
        return pm

    def _line_width(self, mm: float, least: float) -> float:
        return max(mm * self.cam.scale(), least)

    def _ink_pen(self) -> QPen:
        return QPen(QColor("#1e3a8a"), self._line_width(PEN_WIDTH_MM, 1.5), Qt.SolidLine,
                    Qt.RoundCap, Qt.RoundJoin)

    def _draw_paper(self) -> QPixmap:
        """Durağan katman: zemin, tabla, kağıt, ölçek çizgileri, dosyanın planı."""
        c, cam = theme.current(), self.cam
        dark = theme.current_name() == theme.DARK
        pm = self._new_layer()
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(c.bg))
        flat = cam.plane()
        w, h = self.cfg.area.width_mm, self.cfg.area.height_mm

        def rect(x0: float, y0: float, x1: float, y1: float, tr=flat) -> QPolygonF:
            return QPolygonF([tr.map(QPointF(x, y)) for x, y in
                              ((x0, y0), (x1, y0), (x1, y1), (x0, y1))])

        def line(x0: float, y0: float, x1: float, y1: float) -> None:
            p.drawLine(flat.map(QPointF(x0, y0)), flat.map(QPointF(x1, y1)))

        # Tabla: alt yüzü biraz aşağıda, kalınlığı görünsün
        p.setPen(Qt.NoPen)
        base = (-BOARD_SIDE, -BOARD_FRONT, w + BOARD_SIDE, h + BOARD_BACK)
        p.setBrush(QColor("#0a0d12" if dark else "#c3c9d3"))
        lo, hi = rect(*base, tr=cam.plane(-12.0)), rect(*base)
        for i in range(4):                             # dört yan yüz
            j = (i + 1) % 4
            p.drawPolygon(QPolygonF([lo[i], lo[j], hi[j], hi[i]]))
        p.setBrush(QColor("#222936" if dark else "#e3e7ed"))
        p.drawPolygon(hi)
        # Kağıt: iki temada da kağıt rengi (koyuda biraz kısık)
        p.setBrush(QColor("#dfe3ea" if dark else "#ffffff"))
        p.setPen(QPen(QColor("#8b95a5" if dark else "#b9c0cc"), 1))
        p.drawPolygon(rect(0, 0, w, h))
        for step, color in ((10, "#d3d8e1" if dark else "#eef1f5"),
                            (50, "#bac2ce" if dark else "#d5dbe4")):
            if step * cam.scale() < 5:
                continue                               # çok sık: gri leke olur
            p.setPen(QPen(QColor(color), 1))
            for k in range(1, int(w // step) + 1):
                line(k * step, 0, k * step, h)
            for k in range(1, int(h // step) + 1):
                line(0, k * step, w, k * step)
        # Ölçek yazıları: kağıdın ön ve sol kenarı (ray arkada)
        p.setFont(QFont("Segoe UI", 8))
        p.setPen(QColor(c.muted))
        every = 100 if 100 * cam.scale() > 60 else 300     # küçükken üst üste binmesin
        for axis, length in (("X", w), ("Y", h)):
            for k in range(0 if axis == "X" else every, int(length) + 1, every):
                at = flat.map(QPointF(k, -18) if axis == "X" else QPointF(-24, k))
                p.drawText(QRectF(at.x() - 30, at.y() - 9, 60, 18), Qt.AlignCenter,
                           f"{axis} {k}" if k else "0")
        # Plan
        p.setBrush(Qt.NoBrush)
        dash = QPen(QColor("#9aa5b5" if dark else "#aab4c3"), 1, Qt.CustomDashLine)
        dash.setDashPattern([3, 4])
        plan = QPen(QColor("#86a6e8"), self._line_width(0.5, 1.2), Qt.SolidLine, Qt.RoundCap,
                    Qt.RoundJoin)
        for ink, pen in ((self.travel_plan, dash), (self.draw_plan, plan),
                         (self.bad_plan, QPen(QColor("#dc2626"), 2))):
            p.setPen(pen)
            for pts in ink.chunks:
                p.drawPolyline(flat.map(_poly(pts)))
        p.end()
        return pm

    def _update_layers(self) -> None:
        key = (self.cam.key(), self.devicePixelRatioF(), self.width(), self.height())
        if key != self._key:
            self._key = key
            self._paper = self._ink_layer = None
        if self._paper is None:
            self._paper = self._draw_paper()
        fresh = self._ink_layer is None
        if fresh:
            self._ink_layer = self._new_layer()
        new = self.ink.chunks if fresh else self._ink_new
        if new:
            p = QPainter(self._ink_layer)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(self._ink_pen())
            flat = self.cam.plane()
            for pts in new:
                p.drawPolyline(flat.map(_poly(pts)))
            p.end()
        self._ink_new = []

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        self._update_layers()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()), 8, 8)
        p.setClipPath(clip)
        p.drawPixmap(0, 0, self._paper)
        p.drawPixmap(0, 0, self._ink_layer)
        flat = self.cam.plane()
        if len(self.partial) > 1:
            # O an çizilen satır turuncu; bitince mürekkep rengine döner.
            pen = self._ink_pen()
            pen.setColor(QColor("#ea580c"))
            pen.setWidthF(pen.widthF() * 1.5)
            p.setPen(pen)
            p.drawPolyline(flat.map(_poly(self.partial)))
        if self.known:
            self._draw_machine(p, flat)
        else:
            # Konum bilinmiyor: makine yarı saydam. Ayrı katmana çizilir, yoksa
            # üst üste gelen yüzeylerin içi görünürdü.
            layer = self._new_layer()
            q = QPainter(layer)
            q.setRenderHint(QPainter.Antialiasing)
            self._draw_machine(q, flat)
            q.end()
            p.setOpacity(0.35)
            p.drawPixmap(0, 0, layer)
        p.end()

    def _draw_machine(self, p: QPainter, flat) -> None:
        x, y, pen = self.tool
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(15, 23, 42, 38))
        for poly in shadow_polys(self.cfg, x, y, pen):
            p.drawPolygon(flat.map(poly))
        colors = DARK_COLORS if theme.current_name() == theme.DARK else LIGHT_COLORS
        machine_mesh(self.cam, self.cfg, x, y, pen, colors).paint(p)


class LivePanel(QWidget):
    """Kart: başlık ve düğmeler, tuval, oynatma satırı."""

    close_requested = Signal()

    def __init__(self, ctrl: PlotterController, cfg: MachineConfig, parent=None) -> None:
        super().__init__(parent)
        self.ctrl = ctrl
        self.cfg = cfg
        self.tracker = LiveTracker(cfg)
        self.program: Optional[Program] = None
        self.motions: list[Motion] = []
        self._ends: list[float] = []            # her satırın bitiş anı (önizleme saati, s)
        self._stale = False                     # kapalıyken dosya değişti: açılınca hesapla
        self.live_ink = Ink()
        self.preview = False                    # ÖNİZLEME mi CANLI mı
        self.playing = False
        self.play_t = 0.0
        self._shown_line = 0                    # önizlemede izi çizilmiş satır sayısı
        self._last_tick = 0.0

        card = QFrame()
        card.setObjectName("card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 8, 12, 10)
        lay.setSpacing(6)

        head = QHBoxLayout()
        head.setSpacing(4)
        title = QLabel("3B GÖRÜNÜM")
        set_role(title, "section")
        head.addWidget(title)
        head.addSpacing(6)
        self.lbl_mode = QLabel()
        head.addWidget(self.lbl_mode, 0, Qt.AlignVCenter)
        head.addStretch(1)
        self.canvas = LiveCanvas(cfg)
        self.btn_help = self._tool("info", "Sürükle: döndür\nSağ tuşla sürükle: kaydır\n"
                                   "Tekerlek: yakınlaştır\nÇift tık: başa dön", lambda: None)
        self.btn_clear = self._tool("eraser", "Kağıdı temizle (yalnızca ekrandaki iz)",
                                    self.clear_ink)
        self.btn_top = self._tool("scan", "Üstten bak", lambda: self.canvas.look(top=True))
        self.btn_reset = self._tool("rotate-3d", "3B açıya dön (çift tık)",
                                    lambda: self.canvas.look(top=False))
        self.btn_close = self._tool("x", "3B görünümü kapat (Ctrl+3)", self.close_requested.emit)
        for b in (self.btn_help, self.btn_clear, self.btn_top, self.btn_reset, self.btn_close):
            head.addWidget(b)
        lay.addLayout(head)
        lay.addWidget(self.canvas, 1)

        # --- önizleme satırı (dosya açıkken)
        self.play_row = QWidget()
        row = QHBoxLayout(self.play_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.btn_play = self._tool("play", "Dosyayı makineye göndermeden oynat", self.toggle_play)
        self.btn_play.setObjectName("live_play")
        row.addWidget(self.btn_play)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setObjectName("live_slider")
        self.slider.setRange(0, 1000)
        self.slider.setToolTip("Önizlemede istenen ana git")
        self.slider.valueChanged.connect(self._on_slider)
        row.addWidget(self.slider, 1)
        self.lbl_time = QLabel()
        set_role(self.lbl_time, "muted")
        row.addWidget(self.lbl_time)
        self.speed = QComboBox()
        for s in SPEEDS:
            self.speed.addItem(f"{s}×", s)
        self.speed.setToolTip("Önizleme hızı (makinenin hızını değiştirmez)")
        row.addWidget(self.speed)
        lay.addWidget(self.play_row)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 12, 12, 0)
        outer.addWidget(card)

        self._timer = QTimer(self)
        self._timer.setInterval(FRAME_MS)
        self._timer.timeout.connect(self._tick)

        ctrl.line_sent.connect(self._on_sent)
        ctrl.line_done.connect(self._on_done)
        ctrl.machine_changed.connect(self._on_machine)
        ctrl.connection_changed.connect(lambda *_: self._on_connection())
        ctrl.job_started.connect(self._on_job_started)
        ctrl.job_finished.connect(lambda *_: self._refresh())
        self.canvas.set_ink(self.live_ink)
        self._show_mode()

    def _tool(self, icon_name: str, tip: str, slot) -> QToolButton:
        b = QToolButton()
        bind_icon(b, icon_name, 18)
        b.setIconSize(QSize(18, 18))
        b.setToolTip(tip)
        set_role(b, "icon")
        b.clicked.connect(lambda *_: slot())
        return b

    # ============================================================ dosya
    def set_program(self, program: Optional[Program]) -> None:
        self.program = program
        self._stale = True
        if self.isVisible():
            self._build()

    def _build(self) -> None:
        self._stale = False
        self.motions = program_motions(self.program, self.cfg) if self.program else []
        uncertain = set(self.program.uncertain) if self.program else set()
        self._ends = list(accumulate(UNKNOWN_HOME_S if i in uncertain else m.duration
                                     for i, m in enumerate(self.motions)))
        self.canvas.set_plan(self.motions)
        self.go_live()

    def showEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        super().showEvent(event)
        if self._stale:
            self._build()
        self._refresh()
        self._wake()

    def hideEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        super().hideEvent(event)
        self.playing = False
        self._timer.stop()

    # ============================================================ canlı
    def _on_sent(self, item) -> None:
        self.go_live()
        self.tracker.begin(item.line, self.ctrl.confirmed)
        self._wake()

    def _on_done(self, _item, reply) -> None:
        points = self.tracker.end(bool(reply.ok), self.ctrl.confirmed)
        if self.preview:
            self.live_ink.add(points)
        else:
            self.canvas.add_ink(points)          # canvas.ink, live_ink'in kendisi
        self._refresh()

    def _on_machine(self, state) -> None:
        # Cevabın "ok"u bu sinyalden hemen sonra _on_done ile gelir; hareket
        # sürerken durumu oradan alıyoruz (iz kaybolmasın diye).
        if not self.tracker.moving:
            self.tracker.sync(state)
        self._refresh()

    def _on_connection(self) -> None:
        self.tracker.sync(self.ctrl.confirmed)
        self.tracker.slowdown = 1.0               # başka kart, başka hız
        self._refresh()

    def _on_job_started(self, _program) -> None:
        self.clear_ink()                          # yeni dosya = yeni kağıt

    def clear_ink(self) -> None:
        self.go_live()
        self.live_ink.clear()
        self.canvas.set_ink(self.live_ink)

    def go_live(self) -> None:
        """Önizlemeden çık, makinenin gerçek durumuna dön."""
        self.playing = False
        if self.preview:
            self.preview = False
            self.canvas.set_ink(self.live_ink)
        self.play_t = 0.0
        self._show_slider()
        self._refresh()

    # ============================================================ önizleme
    @property
    def total(self) -> float:
        return self._ends[-1] if self._ends else 0.0

    def toggle_play(self) -> None:
        if not self.motions or self.ctrl.streamer.job_active:
            return
        self.playing = not self.playing
        if self.playing:
            self.seek(0.0 if self.play_t >= self.total else self.play_t)
            self._last_tick = time.monotonic()
            self._wake()
        self._refresh()

    def _on_slider(self, value: int) -> None:
        if self.motions and not self.ctrl.streamer.job_active:
            self.seek(value / 1000 * self.total)

    def seek(self, t: float) -> None:
        """Önizlemeyi t. saniyeye götür."""
        if not self.preview:
            self.preview = True
            self._shown_line = 0
            self.canvas.set_ink(Ink())
        self.play_t = min(max(t, 0.0), self.total)
        line = bisect_right(self._ends, self.play_t)
        if line < self._shown_line:               # geri sarıldı: izi baştan kur
            self._shown_line = 0
            self.canvas.set_ink(Ink())
        for m in self.motions[self._shown_line:line]:
            if m.draws and not m.outside:
                self.canvas.add_ink(list(m.points))
        self._shown_line = line
        self._refresh()

    # ============================================================ kareler
    def _wake(self) -> None:
        if (self.isVisible() and (self.playing or self.tracker.moving)
                and not self._timer.isActive()):
            self._timer.start()

    def _tick(self) -> None:
        if self.playing:
            now = time.monotonic()
            t = self.play_t + (now - self._last_tick) * float(self.speed.currentData())
            self._last_tick = now
            if t >= self.total:
                self.playing = False
            self.seek(t)
            self._show_slider()
        elif self.tracker.moving and self.ctrl.streamer.inflight is None:
            self.tracker.sync(self.ctrl.confirmed)   # cevap gelmedi (zaman aşımı, reset)
        if not (self.playing or self.tracker.moving):
            self._timer.stop()
        self._refresh()

    def _show_slider(self) -> None:
        self.slider.blockSignals(True)
        self.slider.setValue(round(1000 * self.play_t / self.total) if self.total else 0)
        self.slider.blockSignals(False)

    def _refresh(self) -> None:
        if not self.isVisible():
            return
        if self.preview:
            i = min(self._shown_line, len(self.motions) - 1)
            m = self.motions[i]
            before = self._ends[i - 1] if i else 0.0
            # Süresi bilinmeyen G28 önizlemede kısaltıldı: hareketin saatine çevir.
            t = (self.play_t - before) * m.duration / max(self._ends[i] - before, 1e-9)
            self.canvas.known = True
            if m.outside:                             # firmware reddeder: kalem yerinde kalır
                self.canvas.set_tool(*m.at(0.0), [])
            else:
                self.canvas.set_tool(*m.at(t), m.drawn(t))
        else:
            self.canvas.known = self.ctrl.connected and self.tracker.state.position_known
            self.canvas.set_tool(*self.tracker.sample(), self.tracker.partial())
        self._show_mode()

    def _show_mode(self) -> None:
        if self.preview:
            text, role, tip = "ÖNİZLEME", "chip-warn", "Makineye hiçbir şey gönderilmiyor"
        elif not self.ctrl.connected:
            text, role, tip = "bağlı değil", "chip", "Bağlanınca makine burada canlı izlenir"
        elif (not self.tracker.state.position_known and self.ctrl.streamer.inflight is not None
              and self.ctrl.streamer.inflight.line.strip().upper().startswith("G28")):
            text, role = "sıfırlanıyor…", "chip-warn"
            tip = "Taşıyıcının yeri bilinmediği için G28 bitene kadar soluk çizilir"
        elif not self.tracker.state.position_known:
            text, role = "konum bilinmiyor", "chip-warn"
            tip = "Gerçek yer G28 ya da G92'den sonra bilinir; makine o zamana kadar soluk çizilir"
        else:
            text, role = "CANLI", "chip-ok"
            tip = ("Hareket sırasındaki yer, firmware'in hız hesabından tahmin edilir; "
                   "her satırın cevabıyla kesinleşir")
        if self.lbl_mode.text() != text:
            self.lbl_mode.setText(text)
            self.lbl_mode.setToolTip(tip)
            set_role(self.lbl_mode, role)
        self.play_row.setVisible(bool(self.motions) and not self.ctrl.streamer.job_active)
        shown = "pause" if self.playing else "play"
        if self.btn_play.property("shown") != shown:
            self.btn_play.setProperty("shown", shown)
            bind_icon(self.btn_play, shown, 18)
        t, total = round(self.play_t), round(self.total)
        text = f"{t // 60:02d}:{t % 60:02d} / {total // 60:02d}:{total % 60:02d}"
        if self.lbl_time.text() != text:
            self.lbl_time.setText(text)


__all__ = ["Ink", "LiveCanvas", "LivePanel"]
