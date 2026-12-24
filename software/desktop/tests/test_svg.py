"""Aşama 5: SVG okuma, çevirme (vpype) ve SVG penceresi."""
import math
import os
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QToolButton  # noqa: E402

from fullarea import a4_config, full_area_config  # noqa: E402
from xyplotter import protocol  # noqa: E402
from xyplotter.config import MachineConfig  # noqa: E402
from xyplotter.gcode import MachineState, load_program  # noqa: E402
from xyplotter.gcode.svg_import import SvgError, SvgOptions, convert, read_svg  # noqa: E402
from xyplotter.mock_device import MockDevice  # noqa: E402

CFG = full_area_config()
HOME = MachineState(position_known=True, homed=True)
EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "07_cicek.svg"


def svg(tmp_path, body, size='width="100mm" height="100mm" viewBox="0 0 100 100"'):
    f = tmp_path / "çizim dosyası.svg"                       # Türkçe harf ve boşluk
    f.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" {size}>{body}</svg>', encoding="utf-8")
    return f


def box(polylines):
    xs = [x for line in polylines for x, _ in line]
    ys = [y for line in polylines for _, y in line]
    return min(xs), min(ys), max(xs), max(ys)


def test_real_size_and_orientation(tmp_path):
    # SVG'de üstte duran kısa çizgi kağıtta da üstte (büyük Y) olmalı
    d = read_svg(svg(tmp_path, '<path stroke="k" d="M10 10 H30 M10 60 H90"/>'))
    assert (d.width_mm, d.height_mm) == pytest.approx((80, 50), abs=.01)
    c = convert(d, SvgOptions(fit=False), CFG)
    assert box(c.polylines) == pytest.approx((170, 155, 250, 205), abs=.02)     # ortada
    short = min(c.polylines, key=lambda p: abs(p[0][0] - p[-1][0]))
    assert short[0][1] == pytest.approx(205, abs=.02)
    assert min(short[0][0], short[-1][0]) == pytest.approx(170, abs=.02)        # ayna değil


def test_fit_rotate_and_corner_placement(tmp_path):
    d = read_svg(svg(tmp_path, '<rect x="5" y="5" width="20" height="10"/>'))
    assert box(convert(d, SvgOptions(), CFG).polylines) == pytest.approx((10, 80, 410, 280), abs=.02)
    turned = convert(d, SvgOptions(rotate=90, center=False, margin_mm=20), CFG)
    assert box(turned.polylines) == pytest.approx((20, 20, 180, 340), abs=.02)


def test_touching_lines_are_merged_and_travel_is_short(tmp_path):
    body = "".join(f'<line x1="{x}" y1="10" x2="{x + 10}" y2="10"/>' for x in (50, 10, 30, 20, 40))
    c = convert(read_svg(svg(tmp_path, body)), SvgOptions(fit=False), CFG)
    assert c.paths_before == 5 and len(c.polylines) == 1
    assert c.text.count("M3") == 1


def test_small_icon_stays_round_when_enlarged(tmp_path):
    f = svg(tmp_path, '<circle cx="12" cy="12" r="10"/>', 'width="24" height="24" viewBox="0 0 24 24"')
    c = convert(read_svg(f), SvgOptions(tolerance_mm=0), CFG)
    (line,) = c.polylines
    r = [math.hypot((a[0] + b[0]) / 2 - 210, (a[1] + b[1]) / 2 - 180) for a, b in zip(line, line[1:])]
    assert max(r) == pytest.approx(170, abs=.1) and max(r) - min(r) < 0.05


@pytest.mark.parametrize("opt", [SvgOptions(), SvgOptions(home=True, rotate=270, margin_mm=0, feed=3000),
                                 SvgOptions(fit=False, scale=.5, center=False, tolerance_mm=0)])
