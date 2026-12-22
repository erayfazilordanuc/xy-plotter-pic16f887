"""Aşama 4: Çizim sayfası (ekransız, gerçek fare ve klavye olaylarıyla)."""
import math
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from fullarea import full_area_config  # noqa: E402
from xyplotter.config import MachineConfig, load_config  # noqa: E402
from xyplotter.gcode.drawing import Circle, Polyline, Text  # noqa: E402
from xyplotter.mock_device import MockDevice  # noqa: E402
from xyplotter.transport import MOCK_PORT_NAME, MockTransport  # noqa: E402
from xyplotter.ui import theme  # noqa: E402
from xyplotter.ui.draw_panel import CIRCLE, LINE, RECT, SELECT, TEXT, DrawPanel  # noqa: E402

CFG = full_area_config()


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def panel(qapp):
    p = DrawPanel(CFG)
    p.resize(900, 700)
    p.show()
    qapp.processEvents()
    yield p
    p.close()


def px(canvas, p):
    return canvas.view().map(QPointF(*p)).toPoint()


def drag(canvas, *pts, mod=Qt.NoModifier, button=Qt.LeftButton):
    QTest.mousePress(canvas, button, mod, px(canvas, pts[0]))
    # Shift bilgisi taşınsın diye olayı kendimiz gönderiyoruz (QTest.mouseMove taşımıyor)
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QMouseEvent
    for p in pts[1:]:
        at = QPointF(px(canvas, p))
        QApplication.sendEvent(canvas, QMouseEvent(QEvent.MouseMove, at, canvas.mapToGlobal(at),
                                                   Qt.NoButton, button, mod))
    QTest.mouseRelease(canvas, button, mod, px(canvas, pts[-1]))


def test_view_maps_the_paper_with_origin_at_bottom_left(panel):
    c = panel.canvas
    a, b = c.view().map(QPointF(0, 0)), c.view().map(QPointF(420, 360))
    assert a.x() < b.x() and a.y() > b.y()
    assert 0 <= a.x() and b.x() <= c.width() and 0 <= b.y() and a.y() <= c.height()
    assert c.to_mm(QPointF(b)) == pytest.approx((420, 360))


def test_freehand_is_thinned_and_stays_on_the_paper(panel):
    c = panel.canvas
    drag(c, *[(i, 180 + 60 * math.sin(i / 25)) for i in range(100, 460)])
    (shape,) = c.shapes
    b = shape.bounds
    assert b[0] >= 0 and b[2] <= 420
    g = panel.generated()
    assert g.points_after < g.points_before / 5


def test_line_rectangle_circle_tools(panel):
    c = panel.canvas
    tol = 1.5 / c.scale()
    panel.set_tool(LINE)
    drag(c, (50, 50), (100, 90))
    drag(c, (50, 50), (150, 60), mod=Qt.ShiftModifier)
    assert c.shapes[0].points[1] == pytest.approx((100, 90), abs=tol)
    assert c.shapes[1].points[1][1] == pytest.approx(c.shapes[1].points[0][1])      # yatay
    panel.set_tool(RECT)
    drag(c, (200, 200), (260, 230), mod=Qt.ShiftModifier)
    b = c.shapes[2].bounds
    assert b[2] - b[0] == pytest.approx(b[3] - b[1])                                # kare
    panel.set_tool(CIRCLE)
    drag(c, (100, 30), (300, 30))
    circle = c.shapes[3]
    assert isinstance(circle, Circle) and circle.r == pytest.approx(30, abs=tol)    # alana sığdı
    drag(c, (100, 100), (100, 100))                                                 # tıklama: şekil yok
    assert len(c.shapes) == 4


def test_snap_rounds_to_the_grid(panel):
    panel.btn_snap.click()
    panel.set_tool(LINE)
    drag(panel.canvas, (51.2, 48.9), (101.4, 91.8))
    assert panel.canvas.shapes[0].points == ((50, 50), (100, 90))


def test_text_tool_places_text_and_warns_about_missing_letters(panel):
    panel.set_tool(TEXT)
    QTest.mouseClick(panel.canvas, Qt.LeftButton, Qt.NoModifier, px(panel.canvas, (50, 50)))
    assert panel.canvas.shapes == ()                           # yazı boş: şekil yok
    QTest.keyClicks(panel.text_edit, "Vida L")                 # V ve L araç kısayolu; yazıya gitmeli
    assert panel.text_edit.text() == "Vida L" and panel.canvas.tool == TEXT
    panel.text_edit.setText("Ağaç€")
    assert "€" in panel.lbl_missing.text() and panel.lbl_missing.isVisible()
    QTest.mouseClick(panel.canvas, Qt.LeftButton, Qt.NoModifier, px(panel.canvas, (415, 50)))
    (t,) = panel.canvas.shapes
    assert isinstance(t, Text) and t.bounds[2] <= 420 + 1e-6   # sığsın diye sola kaydı


