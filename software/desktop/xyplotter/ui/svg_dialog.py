"""
ui/svg_dialog.py - SVG açma penceresi: yerleşim ayarları ve canlı önizleme.

Dosya kartında .svg seçilince açılır. Ayar değiştikçe çizim yeniden çevrilir
(gcode/svg_import.py) ve kağıt üzerinde gösterilir. Çizimin yeri 9 hazır
konumdan seçilir, X/Y kutularına yazılır ya da önizlemede fareyle sürüklenir;
her durumda kenar payının içinde kalır. "Dosya kartına aç" üretilen
G-code'u Dosya kartına verir; kontrol, 3B önizleme ve gönderim oradan sürer.

Okuma ve çevirme ayrı bir thread'de yapılır: karmaşık bir SVG saniyeler
sürebilir, o sırada pencere donmasın. Aynı anda tek iş çalışır; iş sürerken
ayar değişirse bitince yalnızca EN SON ayarla bir kez daha çalıştırılır.
"""
from __future__ import annotations

import math
import threading
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QDialog, QDoubleSpinBox, QGridLayout,
                               QHBoxLayout, QLabel, QPushButton, QRadioButton, QSizePolicy,
                               QSpinBox, QToolButton, QVBoxLayout, QWidget)

from ..config import MachineConfig
from ..gcode import Program, load_program
from ..gcode.svg_import import Converted, SvgDrawing, SvgError, SvgOptions, convert, read_svg
from . import theme
from .icons import ON_ACCENT, bind_icon
from .theme import set_role


