"""Aşama 2: dosya gönderimi (controller + Dosya kartı). Ekransız çalışır.

Sanal cihaz threaded=False: her satırın cevabı hemen gelir, iş start_job
içinde baştan sona çalışır. Duraklatma testlerinde cevaplar mute_results ile
bekletilir.
"""
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from fullarea import full_area_config  # noqa: E402
from xyplotter.config import MachineConfig  # noqa: E402
from xyplotter.controller import LOG_ERROR, LOG_WARN, PlotterController  # noqa: E402
from xyplotter.gcode import load_program  # noqa: E402
from xyplotter.mock_device import MockDevice  # noqa: E402
from xyplotter.transport import MOCK_PORT_NAME, MockTransport  # noqa: E402

CFG = full_area_config()      # gönderim mekaniği; A4 + kenar payı ayrı sınanır
EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def ctrl(qapp):
    c = PlotterController(CFG)
    c.logs, c.results = [], []
    c.log.connect(lambda kind, text: c.logs.append((kind, text)))
    c.job_finished.connect(c.results.append)
    t = MockTransport(MockDevice(), threaded=False)
    assert c.connect_to(MOCK_PORT_NAME, transport=t)
    c.mock = t
    yield c
    c.disconnect()


def prog(c, text):
    return load_program(text, CFG, c.planned, "test.gcode")


def texts(c, kind):
    return [t for k, t in c.logs if k == kind]


def test_job_runs_to_the_end_and_tracks_position(ctrl):
    p = prog(ctrl, "G28\nG0 X10 Y10\nM3\nG1 X40 Y10\nM5\n")
    assert ctrl.start_job(p)
    assert ctrl.results[-1].status == "done"
    assert (ctrl.confirmed.x, ctrl.confirmed.y) == (40, 10)
    assert ctrl.planned == ctrl.confirmed                  # jog sonra doğru yerden başlasın
    assert ctrl.mock.device.position_mm == (40, 10)


def test_remaining_time_keeps_falling_during_a_long_line(ctrl, monkeypatch):
    from xyplotter.ui.job_panel import JobPanel
    panel = JobPanel(ctrl, CFG)
    p = load_program("G28\nG0 X300 Y0\nG1 X0 Y0 F1500\nG1 X300 Y0\n", CFG)
    now = [40.0]                                      # G28 40 s sürdü
    monkeypatch.setattr(panel, "_active_elapsed", lambda: now[0])
    panel._sending = p
    panel._on_progress(1, 4)
    for i in (1, 2):                                  # tahmin tuttuğunda: geçen + kalan sabit
        now[0] += p.times[i]
        panel._on_progress(i + 1, 4)
    total = 40 + p.total_time
    for t in (0, 3, 8):
        now[0] = 40 + p.time_before(3) + t
        left, homing = panel._remaining(p, 3)
        assert not homing and now[0] + left == pytest.approx(total, abs=0.01)
    assert panel._remaining(p, 0)[1]                  # G28 bitmeden: "+ G28"


def test_job_refused_when_position_unknown_and_no_g28(ctrl):
    p = prog(ctrl, "G0 X10 Y10\n")
    assert not ctrl.start_job(p)
    assert any("Konum bilinmiyor" in t for t in texts(ctrl, LOG_WARN))
    ctrl.set_position(0, 0)
    assert ctrl.start_job(p)


def test_job_with_errors_needs_force_and_stops_on_err_with_pen_up(ctrl):
    p = prog(ctrl, "G28\nG0 X10 Y10\nM3\nG1 X450 Y10\nG1 X20 Y20\nM5\n")
    assert not ctrl.start_job(p)                           # hata var: gönderilmez
    assert ctrl.start_job(p, force=True)
    res = ctrl.results[-1]
    assert res.status == "error" and res.reply.code == 4
    assert ctrl.job_source_line(res.item.index) == 4       # dosyadaki satır numarası
    assert not ctrl.mock.device.pen_down                   # ERR'den sonra M5 gitti
    assert any("dosyanın 4. satırı" in t for t in texts(ctrl, LOG_ERROR))
    assert "G1 X20 Y20" not in [l for _, l in ctrl.mock.device.executed]


def test_manual_commands_blocked_while_running_allowed_when_paused(ctrl):
    ctrl.mock.device.mute_results = True                  # satırlar bitmesin
    p = prog(ctrl, "G28\nG0 X10 Y10\nG0 X20 Y20\n")
    assert ctrl.start_job(p)
    assert not ctrl.send_line("M114")
    assert not ctrl.jog(10, 0)
    ctrl.pause_job()
    assert ctrl.streamer.paused
    assert ctrl.send_line("M114")                          # duraklatınca serbest


