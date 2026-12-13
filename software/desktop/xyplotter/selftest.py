"""
selftest.py - paketlenmiş uygulamanın kendini denemesi: XYPlotter.exe --selftest rapor.txt

PyInstaller bir veri dosyasını (ikon, gwrite profili, çeviri) ya da gizli bir
modülü almayı unutursa hata ancak o özellik kullanılınca çıkar. Bu deneme
hepsini bir kez, pencere göstermeden çalıştırır ve sonucu dosyaya yazar
(pencereli exe'nin konsolu yok). Çıkış kodu: 0 = hepsi geçti.
"""
from __future__ import annotations

import os
import time
import traceback
from pathlib import Path


def run(report: Path) -> int:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtWidgets import QApplication, QMessageBox

    from .config import MachineConfig
    from .mock_device import MockDevice
    from .transport import MOCK_PORT_NAME, MockTransport, list_serial_ports

    cfg = MachineConfig()
    app = QApplication([])
    lines: list[str] = []
    failed = 0

    def check(name: str, test) -> None:
        nonlocal failed
        t0 = time.perf_counter()
        try:
            detail = test()
            lines.append(f"GEÇTİ  {name}: {detail}  ({time.perf_counter() - t0:.2f} s)")
        except Exception:                        # noqa: BLE001
            failed += 1
            lines.append(f"KALDI  {name}\n{traceback.format_exc()}")

    def turkish():
        from .app import install_turkish
        assert install_turkish(app)
        box = QMessageBox(QMessageBox.Question, "", "", QMessageBox.Yes)
        assert box.button(QMessageBox.Yes).text().replace("&", "") == "Evet"
        return "Qt çevirisi"

    def icons():
        from .ui.icons import ICON_DIR, icon
        names = sorted(p.stem for p in ICON_DIR.glob("*.svg"))
        assert len(names) > 30 and not any(icon(n).isNull() for n in names)
        return f"{len(names)} ikon"

    def job():
        from .ui import theme
        from .ui.job_panel import EXAMPLES_DIR
        from .ui.main_window import MainWindow
        theme.load_live_view = lambda: True      # kullanıcının tercihinden bağımsız
        theme.apply_theme(app, theme.DARK)
        w = MainWindow(cfg)
        w.resize(1200, 800)
        w.show()
        w.ctrl.connect_to(MOCK_PORT_NAME, transport=MockTransport(MockDevice(), threaded=False))
        w.job_panel.load_file(EXAMPLES_DIR / "01_kare_daire.gcode")
        assert w.job_panel.send() and w.job_panel.lbl_result.text().startswith("✓")
        app.processEvents()
        assert not w.grab().isNull() and w.live_panel.live_ink
        w.close()
        return "örnek dosya sanal cihaza gönderildi, 3B görünüm çizildi"

    def svg():
        from .gcode import load_program
        from .gcode.svg_import import SvgOptions, convert, read_svg
        from .ui.job_panel import EXAMPLES_DIR
        made = convert(read_svg(EXAMPLES_DIR / "07_cicek.svg"), SvgOptions(), cfg)
        program = load_program(made.text, cfg)
        assert program.ok and len(made.polylines) > 5
        return f"{len(made.polylines)} yol, {len(program.lines)} satır"

    check("Türkçe düğmeler", turkish)
    check("ikonlar", icons)
    check("seri port listesi", lambda: f"{len(list_serial_ports())} port")
    check("arayüz ve gönderim", job)
    check("SVG (vpype)", svg)
    lines.append("SONUÇ: " + ("hepsi geçti" if not failed else f"{failed} deneme kaldı"))
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 1 if failed else 0
