"""Aşama 3: hareket modeli (gcode/motion.py), canlı takip (live.py) ve 3B
görünüm. Arayüz kısmı ekransız çalışır."""
import math
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QLibraryInfo, QPointF, QTranslator  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from fullarea import full_area_config  # noqa: E402
from xyplotter.config import MachineConfig  # noqa: E402
from xyplotter.controller import PlotterController  # noqa: E402
from xyplotter.gcode import MachineState, load_program, move_time  # noqa: E402
from xyplotter.gcode.motion import parse_motion, program_motions  # noqa: E402
from xyplotter.live import LiveTracker  # noqa: E402
from xyplotter.mock_device import MockDevice  # noqa: E402
from xyplotter.transport import MOCK_PORT_NAME, MockTransport  # noqa: E402
from xyplotter.ui import theme  # noqa: E402
from xyplotter.ui.live_view import LivePanel  # noqa: E402
from xyplotter.ui.scene3d import Camera  # noqa: E402

CFG = full_area_config()
HOME = MachineState(position_known=True, homed=True)


def near(a, b, tol=1e-6):
    return all(abs(p - q) <= tol for p, q in zip(a, b))


# ---------------------------------------------------------------- hareket modeli
def test_line_follows_the_trapezoid_profile():
    m = parse_motion("G1 X100 Y0 F1500", HOME, CFG)
    assert m.duration == pytest.approx(move_time(100, 0, 1500, CFG))
    assert near(m.at(0), (0, 0, 0)) and near(m.at(m.duration + 1), (100, 0, 0))
    assert m.at(m.duration / 2)[0] == pytest.approx(50)            # profil simetrik
    # Ortada hız F kadar (25 mm/s), başta daha yavaş
    mid = m.duration / 2
    assert (m.at(mid + .1)[0] - m.at(mid)[0]) / .1 == pytest.approx(25, rel=.01)
    assert m.at(.01)[0] / .01 < 10
    xs = [m.at(m.duration * k / 50)[0] for k in range(51)]
    assert xs == sorted(xs)


def test_arc_stays_on_the_circle_and_full_circle_returns():
    s = MachineState(x=180, y=70, pen_down=True, position_known=True)
    m = parse_motion("G2 X180 Y70 I-30 J0", s, CFG)
    for k in range(21):
        x, y, _ = m.at(m.duration * k / 20)
        assert math.hypot(x - 150, y - 70) == pytest.approx(30, abs=0.02)
    assert m.at(m.duration * .25)[1] < 70                           # G2 = saat yönü: önce aşağı
    assert near(m.points[-1], (180, 70))
    assert len(m.drawn(m.duration / 2)) < len(m.points) / 2 + 3


def test_pen_moves_during_the_servo_wait():
    m = parse_motion("M3", HOME, CFG)
    assert m.at(0)[2] == 0 and m.at(m.duration)[2] == 1
    assert 0 < m.at(m.duration / 2)[2] < 1
    assert not m.draws


def test_g28_lifts_pen_then_homes_x_before_y():
    s = MachineState(x=100, y=50, pen_down=True, position_known=True)
    m = parse_motion("G28", s, CFG)
    assert near(m.at(CFG.pen.servo_wait_s), (100, 50, 0))
    during_x = m.at(5)
    assert 0 < during_x[0] < 100 and during_x[1] == 50
    during_y = m.at(m.duration - 5)
    assert during_y[0] == 0 and 0 < during_y[1] < 50
    assert near(m.at(m.duration), (0, 0, 0)) and not m.draws


def test_g28_from_unknown_position_does_not_invent_a_path():
    m = parse_motion("G28", MachineState(), CFG)
    assert len(m.points) == 1


# ---------------------------------------------------------------- süre tahmini
def test_estimate_leaves_out_homing_of_unknown_length():
    text = "G28\nG0 X40 Y40\nM3\nG1 X100 Y40\nM5\n"
    unknown = load_program(text, CFG)
    known = load_program(text, CFG, HOME)
    assert unknown.uncertain == [0] and known.uncertain == []
    assert unknown.total_time < 10 and unknown.describe_total().endswith("+ G28")
    assert unknown.times[0] > 60                                     # zaman aşımı payı korunur
    assert "G28" not in known.describe_total()
    assert unknown.time_before(1) == 0