def test_select_move_scale_delete_and_undo(panel):
    c = panel.canvas
    panel.set_tool(RECT)
    drag(c, (50, 50), (100, 80))
    first = c.shapes
    panel.set_tool(SELECT)
    drag(c, (75, 50), (95, 60), (115, 70))                     # kenarından tut, taşı
    assert c.selected == 0
    moved = c.shapes[0].bounds
    tol = 2.5 / c.scale()
    assert moved[:2] == pytest.approx((90, 70), abs=tol)
    h = c._handle().center().toPoint()
    start = c.to_mm(QPointF(h))
    drag(c, start, (start[0] + 50, start[1] + 30))
    scaled = c.shapes[0].bounds
    assert scaled[:2] == pytest.approx(moved[:2]) and scaled[2] - scaled[0] > 90
    QTest.keyClick(c, Qt.Key_Delete)
    assert c.shapes == ()
    for _ in range(3):
        QTest.keyClick(c, Qt.Key_Z, Qt.ControlModifier)
    assert c.shapes == first
    QTest.keyClick(c, Qt.Key_Y, Qt.ControlModifier)
    assert c.shapes[0].bounds == pytest.approx(moved)


def test_escape_cancels_the_shape_being_drawn(panel):
    c = panel.canvas
    panel.set_tool(RECT)
    QTest.mousePress(c, Qt.LeftButton, Qt.NoModifier, px(c, (50, 50)))
    QTest.mouseMove(c, px(c, (90, 90)))
    QTest.keyClick(c, Qt.Key_Escape)
    QTest.mouseRelease(c, Qt.LeftButton, Qt.NoModifier, px(c, (90, 90)))
    assert c.shapes == () and c._drag is None


def test_zoom_keeps_the_point_under_the_cursor(panel):
    c = panel.canvas
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QWheelEvent
    at = QPointF(px(c, (100, 300)))
    before = c.to_mm(at)
    c.wheelEvent(QWheelEvent(at, c.mapToGlobal(at), QPoint(), QPoint(0, 480), Qt.NoButton,
                             Qt.NoModifier, Qt.NoScrollPhase, False))
    assert c.zoom > 1.9 and c.to_mm(at) == pytest.approx(before)
    panel.grab()


def test_save_writes_gcode(panel, tmp_path):
    assert not panel.save(str(tmp_path / "bos.gcode"))
    panel.canvas.add(Circle(100, 100, 20))
    f = tmp_path / "cizim.gcode"
    assert panel.save(str(f))
    assert "G2 " in f.read_text(encoding="utf-8")


def test_drawing_goes_to_the_machine_page_and_is_sent(qapp, monkeypatch):
    from xyplotter.ui.main_window import DRAW_PAGE, MACHINE_PAGE, MainWindow
    monkeypatch.setattr(theme, "load_live_view", lambda: True)
    w = MainWindow(CFG)
    w.show()
    dev = MockDevice()
    w.ctrl.connect_to(MOCK_PORT_NAME, transport=MockTransport(dev, threaded=False))
    w.page_btns[DRAW_PAGE].click()
    assert w.draw_panel.isVisible() and not w.live_panel.isVisible()
    assert not w.draw_panel.btn_ready.isEnabled()              # boş kağıt
    w.draw_panel.canvas.add(Polyline(((20, 20), (80, 20), (80, 60))))
    w.draw_panel.btn_ready.click()
    assert w.pages.currentIndex() == MACHINE_PAGE and w.page_btns[MACHINE_PAGE].isChecked()
    assert w.job_panel.lbl_name.text() == "Çizim" and w.job_panel.btn_send.isEnabled()
    assert not w.job_panel.btn_reload.isEnabled()
    assert w.live_panel.canvas.draw_plan.chunks == [[(20, 20), (80, 20), (80, 60)]]
    w.ctrl.set_position(0, 0)
    w.job_panel.btn_send.click()
    assert w.job_panel.lbl_result.text().startswith("✓ Bitti")
    assert w.live_panel.live_ink.chunks == [[(20, 20), (80, 20), (80, 60)]]
    assert w.draw_panel.canvas.shapes                          # çizim duruyor, düzenlenebilir
    w.close()


def test_drawing_cannot_replace_a_running_job(qapp, monkeypatch):
    from xyplotter.ui.main_window import DRAW_PAGE, MainWindow
    monkeypatch.setattr(theme, "load_live_view", lambda: True)
    w = MainWindow(CFG)
    w.show()
    w.ctrl.connect_to(MOCK_PORT_NAME, transport=MockTransport(MockDevice(), threaded=False))
    w.ctrl.set_position(0, 0)
    w.draw_panel.canvas.add(Circle(100, 100, 20))
    w.draw_panel.make_ready()
    w.ctrl.transport.device.mute_results = True                # gönderim ortada kalsın
    w.job_panel.send()
    w.show_page(DRAW_PAGE)
    assert w.ctrl.streamer.job_active and not w.draw_panel.btn_ready.isEnabled()
    assert not w.job_panel.load_text("G0 X1 Y1\n", "başka")
    w.ctrl.disconnect()
    assert w.draw_panel.btn_ready.isEnabled()
    w.close()


def test_old_config_files_without_draw_section_still_load(tmp_path):
    f = tmp_path / "machine.toml"
    f.write_text("[area]\nwidth_mm = 300\n", encoding="utf-8")
    cfg, warnings = load_config(f)
    assert cfg.draw.tolerance_mm == 0.2 and warnings == []
