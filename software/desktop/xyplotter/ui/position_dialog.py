"""
ui/position_dialog.py - "Konumu tanımla" penceresi.

Firmware açıldığında taşıyıcının nerede olduğunu bilmez, (0, 0) sayar. Gerçek
yeri öğrenmenin iki yolu var: limit anahtarlarını aramak (G28) ya da elle
söylemek (G92). Pencere iki yerden açılır:
  * soldaki "Konumu tanımla" düğmeleri
  * konum bilinmezken Gönder'e basılınca; seçimden sonra gönderim başlar

Neden açılır menü değil? Menü basınca açılıyor, çift tıklamada hemen kapanıp
"hiçbir şey olmuyor" izlenimi veriyordu; seçeneklerin ne anlama geldiğini yazacak
yer de yoktu.
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from ..config import MachineConfig
from ..controller import PlotterController
from . import theme
from .icons import bind_icon
from .theme import set_role

HOME, ORIGIN, CENTER = "home", "origin", "center"


class PositionDialog(QDialog):
    def __init__(self, cfg: MachineConfig, for_send: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.choice: Optional[str] = None
        self.setWindowTitle("Konum bilinmiyor" if for_send else "Konumu tanımla")
        cx, cy = cfg.area.width_mm / 2, cfg.area.height_mm / 2
        then = " Sonra gönderim başlar." if for_send else ""

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)
        intro = QLabel(("Makine, taşıyıcının nerede olduğunu bilmiyor; böyle gönderilirse çizim "
                        "yanlış yere düşer. " if for_send else "")
                       + "Taşıyıcı şu anda nerede?")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        for choice, icon_name, title, text in (
                (HOME, "house", "Bilmiyorum, sıfırla (G28)",
                 f"Limit anahtarlarını arar. Anahtarlar takılı değilse seçmeyin.{then}"),
                (ORIGIN, "locate-fixed", "Sıfır noktasında: (0, 0)",
                 f"Kalem kağıdın sol ön köşesinde. Makine hareket etmez.{then}"),
                (CENTER, "crosshair", f"Alanın ortasında: ({cx:g}, {cy:g})",
                 f"Taşıyıcıyı elle ortaya ittiyseniz. Makine hareket etmez.{then}")):
            b = QPushButton(f"{title}\n{text}")
            b.setObjectName(f"pos_{choice}")
            bind_icon(b, icon_name, 20)
            b.setIconSize(QSize(20, 20))
            b.setCursor(Qt.PointingHandCursor)
            b.setAutoDefault(False)              # Enter yanlışlıkla G28 başlatmasın
            set_role(b, "choice")
            b.clicked.connect(lambda _=False, c=choice: self._pick(c))
            lay.addWidget(b)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("Vazgeç")
        cancel.setObjectName("pos_cancel")
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        lay.addLayout(row)
        self.setMinimumWidth(460)

    def _pick(self, choice: str) -> None:
        self.choice = choice
        self.accept()

    def showEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        super().showEvent(event)
        theme.set_title_bar_dark(self, theme.current_name() == theme.DARK)


def ask_position(cfg: MachineConfig, for_send: bool = False, parent=None) -> Optional[str]:
    """Pencereyi aç; seçilen HOME / ORIGIN / CENTER ya da vazgeçildiyse None."""
    dialog = PositionDialog(cfg, for_send, parent)
    dialog.exec()
    return dialog.choice


def apply_choice(ctrl: PlotterController, choice: str) -> bool:
    """Seçime karşılık gelen komutu gönder."""
    if choice == HOME:
        return ctrl.send_line("G28")
    if choice == CENTER:
        a = ctrl.cfg.area
        return ctrl.set_position(a.width_mm / 2, a.height_mm / 2)
    return ctrl.set_position(0, 0)


__all__ = ["CENTER", "HOME", "ORIGIN", "PositionDialog", "apply_choice", "ask_position"]
