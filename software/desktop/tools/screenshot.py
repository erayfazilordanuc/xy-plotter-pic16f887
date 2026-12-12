"""
tools/screenshot.py - README için ekran görüntüsü üretir.

Pencereyi ekransız açar, sanal cihaza bağlar, birkaç komut gönderir ve
pencerenin görüntüsünü docs/screenshots/ altına kaydeder. Ekranda pencere
açılmaz.

Çalıştırma:  .venv\\Scripts\\python tools\\screenshot.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# Ekransız (offscreen) Qt sistem fontlarını kendisi bulamaz; bulamayınca
# her harf kutucuk çizilir. Windows font klasörünü gösteriyoruz.
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))

from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

from xyplotter.config import MachineConfig  # noqa: E402
from xyplotter.mock_device import MockDevice  # noqa: E402
from xyplotter.transport import MOCK_PORT_NAME, MockTransport  # noqa: E402
from xyplotter.ui.about import AboutDialog  # noqa: E402
from xyplotter.ui.main_window import MainWindow  # noqa: E402
from xyplotter.ui.theme import DARK, LIGHT, apply_theme  # noqa: E402


def main() -> None:
    out_dir = ROOT / "docs" / "screenshots"
    out_dir.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    cfg = MachineConfig()
    for mode, suffix in ((LIGHT, ""), (DARK, "-dark")):
        apply_theme(app, mode)             # app.py ile aynı görünüm
        shoot(app, cfg, out_dir, suffix)
    print("kaydedildi:", out_dir)


def shoot(app: QApplication, cfg: MachineConfig, out_dir: Path, suffix: str) -> None:

    w = MainWindow(cfg)
    w.resize(1280, 820)                    # 1080p ekranda tipik pencere boyu
    w.show()                               # gösterilmeden yakalanırsa yerleşim eksik kalıyor
    # Port kutusunda sanal cihaz görünsün (bilgisayardaki gerçek portlar değil).
    w.port_combo.setCurrentIndex(w.port_combo.findData(MOCK_PORT_NAME))
    transport = MockTransport(MockDevice(), threaded=False)
    w.ctrl.connect_to(MOCK_PORT_NAME, transport=transport)
    w.panel.findChild(QPushButton, "quick_G28").click()
    for _ in range(3):
        w.panel.findChild(QPushButton, "jog_xp").click()
    w.panel.findChild(QPushButton, "jog_yp").click()
    w.ctrl.send_line("M3")
    w.ctrl.send_line("G1 X60 Y40 F1500")
    w.ctrl.send_line("M5")
    w.ctrl.send_line("G1 X500")           # ERR 4 örneği
    w.panel.findChild(QPushButton, "quick_M119").click()
    w.panel.findChild(QPushButton, "quick_M114").click()
    # Son satır cevap bekliyor görünsün (nokta animasyonu): sanal cihaz cevap vermesin.
    transport.device.mute_results = True
    w.ctrl.send_line("G1 X120 Y80")
    w.terminal._animate()
    w.terminal._animate()
    app.processEvents()
    w.grab().save(str(out_dir / f"stage1-main{suffix}.png"))
    menu = w.menuBar().actions()[1].menu()         # Ayarlar
    menu.popup(w.mapToGlobal(w.menuBar().geometry().bottomLeft()))
    app.processEvents()
    menu.grab().save(str(out_dir / f"menu{suffix}.png"))
    menu.close()

    about = AboutDialog(cfg)
    about.resize(640, 760)
    about.show()
    app.processEvents()
    about.grab().save(str(out_dir / f"about{suffix}.png"))
    about.close()
    w.close()


if __name__ == "__main__":
    main()
