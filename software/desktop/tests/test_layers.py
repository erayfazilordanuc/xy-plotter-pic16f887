"""Birkaç dosyayı üst üste koymak ve Dosya kartındaki dosyayı kapatmak (ekransız).

Dosyalar Çizim sayfasına ayrı parça olarak eklenir: her biri seçilir, taşınır,
silinir; "Gönderime hazırla" hepsini tek G-code yapar. Dosya kartındaki dosya
Kapat ile kaldırılır.
"""
import math
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QToolButton  # noqa: E402

from fullarea import full_area_config  # noqa: E402
from xyplotter.gcode import load_program  # noqa: E402
from xyplotter.gcode.drawing import Group  # noqa: E402
from xyplotter.gcode.program import ink_paths  # noqa: E402
from xyplotter.ui.draw_panel import SELECT  # noqa: E402

CFG = full_area_config()
EXAMPLES = Path(__file__).resolve().parents[1] / "examples"

SQUARE = """G21
G90
G0 X10 Y10
M3
G1 X30 Y10
G1 X30 Y30
G1 X10 Y30
G1 X10 Y10
M5
G0 X60 Y60
M3
G2 X80 Y60 I10 J0
M5
G0 X0 Y0
"""


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(qapp):
    from xyplotter.ui.main_window import MainWindow
    w = MainWindow(CFG)
    yield w
    w.close()


def test_ink_paths_follow_the_pen_and_split_arcs():
    paths = ink_paths(SQUARE, CFG)
    assert len(paths) == 2                                 # kalem bir kez kalktı
    assert paths[0] == ((10, 10), (30, 10), (30, 30), (10, 30), (10, 10))
    arc = paths[1]
    assert arc[0] == (60, 60) and arc[-1] == (80, 60) and len(arc) > 5
    assert all(abs(math.hypot(x - 70, y - 60) - 10) < 0.05 for x, y in arc)   # yay doğrulara bölündü
    moved = ink_paths(SQUARE, CFG, offset=(5, 5), scale=2)  # Yerleştir ile aynı anlam
    assert moved[0][0] == (25, 25) and moved[0][1] == (65, 25)


def test_several_files_become_separate_parts_that_can_be_deleted(win, tmp_path):
    draw = win.draw_panel
    a, b = tmp_path / "a.gcode", tmp_path / "b.gcode"
    a.write_text(SQUARE, encoding="utf-8")
    b.write_text((EXAMPLES / "02_yildiz.gcode").read_text(encoding="utf-8"), encoding="utf-8")
    assert draw.add_files([a, b]) == 2
    shapes = draw.canvas.shapes
    assert len(shapes) == 2 and all(isinstance(s, Group) for s in shapes)
    assert [s.name for s in shapes] == ["a.gcode", "b.gcode"]
    assert draw.canvas.tool == SELECT and draw.canvas.selected == 1    # son eklenen seçili
    draw.canvas.delete_selected()
    assert [s.name for s in draw.canvas.shapes] == ["a.gcode"]
    draw.canvas.undo()                                     # silme geri alınır
    assert len(draw.canvas.shapes) == 2
    # İkisi birlikte tek G-code: iki dosyanın da çizgileri içinde
    p = load_program(draw.generated().text, CFG)
    assert p.ok and p.draw_mm > 80 + 60


def test_open_file_goes_to_the_drawing_with_its_placement(win):
    panel = win.job_panel
    assert panel.load_text(SQUARE, "kare")
    panel.set_offset(20, 0)
    panel.findChild(QToolButton, "job_to_draw").click()
    assert win.pages.currentWidget() is win.draw_panel
    shape = win.draw_panel.canvas.shapes[-1]
    assert shape.name == "kare" and shape.bounds[0] == pytest.approx(30)   # 10 + 20 kaydırma


def test_close_removes_the_file_from_the_card(win):
    panel = win.job_panel
    seen = []
    panel.program_changed.connect(seen.append)
    close = panel.findChild(QToolButton, "job_close")
    assert close.isHidden()                                # dosya yokken kapatılacak şey yok
    assert panel.load_file(EXAMPLES / "01_kare_daire.gcode")
    assert not close.isHidden()
    close.click()
    assert panel.program is None and panel.path is None and seen[-1] is None
    assert close.isHidden() and not panel.chips
    assert "açın" in panel.lbl_name.text()


def test_dropping_several_files_on_the_card_stacks_them_in_the_drawing(win):
    win.job_panel.files_to_drawing.emit([EXAMPLES / "01_kare_daire.gcode",
                                         EXAMPLES / "02_yildiz.gcode"])
    assert win.pages.currentWidget() is win.draw_panel
    assert [s.name for s in win.draw_panel.canvas.shapes] == ["01_kare_daire.gcode",
                                                               "02_yildiz.gcode"]
