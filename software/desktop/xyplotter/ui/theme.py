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
QToolTip {{ background: {TEXT}; color: white; border: none; padding: 5px 8px; }}

QToolBar {{
    background: {CARD}; border: none; border-bottom: 1px solid {BORDER};
    padding: 8px 12px; spacing: 8px;
}}
QToolBar QLabel {{ color: {MUTED}; }}
QMenuBar {{ background: {CARD}; padding: 2px 6px; }}
QMenuBar::item {{ padding: 4px 8px; border-radius: 5px; }}
QMenuBar::item:selected {{ background: {ACCENT_SOFT}; }}
QMenu {{ background: {CARD}; border: 1px solid {BORDER}; padding: 4px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 5px; }}
QMenu::item:selected {{ background: {ACCENT_SOFT}; color: {TEXT}; }}

QScrollArea#sidebar, QScrollArea#sidebar > QWidget > QWidget {{ background: {BG}; border: none; }}
QSplitter::handle {{ background: transparent; width: 4px; }}

/* Kart: beyaz, ince kenarlık, yuvarlak köşe (ekrandaki bölümler) */
QFrame#card {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 12px; }}
QLabel[role="section"] {{ color: {MUTED}; font-size: 8pt; font-weight: 700; letter-spacing: 1px; }}
QLabel[role="muted"] {{ color: {MUTED}; }}
QLabel[role="axis"] {{ color: {MUTED}; font-weight: 700; }}
QLabel[role="dro"] {{
    font-family: "Cascadia Mono", Consolas, monospace; font-size: 20pt; font-weight: 600;
    color: {TEXT};
}}
QLabel[role="chip"] {{
    background: #f1f3f6; color: #374151; border-radius: 9px; padding: 2px 9px;
}}
QLabel[role="chip-warn"] {{
    background: #fff4e5; color: #b45309; border-radius: 9px; padding: 2px 9px; font-weight: 600;
}}

/* Durum rozeti (araç çubuğunun sağı) */
QLabel[role="pill"] {{ border-radius: 11px; padding: 4px 12px; font-weight: 600; }}
QLabel[role="pill"][state="off"]  {{ background: #eef0f3; color: {MUTED}; }}
QLabel[role="pill"][state="ok"]   {{ background: #dcfce7; color: #166534; }}
QLabel[role="pill"][state="busy"] {{ background: {ACCENT_SOFT}; color: {ACCENT_HOVER}; }}
QLabel[role="pill"][state="warn"] {{ background: #fef3c7; color: #92400e; }}
QLabel[role="pill"][state="err"]  {{ background: #fee2e2; color: #991b1b; }}

/* Butonlar */
QPushButton, QToolButton {{
    background: {CARD}; border: 1px solid {BORDER}; border-radius: 8px;
    padding: 6px 12px;
}}
QPushButton:hover, QToolButton:hover {{ background: {ACCENT_SOFT}; border-color: {ACCENT}; }}
QPushButton:pressed, QToolButton:pressed {{ background: #d6e2ff; }}
QPushButton:disabled, QToolButton:disabled {{ color: #a3a8b3; background: #f7f7f9; border-color: #e6e8ec; }}
QToolButton::menu-indicator {{ image: none; width: 0; }}

QPushButton[role="primary"] {{
    background: {ACCENT}; color: white; border: 1px solid {ACCENT}; font-weight: 600;
}}
QPushButton[role="primary"]:hover {{ background: {ACCENT_HOVER}; border-color: {ACCENT_HOVER}; }}
QPushButton[role="primary"]:disabled {{ background: #9db7f5; border-color: #9db7f5; color: #f1f5ff; }}
QPushButton[role="action"] {{ text-align: left; padding: 7px 10px; }}
QPushButton[role="jog"], QToolButton[role="jog"] {{
    min-height: 40px; font-weight: 600; padding: 4px 6px;
}}
QToolButton[role="icon"] {{ border: none; background: transparent; padding: 5px; border-radius: 6px; }}
QToolButton[role="icon"]:hover {{ background: {ACCENT_SOFT}; }}
/* Segmentli seçici (jog adımı): seçili olan mavi çerçeveli */
QPushButton[role="seg"] {{ padding: 5px 0; border-radius: 7px; }}
QPushButton[role="seg"]:checked {{
    background: {ACCENT_SOFT}; border: 1px solid {ACCENT}; color: {ACCENT_HOVER}; font-weight: 700;
}}

/* Giriş kutuları */
QLineEdit, QComboBox, QSpinBox {{
    background: {CARD}; border: 1px solid {BORDER}; border-radius: 8px;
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
    selection-color: {TEXT}; outline: none; padding: 4px;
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

QPlainTextEdit#log {{ background: {CARD}; border: none; }}
QTextBrowser {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 10px; padding: 6px; }}

/* İnce kaydırma çubukları: ok düğmesi yok, üzerine gelince koyulaşır */
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #cfd3da; border-radius: 3px; min-height: 32px; }}
QScrollBar::handle:horizontal {{ background: #cfd3da; border-radius: 3px; min-width: 32px; }}
QScrollBar::handle:hover {{ background: #a9afba; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; border: none; background: none; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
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