# ---------------------------------------------------------------- canlı takip
class Clock:
    t = 100.0

    def __call__(self):
        return self.t


def test_tracker_interpolates_then_snaps_to_the_confirmed_position():
    clock = Clock()
    tr = LiveTracker(CFG, clock)
    s = MachineState(x=10, y=0, pen_down=True, position_known=True)
    tr.begin("G1 X110 Y0 F1500", s)
    clock.t += tr.motion.duration / 2
    assert tr.sample()[0] == pytest.approx(60)
    assert near(tr.partial()[-1], (60, 0), 1e-3)
    clock.t += 60                                                   # cevap gecikti: hedefte bekle
    assert tr.sample()[0] == 110 and tr.moving
    done = MachineState(x=110, y=0, pen_down=True, position_known=True)
    assert tr.end(True, done) == [(10, 0), (110, 0)]
    assert tr.sample() == (110, 0, 1.0) and not tr.moving


def test_tracker_slows_down_on_a_slow_link():
    clock = Clock()
    tr = LiveTracker(CFG, clock)
    for _ in range(8):                                              # Proteus: 3 kat yavaş
        tr.begin("G1 X100 Y0", HOME)
        clock.t += tr.motion.duration * 3
        tr.end(True, HOME)
    assert tr.slowdown == pytest.approx(3, rel=.05)


def test_tracker_ignores_moves_the_firmware_will_refuse():
    tr = LiveTracker(CFG, Clock())
    s = MachineState(x=10, y=10, pen_down=True, position_known=True)
    tr.begin("G1 X450 Y10", s)
    assert not tr.moving and tr.sample()[:2] == (10, 10)
    assert tr.end(False, s) == []


# ---------------------------------------------------------------- kamera
@pytest.mark.parametrize("top", [False, True])
def test_plane_transform_matches_point_projection(top):
    cam = Camera(CFG)
    cam.resize(800, 500)
    cam.reset(top)
    flat = cam.plane()
    for x, y in ((0, 0), (420, 0), (420, 360), (123, 77)):
        a, b = cam.project((x, y, 0)), flat.map(QPointF(x, y))
        assert near(a[:2], (b.x(), b.y()), 1e-3)
        assert 0 <= a[0] <= 800 and 0 <= a[1] <= 500                # alan pencereye sığıyor
    assert cam.project((420, 0, 0))[0] > cam.project((0, 0, 0))[0]  # X sağa
    assert cam.project((0, 360, 0))[1] < cam.project((0, 0, 0))[1]  # Y yukarı/ileri


@pytest.mark.parametrize("size", [(540, 240), (560, 420)])
def test_machine_stays_in_view_from_every_angle(size):
    cam = Camera(CFG)
    cam.resize(*size)
    for az in range(-180, 180, 30):
        cam.reset()
        cam.orbit(az, 0)
        for x, y, z in ((0, 0, 120), (420, 0, 120), (-50, 430, 46), (490, 430, 46)):
            px, py, _ = cam.project((x, y, z))
            assert 0 <= px <= size[0] and 0 <= py <= size[1], (az, x, y)


# ---------------------------------------------------------------- kart
@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def rig(qapp):
    ctrl = PlotterController(CFG)
    panel = LivePanel(ctrl, CFG)
    panel.resize(700, 420)
    panel.show()
    ctrl.connect_to(MOCK_PORT_NAME, transport=MockTransport(MockDevice(), threaded=False))
    yield ctrl, panel
    ctrl.disconnect()
    panel.close()


DRAWING = "G28\nG0 X10 Y10\nM3\nG1 X60 Y10\nG1 X60 Y60\nM5\nG0 X0 Y0\n"
TRACE = [(10, 10), (60, 10), (60, 60)]


def test_live_ink_shows_only_what_was_drawn(rig):
    ctrl, panel = rig
    assert panel.lbl_mode.text() == "konum bilinmiyor" and not panel.canvas.known
    assert ctrl.start_job(load_program(DRAWING, CFG, ctrl.planned))
    assert panel.live_ink.chunks == [TRACE]
    assert panel.lbl_mode.text() == "CANLI" and panel.canvas.known
    assert panel.canvas.tool == (0, 0, 0)
    panel.grab()                                                    # çizim hata vermeden bitsin
    panel._tick()
    assert not panel._timer.isActive()                              # boştayken kare çizilmez


