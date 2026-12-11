"""Qt köprüsü (controller) ve ana pencerenin testleri. Ekransız (offscreen) çalışır.

Sahte cihaz threaded=False kullanılır: cevaplar aynı thread'de hemen gelir,
Qt sinyalleri doğrudan çağrılır; olay döngüsü beklemek gerekmez.
"""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

from xyplotter.config import MachineConfig  # noqa: E402
from xyplotter.controller import LOG_ERR, LOG_WARN, PlotterController  # noqa: E402
from xyplotter.mock_device import MockDevice  # noqa: E402
from xyplotter.transport import MOCK_PORT_NAME, MockTransport  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def ctrl(qapp):
    c = PlotterController(MachineConfig())
    c.logs = []
    c.log.connect(lambda kind, text: c.logs.append((kind, text)))
    t = MockTransport(MockDevice(), threaded=False)
    assert c.connect_to(MOCK_PORT_NAME, transport=t)
    c.mock = t
    yield c
    c.disconnect()


def kinds(c, kind):
    return [text for k, text in c.logs if k == kind]


def test_connect_syncs_position(ctrl):
    # Bağlanınca açılış mesajı işlendi ve M114 ile konum okundu.
    assert ctrl.firmware_version == "B12"
    assert any("X:0.00 Y:0.00" in t for _, t in ctrl.logs)
    assert not ctrl._syncing


def test_jog_moves_and_tracks_position(ctrl):
    ctrl.set_position(100, 100)
    assert ctrl.jog(10, -5)
    assert (ctrl.confirmed.x, ctrl.confirmed.y) == (110, 95)
    assert ctrl.mock.device.position_mm == (110, 95)


def test_jog_refuses_negative_when_position_unknown(ctrl):
    assert not ctrl.jog(-10, 0)
    assert any("Konum bilinmiyor" in t for t in kinds(ctrl, LOG_WARN))


def test_jog_clamps_to_area(ctrl):
    ctrl.send_line("G28")
    assert ctrl.confirmed.homed
    assert ctrl.jog(1000, 0)
    assert ctrl.confirmed.x == 420
    assert not ctrl.jog(10, 0)             # kenarda: gidecek yer yok


def test_err_reported_with_text(ctrl):
    ctrl.send_line("G1 X500")
    assert any("ERR 4" in t and "alanı" in t for t in kinds(ctrl, LOG_ERR))
    assert ctrl.planned == ctrl.confirmed


def test_unsupported_command_warns(ctrl):
    ctrl.send_line("G21")
    assert any("G21" in t for t in kinds(ctrl, LOG_WARN))


def test_button_press_tracked(ctrl):
    ctrl.mock.press_button("pen")           # karttaki BTN2: kalemi indirir
    assert ctrl.confirmed.pen_down


def test_timeout_is_reported(ctrl, monkeypatch):
    ctrl.mock.device.mute_results = True
    ctrl.send_line("M3")
    item = ctrl.streamer.inflight
    assert item is not None
    monkeypatch.setattr(ctrl.streamer, "_clock", lambda: item.deadline + 1)
    ctrl.streamer.poll()
    assert any("Zaman aşımı" in t for _, t in ctrl.logs)


def test_timeout_scales_with_move_length(ctrl):
    short = ctrl._timeout_for("G1 X1 Y0 F1500")
    long_ = ctrl._timeout_for("G1 X300 Y400 F600")
    home = ctrl._timeout_for("G28")
    assert short < long_ < home
    assert home > 100                       # G28 en kötü durum ~100 s x 1,5


def test_main_window_smoke(qapp):
    from xyplotter.ui.main_window import MainWindow
    w = MainWindow(MachineConfig())
    w.ctrl.connect_to(MOCK_PORT_NAME, transport=MockTransport(MockDevice(), threaded=False))
    assert w.connect_btn.text() == "Bağlantıyı kes"
    w.panel.findChild(QPushButton, "quick_G28").click()
    w.panel.findChild(QPushButton, "jog_xp").click()        # X+ 10 mm
    text = w.terminal.plain_text()
    assert "→ G28" in text and "ok" in text
    assert w.ctrl.confirmed.x == 10
    w.close()
    assert not w.ctrl.connected


def test_theme_applies_and_arrow_images_exist(qapp):
    from pathlib import Path
    from xyplotter.ui.theme import apply_theme, build_qss
    qss = build_qss()
    assert "{" in qss and "{ACCENT}" not in qss        # tüm yer tutucular dolduruldu
    for line in qss.splitlines():
        if 'url("' in line:
            assert Path(line.split('url("')[1].split('")')[0]).is_file()
    apply_theme(qapp)
    from xyplotter.ui.theme import ACCENT
    assert ACCENT in qapp.styleSheet()
