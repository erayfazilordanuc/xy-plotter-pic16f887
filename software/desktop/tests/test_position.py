"""Konumu tanımla penceresi ve konum bilinmezken Gönder (ekransız)."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton, QToolButton  # noqa: E402

from fullarea import full_area_config  # noqa: E402
from xyplotter.config import MachineConfig  # noqa: E402
from xyplotter.mock_device import MockDevice  # noqa: E402
from xyplotter.transport import MOCK_PORT_NAME, MockTransport  # noqa: E402
from xyplotter.ui import theme  # noqa: E402
from xyplotter.ui.main_window import MainWindow  # noqa: E402

CFG = full_area_config()
_timers = []                                       # answer() zamanlayıcıları: test bitince durur
NO_HOME = "G0 X10 Y10\nM3\nG1 X50 Y10\nM5\n"


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(qapp, monkeypatch):
    monkeypatch.setattr(theme, "load_live_view", lambda: True)
    w = MainWindow(CFG)
    w.show()
    w.ctrl.connect_to(MOCK_PORT_NAME, transport=MockTransport(MockDevice(), threaded=False))
    yield w
    for t in _timers:                              # basılmamış "düğmeye bas" sonraki testin
        t.stop()                                   # penceresine basmasın
    _timers.clear()
    w.ctrl.disconnect()
    w.close()


def answer(name):
    """Açılacak pencerede düğmeye bas; pencere açılmazsa test 'seen' ile anlar."""
    seen = []

    def press():
        dialog = QApplication.activeModalWidget()
        if dialog is not None:
            seen.append(dialog.windowTitle())
            dialog.findChild(QPushButton, name).click()
    t = QTimer()
    t.setSingleShot(True)
    t.timeout.connect(press)
    t.start(50)
    _timers.append(t)
    return seen


def spin(qapp):
    for _ in range(5):
        qapp.processEvents()


def sent(w):
    return [x for x, _err in w.ctrl.transport.device.executed if x != "M114"]


@pytest.mark.parametrize("kind,name", [(QToolButton, "jog_origin"), (QPushButton, "quick_position")])
@pytest.mark.parametrize("choice,line", [("pos_origin", "G92 X0 Y0"), ("pos_center", "G92 X210 Y180"),
                                         ("pos_home", "G28"), ("pos_cancel", None)])
def test_both_buttons_open_the_dialog(win, kind, name, choice, line):
    seen = answer(choice)
    win.panel.findChild(kind, name).click()
    assert seen == ["Konumu tanımla"]
    assert sent(win) == ([line] if line else [])
    assert win.ctrl.confirmed.position_known == (line is not None)


@pytest.mark.parametrize("choice,line", [("pos_center", "G92 X210 Y180"), ("pos_home", "G28")])
def test_send_asks_for_the_position_then_starts(qapp, win, choice, line):
    win.job_panel.load_text(NO_HOME, "t")
    seen = answer(choice)
    win.job_panel.btn_send.click()
    spin(qapp)
    assert seen == ["Konum bilinmiyor"]
    assert sent(win) == [line, "G0 X10 Y10", "M3", "G1 X50 Y10", "M5"]
    assert win.job_panel.lbl_result.text().startswith("✓ Bitti")


def test_cancel_sends_nothing_and_known_position_is_not_asked(qapp, win):
    win.job_panel.load_text(NO_HOME, "t")
    answer("pos_cancel")
    win.job_panel.btn_send.click()
    spin(qapp)
    assert sent(win) == []
    win.ctrl.set_position(0, 0)                    # sonradan tanımlamak gönderimi başlatmaz
    spin(qapp)
    assert sent(win) == ["G92 X0 Y0"]
    seen = answer("pos_cancel")
    win.job_panel.btn_send.click()
    spin(qapp)
    assert seen == [] and len(sent(win)) == 5


def test_failed_homing_does_not_start_the_job(qapp, win):
    win.job_panel.load_text(NO_HOME, "t")
    dev = win.ctrl.transport.device
    dev.phys = [1e9, 1e9]                          # anahtar menzil dışında: ERR 5
    answer("pos_home")
    win.job_panel.btn_send.click()
    spin(qapp)
    assert dev.executed[-1] == ("G28", 5) and win.job_panel._after_position is None
    win.ctrl.set_position(0, 0)
    spin(qapp)
    assert sent(win) == ["G28", "G92 X0 Y0"]


def test_disconnect_while_homing_forgets_the_pending_send(qapp, win):
    win.job_panel.load_text(NO_HOME, "t")
    win.ctrl.transport.device.mute_results = True
    answer("pos_home")
    win.job_panel.btn_send.click()
    assert win.job_panel._after_position is False
    win.ctrl.disconnect()
    assert win.job_panel._after_position is None
