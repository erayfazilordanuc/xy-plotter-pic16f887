"""
ui/theme.py - uygulamanın görünümü: açık ve koyu tema.

Qt'nin "Fusion" stili her Windows sürümünde aynı görünür; üstüne bir stil
sayfası (QSS, CSS'e benzer) ile renk, köşe yuvarlama ve boşluk verilir.
Görünümle ilgili her şey burada: başka modül renk ya da kenarlık yazmaz,
renk gerekiyorsa current() paletinden okur.
Butonların özel görünümü "role" özelliğiyle seçilir:
    btn.setProperty("role", "primary")   # mavi, öne çıkan buton
    btn.setProperty("role", "jog")       # jog oku

Tema değişince (apply_theme) stil sayfası yeniden kurulur, temaya bağlı
ikonlar yeniden boyanır (icons.bind_icon) ve signals.changed yayınlanır;
terminal gibi kendi HTML'ini çizen yerler bu sinyalle yeniden çizer.
Seçim QSettings'te saklanır; hiç seçilmediyse Windows'un tercihine uyulur.
"""
from __future__ import annotations

import sys
import tempfile
from dataclasses import dataclass, fields
from pathlib import Path

from PySide6.QtCore import QObject, QPointF, QSettings, Qt, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPalette, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QApplication, QMenu

LIGHT, DARK = "light", "dark"


@dataclass(frozen=True)
class Palette:
    accent: str             # birincil buton, odak, seçim
    accent_hover: str
    accent_soft: str        # üzerine gelince açık zemin
    accent_press: str
    accent_text: str        # açık zemin üstünde vurgulu yazı (seçili adım, meşgul rozeti)
    bg: str                 # pencere zemini
    card: str               # kartlar, terminal, araç çubuğu
    border: str
    text: str
    muted: str
    icon: str               # çizgi ikonların rengi
    icon_off: str           # pasif ikon
    off_text: str           # pasif buton yazısı
    off_bg: str
    off_border: str
    primary_off_bg: str
    primary_off_text: str
    chip_bg: str
    chip_text: str
    warn_bg: str
    warn_text: str
    pill_off_bg: str
    ok_bg: str
    ok_text: str
    hold_bg: str            # "Duraklatıldı" rozeti
    hold_text: str
    err_bg: str
    err_text: str
    scroll: str
    scroll_hover: str
    arrow: str
    arrow_off: str
    tip_bg: str
    tip_text: str
    # terminal yazı renkleri
    t_sent: str
    t_echo: str
    t_info: str
    t_ok: str
    t_err: str
    t_device: str
    t_system: str
    t_warn: str


PALETTES = {
    LIGHT: Palette(
        accent="#2563eb", accent_hover="#1d4ed8", accent_soft="#e8efff", accent_press="#d6e2ff",
        accent_text="#1d4ed8",
        bg="#f3f4f6", card="#ffffff", border="#d9dce3", text="#1f2937", muted="#6b7280",
        icon="#374151", icon_off="#b4b9c3",
        off_text="#a3a8b3", off_bg="#f7f7f9", off_border="#e6e8ec",
        primary_off_bg="#9db7f5", primary_off_text="#f1f5ff",
        chip_bg="#f1f3f6", chip_text="#374151", warn_bg="#fff4e5", warn_text="#b45309",
        pill_off_bg="#eef0f3", ok_bg="#dcfce7", ok_text="#166534",
        hold_bg="#fef3c7", hold_text="#92400e", err_bg="#fee2e2", err_text="#991b1b",
        scroll="#cfd3da", scroll_hover="#a9afba", arrow="#6b7280", arrow_off="#c4c8d0",
        tip_bg="#1f2937", tip_text="#ffffff",
        t_sent="#1d4ed8", t_echo="#9ca3af", t_info="#0f766e", t_ok="#15803d", t_err="#dc2626",
        t_device="#7e22ce", t_system="#6b7280", t_warn="#c2410c",
    ),
    # Koyu: saf siyah yerine lacivert-gri (göz yormaz, kartlar zeminden ayrılır).
    # Durum renkleri koyu zeminde okunsun diye açık tonlar.
    DARK: Palette(
        accent="#2563eb", accent_hover="#3b82f6", accent_soft="#1c2a47", accent_press="#233a66",
        accent_text="#93c5fd",
        bg="#0f1218", card="#171b23", border="#2a303b", text="#e5e7eb", muted="#9aa3b2",
        icon="#cbd5e1", icon_off="#4b5261",
        off_text="#5b6271", off_bg="#141820", off_border="#232833",
        primary_off_bg="#1e3466", primary_off_text="#7d8fb3",
        chip_bg="#232833", chip_text="#cbd5e1", warn_bg="#3a2a12", warn_text="#fbbf24",
        pill_off_bg="#232833", ok_bg="#123222", ok_text="#4ade80",
        hold_bg="#3a2e10", hold_text="#fcd34d", err_bg="#3d1719", err_text="#f87171",
        scroll="#363c48", scroll_hover="#4b5262", arrow="#9aa3b2", arrow_off="#4b5261",
        tip_bg="#e5e7eb", tip_text="#111318",
        t_sent="#60a5fa", t_echo="#6b7280", t_info="#2dd4bf", t_ok="#4ade80", t_err="#f87171",
        t_device="#c084fc", t_system="#9aa3b2", t_warn="#fb923c",
    ),
}

