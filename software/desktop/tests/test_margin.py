"""Kenar payı (area.margin_mm): kalem kağıttayken kenardan uzak durur,
kalem kalkıkken alanın tamamı serbest. Varsayılan X 200 x Y 200, pay 10 mm; mekanik
A4 dikey (X 210 x Y 297, pay 20) sayılarıyla sınanır."""
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QDialogButtonBox  # noqa: E402

from fullarea import a4_config  # noqa: E402
from xyplotter.config import MachineConfig  # noqa: E402
from xyplotter.controller import PlotterController  # noqa: E402
from xyplotter.gcode import MachineState, load_program  # noqa: E402
from xyplotter.gcode.drawing import Circle, bounds_of, fit_to_area, fits, keep_inside, rectangle  # noqa: E402
from xyplotter.mock_device import MockDevice  # noqa: E402
from xyplotter.transport import MOCK_PORT_NAME, MockTransport  # noqa: E402

CFG = a4_config()
KNOWN = MachineState(position_known=True)
EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def load(text):
    return load_program(text, CFG, KNOWN, "t.gcode")


def test_defaults():
    cfg = MachineConfig()
    a = cfg.area
    assert (a.width_mm, a.height_mm, a.margin_mm) == (200.0, 200.0, 10.0)
    assert a.drawable() == (10.0, 10.0, 190.0, 190.0)
    assert cfg.validate() == [] and CFG.validate() == []
    bad = MachineConfig()
    bad.area.margin_mm = 100                                   # 2 x 100 >= 200
    assert any("Kenar payı" in p for p in bad.validate())


def test_pen_up_may_use_the_whole_paper():
    p = load("G0 X0 Y0\nG0 X210 Y297\nG0 X5 Y5\nG0 X0 Y0\n")
    assert p.ok and p.ink_bbox is None


def test_pen_down_inside_margin_is_ok_and_ink_bbox_ignores_travel():
    p = load("G0 X20 Y20\nM3\nG1 X190 Y20 F1500\nG1 X190 Y277\nM5\nG0 X0 Y0\n")
    assert p.ok
    assert p.ink_bbox == (20, 20, 190, 277) and p.bbox == (0, 0, 190, 277)


@pytest.mark.parametrize("text, line", [
    ("G0 X30 Y30\nM3\nG1 X10 Y30 F1500\nM5\n", 3),            # çizgi sol kenar payına
    ("G0 X30 Y30\nM3\nG1 X30 Y285 F1500\nM5\n", 3),           # üst kenar payına
    ("G0 X10 Y100\nM3\nM5\n", 2),                             # kalem payın içinde iniyor
    ("G0 X60 Y100\nM3\nG2 I-50 J0\nM5\n", 3),                 # daire (merkez 10,100) taşıyor
])
def test_pen_down_into_margin_is_an_error_that_cannot_be_forced(text, line):
    p = load(text)
    assert not p.ok and not p.sendable_anyway
    e = p.errors[0]
    assert e.line_no == line and "kenar payı" in e.message


def test_examples_respect_the_margin():
    cfg = MachineConfig()                                      # örnekler makinenin alanı için
    for path in sorted(EXAMPLES.glob("*.gcode")):
        p = load_program(path.read_text(encoding="utf-8"), cfg, KNOWN, path.name)
        assert not [e for e in p.errors if "kenar payı" in e.message], path.name
        if p.ink_bbox:
            x0, y0, x1, y1 = p.ink_bbox
            assert x0 >= 10 and y0 >= 10 and x1 <= 190 and y1 <= 190, path.name


def test_shapes_stay_out_of_the_margin():
    near_edge = rectangle((5, 5), (60, 40))
    assert not fits(near_edge, CFG)
    assert bounds_of([keep_inside(near_edge, CFG)]) == pytest.approx((20, 20, 75, 55))
    big = fit_to_area([Circle(0, 0, 500)], CFG)
    x0, y0, x1, y1 = bounds_of(big)
    assert x0 == pytest.approx(20) and x1 == pytest.approx(190) and y0 >= 20 and y1 <= 277


@pytest.fixture
def ctrl(qapp):
    c = PlotterController(CFG)
    t = MockTransport(MockDevice(), threaded=False)
    assert c.connect_to(MOCK_PORT_NAME, transport=t)
    yield c
    c.disconnect()


def test_jog_stops_at_margin_only_while_pen_is_down(ctrl):
    assert ctrl.set_position(30, 30)
    assert ctrl.send_line("M3")
    assert ctrl.jog(-50, -50)                                 # kalem kağıtta: 20'de durur
    assert (ctrl.planned.x, ctrl.planned.y) == (20, 20)
    assert not ctrl.jog(-5, 0)                                # payın sınırında: gitmez
    assert ctrl.send_line("M5")
    assert ctrl.jog(-50, -50)                                 # kalem kalkık: köşeye gider
    assert (ctrl.planned.x, ctrl.planned.y) == (0, 0)


def test_svg_is_placed_inside_the_margin():
    pytest.importorskip("vpype")
    from xyplotter.gcode.svg_import import SvgOptions, convert, read_svg
    d = read_svg(EXAMPLES / "07_cicek.svg")
    for opt in (SvgOptions(), SvgOptions(margin_mm=0, center=False, fit=False, scale=0.5)):
        c = convert(d, opt, CFG, "cicek")
        p = load_program(c.text, CFG, KNOWN)
        assert p.ok
        x0, y0, x1, y1 = p.ink_bbox
        assert x0 >= 20 - 0.01 and y0 >= 20 - 0.01 and x1 <= 190.01 and y1 <= 277.01


def test_dialog_edits_margin_and_refuses_too_big(qapp):
    from xyplotter.ui.machine_dialog import MachineDialog
    cfg = MachineConfig()
    d = MachineDialog(cfg)
    save = d.buttons.button(QDialogButtonBox.Save)
    d.margin_mm.setValue(50)
    assert save.isEnabled()
    d._use_preset(0)
    d.width_mm.setValue(90)                                   # 2 x 50 >= 90: yer kalmıyor
    assert not save.isEnabled() and "Kenar payı çok büyük" in d.warn.text()
    d.width_mm.setValue(210)
    d.margin_mm.setValue(15)
    assert save.isEnabled() and d.apply() and cfg.area.margin_mm == 15
