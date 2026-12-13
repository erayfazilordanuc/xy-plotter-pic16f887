"""
app.py - uygulamanın giriş noktası: ayarları yükler, ana pencereyi açar.

Çalıştırma:  python -m xyplotter [--config DOSYA]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PySide6.QtCore import QLibraryInfo, QTranslator
from PySide6.QtWidgets import QApplication

from .config import default_config_path, load_config
from .ui.main_window import MainWindow
from .ui.icons import app_icon
from .ui.theme import apply_theme, load_mode


def install_turkish(app: QApplication) -> bool:
    """Qt'nin kendi yazıları (Evet/Hayır, Kopyala/Yapıştır menüsü) Türkçe olsun.
    Çeviri dosyası PySide6 ile geliyor; bulunamazsa yazılar İngilizce kalır."""
    tr = QTranslator(app)
    if not tr.load("qtbase_tr", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        return False
    return app.installTranslator(tr)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="xyplotter", description="XY plotter kontrol uygulaması")
    parser.add_argument("--config", type=Path, default=None,
                        help=f"makine ayar dosyası (varsayılan: {default_config_path()})")
    parser.add_argument("--selftest", type=Path, default=None, metavar="RAPOR",
                        help="pencere açmadan kendini dene, sonucu dosyaya yaz (paketleme için)")
    args = parser.parse_args(argv)
    if args.selftest:
        from .selftest import run
        return run(args.selftest)

    config_path = args.config or default_config_path()
    try:
        cfg, warnings = load_config(config_path)
    except (OSError, ValueError) as exc:          # bozuk dosya: varsayılanlarla aç
        from .config import MachineConfig
        cfg, warnings = MachineConfig(), [f"okunamadı, varsayılanlar kullanılıyor: {exc}"]

    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("XY Plotter Kontrol")
    install_turkish(app)
    app.setWindowIcon(app_icon())                 # diyaloglar da aynı ikonu alsın
    apply_theme(app, load_mode())                 # son seçilen tema ya da Windows'unki
    window = MainWindow(cfg, config_path, warnings)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
