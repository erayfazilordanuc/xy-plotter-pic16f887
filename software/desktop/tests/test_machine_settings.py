"""Makine ayarları penceresi: alan ve kalem kalınlığı, firmware uyarıları, canlı uygulama."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QDialogButtonBox  # noqa: E402

from xyplotter.config import MachineConfig, load_config  # noqa: E402
from xyplotter.gcode.drawing import Polyline, fits  # noqa: E402
from xyplotter.ui.machine_dialog import MachineDialog, firmware_notes  # noqa: E402
from xyplotter.ui.main_window import MainWindow  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_firmware_notes():
    assert firmware_notes(200, 200) == [] and firmware_notes(150, 180) == []
    notes = firmware_notes(420, 360)                            # firmware'e sığar, mekaniğe değil
    assert len(notes) == 1 and "Mekanik" in notes[0]
    assert "ERR 4" in firmware_notes(500, 360)[1]
    notes = firmware_notes(500, 400)
    assert len(notes) == 3 and "HOME_MAX_MM" in notes[2]


def test_pen_width_validation():
    cfg = MachineConfig()
    assert cfg.validate() == []
    cfg.pen.width_mm = 0
    assert any("Kalem" in p for p in cfg.validate())


def test_dialog_busy_disables_save(qapp):
    d = MachineDialog(MachineConfig(), busy=True)
    assert not d.buttons.button(QDialogButtonBox.Save).isEnabled()
    assert "sürerken" in d.warn.text()


def test_apply_updates_app_and_file(qapp, tmp_path):
    path = tmp_path / "machine.toml"
    cfg, _ = load_config(path)
    w = MainWindow(cfg, path)
    w.draw_panel.canvas.add(Polyline(((10.0, 10.0), (350.0, 300.0))))

    d = MachineDialog(cfg)
    d.width_mm.setValue(300)
    d.height_mm.setValue(250)
    d.pen_mm.setValue(0.7)
    assert "Mekanik" in d.warn.text()                           # uyarır ama kaydettirir
    assert d.apply()
    w.apply_machine()

    assert "300 × 250" in w.panel.area_label.text()
    assert w.remote.area == (300.0, 250.0) and w.remote.machine["pen"] == 0.7
    assert not fits(w.draw_panel.canvas.shapes[0], cfg)        # artık alan dışında
    assert w.draw_panel.canvas.center == (150.0, 125.0)

    from xyplotter.config import save_config
    save_config(cfg, path)
    again, warnings = load_config(path)
    assert warnings == []
    assert (again.area.width_mm, again.area.height_mm, again.pen.width_mm) == (300, 250, 0.7)
    w.close()


def test_no_change_reports_false(qapp):
    d = MachineDialog(MachineConfig())
    assert not d.apply()


def test_area_presets(qapp):
    from xyplotter.ui.machine_dialog import AREA_PRESETS, preset_index
    assert all(firmware_notes(w, h) == [] for _n, w, h in AREA_PRESETS)   # mekaniğe de sığar
    assert preset_index(200, 200) == 0 and preset_index(210, 297) == -1
    assert (MachineConfig().area.width_mm, MachineConfig().area.height_mm) == (200.0, 200.0)
    d = MachineDialog(MachineConfig())
    assert d.preset.currentIndex() == 0                    # varsayılan makinenin alanı
    assert d.preset.currentText().startswith("Makinenin alanı")
    d.width_mm.setValue(150)                               # elle değişince "Özel"
    assert d.preset.currentText() == "Özel"
    d._use_preset(0)
    assert d.values()[:2] == (200.0, 200.0) and d.preset.currentIndex() == 0
