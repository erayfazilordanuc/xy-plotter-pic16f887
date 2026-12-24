"""
tools/screenshot.py - README için ekran görüntüsü üretir.

Pencereyi ekransız açar, sanal cihaza bağlar, birkaç komut gönderir ve
pencerenin görüntüsünü docs/screenshots/ altına kaydeder. Ekranda pencere
açılmaz. Aşama 2 görüntüleri examples/ altındaki örnek dosyalarla çekilir.

Çalıştırma:  .venv\\Scripts\\python tools\\screenshot.py
"""
from __future__ import annotations

import math
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# Ekransız (offscreen) Qt sistem fontlarını kendisi bulamaz; bulamayınca
# her harf kutucuk çizilir. Windows font klasörünü gösteriyoruz.
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))

from PySide6.QtCore import QObject, Signal  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

from xyplotter.config import MachineConfig  # noqa: E402
from xyplotter.gcode.drawing import Circle, Polyline, Text, rectangle  # noqa: E402
from xyplotter.mock_device import MockDevice  # noqa: E402
from xyplotter.transport import MOCK_PORT_NAME, MockTransport  # noqa: E402
from xyplotter.ui.about import AboutDialog  # noqa: E402
from xyplotter.ui.main_window import MainWindow  # noqa: E402
from xyplotter.ui import theme  # noqa: E402
from xyplotter.ui.svg_dialog import SvgDialog  # noqa: E402
from xyplotter.ui.theme import DARK, LIGHT, apply_theme  # noqa: E402

theme.load_live_view = lambda: True        # kullanıcının kayıtlı tercihi görüntüyü değiştirmesin


def main() -> None:
    out_dir = ROOT / "docs" / "screenshots"
    out_dir.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    cfg = MachineConfig()
    for mode, suffix in ((LIGHT, ""), (DARK, "-dark")):
        apply_theme(app, mode)             # app.py ile aynı görünüm
        shoot(app, cfg, out_dir, suffix)
        shoot_job(app, cfg, out_dir, suffix)
        shoot_live(app, cfg, out_dir, suffix)
        shoot_draw(app, cfg, out_dir, suffix)
        shoot_svg(app, cfg, out_dir, suffix)
    shoot_hero(app, cfg, out_dir)              # döngü koyu temada bitti
    apply_theme(app, LIGHT)
    shoot_phone(app, out_dir)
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


class StallingDevice(MockDevice):
    """Belli sayıda komuttan sonra cevap vermeyi bırakan sanal cihaz.

    Senkron sanal cihaz bütün dosyayı bir anda bitirir; gönderimin ortasını
    göstermek için cihazı N. komuttan sonra susturuyoruz.
    """

    def __init__(self, stall_after: int) -> None:
        super().__init__()
        self.stall_after = stall_after

    def _execute(self) -> int:
        if len(self.executed) >= self.stall_after:
            self.mute_results = True
        return super()._execute()


def _window(cfg: MachineConfig, device: MockDevice) -> MainWindow:
    w = MainWindow(cfg)
    w.resize(1280, 820)
    w.show()
    w.port_combo.setCurrentIndex(w.port_combo.findData(MOCK_PORT_NAME))
    w.ctrl.connect_to(MOCK_PORT_NAME, transport=MockTransport(device, threaded=False))
    return w


def shoot_job(app: QApplication, cfg: MachineConfig, out_dir: Path, suffix: str) -> None:
    examples = ROOT / "examples"

    # 1) Başka programın dosyası: dönüştürmeler ve uyarılar listede.
    w = _window(cfg, MockDevice())
    w.panel.findChild(QPushButton, "quick_G28").click()
    w.job_panel.load_file(examples / "06_baska_program.gcode")
    app.processEvents()
    w.grab().save(str(out_dir / f"stage2-load{suffix}.png"))
    w.close()

    # 2) Uzun dosya gönderilirken: ilerleme, sıradaki satır, kalan süre.
    w = _window(cfg, StallingDevice(stall_after=420))
    w.job_panel.load_file(examples / "03_spiral_uzun.gcode")
    w.job_panel.send()
    w.job_panel._run_since -= 58            # görüntüde "geçen" süre gerçekçi dursun
    w.job_panel._update_progress_text()
    app.processEvents()
    w.grab().save(str(out_dir / f"stage2-send{suffix}.png"))
    w.close()

    # 3) Hatalı dosya "yine de" gönderildi: ERR'de durdu, kalem kalktı.
    w = _window(cfg, MockDevice())
    w.panel.findChild(QPushButton, "quick_G28").click()
    w.job_panel.load_file(examples / "05_err_testi.gcode")
    w.job_panel.send(force=True)
    app.processEvents()
    w.grab().save(str(out_dir / f"stage2-err{suffix}.png"))
    w.close()