def test_output_runs_on_the_firmware_without_errors(opt):
    c = convert(read_svg(EXAMPLE), opt, CFG)
    p = load_program(c.text, CFG, HOME)
    assert p.issues == []                                    # profil firmware'e uygun: uyarı bile yok
    assert {x.split()[0] for x in p.lines} <= {"G28", "G0", "G1", "M3", "M5"}
    assert all(protocol.check_line(x) == [] for x in p.lines)
    assert p.homes_first == opt.home and f"G1 F{opt.feed:.0f}" in p.lines
    down = False
    for x in p.lines:                                        # G0 yalnızca kalem yukarıyken
        down = {"M3": True, "M5": False}.get(x, down)
        assert not (x.startswith("G0") and down) and not (x.startswith("G1 X") and not down)
    dev = MockDevice()
    for x in p.lines:
        dev.rx_isr((x + "\r").encode())
        dev.run_until_idle()
    assert len(dev.executed) == len(p.lines) and not [e for e in dev.executed if e[1]]


def test_text_and_images_are_reported(tmp_path):
    d = read_svg(svg(tmp_path, '<path d="M0 0 H9"/><text x="1" y="5">a</text><image href="a.png"/>'))
    assert len(d.warnings) == 2
    assert read_svg(EXAMPLE).warnings == []


@pytest.mark.parametrize("content", ["<svg", "bu bir svg değil", "",
                                     '<svg xmlns="http://www.w3.org/2000/svg"><text>a</text></svg>'])
def test_broken_or_empty_files_give_a_readable_error(tmp_path, content):
    f = tmp_path / "bozuk.svg"
    f.write_text(content, encoding="utf-8")
    with pytest.raises(SvgError):
        read_svg(f)
    with pytest.raises(SvgError):
        read_svg(tmp_path / "yok.svg")


# ---------------------------------------------------------------- pencere
@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def wait(qapp, dialog, seconds=20):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        qapp.processEvents()
        if not dialog._running and not dialog._later.isActive():
            return
        time.sleep(.005)
    raise AssertionError("çeviri bitmedi")


def test_dialog_converts_and_reacts_to_options(qapp):
    from xyplotter.ui.svg_dialog import SvgDialog
    d = SvgDialog(EXAMPLE, CFG)
    d.show()
    wait(qapp, d)
    assert d.btn_ok.isEnabled() and "yol" in d.lbl_info.text() and not d.lbl_warn.isVisible()
    d.real.setChecked(True)
    assert not d.btn_ok.isEnabled()                          # eski sonuç onaylanamaz
    d.scale.setValue(1000)
    wait(qapp, d)
    assert not d.btn_ok.isEnabled() and "sığmıyor" in d.lbl_warn.text()
    d.scale.setValue(100)
    for _ in range(3):                                       # iş sürerken peş peşe değişiklik
        d.rotate.click()
        d._start()
    wait(qapp, d)
    assert d.angle == 270 and d._current.scale == 1 and d.btn_ok.isEnabled()
    d.grab()
    d.btn_ok.click()
    assert d.result_text == d._current.text


def test_dialog_shows_errors_and_survives_closing_early(qapp, tmp_path):
    from xyplotter.ui.svg_dialog import SvgDialog
    f = tmp_path / "bozuk.svg"
    f.write_text("<svg", encoding="utf-8")
    d = SvgDialog(f, CFG)
    wait(qapp, d)
    assert d.preview.message and not d.btn_ok.isEnabled()
    early = SvgDialog(EXAMPLE, CFG)
    early.reject()
    wait(qapp, early)
    assert early.result_text is None and early._current is None


def test_job_panel_opens_svg_through_the_dialog(qapp, monkeypatch):
    from xyplotter.controller import PlotterController
    from xyplotter.ui import svg_dialog
    from xyplotter.ui.job_panel import JobPanel
    panel = JobPanel(PlotterController(CFG), CFG)
    monkeypatch.setattr(svg_dialog, "open_svg", lambda *a: None)
    assert not panel.open_path(EXAMPLE) and panel.program is None     # vazgeçildi
    text = convert(read_svg(EXAMPLE), SvgOptions(), CFG).text
    monkeypatch.setattr(svg_dialog, "open_svg", lambda *a: text)
    assert panel.open_path(EXAMPLE)
    assert panel.lbl_name.text() == "07_cicek.svg" and panel.program.ok
    assert panel.open_path(EXAMPLE.with_name("01_kare_daire.gcode"))  # G-code yolu değişmedi
    assert panel.path is not None


