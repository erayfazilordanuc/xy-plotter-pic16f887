"""
ui/icons.py - Lucide ikonlarını (SVG) istenen renkte QIcon'a çevirir.

İkonlar xyplotter/ui/icons/ klasöründe; lisansı ISC (bazıları Feather'dan,
MIT), ayrıntı icons/LICENSE-lucide.txt. Kaynak: lucide-static 1.90.0.
SVG'ler "currentColor" ile çizildiği için renk, dosya okunurken metin olarak
değiştirilir; böylece aynı dosyadan normal, pasif ve beyaz (mavi buton
üstü) sürüm üretilir. Yeni ikon eklemek: lucide.dev'den SVG'yi bu klasöre
kopyala, adını icon("ad") ile kullan.

Tema: bind_icon(düğme, "ad") ikonu temanın rengiyle koyar ve düğmeyi
hatırlar; tema değişince refresh_bound_icons() hepsini yeni renkle yeniden
boyar. Düğme silinince kayıt kendiliğinden düşer (zayıf referans).
"""
from __future__ import annotations

import weakref
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from . import theme

ICON_DIR = Path(__file__).resolve().parent / "icons"

# İkon tonları: normal = temanın çizgi rengi, on_accent = mavi buton üstü (beyaz)
NORMAL, ON_ACCENT = "normal", "on_accent"


def _renderer(name: str, color: str) -> QSvgRenderer:
    svg = (ICON_DIR / f"{name}.svg").read_text(encoding="utf-8").replace("currentColor", color)
    return QSvgRenderer(QByteArray(svg.encode("utf-8")))


def _pixmap(name: str, color: str, size: int) -> QPixmap:
    renderer = _renderer(name, color)
    # Yüksek DPI'lı ekranda (Windows %125-150 ölçek) bulanık olmasın diye
    # ekranın piksel oranında çiz.
    app = QGuiApplication.instance()
    dpr = app.devicePixelRatio() if app else 1.0
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    renderer.render(p)
    p.end()
    pm.setDevicePixelRatio(dpr)
    return pm


@lru_cache(maxsize=None)
def _icon(name: str, color: str, off_color: str, size: int) -> QIcon:
    ic = QIcon()
    ic.addPixmap(_pixmap(name, color, size), QIcon.Normal)
    ic.addPixmap(_pixmap(name, off_color, size), QIcon.Disabled)
    return ic


def icon(name: str, color: str | None = None, size: int = 20) -> QIcon:
    """Lucide ikonu; renk verilmezse temanın ikon rengi. Pasif durum için
    gri sürüm de içerir."""
    c = theme.current()
    return _icon(name, color or c.icon, c.icon_off, size)


# ------------------------------------------------------------ temaya bağlı
_bound: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()


def _tone_color(tone: str) -> str:
    return "#ffffff" if tone == ON_ACCENT else theme.current().icon


def bind_icon(target, name: str, size: int = 20, tone: str = NORMAL) -> None:
    """target (düğme ya da QAction) üzerine ikonu koy ve tema değişince
    yenilenmek üzere kaydet. Aynı hedefe yeniden çağrılırsa kayıt güncellenir."""
    target.setIcon(icon(name, _tone_color(tone), size))
    _bound[target] = (name, size, tone)


def refresh_bound_icons() -> None:
    for target, (name, size, tone) in list(_bound.items()):
        try:
            target.setIcon(icon(name, _tone_color(tone), size))
        except RuntimeError:                 # Qt nesnesi silinmiş, Python sarmalayıcısı kalmış
            _bound.pop(target, None)


# ------------------------------------------------------------ uygulama ikonu
def app_icon() -> QIcon:
    """Pencere ve görev çubuğu ikonu: mavi yuvarlak kare içinde beyaz ekran
    ve ekranda çizen kalem (icons/app-monitor-pen.svg): bilgisayardan
    plottera çizim. Dolu zemin görev çubuğunda her boyutta ve iki temada da
    seçilir; çizgi ikon tek başına soluk kalıyordu."""
    ic = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.ACCENT))
        r = size * 0.22
        p.drawRoundedRect(QRectF(0, 0, size, size), r, r)
        m = size * 0.16                      # ikonun kenar boşluğu
        _renderer("app-monitor-pen", "#ffffff").render(p, QRectF(m, m, size - 2 * m, size - 2 * m))
        p.end()
        ic.addPixmap(pm)
    return ic
