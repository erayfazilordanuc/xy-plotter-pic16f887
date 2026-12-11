"""
ui/theme.py - uygulamanın görünümü (açık tema).

Qt'nin "Fusion" stili her Windows sürümünde aynı görünür; üstüne bir stil
sayfası (QSS, CSS'e benzer) ile renk, köşe yuvarlama ve boşluk verilir.
Görünümle ilgili her şey burada: başka modül renk ya da kenarlık yazmaz.
Butonların özel görünümü "role" özelliğiyle seçilir:
    btn.setProperty("role", "primary")   # mavi, öne çıkan buton
    btn.setProperty("role", "jog")       # jog oku
"""
from __future__ import annotations

import tempfile
from pathlib import Path

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPalette, QPixmap, QPolygonF
from PySide6.QtWidgets import QApplication

ACCENT = "#2563eb"          # mavi: birincil buton, odak, seçim
ACCENT_HOVER = "#1d4ed8"
ACCENT_SOFT = "#e8efff"     # üzerine gelince açık mavi zemin
BG = "#f3f4f6"              # pencere zemini
CARD = "#ffffff"            # kutular, terminal
BORDER = "#d9dce3"
TEXT = "#1f2937"
MUTED = "#6b7280"

_QSS = """
QMainWindow, QDialog {{ background: {BG}; }}
QWidget {{ color: {TEXT}; }}
QToolTip {{ background: {TEXT}; color: white; border: none; padding: 4px 6px; }}

QToolBar {{
    background: {CARD}; border: none; border-bottom: 1px solid {BORDER};
    padding: 6px 8px; spacing: 6px;
}}
QMenuBar {{ background: {CARD}; }}
QStatusBar {{ background: {CARD}; border-top: 1px solid {BORDER}; color: {MUTED}; }}
QStatusBar QLabel {{ color: {MUTED}; }}

QDockWidget {{ titlebar-close-icon: none; }}
QDockWidget::title {{
    background: {BG}; padding: 8px 10px; font-weight: 600; text-align: left;
}}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: {BG}; border: none; }}

QGroupBox {{
    background: {CARD}; border: 1px solid {BORDER}; border-radius: 10px;
    margin-top: 18px; padding: 8px 8px 8px 8px; font-weight: 600;
}}
QGroupBox::title {{
    subcontrol-origin: margin; left: 4px; top: 2px; padding: 0 2px;
    color: {MUTED};
}}
QGroupBox QLabel {{ font-weight: normal; }}

QPushButton, QToolButton {{
    background: {CARD}; border: 1px solid {BORDER}; border-radius: 7px;
    padding: 6px 12px; font-weight: normal;
}}
QPushButton:hover, QToolButton:hover {{ background: {ACCENT_SOFT}; border-color: {ACCENT}; }}
QPushButton:pressed, QToolButton:pressed {{ background: #d6e2ff; }}
QPushButton:disabled, QToolButton:disabled {{ color: #a3a8b3; background: #f7f7f9; border-color: #e6e8ec; }}

QPushButton[role="primary"] {{
    background: {ACCENT}; color: white; border: 1px solid {ACCENT}; font-weight: 600;
}}
QPushButton[role="primary"]:hover {{ background: {ACCENT_HOVER}; }}
QPushButton[role="danger"] {{ background: #dc2626; color: white; border: 1px solid #dc2626; font-weight: 600; }}
QPushButton[role="jog"] {{ font-size: 11pt; font-weight: 600; min-height: 34px; }}

QLineEdit, QComboBox, QSpinBox {{
    background: {CARD}; border: 1px solid {BORDER}; border-radius: 7px;
    padding: 5px 8px; selection-background-color: {ACCENT};
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border-color: {ACCENT}; }}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{ color: #a3a8b3; background: #f7f7f9; }}
QComboBox::drop-down {{
    subcontrol-origin: padding; subcontrol-position: center right; border: none; width: 22px;
}}
QComboBox::down-arrow {{ image: url("{down}"); width: 10px; height: 6px; }}
QComboBox::down-arrow:disabled {{ image: url("{down_off}"); }}
QComboBox QAbstractItemView {{
    background: {CARD}; border: 1px solid {BORDER}; selection-background-color: {ACCENT_SOFT};
    selection-color: {TEXT}; outline: none;
}}
QSpinBox {{ padding-right: 22px; }}
QSpinBox::up-button, QSpinBox::down-button {{
    subcontrol-origin: border; width: 20px; border: none; background: transparent;
}}
QSpinBox::up-button {{ subcontrol-position: top right; }}
QSpinBox::down-button {{ subcontrol-position: bottom right; }}
QSpinBox::up-button:hover, QSpinBox::down-button:hover {{ background: {ACCENT_SOFT}; }}
QSpinBox::up-arrow {{ image: url("{up}"); width: 9px; height: 5px; }}
QSpinBox::down-arrow {{ image: url("{down}"); width: 9px; height: 5px; }}
QSpinBox::up-arrow:disabled {{ image: url("{up_off}"); }}
QSpinBox::down-arrow:disabled {{ image: url("{down_off}"); }}

QPlainTextEdit, QTextBrowser {{
    background: {CARD}; border: 1px solid {BORDER}; border-radius: 10px; padding: 6px;
}}
QLabel[role="muted"] {{ color: {MUTED}; }}
"""