def test_selftest_used_by_the_exe_build_passes(tmp_path):
    """packaging/build.ps1 exe'yi bununla deniyor; kaynak koddan da geçmeli."""
    import subprocess
    import sys
    report = tmp_path / "rapor.txt"
    root = Path(__file__).resolve().parents[1]
    done = subprocess.run([sys.executable, "-m", "xyplotter", "--selftest", str(report)], cwd=root,
                          timeout=60)
    assert done.returncode == 0, report.read_text(encoding="utf-8")
    assert "KALDI" not in report.read_text(encoding="utf-8")


def test_place_anchors_and_position_stay_inside_the_margin():
    from xyplotter.gcode.svg_import import place
    a = (50, 40, 210, 297, 20)                                   # 50 x 40 çizim, A4 dikey, pay 20
    assert place(SvgOptions(anchor="tl"), *a) == (20, 237)
    assert place(SvgOptions(anchor="br"), *a) == (140, 20)
    assert place(SvgOptions(anchor="mc"), *a) == (80, 128.5)
    assert place(SvgOptions(pos=(60, 70)), *a) == (60, 70)
    assert place(SvgOptions(pos=(-30, 999)), *a) == (20, 237)   # kağıttan taşan konum içeri


def test_dialog_places_the_drawing_where_chosen(qapp):
    from xyplotter.config import MachineConfig
    from xyplotter.ui.svg_dialog import SvgDialog
    cfg = a4_config()                                             # A4 dikey, 20 mm pay
    d = SvgDialog(EXAMPLE, cfg)
    d.show()
    d.real.setChecked(True)
    d.scale.setValue(50)                                          # 60 x 60 mm çiçek
    wait(qapp, d)
    d.findChild(QToolButton, "svg_anchor_tl").click()             # sol üst
    wait(qapp, d)
    x0, y0, x1, y1 = box(d._current.polylines)
    assert x0 == pytest.approx(20, abs=.05) and y1 == pytest.approx(277, abs=.05)
    assert (d.pos_x.value(), d.pos_y.value()) == pytest.approx(d._current.origin, abs=.05)
    d.pos_x.setValue(100)                                         # elle X/Y
    d.pos_y.setValue(50)
    wait(qapp, d)
    assert d._current.origin == pytest.approx((100, 50))
    assert not any(b.isChecked() for b in d.anchors.buttons())    # elle konum: hazır konum yok
    d.preview.dragged.emit(10.0, 20.0)                            # önizlemede sürükleme
    wait(qapp, d)
    assert d._current.origin == pytest.approx((110, 70))
    d.preview.dragged.emit(500.0, 0.0)                            # sağa çok sürükle: payda durur
    wait(qapp, d)
    x0, y0, x1, y1 = box(d._current.polylines)
    assert x1 <= 190 + .05 and d.btn_ok.isEnabled()


def test_rose_example_fits_a4_portrait_inside_the_margin():
    from xyplotter.config import MachineConfig
    from xyplotter.gcode import MachineState
    cfg = a4_config()                                             # A4 dikey, 20 mm pay
    d = read_svg(EXAMPLE.with_name("gul.svg"))
    assert not d.warnings
    for opt in (SvgOptions(fit=False), SvgOptions()):
        p = load_program(convert(d, opt, cfg).text, cfg, MachineState(position_known=True))
        assert p.ok and not p.warnings
        x0, y0, x1, y1 = p.ink_bbox
        assert x0 >= 20 - .01 and y0 >= 20 - .01 and x1 <= 190.01 and y1 <= 277.01
