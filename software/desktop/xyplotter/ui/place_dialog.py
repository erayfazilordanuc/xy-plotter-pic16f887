"""
ui/place_dialog.py - açık çizimi kağıtta başka yere taşıma penceresi.

Dosya kartındaki "Yerleştir" düğmesi açar. G-code dosyası, SVG'den ya da
Çizim sayfasından gelen her çizim için çalışır. Kağıtta kalemin değeceği yer
(mürekkep kutusu) 9 hazır konumdan birine konur, sol alt köşesi X/Y
kutularına yazılır ya da önizlemede fareyle sürüklenir; her durumda kenar
payının içinde kalır. Boyut % ile büyütülüp küçültülür; "Alana sığdır" kenar
payına sığan en büyük boyu seçip ortalar. Sonuç bir ölçek ve kaydırmadır
(scale, dx, dy mm): dosyanın kendisi değişmez, Dosya kartı onu okurken
dönüştürür (gcode.load_program(scale=, offset=)).
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDoubleSpinBox, QGridLayout, QHBoxLayout, QLabel,
                               QPushButton, QVBoxLayout)

from ..config import MachineConfig
from ..gcode import load_program
from ..gcode.motion import program_motions
from ..gcode.svg_import import SvgOptions, place
from . import theme
from .icons import ON_ACCENT, bind_icon
from .svg_dialog import PaperPreview, anchor_grid, clear_anchor, mm_spin
from .theme import set_role

Box = tuple[float, float, float, float]


def ink_lines(text: str, cfg: MachineConfig, name: str = "") -> tuple[list[list[tuple[float, float]]], Optional[Box]]:
    """Kaydırılmamış çizimin kalem-aşağı yolları ve kağıtta kapladığı kutu
    (kalemsiz dosyada tüm hareketlerin kutusu)."""
    p = load_program(text, cfg, name=name)
    lines: list[list[tuple[float, float]]] = []
    for m in program_motions(p, cfg):
        if not m.draws:
            continue
        pts = list(m.points)
        if lines and lines[-1][-1] == pts[0]:
            lines[-1].extend(pts[1:])            # ardışık parçalar tek yol olsun
        else:
            lines.append(pts)
    return lines, p.ink_bbox or p.bbox


class PlaceDialog(QDialog):
    def __init__(self, text: str, name: str, cfg: MachineConfig,
                 offset: tuple[float, float] = (0.0, 0.0), scale: float = 1.0,
                 parent=None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.lines, self.box = ink_lines(text, cfg, name)
        self.offset = offset
        self.scale = scale
        self.setWindowTitle(f"Kağıtta yerleştir: {name}")
        self.resize(820, 560)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(16)
        self.preview = PaperPreview(cfg)
        lay.addWidget(self.preview, 1)
        side = QVBoxLayout()
        side.setSpacing(10)
        lay.addLayout(side)

        label = QLabel("YERLEŞİM")
        set_role(label, "section")
        side.addWidget(label)
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        self.anchors, cells = anchor_grid(self, "place_anchor_", self.set_anchor)
        self.pos_x = mm_spin(cfg.area.width_mm)
        self.pos_y = mm_spin(cfg.area.height_mm)
        xy = QHBoxLayout()
        xy.setSpacing(6)
        for axis, spin in (("X", self.pos_x), ("Y", self.pos_y)):
            xy.addWidget(QLabel(axis))
            xy.addWidget(spin, 1)
            spin.valueChanged.connect(self._typed)
        box = QVBoxLayout()
        box.setSpacing(4)
        box.addLayout(xy)
        hint = QLabel("Çizimin sol alt köşesi. Önizlemede fareyle de sürükleyebilirsiniz.")
        hint.setWordWrap(True)
        set_role(hint, "muted")
        box.addWidget(hint)
        grid.addWidget(QLabel("Konum"), 0, 0, Qt.AlignTop)
        row = QHBoxLayout()
        row.addLayout(cells)
        row.addLayout(box, 1)
        grid.addLayout(row, 0, 1)
        self.size_pct = QDoubleSpinBox()
        self.size_pct.setObjectName("place_size")
        self.size_pct.setRange(5.0, 1000.0)
        self.size_pct.setDecimals(0)
        self.size_pct.setSingleStep(5.0)
        self.size_pct.setSuffix(" %")
        self.size_pct.setKeyboardTracking(False)
        self.size_pct.setValue(round(scale * 100))
        self.size_pct.setToolTip("Dosyadaki boyuna göre: 100 % = dosyadaki gibi")
        self.size_pct.valueChanged.connect(self._resized)
        self.btn_fit = QPushButton("Alana sığdır")
        self.btn_fit.setObjectName("place_fit")
        bind_icon(self.btn_fit, "maximize", 16)
        self.btn_fit.setToolTip("Kenar payına sığan en büyük boy, ortada")
        self.btn_fit.clicked.connect(self.fit)
        size_row = QHBoxLayout()
        size_row.setSpacing(6)
        size_row.addWidget(self.size_pct, 1)
        size_row.addWidget(self.btn_fit)
        grid.addWidget(QLabel("Boyut"), 1, 0)
        grid.addLayout(size_row, 1, 1)
        side.addLayout(grid)
        self.btn_reset = QPushButton("Dosyadaki yerine al")
        self.btn_reset.setObjectName("place_reset")
        bind_icon(self.btn_reset, "rotate-ccw", 16)
        self.btn_reset.setToolTip("Kaydırmayı ve boyutu kaldır: çizim dosyada yazdığı yerde, "
                                  "dosyadaki boyda çizilir")
        self.btn_reset.clicked.connect(self.reset)
        side.addWidget(self.btn_reset)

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
        for w in (self.lbl_info, self.lbl_warn):
            w.setFixedWidth(280)

        buttons = QHBoxLayout()
        cancel = QPushButton("Vazgeç")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        self.btn_ok = QPushButton("Uygula")
        self.btn_ok.setObjectName("place_ok")
        self.btn_ok.setDefault(True)
        set_role(self.btn_ok, "primary")
        bind_icon(self.btn_ok, "move", 18, ON_ACCENT)
        self.btn_ok.clicked.connect(self.accept)
        self.btn_ok.setEnabled(self.box is not None)
        buttons.addWidget(self.btn_ok, 1)
        side.addLayout(buttons)

        self.preview.dragged.connect(self._dragged)
        self._show()

    # ------------------------------------------------------------ konum
    def _size(self) -> tuple[float, float]:
        """Çizimin kağıttaki boyu (ölçekli)."""
        assert self.box is not None
        k = self.scale
        return (self.box[2] - self.box[0]) * k, (self.box[3] - self.box[1]) * k

    def _corner(self) -> tuple[float, float]:
        """Çizimin kağıttaki sol alt köşesi."""
        assert self.box is not None
        return self.box[0] * self.scale + self.offset[0], self.box[1] * self.scale + self.offset[1]

    def _place(self, opt: SvgOptions) -> None:
        if self.box is None:
            return
        w, h = self._size()
        a = self.cfg.area
        x, y = place(opt, w, h, a.width_mm, a.height_mm, a.margin_mm)
        self.set_offset(x - self.box[0] * self.scale, y - self.box[1] * self.scale,
                        keep_anchor=bool(opt.anchor))

    def set_scale(self, scale: float) -> None:
        """Boyutu değiştir; sol alt köşe yerinde kalır (kenar payından taşarsa içeri alınır)."""
        if self.box is None:
            return
        x, y = self._corner()
        self.scale = max(0.05, round(scale, 4))
        self.size_pct.blockSignals(True)
        self.size_pct.setValue(round(self.scale * 100))
        self.size_pct.blockSignals(False)
        self.set_position(x, y)

    def _resized(self, pct: float) -> None:
        self.set_scale(pct / 100.0)

    def fit(self) -> None:
        """Kenar payına sığan en büyük boy, alanın ortasında."""
        if self.box is None:
            return
        w0, h0 = self.box[2] - self.box[0], self.box[3] - self.box[1]
        d0, e0, d1, e1 = self.cfg.area.drawable()
        ks = [v for v in ((d1 - d0) / w0 if w0 > 0 else None, (e1 - e0) / h0 if h0 > 0 else None) if v]
        if not ks:
            return
        self.set_scale(int(min(ks) * 1000) / 1000)   # aşağı yuvarla: payın içinde kalsın
        self.set_anchor("mc")
        for b in self.anchors.buttons():
            if b.objectName().endswith("_mc"):
                b.setChecked(True)

    def reset(self) -> None:
        self.scale = 1.0
        self.size_pct.blockSignals(True)
        self.size_pct.setValue(100)
        self.size_pct.blockSignals(False)
        self.set_offset(0.0, 0.0)

    def set_anchor(self, anchor: str) -> None:
        """Hazır konum: "tl" sol üst … "mc" orta … "br" sağ alt."""
        self._place(SvgOptions(anchor=anchor))

    def set_position(self, x: float, y: float) -> None:
        """Çizimin sol alt köşesi (mm); kenar payının dışına taşan değer içeri alınır."""
        self._place(SvgOptions(pos=(x, y)))

    def set_offset(self, dx: float, dy: float, keep_anchor: bool = False) -> None:
        self.offset = (round(dx, 1) + 0.0, round(dy, 1) + 0.0)   # +0.0: -0.0 olmasın
        if not keep_anchor:
            clear_anchor(self.anchors)
        self._show()

    def _typed(self, *_args) -> None:
        self.set_position(self.pos_x.value(), self.pos_y.value())

    def _dragged(self, dx: float, dy: float) -> None:
        if self.box is not None:
            x, y = self._corner()
            self.set_position(x + dx, y + dy)

    # ------------------------------------------------------------ görünüm
    def _show(self) -> None:
        if self.box is None:
            self.preview.show_message("Dosyada hareket yok: yerleştirilecek çizim bulunamadı")
            return
        dx, dy = self.offset
        k = self.scale
        self.preview.show_lines([[(x * k + dx, y * k + dy) for x, y in line] for line in self.lines])
        x0, y0, x1, y1 = (self.box[0] * k + dx, self.box[1] * k + dy,
                          self.box[2] * k + dx, self.box[3] * k + dy)
        for spin, v in ((self.pos_x, x0), (self.pos_y, y0)):
            spin.blockSignals(True)
            spin.setValue(v)
            spin.blockSignals(False)
        moved = (f"dosyadaki yerinden X {dx:+g}, Y {dy:+g} mm kaydı" if (dx, dy) != (0, 0)
                 else "dosyadaki yerinde")
        if k != 1.0:
            moved += f", boyu %{k * 100:.0f}"
        self.lbl_info.setText(f"Kağıtta {x1 - x0:.0f} × {y1 - y0:.0f} mm, X {x0:.0f}–{x1:.0f} · "
                              f"Y {y0:.0f}–{y1:.0f} mm; {moved}")
        a = self.cfg.area
        d0, e0, d1, e1 = a.drawable()
        w, h = self._size()
        if w > d1 - d0 + 0.01 or h > e1 - e0 + 0.01:
            self.lbl_warn.setText(f"Çizim kenar payının içine ({d1 - d0:g} × {e1 - e0:g} mm) "
                                  "sığmıyor: Boyut'u küçültün ya da Alana sığdır'a basın")
            self.lbl_warn.show()
        elif w > d1 - d0 - 20 and h > e1 - e0 - 20:
            self.lbl_warn.setText("Çizim alanı neredeyse dolduruyor, ancak birkaç mm kayabilir: "
                                  "taşımak için önce Boyut'u küçültün")
            self.lbl_warn.show()
        else:
            self.lbl_warn.hide()

    def showEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        super().showEvent(event)
        theme.set_title_bar_dark(self, theme.current_name() == theme.DARK)


def ask_offset(text: str, name: str, cfg: MachineConfig, offset: tuple[float, float],
               parent=None, scale: float = 1.0) -> Optional[tuple[float, float, float]]:
    """Pencereyi aç; seçilen (dx, dy, ölçek) ya da vazgeçildiyse None."""
    dialog = PlaceDialog(text, name, cfg, offset, scale, parent)
    if dialog.exec() != QDialog.Accepted:
        return None
    return (*dialog.offset, dialog.scale)


__all__ = ["PlaceDialog", "ask_offset", "ink_lines"]