# Geriye uyum: vurgu rengi iki temada aynı.
ACCENT = PALETTES[LIGHT].accent

_current = LIGHT


class _Signals(QObject):
    changed = Signal(str)          # yeni tema adı


signals = _Signals()


def current() -> Palette:
    return PALETTES[_current]


def current_name() -> str:
    return _current


_QSS = """
QMainWindow, QDialog {{ background: {bg}; }}
QWidget {{ color: {text}; }}
QToolTip {{ background: {tip_bg}; color: {tip_text}; border: none; padding: 5px 8px; }}

/* Üst bölge: menü satırı + bağlantı çubuğu tek parça bir başlık gibi görünür */
QMenuBar {{ background: {card}; padding: 4px 8px 0 8px; spacing: 2px; }}
QMenuBar::item {{ padding: 5px 10px; border-radius: 6px; background: transparent; color: {text}; }}
QMenuBar::item:selected {{ background: {accent_soft}; color: {accent_text}; }}
QMenuBar::item:pressed {{ background: {accent_soft}; color: {accent_text}; }}
QToolBar {{
    background: {card}; border: none; border-bottom: 1px solid {border};
    padding: 6px 12px 8px 12px; spacing: 8px;
}}
QToolBar QLabel {{ color: {muted}; }}
QToolBar QToolButton#qt_toolbar_ext_button {{ border: none; background: transparent; }}

/* Açılır menü: yuvarlak köşe (style_menu pencereyi saydam yapar) */
QMenu {{
    background: {card}; border: 1px solid {border}; border-radius: 10px; padding: 6px;
}}
QMenu::item {{ padding: 7px 26px 7px 10px; border-radius: 6px; background: transparent; }}
QMenu::item:selected {{ background: {accent_soft}; color: {accent_text}; }}
QMenu::item:disabled {{ color: {off_text}; }}
QMenu::icon {{ padding-left: 8px; }}
QMenu::separator {{ height: 1px; background: {border}; margin: 5px 8px; }}

QScrollArea#sidebar, QScrollArea#sidebar > QWidget > QWidget {{ background: {bg}; border: none; }}
QSplitter::handle {{ background: transparent; width: 4px; }}

/* Kart: ince kenarlık, yuvarlak köşe (ekrandaki bölümler) */
QFrame#card {{ background: {card}; border: 1px solid {border}; border-radius: 12px; }}
QLabel[role="section"] {{ color: {muted}; font-size: 8pt; font-weight: 700; letter-spacing: 1px; }}
QLabel[role="muted"] {{ color: {muted}; }}
QLabel[role="axis"] {{ color: {muted}; font-weight: 700; }}
QLabel[role="dro"] {{
    font-family: "Cascadia Mono", Consolas, monospace; font-size: 20pt; font-weight: 600;
    color: {text};
}}
QLabel[role="chip"] {{
    background: {chip_bg}; color: {chip_text}; border-radius: 9px; padding: 2px 9px;
}}
QLabel[role="chip-warn"] {{
    background: {warn_bg}; color: {warn_text}; border-radius: 9px; padding: 2px 9px; font-weight: 600;
}}
QLabel[role="chip-err"] {{
    background: {err_bg}; color: {err_text}; border-radius: 9px; padding: 2px 9px; font-weight: 600;
}}
QLabel[role="chip-ok"] {{
    background: {ok_bg}; color: {ok_text}; border-radius: 9px; padding: 2px 9px; font-weight: 600;
}}

/* Durum rozeti (araç çubuğunun sağı) */
QLabel[role="pill"] {{ border-radius: 11px; padding: 4px 12px; font-weight: 600; }}
QLabel[role="pill"][state="off"]  {{ background: {pill_off_bg}; color: {muted}; }}
QLabel[role="pill"][state="ok"]   {{ background: {ok_bg}; color: {ok_text}; }}
QLabel[role="pill"][state="busy"] {{ background: {accent_soft}; color: {accent_text}; }}
QLabel[role="pill"][state="warn"] {{ background: {hold_bg}; color: {hold_text}; }}
QLabel[role="pill"][state="err"]  {{ background: {err_bg}; color: {err_text}; }}

/* Butonlar */
QPushButton, QToolButton {{
    background: {card}; border: 1px solid {border}; border-radius: 8px;
    padding: 6px 12px; color: {text};
}}
QPushButton:hover, QToolButton:hover {{ background: {accent_soft}; border-color: {accent}; }}
QPushButton:pressed, QToolButton:pressed {{ background: {accent_press}; }}
QPushButton:disabled, QToolButton:disabled {{ color: {off_text}; background: {off_bg}; border-color: {off_border}; }}
QToolButton::menu-indicator {{ image: none; width: 0; }}

QPushButton[role="primary"] {{
    background: {accent}; color: white; border: 1px solid {accent}; font-weight: 600;
}}
QPushButton[role="primary"]:hover {{ background: {accent_hover}; border-color: {accent_hover}; }}
QPushButton[role="primary"]:disabled {{
    background: {primary_off_bg}; border-color: {primary_off_bg}; color: {primary_off_text};
}}
QPushButton[role="action"] {{ text-align: left; padding: 7px 10px; }}
QPushButton[role="choice"] {{ text-align: left; padding: 10px 14px; }}
QPushButton[role="danger"] {{ color: {err_text}; }}
QPushButton[role="danger"]:hover {{ background: {err_bg}; border-color: {err_text}; }}
QPushButton[role="link"] {{ border: none; background: transparent; color: {accent_text}; padding: 6px 4px; }}
QPushButton[role="link"]:hover {{ text-decoration: underline; background: transparent; }}
QPushButton[role="jog"], QToolButton[role="jog"] {{
    min-height: 40px; font-weight: 600; padding: 4px 6px;
}}
QToolButton[role="icon"] {{ border: none; background: transparent; padding: 5px; border-radius: 6px; }}
QToolButton[role="icon"]:hover {{ background: {accent_soft}; }}
QToolButton[role="icon"]:disabled {{ background: transparent; }}
QToolButton[role="icon"]:checked {{ background: {accent_soft}; }}
/* Önizleme kaydırıcısı */
QSlider::groove:horizontal {{ height: 4px; background: {chip_bg}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {accent}; border-radius: 2px; }}
QSlider::handle:horizontal {{
    width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; background: {accent};
}}
QSlider::handle:horizontal:hover {{ background: {accent_hover}; }}
/* Sayfa seçici (menü satırının sağı) */
QPushButton[role="page"] {{
    border: none; background: transparent; color: {muted}; padding: 5px 12px; font-weight: 600;
}}
QPushButton[role="page"]:hover {{ color: {text}; background: {accent_soft}; }}
QPushButton[role="page"]:checked {{ color: {accent_text}; background: {accent_soft}; }}
/* Segmentli seçici (jog adımı): seçili olan mavi çerçeveli */
QPushButton[role="seg"] {{ padding: 5px 0; border-radius: 7px; }}
QPushButton[role="seg"]:checked {{
    background: {accent_soft}; border: 1px solid {accent}; color: {accent_text}; font-weight: 700;
}}

/* Giriş kutuları */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background: {card}; border: 1px solid {border}; border-radius: 8px;
    padding: 5px 8px; selection-background-color: {accent}; selection-color: white; color: {text};
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border-color: {accent}; }}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{ color: {off_text}; background: {off_bg}; }}
QComboBox::drop-down {{
    subcontrol-origin: padding; subcontrol-position: center right; border: none; width: 22px;
}}
QComboBox::down-arrow {{ image: url("{down}"); width: 10px; height: 6px; }}
QComboBox::down-arrow:disabled {{ image: url("{down_off}"); }}
QComboBox QAbstractItemView {{
    background: {card}; border: 1px solid {border}; selection-background-color: {accent_soft};
    selection-color: {text}; outline: none; padding: 4px; color: {text};
}}
QSpinBox, QDoubleSpinBox {{ padding-right: 22px; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
    subcontrol-origin: border; width: 20px; border: none; background: transparent;
}}
QSpinBox::up-button, QDoubleSpinBox::up-button {{ subcontrol-position: top right; }}
QSpinBox::down-button, QDoubleSpinBox::down-button {{ subcontrol-position: bottom right; }}
QSpinBox::up-button:hover, QSpinBox::down-button:hover, QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover {{ background: {accent_soft}; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url("{up}"); width: 9px; height: 5px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url("{down}"); width: 9px; height: 5px; }}
QSpinBox::up-arrow:disabled, QDoubleSpinBox::up-arrow:disabled {{ image: url("{up_off}"); }}
QSpinBox::down-arrow:disabled, QDoubleSpinBox::down-arrow:disabled {{ image: url("{down_off}"); }}

QCheckBox, QRadioButton {{ spacing: 7px; }}
QRadioButton::indicator {{
    width: 14px; height: 14px; border: 1px solid {muted}; border-radius: 8px; background: {card};
}}
QRadioButton::indicator:hover {{ border-color: {accent}; }}
QRadioButton::indicator:checked {{
    width: 6px; height: 6px; border: 5px solid {accent}; background: white;
}}
QCheckBox::indicator {{
    width: 14px; height: 14px; border: 1px solid {muted}; border-radius: 4px; background: {card};
}}
QCheckBox::indicator:hover {{ border-color: {accent}; }}
QCheckBox::indicator:checked {{ background: {accent}; border-color: {accent}; image: url("{check}"); }}

/* Dosya kartı: ilerleme çubuğu ve sorun listesi */
QProgressBar {{ background: {chip_bg}; border: none; border-radius: 4px; }}
QProgressBar::chunk {{ background: {accent}; border-radius: 4px; }}
QListWidget#issues {{
    background: {bg}; border: 1px solid {border}; border-radius: 8px; padding: 4px; color: {text};
}}
QListWidget#issues::item {{ padding: 2px 4px; border: none; }}
QListWidget#issues::item:selected {{ background: {accent_soft}; color: {text}; }}

QPlainTextEdit#log {{ background: {card}; border: none; color: {text}; }}
QTextBrowser {{ background: {card}; border: 1px solid {border}; border-radius: 10px; padding: 6px; }}

/* İnce kaydırma çubukları: ok düğmesi yok, üzerine gelince koyulaşır */
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {scroll}; border-radius: 3px; min-height: 32px; }}
QScrollBar::handle:horizontal {{ background: {scroll}; border-radius: 3px; min-width: 32px; }}
QScrollBar::handle:hover {{ background: {scroll_hover}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; border: none; background: none; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
"""