class PaperPreview(QWidget):
    """Çalışma alanı ve üstünde çizim. Çizim fareyle sürüklenebilir: bırakınca
    dragged(dx, dy) mm gönderilir, pencere yeni konumla yeniden çevirir."""

    dragged = Signal(float, float)

    def __init__(self, cfg: MachineConfig, parent=None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.path = QPainterPath()               # makine mm, Y yukarı
        self.message = ""
        self._k = 1.0                            # 1 mm kaç piksel (son çizimde)
        self._press: Optional[QPointF] = None
        self.offset = (0.0, 0.0)                 # sürüklenirken çizimin kayması, mm
        self.setMouseTracking(True)
        self.setMinimumSize(380, 300)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt adı)
        return QSize(560, 460)

    def show_lines(self, polylines: list[list[tuple[float, float]]]) -> None:
        self.offset = (0.0, 0.0)
        self.path = QPainterPath()
        for line in polylines:
            self.path.moveTo(*line[0])
            for p in line[1:]:
                self.path.lineTo(*p)
        self.message = ""
        self.update()

    def show_message(self, text: str) -> None:
        self.path, self.message = QPainterPath(), text
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        dark = theme.current_name() == theme.DARK
        w, h = self.cfg.area.width_mm, self.cfg.area.height_mm
        k = min((self.width() - 24) / w, (self.height() - 24) / h)
        self._k = k
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.current().bg))
        p.drawRoundedRect(self.rect(), 8, 8)
        p.translate((self.width() - w * k) / 2, (self.height() + h * k) / 2)
        p.scale(k, -k)
        border = QPen(QColor("#8b95a5" if dark else "#b9c0cc"), 1)
        border.setCosmetic(True)                 # kalınlık ölçekle büyümesin
        p.setPen(border)
        p.setBrush(QColor("#dfe3ea" if dark else "#ffffff"))
        p.drawRect(QRectF(0, 0, w, h))
        x0, y0, x1, y1 = self.cfg.area.drawable()
        if x0 > 0 or y0 > 0:                     # kenar payı: kalemin girmediği şerit
            band = QPainterPath()
            band.addRect(QRectF(0, 0, w, h))
            band.addRect(QRectF(x0, y0, x1 - x0, y1 - y0))
            p.fillPath(band, QColor(148, 163, 184, 60 if dark else 45))
            dash = QPen(QColor("#94a3b8"), 1, Qt.DashLine)
            dash.setCosmetic(True)
            p.setPen(dash)
            p.drawRect(QRectF(x0, y0, x1 - x0, y1 - y0))
        p.translate(*self.offset)
        ink = QPen(QColor("#1e3a8a"), 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        ink.setCosmetic(True)
        p.setPen(ink)
        p.setBrush(Qt.NoBrush)
        p.drawPath(self.path)
        if self.message:
            p.resetTransform()
            p.setPen(QColor("#4b5563"))
            p.drawText(QRectF(self.rect()).adjusted(40, 20, -40, -20),
                       Qt.AlignCenter | Qt.TextWordWrap, self.message)
        p.end()

    def _on_drawing(self, pos: QPointF) -> bool:
        """Fare çizimin üstünde mi (kutusunun 5 mm yakınında)?"""
        if self.path.isEmpty():
            return False
        w, h = self.cfg.area.width_mm, self.cfg.area.height_mm
        k = self._k
        x = (pos.x() - (self.width() - w * k) / 2) / k
        y = ((self.height() + h * k) / 2 - pos.y()) / k
        return self.path.boundingRect().adjusted(-5, -5, 5, 5).contains(QPointF(x, y))

    def mousePressEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        if event.button() == Qt.LeftButton and self._on_drawing(event.position()):
            self._press = event.position()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        if self._press is None:
            self.setCursor(Qt.OpenHandCursor if self._on_drawing(event.position())
                           else Qt.ArrowCursor)
            return
        d = event.position() - self._press
        self.offset = (d.x() / self._k, -d.y() / self._k)
        self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        if self._press is None:
            return
        self._press = None
        self.setCursor(Qt.OpenHandCursor)
        if abs(self.offset[0]) > 0.05 or abs(self.offset[1]) > 0.05:
            self.dragged.emit(*self.offset)      # çizim yeni yerine çevrilince offset sıfırlanır


def anchor_grid(owner: QWidget, prefix: str, pick, checked: str = "") -> tuple[QButtonGroup, QGridLayout]:
    """9 hazır konum düğmesi (üst/orta/alt x sol/orta/sağ). Basılınca pick("tl")…"""
    group = QButtonGroup(owner)
    cells = QGridLayout()
    cells.setSpacing(2)
    for r, row in enumerate("tmb"):
        for c, col in enumerate("lcr"):
            b = QToolButton()
            b.setText("↖↑↗←•→↙↓↘"[r * 3 + c])
            b.setCheckable(True)
            b.setFixedSize(30, 26)
            b.setObjectName(f"{prefix}{row}{col}")
            b.setToolTip({"t": "üst", "m": "orta", "b": "alt"}[row] + " "
                         + {"l": "sol", "c": "orta", "r": "sağ"}[col])
            b.setChecked(row + col == checked)
            group.addButton(b)
            b.clicked.connect(lambda _=False, a=row + col: pick(a))
            cells.addWidget(b, r, c)
    return group, cells


def clear_anchor(group: QButtonGroup) -> None:
    """Hiçbir hazır konum seçili olmasın (elle konum)."""
    group.setExclusive(False)
    for b in group.buttons():
        b.setChecked(False)
    group.setExclusive(True)


def mm_spin(top: float) -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setRange(0.0, top)
    s.setDecimals(1)
    s.setSingleStep(5.0)
    s.setSuffix(" mm")
    s.setKeyboardTracking(False)                 # yazarken her rakamda çevirmesin
    return s


class SvgDialog(QDialog):
    _finished = Signal(object)                   # (Converted, Program) ya da SvgError

    def __init__(self, path: Path, cfg: MachineConfig, parent=None) -> None:
        super().__init__(parent)
        self.path = path
        self.cfg = cfg
        self.drawing: Optional[SvgDrawing] = None
        self.result_text: Optional[str] = None   # kabul edilen G-code
        self._current: Optional[Converted] = None
        self._program: Optional[Program] = None
        self._running = False
        self._again = False
        self._closed = False
        self.setWindowTitle(f"SVG aç: {path.name}")
        self.resize(920, 600)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(16)
        self.preview = PaperPreview(cfg)
        lay.addWidget(self.preview, 1)

        side = QVBoxLayout()
        side.setSpacing(10)
        lay.addLayout(side)

        def section(text: str) -> None:
            label = QLabel(text)
            set_role(label, "section")
            side.addWidget(label)

        # --- boyut
        section("BOYUT")
        self.fit = QRadioButton("Çalışma alanına sığdır")
        self.real = QRadioButton("Dosyadaki boyutun katı")
        group = QButtonGroup(self)
        group.addButton(self.fit)
        group.addButton(self.real)
        self.fit.setChecked(True)
        side.addWidget(self.fit)
        row = QHBoxLayout()
        row.addWidget(self.real, 1)
        self.scale = QDoubleSpinBox()
        self.scale.setRange(1.0, 5000.0)
        self.scale.setDecimals(0)
        self.scale.setValue(100)
        self.scale.setSuffix(" %")
        self.scale.setEnabled(False)
        row.addWidget(self.scale)
        side.addLayout(row)
        self.lbl_size = QLabel()
        set_role(self.lbl_size, "muted")
        side.addWidget(self.lbl_size)

        # --- yerleşim
        section("YERLEŞİM")
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        self.anchor, self.pos = "mc", None      # hazır konum ya da elle konum (sol alt köşe)
        self.anchors, cells = anchor_grid(self, "svg_anchor_", self._set_anchor, "mc")
        self.pos_x = mm_spin(cfg.area.width_mm)
        self.pos_y = mm_spin(cfg.area.height_mm)
        xy = QHBoxLayout()
        xy.setSpacing(6)
        for name, spin in (("X", self.pos_x), ("Y", self.pos_y)):
            xy.addWidget(QLabel(name))
            xy.addWidget(spin, 1)
            spin.valueChanged.connect(self._typed_pos)
        place_box = QVBoxLayout()
        place_box.setSpacing(4)
        place_box.addLayout(xy)
        hint = QLabel("Sol alt köşe. Önizlemede çizimi fareyle de sürükleyebilirsiniz.")
        hint.setWordWrap(True)
        set_role(hint, "muted")
        place_box.addWidget(hint)
        grid.addWidget(QLabel("Konum"), 0, 0, Qt.AlignTop)
        konum = QHBoxLayout()
        konum.addLayout(cells)
        konum.addLayout(place_box, 1)
        grid.addLayout(konum, 0, 1)
        self.margin = QSpinBox()
        # Makinenin kenar payından az olamaz: kalem o şeride girmez.
        self.margin.setRange(int(math.ceil(cfg.area.margin_mm)), 150)
        self.margin.setValue(int(math.ceil(cfg.area.margin_mm)))
        self.margin.setToolTip("Kağıdın kenarından boşluk. Makine ayarlarındaki kenar "
                               f"payından ({cfg.area.margin_mm:g} mm) az olamaz.")
        self.margin.setSuffix(" mm")
        self.rotate = QPushButton("90° döndür")
        bind_icon(self.rotate, "rotate-ccw", 16)
        self.angle = 0
        self.rotate.clicked.connect(self._turn)
        grid.addWidget(QLabel("Kenar boşluğu"), 1, 0)
        grid.addWidget(self.margin, 1, 1)
        grid.addWidget(QLabel("Yön"), 2, 0)
        grid.addWidget(self.rotate, 2, 1)
        side.addLayout(grid)

        # --- çizim
        section("ÇİZİM")
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        self.tolerance = QDoubleSpinBox()
        self.tolerance.setRange(0.0, 5.0)
        self.tolerance.setSingleStep(0.1)
        self.tolerance.setValue(cfg.draw.tolerance_mm)
        self.tolerance.setSuffix(" mm")
        self.tolerance.setToolTip("Çizgi en çok bu kadar sapabilir. Büyük değer: daha az satır, "
                                  "daha hızlı çizim")
        self.feed = QSpinBox()
        self.feed.setRange(int(cfg.motion.feed_min), int(cfg.motion.feed_max))
        self.feed.setSingleStep(100)
        self.feed.setValue(int(cfg.motion.feed_default))
        self.feed.setSuffix(" mm/dk")
        grid.addWidget(QLabel("Sadeleştirme"), 0, 0)
        grid.addWidget(self.tolerance, 0, 1)
        grid.addWidget(QLabel("Hız"), 1, 0)
        grid.addWidget(self.feed, 1, 1)
        self.home = QCheckBox("Başta sıfırla (G28)")
        self.home.setToolTip("Limit anahtarları takılı değilse kapalı bırakın")
        grid.addWidget(self.home, 2, 0, 1, 2)
        side.addLayout(grid)

        side.addStretch(1)
        self.lbl_info = QLabel()
        self.lbl_info.setWordWrap(True)
        set_role(self.lbl_info, "muted")
        side.addWidget(self.lbl_info)
        self.lbl_warn = QLabel()
        self.lbl_warn.setWordWrap(True)
        set_role(self.lbl_warn, "chip-warn")
        self.lbl_warn.hide()
        side.addWidget(self.lbl_warn)

        row = QHBoxLayout()
        cancel = QPushButton("Vazgeç")
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        self.btn_ok = QPushButton("Dosya kartına aç")
        self.btn_ok.setObjectName("svg_ok")
        self.btn_ok.setDefault(True)
        set_role(self.btn_ok, "primary")
        bind_icon(self.btn_ok, "send-horizontal", 18, ON_ACCENT)
        self.btn_ok.clicked.connect(self._accept)
        self.btn_ok.setEnabled(False)
        row.addWidget(self.btn_ok, 1)
        side.addLayout(row)
        for w in (self.lbl_info, self.lbl_warn):
            w.setFixedWidth(290)

        # Sayı kutusunda art arda basışlar tek çeviriye insin.
        self._later = QTimer(self)
        self._later.setSingleShot(True)
        self._later.setInterval(150)
        self._later.timeout.connect(self._start)
        self._finished.connect(self._on_finished)
        self.fit.toggled.connect(lambda on: self.scale.setEnabled(not on))
        self.preview.dragged.connect(self._dragged)
        for signal in (self.fit.toggled, self.scale.valueChanged,
                       self.margin.valueChanged, self.tolerance.valueChanged,
                       self.feed.valueChanged, self.home.toggled):
            signal.connect(self._changed)
        self.preview.show_message("SVG okunuyor…")
        self._start()

    # ------------------------------------------------------------ ayarlar
    def options(self) -> SvgOptions:
        return SvgOptions(fit=self.fit.isChecked(), scale=self.scale.value() / 100,
                          margin_mm=float(self.margin.value()), rotate=self.angle,
                          anchor="" if self.pos else self.anchor, pos=self.pos,
                          tolerance_mm=self.tolerance.value(),
                          feed=float(self.feed.value()), home=self.home.isChecked())

    def _set_anchor(self, anchor: str) -> None:
        self.anchor, self.pos = anchor, None
        self._changed()

    def set_position(self, x: float, y: float) -> None:
        """Elle konum (sol alt köşe, mm). Kenar payının dışına taşan değer içeri alınır."""
        self.pos = (x, y)
        clear_anchor(self.anchors)
        self._changed()

    def _typed_pos(self, *_args) -> None:
        self.set_position(self.pos_x.value(), self.pos_y.value())

    def _dragged(self, dx: float, dy: float) -> None:
        ox, oy = self._current.origin if self._current is not None else (0.0, 0.0)
        self.set_position(ox + dx, oy + dy)

    def _show_origin(self, origin: tuple[float, float]) -> None:
        for spin, v in zip((self.pos_x, self.pos_y), origin):
            spin.blockSignals(True)
            spin.setValue(v)
            spin.blockSignals(False)

    def _turn(self) -> None:
        self.angle = (self.angle + 90) % 360
        self._changed()

    def _changed(self, *_args) -> None:
        self.btn_ok.setEnabled(False)            # ekrandaki sonuç artık eski
        self._later.start()

    # ------------------------------------------------------------ çevirme
    def _start(self) -> None:
        if self._running:
            self._again = True
            return
        self._running, self._again = True, False
        threading.Thread(target=self._work, args=(self.options(),), daemon=True).start()

    def _work(self, opt: SvgOptions) -> None:
        """Ayrı thread: arayüze dokunmaz, sonucu sinyalle yollar."""
        try:
            if self.drawing is None:
                self.drawing = read_svg(self.path)
            made = convert(self.drawing, opt, self.cfg, self.path.name)
            # Satır kontrolü de burada: on binlerce satırda saniye sürüyor.
            result: object = (made, load_program(made.text, self.cfg, name=self.path.name))
        except SvgError as exc:
            result = exc
        except Exception as exc:                 # noqa: BLE001 (thread sessizce ölmesin)
            result = SvgError(f"Beklenmeyen hata: {exc}")
        try:
            self._finished.emit(result)
        except RuntimeError:
            pass                                 # pencere bu sırada silinmiş

    def _on_finished(self, result: object) -> None:
        self._running = False
        if self._closed:
            return
        if self._again:
            self._start()
            return
        self._current = self._program = None
        if isinstance(result, SvgError):
            self.preview.show_message(str(result))
            self.lbl_info.setText("")
            return
        assert self.drawing is not None
        result, p = result
        self._current, self._program = result, p
        self.preview.show_lines(result.polylines)
        self._show_origin(result.origin)
        d, k = self.drawing, result.scale
        w, h = d.width_mm * k, d.height_mm * k
        if self.angle % 180:
            w, h = h, w
        self.lbl_size.setText(f"Kağıtta {w:.0f} × {h:.0f} mm  (dosyada "
                              f"{d.width_mm:.0f} × {d.height_mm:.0f})")
        joined = (f" ({result.paths_before} çizgiden birleştirildi)"
                  if result.paths_before > len(result.polylines) else "")
        self.lbl_info.setText(f"{len(result.polylines)} yol{joined}, {len(p.lines)} satır, "
                              f"çizgi {p.draw_mm / 1000:.2f} m, ~{p.describe_total()}")
        warnings = list(d.warnings)
        if not p.ok:
            warnings.insert(0, "Çizim çalışma alanına sığmıyor: küçültün, döndürün ya da "
                               "kenar boşluğunu azaltın")
        self.lbl_warn.setText("\n".join(warnings))
        self.lbl_warn.setVisible(bool(warnings))
        self.btn_ok.setEnabled(p.ok and not self._later.isActive())

    def _accept(self) -> None:
        if self._current is not None:
            self.result_text = self._current.text
            self.accept()

    def done(self, code: int) -> None:
        self._closed = True
        self._later.stop()
        super().done(code)

    def showEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        super().showEvent(event)
        theme.set_title_bar_dark(self, theme.current_name() == theme.DARK)


def open_svg(path: Path, cfg: MachineConfig, parent=None) -> Optional[str]:
    """Pencereyi aç; üretilen G-code ya da vazgeçildiyse None."""
    dialog = SvgDialog(path, cfg, parent)
    dialog.exec()
    return dialog.result_text


__all__ = ["PaperPreview", "SvgDialog", "anchor_grid", "clear_anchor", "mm_spin", "open_svg"]
