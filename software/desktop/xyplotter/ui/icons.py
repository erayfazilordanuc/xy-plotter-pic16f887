"""
ui/icons.py - Lucide ikonlarını (SVG) istenen renkte QIcon'a çevirir.

İkonlar xyplotter/ui/icons/ klasöründe; lisansı ISC (bazıları Feather'dan,
MIT), ayrıntı icons/LICENSE-lucide.txt. Kaynak: lucide-static 1.90.0.
SVG'ler "currentColor" ile çizildiği için renk, dosya okunurken metin olarak
değiştirilir; böylece aynı dosyadan normal, pasif ve beyaz (mavi buton
üstü) sürüm üretilir. Yeni ikon eklemek: lucide.dev'den SVG'yi bu klasöre
kopyala, adını icon("ad") ile kullan.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

ICON_DIR = Path(__file__).resolve().parent / "icons"
DISABLED_COLOR = "#b4b9c3"


def _pixmap(name: str, color: str, size: int) -> QPixmap:
    svg = (ICON_DIR / f"{name}.svg").read_text(encoding="utf-8").replace("currentColor", color)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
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
def icon(name: str, color: str = "#374151", size: int = 20) -> QIcon:
    """Lucide ikonunu verilen renkte döndür; pasif durum için gri sürüm de içerir."""
    ic = QIcon()
    ic.addPixmap(_pixmap(name, color, size), QIcon.Normal)
    ic.addPixmap(_pixmap(name, DISABLED_COLOR, size), QIcon.Disabled)
    return ic