def apply_theme(app: QApplication, mode: str = LIGHT) -> None:
    """Fusion stilini, paleti ve stil sayfasını uygula. Çalışırken tekrar
    çağrılabilir: tema anında değişir."""
    global _current
    _current = mode if mode in PALETTES else LIGHT
    c = current()
    app.setStyle("Fusion")
    pal = QPalette()
    for role, color in ((QPalette.Window, c.bg), (QPalette.Base, c.card),
                        (QPalette.AlternateBase, c.bg), (QPalette.Button, c.card),
                        (QPalette.Text, c.text), (QPalette.WindowText, c.text),
                        (QPalette.ButtonText, c.text), (QPalette.PlaceholderText, c.muted),
                        (QPalette.ToolTipBase, c.tip_bg), (QPalette.ToolTipText, c.tip_text),
                        (QPalette.Highlight, c.accent), (QPalette.HighlightedText, "#ffffff"),
                        (QPalette.Link, c.accent_hover if _current == DARK else c.accent),
                        (QPalette.BrightText, "#ffffff")):
        pal.setColor(role, QColor(color))
    for role in (QPalette.Text, QPalette.WindowText, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, role, QColor(c.off_text))
    app.setPalette(pal)
    app.setFont(QFont("Segoe UI", 9))          # Windows'un arayüz fontu
    app.setStyleSheet(build_qss())
    from .icons import refresh_bound_icons    # döngüsel içe aktarma olmasın
    refresh_bound_icons()
    for w in app.topLevelWidgets():
        set_title_bar_dark(w, _current == DARK)
    signals.changed.emit(_current)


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


