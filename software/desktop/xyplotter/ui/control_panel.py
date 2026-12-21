"""
ui/control_panel.py - sol panel: konum göstergesi, elle hareket (jog), makine komutları.

Düzen, CNC kontrol programlarındaki alışkanlığa göre yukarıdan aşağı
"önce bak, sonra oynat, sonra komut ver" sırasında:
  1. Konum (DRO): en çok bakılan bilgi, büyük ve eşit genişlikli rakamlar.
     Altında kalem, sıfır noktası ve hız; anahtarlar M119'dan sonra.
  2. Jog: adım boyu tek tıkla seçilen çipler (açılır liste değil: en sık
     değiştirilen ayar), 3x3 yön pedi, ortada "konumu tanımla".
  3. Makine: ikonlu komut butonları. G-code karşılığı ipucunda yazar;
     etiket ne yaptığını söyler.
"""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (QButtonGroup, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QPushButton, QSizePolicy, QSpinBox, QToolButton,
                               QVBoxLayout, QWidget)

from ..config import MachineConfig
from ..controller import PlotterController
from ..gcode import MachineState
from .icons import bind_icon
from .position_dialog import apply_choice, ask_position
from .theme import set_role

# (komut, ikon, etiket, ipucu). Sıra = ekrandaki sıra. Boş komut: "Konumu
# tanımla" penceresi (Sıfırla'nın yanında, çünkü ikisi aynı işin iki yolu).
QUICK_COMMANDS = [
    ("G28", "house", "Sıfırla",
     "G28 — Kalemi kaldırır, X ve Y limit anahtarlarını bulur. Anahtardan 1 mm "
     "içerideki nokta (0, 0) olur. En fazla ~100 s sürer."),
    ("", "locate-fixed", "Konumu tanımla",
     "G92 — Anahtarlar takılı değilse taşıyıcının yerini elle söyleyin."),
    ("M3", "pencil", "Kalem aşağı", "M3 — Kalemi indirir (servo, 250 ms bekler)."),
    ("M5", "pencil-off", "Kalem yukarı", "M5 — Kalemi kaldırır (servo, 250 ms bekler)."),
    ("M114", "crosshair", "Konumu sor", "M114 — Firmware'in bildiği konumu sorar."),
    ("M119", "toggle-right", "Anahtarlar", "M119 — Limit anahtarlarının ve butonların durumunu sorar."),
    ("M17", "lock", "Motorları kilitle", "M17 — Sürücüleri açar; motorlar konumunu tutar."),
    ("M18", "lock-open", "Serbest bırak",
     "M18 — Sürücüleri kapatır; taşıyıcı elle itilebilir. Sonraki hareket "
     "sürücüleri kendiliğinden açar."),
]


def _card(title: str) -> tuple[QFrame, QVBoxLayout]:
    """Başlıklı beyaz kart. QGroupBox yerine QFrame: başlık ve iç boşluk
    her stilde aynı görünsün diye."""
    frame = QFrame()
    frame.setObjectName("card")
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(14, 12, 14, 14)
    lay.setSpacing(10)
    head = QLabel(title.upper())
    set_role(head, "section")
    lay.addWidget(head)
    return frame, lay


