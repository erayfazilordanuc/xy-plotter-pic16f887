"""
ui/machine_dialog.py - "Makine ayarları": çalışma alanı (X, Y) ve kalem kalınlığı.

Hazır alan: makinenin gerçek yolu (X 200 x Y 200 mm), (0, 0) sıfırlama (G28)
köşesi. Uygulama alanın dışına hiçbir komut göndermez. Mekaniğin yolundan büyük
bir alan girilirse pencere uyarır (taşıyıcı uca dayanır).

Değerler machine.toml'a yazılır ve uygulamada hemen geçerli olur. Firmware'in
kendi sınırı (config.h: X_MAX_MM, Y_MAX_MM) ayrıdır: uygulamadaki alan ondan
küçükse firmware'e dokunmak gerekmez; büyükse kart o hedeflerde ERR 4 verir.
"""
from __future__ import annotations

from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
                               QLabel, QVBoxLayout)

from ..config import AREA_RANGE, MACHINE_TRAVEL_MM, MARGIN_RANGE, PEN_WIDTH_RANGE, MachineConfig
from ..protocol import FIRMWARE_AREA_MM, FIRMWARE_HOME_MAX_MM
from .theme import set_role


#: (ad, X, Y) mm. Mekaniğin gerçek yolu; firmware'in 420 x 360 mm alanına sığar.
AREA_PRESETS: list[tuple[str, float, float]] = [
    (f"Makinenin alanı (X {MACHINE_TRAVEL_MM[0]:g} × Y {MACHINE_TRAVEL_MM[1]:g} mm)",
     *MACHINE_TRAVEL_MM),
]
CUSTOM = "Özel"


def preset_index(width: float, height: float) -> int:
    """Alan hazır alanlardan birine eşitse onun sırası, değilse -1."""
    for i, (_name, w, h) in enumerate(AREA_PRESETS):
        if abs(w - width) < 1e-6 and abs(h - height) < 1e-6:
            return i
    return -1


def firmware_notes(width: float, height: float) -> list[str]:
    """Alanın firmware ile uyumu için uyarılar (boş = firmware'e dokunmak gerekmez)."""
    fx, fy = FIRMWARE_AREA_MM
    mx, my = MACHINE_TRAVEL_MM
    out = []
    if width > mx or height > my:
        out.append(f"Mekanik X {mx:g} × Y {my:g} mm gidebiliyor. Bu alanda taşıyıcı uca "
                   "dayanır, motor adım kaçırır.")
    if width > fx or height > fy:
        out.append(f"Firmware {fx:g} × {fy:g} mm ile derlendi. Bu alanın dışındaki hedeflerde "
                   "kart ERR 4 verir: config.h'de X_MAX_MM / Y_MAX_MM (ve ARC_*_HALF "
                   "satırlarını) değiştirip firmware'i yeniden derleyin.")
    if max(width, height) > FIRMWARE_HOME_MAX_MM:
        out.append(f"Eksen {FIRMWARE_HOME_MAX_MM:g} mm'den uzun: G28 anahtarı bulamadan durur. "
                   "config.h'de HOME_MAX_MM'yi de büyütün.")
    return out