def shoot_live(app: QApplication, cfg: MachineConfig, out_dir: Path, suffix: str) -> None:
    """Aşama 3: geniş pencerede dosyanın önizlemesi (makineye gönderilmeden)."""
    w = _window(cfg, MockDevice())
    w.resize(1500, 860)
    app.processEvents()
    w.job_panel.load_file(ROOT / "examples" / "02_yildiz.gcode")
    app.processEvents()
    w.live_panel.seek(52)
    w.live_panel._show_slider()
    app.processEvents()
    w.grab().save(str(out_dir / f"stage3-preview{suffix}.png"))
    w.close()


def shoot_draw(app: QApplication, cfg: MachineConfig, out_dir: Path, suffix: str) -> None:
    """Aşama 4: Çizim sayfası, her araçtan bir örnekle."""
    w = _window(cfg, MockDevice())
    w.resize(1100, 812)
    w.show_page(1)
    app.processEvents()
    c = w.draw_panel.canvas
    c.add(Text("Merhaba Çağrı!", 20, 160, 14))          # alan 200 x 200, pay 10
    c.add(Polyline(tuple((20 + i * 0.8, 40 + 15 * math.sin(i / 14)) for i in range(200))))
    c.add(Polyline(((20, 80), (115, 118)), "line"))
    c.add(Circle(150, 110, 30))
    c.add(rectangle((20, 126), (95, 148)))
    w.draw_panel.set_tool("select")
    c.select(4)
    w.draw_panel._update_info()
    app.processEvents()
    w.grab().save(str(out_dir / f"stage4-draw{suffix}.png"))
    w.close()


def shoot_svg(app: QApplication, cfg: MachineConfig, out_dir: Path, suffix: str) -> None:
    """Aşama 5: SVG açma penceresi."""
    d = SvgDialog(ROOT / "examples" / "07_cicek.svg", cfg)
    d.show()
    while d._running or d._later.isActive():       # çeviri ayrı thread'de
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()
    d.grab().save(str(out_dir / f"stage5-svg{suffix}.png"))
    d.close()


def shoot_hero(app: QApplication, cfg: MachineConfig, out_dir: Path) -> None:
    """README'nin başındaki görüntü: telefondan gelen Jüpiter çizimi %40'ta, 3B canlı görünüm."""
    gcode = ROOT / "examples" / "11_jupiter.gcode"
    commands = [ln for ln in gcode.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith(";")]
    w = _window(cfg, StallingDevice(stall_after=1 + int(len(commands) * 0.4)))     # +1: önceki G28
    w.resize(1100, 900)
    app.processEvents()
    w.panel.findChild(QPushButton, "quick_G28").click()
    w.job_panel.load_file(gcode)
    w.job_panel.send()
    # Senkron sanal cihaz buraya bir anda geldi; gerçekte geçecek süreyi yaz.
    spent = w.job_panel.program.time_before(w.job_panel._done)
    w.job_panel._line_s = spent
    w.job_panel._run_since -= spent + 1.6
    w.job_panel._update_progress_text()
    w.live_panel.tracker._t0 -= 1.6        # çizilmekte olan satırın ortası
    cam = w.live_panel.canvas.cam          # çizim seçilsin: biraz yukarıdan ve yakından
    cam.orbit(0, 14)
    cam.zoom_by(1.9)
    w.live_panel._tick()
    app.processEvents()
    w.grab().save(str(out_dir / "app-live.png"))
    w.close()


class _ShownServer(QObject):
    """Telefon penceresi için sahte sunucu: gerçek ağ adresi görüntüye girmesin."""
    drawing_received = Signal(str, object)
    running_changed = Signal(bool)
    error = Signal(str)
    running = True
    url = "http://192.168.1.20:8765/?k=ornek"


def shoot_phone(app: QApplication, out_dir: Path) -> None:
    """Telefondan gönder penceresi: QR kod ve son gelen çizim."""
    from xyplotter.ui.remote_dialog import RemoteDialog
    server = _ShownServer()
    d = RemoteDialog(server)
    server.drawing_received.emit("jupiter", [[(0, 0), (1, 1)]] * 216)
    d.resize(360, d.sizeHint().height())
    d.show()
    app.processEvents()
    d.grab().save(str(out_dir / "phone-dialog.png"))
    d.close()


if __name__ == "__main__":
    main()