def test_preview_plays_without_touching_the_machine(rig):
    ctrl, panel = rig
    sent = []
    ctrl.line_sent.connect(lambda item: sent.append(item.line))
    panel.set_program(load_program(DRAWING, CFG, ctrl.planned))
    panel.toggle_play()
    assert panel.preview and panel.playing and panel._timer.isActive()
    panel.seek(panel.total)
    assert panel.canvas.ink.chunks == [TRACE]
    panel.seek(panel._ends[2] + 0.5)                                # ilk çizginin içine geri sar
    assert not panel.canvas.ink and panel.canvas.partial[0] == (10, 10)
    assert 10 < panel.canvas.tool[0] < 60
    panel.grab()
    assert sent == [] and panel.live_ink.chunks == []
    ctrl.send_line("M114")                                          # gerçek komut: canlıya dön
    assert not panel.preview and panel.canvas.ink is panel.live_ink


def test_preview_of_a_rejected_line_keeps_the_pen_still(rig):
    ctrl, panel = rig
    p = load_program("G28\nM3\nG1 X50 Y10\nG1 X450 Y10\n", CFG, ctrl.planned)
    motions = program_motions(p, CFG)
    assert [m.outside for m in motions[:4]] == [False, False, False, True]
    panel.set_program(p)
    assert panel.canvas.bad_plan and panel.canvas.draw_plan
    panel.seek(panel._ends[2] + 1)
    assert panel.canvas.tool[:2] == (50, 10)
    panel.seek(panel.total)
    assert panel.canvas.ink.chunks == [[(0, 0), (50, 10)]]


def test_hidden_panel_does_no_work_but_keeps_the_ink(rig):
    ctrl, panel = rig
    panel.hide()
    program = load_program(DRAWING, CFG, ctrl.planned)
    panel.set_program(program)
    assert panel.motions == []                                      # hesap açılınca
    ctrl.start_job(program)
    assert not panel._timer.isActive()
    panel.show()
    assert panel.live_ink.chunks == [TRACE] and len(panel.motions) == len(program.lines)


def test_lost_reply_does_not_leave_the_animation_running(rig):
    ctrl, panel = rig
    ctrl.transport.device.mute_results = True
    ctrl.send_line("G0 X50 Y50")
    assert panel.tracker.moving and panel._timer.isActive()
    ctrl.disconnect()
    panel._tick()
    assert not panel.tracker.moving and not panel._timer.isActive()
    assert panel.lbl_mode.text() == "bağlı değil"


def test_main_window_toggle_remembers_choice(qapp, monkeypatch):
    from xyplotter.ui.main_window import MainWindow
    saved = []
    monkeypatch.setattr(theme, "load_live_view", lambda: True)      # kullanıcının ayarına dokunma
    monkeypatch.setattr(theme, "save_live_view", saved.append)
    w = MainWindow(CFG)
    w.show()
    assert w.live_panel.isVisible() and w.live_btn.isChecked()
    w.live_panel.btn_close.click()
    assert not w.live_panel.isVisible() and not w.live_btn.isChecked()
    w.live_btn.click()
    assert w.live_panel.isVisible() and saved == [False, True]
    w.close()


def test_view_sits_beside_the_terminal_only_when_there_is_room(qapp, monkeypatch):
    from PySide6.QtCore import Qt
    from xyplotter.ui.main_window import MainWindow
    monkeypatch.setattr(theme, "load_live_view", lambda: True)
    w = MainWindow(CFG)
    for size, want in (((1012, 778), Qt.Vertical), ((1600, 900), Qt.Horizontal),
                       ((1012, 778), Qt.Vertical)):
        w.resize(*size)
        w.show()
        for _ in range(4):
            qapp.processEvents()
        assert w.lower.orientation() == want, size
        assert w.live_panel.canvas.height() >= 100 and w.terminal.view.height() > 40
    w.close()


def test_standard_buttons_are_turkish(qapp):
    from xyplotter.app import install_turkish
    assert install_turkish(qapp)
    box = QMessageBox(QMessageBox.Question, "", "", QMessageBox.Yes | QMessageBox.No)
    texts = {b.text().replace("&", "") for b in box.buttons()}
    for tr in qapp.findChildren(QTranslator):
        qapp.removeTranslator(tr)
    assert texts == {"Evet", "Hayır"}, QLibraryInfo.path(QLibraryInfo.TranslationsPath)