def test_pause_jog_resume_restores_position_and_pen(ctrl):
    p = prog(ctrl, "G28\nG0 X10 Y10\nM3\nG1 X40 Y10\nG1 X40 Y40\nM5\n")
    dev = ctrl.mock.device
    # İşi 4. satır (G1 X40 Y10) bitince duraklat: cevap gelince pause.
    def pause_after_line(item, reply):
        if item.line == "G1 X40 Y10":
            ctrl.pause_job()
    ctrl.line_done.connect(pause_after_line)
    assert ctrl.start_job(p)
    assert ctrl.streamer.paused and ctrl.streamer.next_job_index == 4
    ctrl.line_done.disconnect(pause_after_line)
    assert ctrl.send_line("M5")                            # duraklatınca kalemi kaldır,
    assert ctrl.jog(10, 0)                                 # biraz jog yap
    assert dev.position_mm == (50, 10) and not dev.pen_down
    ctrl.resume_job()
    assert ctrl.results[-1].status == "done"
    sent = [l for l, _ in dev.executed]
    i = sent.index("G1 X50 Y10 F1500")                    # jog
    # Devam: kaldığı yere dön, kalemi indir, sonra sıradaki satır
    assert sent[i + 1:i + 4] == ["G0 X40 Y10", "M3", "G1 X40 Y40"]


def test_stop_clears_queue_and_lifts_pen(ctrl):
    dev = ctrl.mock.device
    dev.mute_results = True
    p = prog(ctrl, "G28\nM3\nG1 X10 Y10\nG1 X20 Y20\n")
    assert ctrl.start_job(p)
    ctrl.stop_job()
    dev.mute_results = False
    # Çalışan satırın (G28) cevabını elle tamamla: sanal cihaz sessizdi.
    ctrl.streamer.feed_line("ok")
    assert ctrl.results[-1].status == "stopped"
    assert [l for l, _ in dev.executed][-1] == "M5"


# ------------------------------------------------------------------ arayüz
def test_job_panel_load_send_finish(qapp):
    from PySide6.QtWidgets import QPushButton
    from xyplotter.ui.main_window import MainWindow
    w = MainWindow(CFG)
    w.ctrl.connect_to(MOCK_PORT_NAME, transport=MockTransport(MockDevice(), threaded=False))
    panel = w.job_panel
    send = panel.findChild(QPushButton, "job_send")
    assert not send.isEnabled()                            # dosya yok
    assert panel.load_file(EXAMPLES / "01_kare_daire.gcode")
    assert send.isEnabled()
    assert any(c.text() == "gönderilmeye hazır" for c in panel.chips)
    send.click()
    assert "Bitti" in panel.lbl_result.text()
    assert panel.progress.value() == panel.progress.maximum()
    assert "Gönderim bitti" in w.terminal.plain_text()
    w.close()


def test_job_panel_errors_disable_send_and_offer_force(qapp, monkeypatch):
    from PySide6.QtWidgets import QMessageBox, QPushButton
    from xyplotter.ui.main_window import MainWindow
    w = MainWindow(CFG)
    w.ctrl.connect_to(MOCK_PORT_NAME, transport=MockTransport(MockDevice(), threaded=False))
    panel = w.job_panel
    panel.load_file(EXAMPLES / "04_hatali.gcode")
    assert not panel.findChild(QPushButton, "job_send").isEnabled()
    assert panel.findChild(QPushButton, "job_force").isHidden()
    assert panel.issues.count() >= 4
    panel.load_file(EXAMPLES / "05_err_testi.gcode")
    force = panel.findChild(QPushButton, "job_force")
    assert not force.isHidden()
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    force.click()
    assert "ERR 4" in panel.lbl_result.text() and "Satır 11" in panel.lbl_result.text()
    w.close()


def test_frame_lines_pen_up_corners():
    from xyplotter.gcode import frame_lines
    assert frame_lines((10, 10, 200, 287), 1500) == [
        "M5", "G1 X10 Y10 F1500", "G1 X200 Y10", "G1 X200 Y287", "G1 X10 Y287", "G1 X10 Y10"]


def test_job_panel_trace_frame_needs_position_then_runs_pen_up(ctrl, monkeypatch):
    from xyplotter.ui import job_panel as jp
    panel = jp.JobPanel(ctrl, CFG)
    asked = []
    monkeypatch.setattr(jp.QMessageBox, "information", lambda *a, **k: asked.append(a))
    panel.load_text("G0 X20 Y30\nM3\nG1 X120 Y30 F1500\nG1 X120 Y80\nM5\n", "t.gcode")
    assert panel.btn_frame.isEnabled()
    assert not panel.trace_frame() and asked              # konum bilinmiyor: gezmez
    assert ctrl.set_position(0, 0)
    assert panel.trace_frame()
    assert ctrl.results[-1].status == "done"
    dev = ctrl.mock.device
    assert dev.position_mm == (20, 30) and not dev.pen_down  # başladığı köşede bitti, kalem kalkık
    assert "M3" not in [c for c, _ in dev.executed[-6:]]  # gezerken kalem hiç inmedi


@pytest.mark.parametrize("name", ["08_a4_kenar_testi.gcode", "09_a4_cerceve.gcode",
                                  "10_a4_test_sayfasi.gcode"])
def test_a4_examples_fit_a4_area(name):
    from xyplotter.gcode import MachineState
    cfg = MachineConfig()
    cfg.area.width_mm, cfg.area.height_mm = 297.0, 210.0
    p = load_program((EXAMPLES / name).read_text(encoding="utf-8"), cfg,
                     MachineState(position_known=True), name)
    assert p.ok and not p.warnings
    x0, y0, x1, y1 = p.bbox
    assert x0 >= 0 and y0 >= 0 and x1 <= 297 and y1 <= 210
    assert not p.homes_first                               # G28 yok: sıfır kağıdın köşesi
