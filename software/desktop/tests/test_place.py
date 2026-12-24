"""Çizimi kağıtta yerleştirme: load_program(offset=), Yerleştir penceresi, Dosya kartı."""
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from fullarea import a4_config  # noqa: E402
from xyplotter.config import MachineConfig  # noqa: E402
from xyplotter.controller import PlotterController  # noqa: E402
from xyplotter.gcode import MachineState, load_program  # noqa: E402
from xyplotter.mock_device import MockDevice  # noqa: E402
from xyplotter.transport import MOCK_PORT_NAME, MockTransport  # noqa: E402

CFG = a4_config()                     # A4 dikey (210 x 297), 20 mm kenar payı
HOME = MachineState(position_known=True)
EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
SQUARE = "G0 X40 Y40\nM3\nG1 X80 Y40 F1500\nG1 X80 Y80\nM5\nG0 X0 Y0\n"


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_offset_moves_xy_but_not_arc_centres_or_g92():
    text = "G92 X0 Y0\nG0 X50 Y50\nM3\nG2 X70 Y50 I10 J0 F900\nG1 Y60\nM5\n"
    p = load_program(text, CFG, HOME, offset=(30, -10))
    assert p.ok
    assert p.lines[:5] == ["G92 X0 Y0", "G0 X80 Y40", "M3", "G2 X100 Y40 I10 J0 F900", "G1 Y50"]


def test_offset_keeps_pen_up_returns_inside_the_area():
    p = load_program(SQUARE, CFG, HOME, offset=(100, 150))
    assert p.ok and not p.warnings
    assert p.ink_bbox == (140, 190, 180, 230)
    assert p.lines[-1] == "G0 X100 Y150"              # sonda (0,0)'a dönüş: kaydırılmış köşe
    p = load_program(SQUARE, CFG, HOME, offset=(-20, -20))
    assert p.ok and p.ink_bbox == (20, 20, 60, 60)    # tam kenar payının çizgisinde
    assert p.lines[-1] == "G0 X0 Y0"                  # eksiye taşmaz, alanın köşesinde kalır
    assert load_program(SQUARE, CFG, HOME, offset=(-30, -30)).errors   # kenar payına inerdi


def test_dialog_anchors_position_drag_and_reset(qapp):
    from xyplotter.ui.place_dialog import PlaceDialog
    d = PlaceDialog(SQUARE, "kare.gcode", CFG)
    assert d.box == (40, 40, 80, 80) and d.offset == (0, 0)
    d.set_anchor("tr")                                # sağ üst: kenar payına dayanır
    assert d.offset == (190 - 80, 277 - 80)
    d.set_anchor("mc")
    assert d.offset == (105 - 20 - 40, 148.5 - 20 - 40)
    d.set_position(0, 0)                              # kenar payının dışı: içeri alınır
    assert d.offset == (20 - 40, 20 - 40)
    assert (d.pos_x.value(), d.pos_y.value()) == (20, 20)
    d._dragged(30, 50)
    assert d.offset == (10, 30)
    d.btn_reset.click()
    assert d.offset == (0, 0)


def test_dialog_warns_when_the_drawing_cannot_fit(qapp):
    from xyplotter.ui.place_dialog import PlaceDialog
    d = PlaceDialog("G0 X10 Y10\nM3\nG1 X200 Y10 F900\nM5\n", "genis.gcode", CFG)
    assert not d.lbl_warn.isHidden()


@pytest.fixture
def panel(qapp):
    from xyplotter.ui.job_panel import JobPanel
    c = PlotterController(CFG)
    assert c.connect_to(MOCK_PORT_NAME, transport=MockTransport(MockDevice(), threaded=False))
    yield JobPanel(c, CFG)
    c.disconnect()


def test_job_panel_place_survives_reload_and_resets_for_a_new_file(panel, monkeypatch):
    from xyplotter.ui import place_dialog
    path = EXAMPLES / "01_kare_daire.gcode"
    assert panel.load_file(path)
    before = panel.program.ink_bbox
    assert panel.btn_place.isVisibleTo(panel)
    monkeypatch.setattr(place_dialog, "ask_offset", lambda *a, **k: (10.0, 25.0))
    panel.place_dialog()
    assert panel.offset == (10, 25)
    after = panel.program.ink_bbox
    assert after == (before[0] + 10, before[1] + 25, before[2] + 10, before[3] + 25)
    assert panel.program.ok
    assert any("kaydırıldı" in c.text() for c in panel.chips)
    panel.reload()                                    # yeniden okuma ve gönderim de kaydırır
    assert panel.program.ink_bbox == after
    assert panel.load_file(EXAMPLES / "09_cerceve.gcode")
    assert panel.offset == (0, 0)                     # başka dosya: kaydırma sıfırlandı
    panel.set_offset(5, 5)
    panel.load_text(SQUARE, "cizim.gcode")            # SVG / Çizim sayfası: yeni çizim
    assert panel.offset == (0, 0)


def test_svg_output_can_be_placed_too(panel):
    from xyplotter.gcode.svg_import import SvgOptions, convert, read_svg
    d = read_svg(EXAMPLES / "07_cicek.svg")
    assert panel.load_text(convert(d, SvgOptions(fit=False), CFG).text, "07_cicek.svg")
    x0, y0, x1, y1 = panel.program.ink_bbox
    panel.set_offset(20 - x0, 20 - y0)                # sol alt köşeye
    assert panel.program.ok
    assert panel.program.ink_bbox[:2] == pytest.approx((20, 20), abs=0.02)


def test_scale_grows_the_drawing_and_its_arcs():
    text = "G0 X20 Y20\nM3\nG1 X40 Y20 F900\nG2 X40 Y20 I-10 J0\nM5\n"
    p = load_program(text, CFG, HOME, offset=(5, 0), scale=2.0)
    assert not p.errors
    x0, y0, x1, y1 = p.ink_bbox
    assert (round(x0), round(y0), round(x1), round(y1)) == (45, 20, 85, 60)


def test_dialog_size_and_fit(qapp):
    from xyplotter.ui.place_dialog import PlaceDialog
    d = PlaceDialog(SQUARE, "kare.gcode", CFG)
    d.size_pct.setValue(50)
    assert d.scale == 0.5
    d.fit()
    x0, y0, x1, y1 = CFG.area.drawable()
    w, h = d._size()
    assert max(w / (x1 - x0), h / (y1 - y0)) == pytest.approx(1.0, abs=0.01)
    cx, cy = d._corner()
    assert x0 - 0.01 <= cx and cx + w <= x1 + 0.01 and y0 - 0.01 <= cy and cy + h <= y1 + 0.01
    d.reset()
    assert d.scale == 1.0 and d.offset == (0.0, 0.0)
