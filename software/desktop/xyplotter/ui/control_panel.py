"""
ui/control_panel.py - hızlı komut butonları, elle hareket (jog) ve makine durumu.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QFormLayout, QGridLayout, QGroupBox, QLabel,
                               QMenu, QPushButton, QSpinBox, QToolButton, QVBoxLayout,
                               QWidget)

from ..config import MachineConfig
from ..controller import PlotterController
from ..gcode import MachineState
from .theme import set_role

# (komut, buton yazısı, açıklama)
QUICK_COMMANDS = [
    ("G28", "G28  Sıfırla", "Kalemi kaldırır, X ve Y limit anahtarlarını bulur; "
                           "anahtardan 1 mm içerideki nokta (0, 0) olur. En fazla ~100 s sürer."),
    ("M3", "M3  Kalem aşağı", "Kalemi indirir (servo, 250 ms bekler)."),
    ("M5", "M5  Kalem yukarı", "Kalemi kaldırır (servo, 250 ms bekler)."),
    ("M114", "M114  Konum", "Firmware'in bildiği konumu sorar."),
    ("M119", "M119  Anahtarlar", "Limit anahtarlarının ve butonların durumunu sorar."),
    ("M17", "M17  Motorlar açık", "Step motor sürücülerini açar (motorlar tutar)."),
    ("M18", "M18  Motorlar kapalı", "Sürücüleri kapatır; taşıyıcı elle itilebilir. "
                                  "Sonraki hareket sürücüleri kendiliğinden açar."),
]


class ControlPanel(QWidget):
    def __init__(self, ctrl: PlotterController, cfg: MachineConfig, parent=None) -> None:
        super().__init__(parent)
        self.ctrl = ctrl
        self.cfg = cfg
        self._buttons: list[QWidget] = []

        layout = QVBoxLayout(self)
        layout.addWidget(self._build_quick())
        layout.addWidget(self._build_jog())
        layout.addWidget(self._build_status())
        layout.addStretch(1)

        ctrl.machine_changed.connect(self.show_machine)
        ctrl.endstops_changed.connect(self.show_endstops)
        self.show_machine(ctrl.confirmed)
        self.set_enabled(False)

    # ------------------------------------------------------------- bölümler
    def _build_quick(self) -> QGroupBox:
        box = QGroupBox("Hızlı komutlar")
        grid = QGridLayout(box)
        for i, (cmd, text, tip) in enumerate(QUICK_COMMANDS):
            btn = QPushButton(text)
            btn.setToolTip(tip)
            btn.setObjectName(f"quick_{cmd}")
            btn.clicked.connect(lambda _=False, cmd=cmd: self.ctrl.send_line(cmd))
            grid.addWidget(btn, i // 2, i % 2)
            self._buttons.append(btn)
        return box

    def _build_jog(self) -> QGroupBox:
        box = QGroupBox("Elle hareket (jog)")
        v = QVBoxLayout(box)

        form = QFormLayout()
        self.step_combo = QComboBox()
        for s in self.cfg.jog.steps_mm:
            self.step_combo.addItem(f"{s:g} mm", s)
        self.step_combo.setCurrentIndex(min(2, self.step_combo.count() - 1))
        self.feed_spin = QSpinBox()
        self.feed_spin.setRange(int(self.cfg.motion.feed_min), int(self.cfg.motion.feed_max))
        self.feed_spin.setSingleStep(100)
        self.feed_spin.setValue(int(self.cfg.jog.feed_mm_min))
        self.feed_spin.setSuffix(" mm/dk")
        form.addRow("Adım:", self.step_combo)
        form.addRow("Hız:", self.feed_spin)
        v.addLayout(form)

        grid = QGridLayout()
        # Y+ yukarıda: plotterın Y ekseni kağıtta yukarı doğru artıyor varsayıldı
        # (anahtarlar eksi uçta). Mekanik farklıysa yalnızca etiketler değişir.
        for text, dx, dy, r, col in (("Y+ ↑", 0, 1, 0, 1), ("← X−", -1, 0, 1, 0),
                                     ("X+ →", 1, 0, 1, 2), ("Y− ↓", 0, -1, 2, 1)):
            btn = QPushButton(text)
            btn.setMinimumHeight(36)
            set_role(btn, "jog")
            btn.setObjectName(f"jog_{'x' if dx else 'y'}{'p' if dx + dy > 0 else 'm'}")
            btn.clicked.connect(lambda _=False, dx=dx, dy=dy: self._jog(dx, dy))
            grid.addWidget(btn, r, col)
            self._buttons.append(btn)

        origin = QToolButton()
        origin.setText("Konumu\ntanımla")
        origin.setToolTip("G92: taşıyıcının şu anki yerine koordinat ver")
        origin.setPopupMode(QToolButton.InstantPopup)
        menu = QMenu(origin)
        menu.addAction("Burası (0, 0)  —  G92", lambda: self.ctrl.set_position(0, 0))
        cx, cy = self.cfg.area.width_mm / 2, self.cfg.area.height_mm / 2
        menu.addAction(f"Burası alanın ortası ({cx:g}, {cy:g})  —  G92",
                       lambda: self.ctrl.set_position(cx, cy))
        origin.setMenu(menu)
        origin.setMinimumHeight(36)
        grid.addWidget(origin, 1, 1)
        self._buttons.append(origin)
        v.addLayout(grid)
        return box

    def _build_status(self) -> QGroupBox:
        box = QGroupBox("Makine durumu")
        form = QFormLayout(box)
        self.lbl_pos = QLabel()
        self.lbl_feed = QLabel()
        self.lbl_pen = QLabel()
        self.lbl_home = QLabel()
        self.lbl_stops = QLabel("— (M119 ile sorun)")
        for lbl in (self.lbl_pos, self.lbl_feed, self.lbl_pen, self.lbl_home, self.lbl_stops):
            lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        form.addRow("Konum:", self.lbl_pos)
        form.addRow("Hız (F):", self.lbl_feed)
        form.addRow("Kalem:", self.lbl_pen)
        form.addRow("Sıfır:", self.lbl_home)
        form.addRow("Anahtarlar:", self.lbl_stops)
        area = QLabel(f"Çalışma alanı: X 0–{self.cfg.area.width_mm:g} mm, "
                      f"Y 0–{self.cfg.area.height_mm:g} mm")
        set_role(area, "muted")
        form.addRow(area)
        return box

    # ------------------------------------------------------------- güncelleme
    def set_enabled(self, enabled: bool) -> None:
        for w in self._buttons:
            w.setEnabled(enabled)

    def show_machine(self, st: MachineState) -> None:
        self.lbl_pos.setText(f"X {st.x:.2f}   Y {st.y:.2f} mm")
        self.lbl_feed.setText(f"{st.feed:g} mm/dk")
        self.lbl_pen.setText("belirsiz (M280 sonrası)" if not st.pen_known
                             else ("aşağıda" if st.pen_down else "yukarıda"))
        if st.homed:
            self.lbl_home.setText("G28 ile bulundu")
        elif st.position_known:
            self.lbl_home.setText("G92 ile tanımlandı")
        else:
            self.lbl_home.setText("bilinmiyor (açılış noktası 0, 0 sayıldı)")

    def show_endstops(self, stops: dict) -> None:
        def mark(name: str) -> str:
            return f"{name} {'●' if stops.get(name) else '○'}"
        self.lbl_stops.setText("  ".join(mark(n) for n in ("X_MIN", "Y_MIN", "BTN1", "BTN2")))

    def _jog(self, dx: int, dy: int) -> None:
        step = float(self.step_combo.currentData())
        self.ctrl.jog(dx * step, dy * step, float(self.feed_spin.value()))