def apply_theme(app: QApplication) -> None:
    """Fusion stilini, paleti ve stil sayfasını uygula."""
    app.setStyle("Fusion")
    pal = app.palette()
    pal.setColor(QPalette.Window, QColor(BG))
    pal.setColor(QPalette.Base, QColor(CARD))
    pal.setColor(QPalette.Button, QColor(CARD))
    pal.setColor(QPalette.Text, QColor(TEXT))
    pal.setColor(QPalette.WindowText, QColor(TEXT))
    pal.setColor(QPalette.ButtonText, QColor(TEXT))
    pal.setColor(QPalette.Highlight, QColor(ACCENT))
    pal.setColor(QPalette.HighlightedText, QColor("white"))
    pal.setColor(QPalette.Link, QColor(ACCENT))
    app.setPalette(pal)
    font = QFont("Segoe UI", 9)          # Windows'un arayüz fontu
    app.setFont(font)
    app.setStyleSheet(build_qss())


def _arrow_png(folder: Path, name: str, up: bool, color: str) -> str:
    """Açılır kutu / sayı kutusu oku. Stil sayfası verilince Qt kendi okunu
    çizmiyor; resmi bir kez çizip geçici klasöre kaydediyoruz (paketlemede
    ayrıca dosya taşımaya gerek kalmasın diye)."""
    path = folder / f"{name}.png"
    pm = QPixmap(20, 12)                      # 2x çiz: yüksek DPI'da da net
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    pts = [QPointF(2, 10), QPointF(18, 10), QPointF(10, 2)] if up else \
          [QPointF(2, 2), QPointF(18, 2), QPointF(10, 10)]
    p.drawPolygon(QPolygonF(pts))
    p.end()
    pm.save(str(path))
    return path.as_posix()


def build_qss() -> str:
    """Stil sayfasını renkler ve ok resimleriyle doldur (QApplication gerekir)."""
    folder = Path(tempfile.gettempdir()) / "xyplotter-theme"
    folder.mkdir(exist_ok=True)
    arrows = {
        "up": _arrow_png(folder, "up", True, MUTED),
        "down": _arrow_png(folder, "down", False, MUTED),
        "up_off": _arrow_png(folder, "up_off", True, "#c4c8d0"),
        "down_off": _arrow_png(folder, "down_off", False, "#c4c8d0"),
    }
    return _QSS.format(ACCENT=ACCENT, ACCENT_HOVER=ACCENT_HOVER, ACCENT_SOFT=ACCENT_SOFT,
                       BG=BG, CARD=CARD, BORDER=BORDER, TEXT=TEXT, MUTED=MUTED, **arrows)


def set_role(widget, role: str) -> None:
    """Butona görünüm rolü ver; rol sonradan değişirse stili yeniden uygula."""
    widget.setProperty("role", role)
    widget.style().unpolish(widget)
    widget.style().polish(widget)