class MachineDialog(QDialog):
    def __init__(self, cfg: MachineConfig, busy: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle("Makine ayarları")
        self.setMinimumWidth(440)
        lay = QVBoxLayout(self)

        form = QFormLayout()
        self.preset = QComboBox()
        self.preset.setObjectName("area_preset")
        for name, _w, _h in AREA_PRESETS:
            self.preset.addItem(name)
        self.preset.addItem(CUSTOM)
        self.preset.setToolTip("Makinenin gidebildiği alan. (0, 0) sıfırlama (G28) köşesidir.")
        form.addRow("Hazır alan", self.preset)
        self.width_mm = self._spin(cfg.area.width_mm, *AREA_RANGE, 1.0, 0, " mm")
        self.height_mm = self._spin(cfg.area.height_mm, *AREA_RANGE, 1.0, 0, " mm")
        self.margin_mm = self._spin(cfg.area.margin_mm, *MARGIN_RANGE, 1.0, 0, " mm")
        self.margin_mm.setObjectName("area_margin")
        self.margin_mm.setToolTip("Kalem kağıda değerken kenardan bu kadar içeride kalır: elle "
                                  "çizim, jog, SVG ve dosyalar dahil. Kalem kalkıkken kenara "
                                  "gidilebilir (köşede konum tanımlamak için).")
        self.pen_mm = self._spin(cfg.pen.width_mm, *PEN_WIDTH_RANGE, 0.05, 2, " mm")
        self.width_mm.setToolTip("Kalemin X'te gidebildiği uzunluk (sıfır noktası limit anahtarında)")
        self.height_mm.setToolTip("Kalemin Y'de gidebildiği uzunluk")
        self.pen_mm.setToolTip("Kalem ucunun çizgi kalınlığı: ince keçeli kalem ~0,4 mm")
        form.addRow("X uzunluğu", self.width_mm)
        form.addRow("Y uzunluğu", self.height_mm)
        form.addRow("Kenar payı", self.margin_mm)
        form.addRow("Kalem kalınlığı", self.pen_mm)
        lay.addLayout(form)

        info = QLabel("Uygulama hiçbir komutu bu alanın dışına göndermez; elle hareketler de "
                      "kenarda durur. (0, 0) sıfırlama (G28) köşesidir; kağıdı alanı kaplayacak "
                      "şekilde koyun. Firmware'in sınırından küçük bir alan için firmware'e "
                      "dokunmak gerekmez.")
        info.setWordWrap(True)
        set_role(info, "muted")
        lay.addWidget(info)
        self.warn = QLabel()
        self.warn.setWordWrap(True)
        self.warn.setStyleSheet("color:#c2410c")
        lay.addWidget(self.warn)

        self.buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        self.buttons.button(QDialogButtonBox.Save).setText("Kaydet")
        self.buttons.button(QDialogButtonBox.Cancel).setText("İptal")
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        lay.addWidget(self.buttons)

        if busy:
            self.buttons.button(QDialogButtonBox.Save).setEnabled(False)
            self.warn.setText("Gönderim sürerken ayarlar değiştirilemez.")
        else:
            for s in (self.width_mm, self.height_mm, self.margin_mm):
                s.valueChanged.connect(self._check)
            self.preset.activated.connect(self._use_preset)
            self._check()
        self._show_preset()

    @staticmethod
    def _spin(value: float, lo: float, hi: float, step: float, decimals: int,
              suffix: str) -> QDoubleSpinBox:
        s = QDoubleSpinBox()
        s.setRange(lo, hi)
        s.setDecimals(decimals)
        s.setSingleStep(step)
        s.setSuffix(suffix)
        s.setValue(value)
        return s

    def _use_preset(self, index: int) -> None:
        if 0 <= index < len(AREA_PRESETS):
            _name, w, h = AREA_PRESETS[index]
            self.width_mm.setValue(w)
            self.height_mm.setValue(h)

    def _show_preset(self) -> None:
        i = preset_index(self.width_mm.value(), self.height_mm.value())
        self.preset.setCurrentIndex(i if i >= 0 else len(AREA_PRESETS))

    def _check(self, *_args) -> None:
        self._show_preset()
        w, h, m = self.width_mm.value(), self.height_mm.value(), self.margin_mm.value()
        notes = firmware_notes(w, h)
        too_big = 2 * m >= min(w, h)
        if too_big:
            notes.insert(0, f"Kenar payı çok büyük: iki kenardan {2 * m:g} mm, alanın kısa "
                            f"kenarı {min(w, h):g} mm. Çizilecek yer kalmıyor.")
        self.warn.setText("\n\n".join(notes))
        self.buttons.button(QDialogButtonBox.Save).setEnabled(not too_big)

    def values(self) -> tuple[float, float, float, float]:
        """(X, Y, kalem kalınlığı, kenar payı) mm."""
        return (self.width_mm.value(), self.height_mm.value(), self.pen_mm.value(),
                self.margin_mm.value())

    def apply(self) -> bool:
        """Değerleri cfg'ye yaz. Değişiklik oldu mu?"""
        w, h, pen, margin = self.values()
        a, p = self.cfg.area, self.cfg.pen
        changed = (w, h, pen, margin) != (a.width_mm, a.height_mm, p.width_mm, a.margin_mm)
        a.width_mm, a.height_mm, p.width_mm, a.margin_mm = w, h, pen, margin
        return changed