def _check_png(folder: Path) -> str:
    """Onay kutusunun beyaz tiki (zemini mavi olduğu için iki temada aynı)."""
    path = folder / "check.png"
    pm = QPixmap(28, 28)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor("#ffffff"), 4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPolyline(QPolygonF([QPointF(6, 15), QPointF(12, 21), QPointF(22, 8)]))
    p.end()
    pm.save(str(path))
    return path.as_posix()


def build_qss(mode: str | None = None) -> str:
    """Stil sayfasını renkler ve ok resimleriyle doldur (QApplication gerekir)."""
    name = mode or _current
    c = PALETTES[name]
    folder = Path(tempfile.gettempdir()) / "xyplotter-theme"
    folder.mkdir(exist_ok=True)
    arrows = {
        "up": _arrow_png(folder, f"up_{name}", True, c.arrow),
        "down": _arrow_png(folder, f"down_{name}", False, c.arrow),
        "up_off": _arrow_png(folder, f"up_off_{name}", True, c.arrow_off),
        "down_off": _arrow_png(folder, f"down_off_{name}", False, c.arrow_off),
        "check": _check_png(folder),
    }
    colors = {f.name: getattr(c, f.name) for f in fields(c)}
    return _QSS.format(**colors, **arrows)


def set_role(widget, role: str) -> None:
    """Butona görünüm rolü ver; rol sonradan değişirse stili yeniden uygula."""
    widget.setProperty("role", role)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def style_menu(menu: QMenu) -> QMenu:
    """Açılır menünün köşelerini yuvarlak göster. Qt menü penceresini dikdörtgen
    çizer; pencere saydam yapılınca QSS'teki border-radius görünür. Windows'un
    dikdörtgen gölgesi de yuvarlak köşeyle uyuşmadığı için kapatılır."""
    menu.setWindowFlags(menu.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
    menu.setAttribute(Qt.WA_TranslucentBackground)
    return menu


# ---------------------------------------------------------------- tercih
_SETTINGS = ("XYPlotter", "XYPlotterKontrol")


def system_prefers_dark() -> bool:
    try:
        return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except AttributeError:                      # Qt 6.5 öncesi
        return False


def load_mode() -> str:
    """Kayıtlı tema; hiç seçilmediyse Windows'un açık/koyu tercihi."""
    saved = QSettings(*_SETTINGS).value("ui/theme", "")
    if saved in PALETTES:
        return saved
    return DARK if system_prefers_dark() else LIGHT


def save_mode(mode: str) -> None:
    QSettings(*_SETTINGS).setValue("ui/theme", mode)


def app_settings() -> QSettings:
    """Uygulamanın küçük tercihleri (tema, son klasör): Windows'ta kayıt defteri."""
    return QSettings(*_SETTINGS)


def load_live_view() -> bool:
    """3B görünüm açık mı (hiç seçilmediyse açık)."""
    return str(app_settings().value("view/live3d", "true")).lower() != "false"


def save_live_view(on: bool) -> None:
    app_settings().setValue("view/live3d", "true" if on else "false")


def set_title_bar_dark(widget, dark: bool) -> None:
    """Windows 10 (20H1+) / 11: pencerenin başlık çubuğunu da koyu yap.
    Qt bunu yalnızca Windows'un kendisi koyu moddayken yapıyor; uygulama
    koyu, Windows açıkken beyaz başlık çubuğu sırıtıyordu. Desteklenmeyen
    sürümde sessizce hiçbir şey olmaz."""
    if sys.platform != "win32" or not widget.isWindow() or not widget.testAttribute(Qt.WA_WState_Created):
        return
    try:
        import ctypes
        value = ctypes.c_int(1 if dark else 0)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(int(widget.winId())), 20,          # DWMWA_USE_IMMERSIVE_DARK_MODE
            ctypes.byref(value), ctypes.sizeof(value))
    except (OSError, AttributeError):
        pass