class ControlPanel(QWidget):
    def __init__(self, ctrl: PlotterController, cfg: MachineConfig, parent=None) -> None:
        super().__init__(parent)
        self.ctrl = ctrl
        self.cfg = cfg
        self._buttons: list[QWidget] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 6, 12)
        layout.setSpacing(12)
        layout.addWidget(self._build_dro())
        layout.addWidget(self._build_jog())
        layout.addWidget(self._build_machine())
        self.area_label = area = QLabel()
        set_role(area, "muted")
        area.setAlignment(Qt.AlignCenter)
        self.show_area()
        layout.addWidget(area)
        layout.addStretch(1)

        ctrl.machine_changed.connect(self.show_machine)
        ctrl.endstops_changed.connect(self.show_endstops)
        self.show_machine(ctrl.confirmed)
        self.set_enabled(False)

    # ------------------------------------------------------------- bölümler
    def _build_dro(self) -> QFrame:
        frame, lay = _card("Konum")
        row = QHBoxLayout()
        row.setSpacing(16)
        self.lbl_x = QLabel()
        self.lbl_y = QLabel()
        for axis, lbl in (("X", self.lbl_x), ("Y", self.lbl_y)):
            col = QVBoxLayout()
            col.setSpacing(0)
            name = QLabel(axis)
            set_role(name, "axis")
            set_role(lbl, "dro")
            lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
            col.addWidget(name)
            col.addWidget(lbl)
            row.addLayout(col, 1)
        unit = QLabel("mm")
        set_role(unit, "muted")
        row.addWidget(unit, 0, Qt.AlignBottom)
        lay.addLayout(row)

        # Durum çipleri: kısa ve taranabilir; ayrıntı ipucunda.
        self.lbl_pen = QLabel()
        self.lbl_home = QLabel()
        self.lbl_feed = QLabel()
        info = QHBoxLayout()
        info.setSpacing(6)
        for lbl in (self.lbl_pen, self.lbl_home, self.lbl_feed):
            set_role(lbl, "chip")
            info.addWidget(lbl)
        info.addStretch(1)
        lay.addLayout(info)

        self.lbl_stops = QLabel("Anahtarlar: M119 ile sorun")
        set_role(self.lbl_stops, "muted")
        lay.addWidget(self.lbl_stops)
        return frame

    def _build_jog(self) -> QFrame:
        frame, lay = _card("Elle hareket")

        # Adım boyu: çipler, tek tık. Varsayılan 10 mm (listede varsa).
        steps = QHBoxLayout()
        steps.setSpacing(6)
        self.step_group = QButtonGroup(self)
        self.step_group.setExclusive(True)
        default = 10.0 if 10.0 in self.cfg.jog.steps_mm else self.cfg.jog.steps_mm[0]
        for s in self.cfg.jog.steps_mm:
            b = QPushButton(f"{s:g}")
            b.setCheckable(True)
            b.setChecked(s == default)
            b.setObjectName(f"step_{s:g}")
            b.setToolTip(f"Her tıklamada {s:g} mm")
            b.setProperty("step", s)
            set_role(b, "seg")
            self.step_group.addButton(b)
            steps.addWidget(b, 1)
            self._buttons.append(b)
        unit = QLabel("mm")
        set_role(unit, "muted")
        steps.addWidget(unit)
        lay.addLayout(steps)

        # 3x3 yön pedi. Y+ yukarıda: kağıtta Y'nin yukarı doğru arttığı
        # varsayıldı (anahtarlar eksi uçta). Mekanik farklıysa yalnızca ikonlar değişir.
        grid = QGridLayout()
        grid.setSpacing(6)
        for name, ic, dx, dy, r, col in (("jog_yp", "arrow-up", 0, 1, 0, 1),
                                         ("jog_xm", "arrow-left", -1, 0, 1, 0),
                                         ("jog_xp", "arrow-right", 1, 0, 1, 2),
                                         ("jog_ym", "arrow-down", 0, -1, 2, 1)):
            btn = QPushButton()
            btn.setObjectName(name)
            bind_icon(btn, ic, 20)
            btn.setIconSize(QSize(20, 20))
            axis = "X" if dx else "Y"
            sign = "+" if dx + dy > 0 else "−"
            btn.setText(f"{axis}{sign}")
            btn.setToolTip(f"{axis}{sign} yönünde seçili adım kadar git")
            set_role(btn, "jog")
            btn.clicked.connect(lambda _=False, dx=dx, dy=dy: self._jog(dx, dy))
            grid.addWidget(btn, r, col)
            self._buttons.append(btn)

        origin = QToolButton()
        origin.setObjectName("jog_origin")
        bind_icon(origin, "locate-fixed", 20)
        origin.setIconSize(QSize(20, 20))
        origin.setToolTip("Konumu tanımla: taşıyıcının şu anki yerini makineye söyle")
        origin.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        origin.clicked.connect(self._define_position)
        set_role(origin, "jog")
        grid.addWidget(origin, 1, 1)
        self._buttons.append(origin)
        for c in range(3):
            grid.setColumnStretch(c, 1)
        lay.addLayout(grid)

        feed_row = QHBoxLayout()
        feed_lbl = QLabel("Hız")
        set_role(feed_lbl, "muted")
        self.feed_spin = QSpinBox()
        self.feed_spin.setRange(int(self.cfg.motion.feed_min), int(self.cfg.motion.feed_max))
        self.feed_spin.setSingleStep(100)
        self.feed_spin.setValue(int(self.cfg.jog.feed_mm_min))
        self.feed_spin.setSuffix(" mm/dk")
        self.feed_spin.setToolTip("Jog hareketlerinin hızı (F)")
        feed_row.addWidget(feed_lbl)
        feed_row.addWidget(self.feed_spin, 1)
        lay.addLayout(feed_row)
        return frame

    def _build_machine(self) -> QFrame:
        frame, lay = _card("Makine")
        grid = QGridLayout()
        grid.setSpacing(6)
        for i, (cmd, ic, text, tip) in enumerate(QUICK_COMMANDS):
            btn = QPushButton(text)
            btn.setObjectName(f"quick_{cmd or 'position'}")
            bind_icon(btn, ic, 18)
            btn.setIconSize(QSize(18, 18))
            btn.setToolTip(tip)
            set_role(btn, "action")
            if cmd:
                btn.clicked.connect(lambda _=False, cmd=cmd: self.ctrl.send_line(cmd))
            else:
                btn.clicked.connect(self._define_position)
            grid.addWidget(btn, i // 2, i % 2)
            self._buttons.append(btn)
        lay.addLayout(grid)
        return frame

    def _define_position(self) -> None:
        choice = ask_position(self.cfg, parent=self.window())
        if choice:
            apply_choice(self.ctrl, choice)

    # ------------------------------------------------------------- güncelleme
    def show_area(self) -> None:
        a = self.cfg.area
        self.area_label.setText(f"Çalışma alanı {a.width_mm:g} × {a.height_mm:g} mm")

    def set_enabled(self, enabled: bool) -> None:
        for w in self._buttons:
            w.setEnabled(enabled)

    def current_step(self) -> float:
        b = self.step_group.checkedButton()
        return float(b.property("step")) if b else 1.0

    def show_machine(self, st: MachineState) -> None:
        self.lbl_x.setText(f"{st.x:.2f}")
        self.lbl_y.setText(f"{st.y:.2f}")
        self.lbl_feed.setText(f"F {st.feed:g}")
        self.lbl_feed.setToolTip("Firmware'in kullandığı hız (mm/dk)")
        if not st.pen_known:
            self.lbl_pen.setText("Kalem ?")
            self.lbl_pen.setToolTip("M280 sonrası kalemin yeri bilinmiyor; M3 ya da M5 gönderin")
        else:
            self.lbl_pen.setText("Kalem aşağı" if st.pen_down else "Kalem yukarı")
            self.lbl_pen.setToolTip("")
        if st.homed:
            self.lbl_home.setText("Sıfır: G28")
            self.lbl_home.setToolTip("Sıfır noktası limit anahtarlarıyla bulundu")
            set_role(self.lbl_home, "chip")
        elif st.position_known:
            self.lbl_home.setText("Sıfır: G92")
            self.lbl_home.setToolTip("Sıfır noktası elle tanımlandı")
            set_role(self.lbl_home, "chip")
        else:
            self.lbl_home.setText("Sıfır yok")
            self.lbl_home.setToolTip("Konum bilinmiyor: açılış noktası (0, 0) sayıldı. "
                                     "Önce Sıfırla (G28) ya da Konumu tanımla (G92).")
            set_role(self.lbl_home, "chip-warn")

    def show_endstops(self, stops: dict) -> None:
        names = (("X_MIN", "X"), ("Y_MIN", "Y"), ("BTN1", "B1"), ("BTN2", "B2"))
        parts = [f"{short} {'●' if stops.get(key) else '○'}" for key, short in names]
        self.lbl_stops.setText("Anahtarlar:  " + "   ".join(parts))
        self.lbl_stops.setToolTip("● = basılı (M119 cevabı)")

    def _jog(self, dx: int, dy: int) -> None:
        step = self.current_step()
        self.ctrl.jog(dx * step, dy * step, float(self.feed_spin.value()))
