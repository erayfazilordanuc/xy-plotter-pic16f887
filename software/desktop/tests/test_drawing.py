"""Aşama 4: nokta seyreltme, yazı tipi, şekillerden G-code (saf fonksiyonlar)."""
import math
import random

import pytest

from fullarea import full_area_config  # noqa: E402
from xyplotter import protocol
from xyplotter.config import MachineConfig
from xyplotter.gcode import MachineState, load_program
from xyplotter.gcode.drawing import (Circle, Path, Polyline, Text, bounds_of, circle_points,
                                     fit_to_area, fits, generate, keep_inside, order_paths,
                                     rectangle)
from xyplotter.gcode.motion import program_motions
from xyplotter.gcode.simplify import rdp, resample, segment_distance, smooth
from xyplotter.gcode.strokefont import _G, glyph, missing, text_strokes
from xyplotter.mock_device import MockDevice

CFG = full_area_config()
HOME = MachineState(position_known=True, homed=True)


def deviation(points, line):
    return max(min(segment_distance(p, a, b) for a, b in zip(line, line[1:])) for p in points)


# ---------------------------------------------------------------- seyreltme
def test_rdp_drops_points_on_a_straight_line_and_keeps_corners():
    pts = [(i / 10, 0) for i in range(101)] + [(10, i / 10) for i in range(1, 101)]
    assert rdp(pts, 0.1) == [(0, 0), (10, 0), (10, 10)]


@pytest.mark.parametrize("tol", [0.05, 0.2, 1.0])
def test_rdp_never_moves_the_line_more_than_the_tolerance(tol):
    rnd = random.Random(1)
    x = y = 0.0
    pts = []
    for _ in range(600):
        x, y = x + rnd.uniform(-.2, 1), y + rnd.uniform(-1, 1)
        pts.append((x, y))
    out = rdp(pts, tol)
    assert len(out) < len(pts) and out[0] == pts[0] and out[-1] == pts[-1]
    assert deviation(pts, out) <= tol + 1e-9


def test_rdp_keeps_the_turning_point_of_a_retraced_line():
    assert rdp([(0, 0), (10, 0), (4, 0)], 0.5) == [(0, 0), (10, 0), (4, 0)]


def test_rdp_handles_closed_shapes_and_very_long_strokes():
    square = rectangle((0, 0), (10, 10)).points
    assert rdp(square, 0.2) == list(square)
    zigzag = [(i * 0.01, i % 2) for i in range(2500)]          # özyineleme olsa derinlik aşılırdı
    assert len(rdp(zigzag, 0.2)) > 2400


def test_resample_gives_even_spacing():
    out = resample([(0, 0), (10, 0), (10, 5)], 1)
    assert len(out) == 16 and out[0] == (0, 0) and out[-1] == (10, 5)
    assert out[10] == pytest.approx((10, 0)) and out[3] == pytest.approx((3, 0))


def test_smoothing_removes_pixel_steps():
    px = 0.8
    true = [(i * .1, 30 * math.sin(i * .1 / 14)) for i in range(2000)]
    mouse = []
    for x, y in true:                                          # fare: tam piksel
        q = (round(x / px) * px, round(y / px) * px)
        if not mouse or q != mouse[-1]:
            mouse.append(q)
    raw, clean = rdp(mouse, .2), rdp(smooth(mouse, px), .2)
    assert len(clean) < len(raw) / 3
    assert deviation(clean, true) < px                          # gerçek eğriden uzaklaşmadı
    assert clean[0] == mouse[0] and clean[-1] == mouse[-1]


# ---------------------------------------------------------------- yazı
def test_font_covers_turkish_and_every_glyph_is_valid():
    assert missing("ABCÇDEFGĞHIİJKLMNOÖPRSŞTUÜVYZabcçdefgğhıijklmnoöprsştuüvyz0123456789.,:!?") == ""
    assert missing("a€b") == "€"
    for ch in _G:
        width, strokes = glyph(ch)
        assert width >= 0 and strokes
        for s in strokes:
            assert len(s) > 1 and all(-2.1 <= y <= 7.8 for _x, y in s), ch


def test_text_height_is_the_capital_height():
    b = Text("H", 10, 20, 12).bounds
    assert b[1] == pytest.approx(20) and b[3] == pytest.approx(32) and b[0] == pytest.approx(10)
    assert text_strokes("  ", 0, 0, 10) == []


# ---------------------------------------------------------------- şekiller
def test_shapes_move_scale_and_stay_inside():
    assert keep_inside(Circle(415, 5, 10), CFG) == Circle(410, 10, 10)
    r = rectangle((0, 0), (10, 5)).scaled(2, 0, 0).moved(3, 4)
    assert r.bounds == (3, 4, 23, 14)
    assert not fits(Polyline(((0, 0), (430, 0))), CFG)


def test_fit_to_area_keeps_proportions():
    shapes = fit_to_area([rectangle((0, 0), (10, 5)), Text("Ağ", 2, 1, 2), Circle(5, 2, 1)], CFG,
                         pad=10)
    b = bounds_of(shapes)
    assert b[2] - b[0] == pytest.approx(400) and b[3] - b[1] == pytest.approx(200)
    assert (b[1] + b[3]) / 2 == pytest.approx(180)
    assert all(fits(s, CFG) for s in shapes)


def test_circle_chords_stay_within_tolerance():
    pts = circle_points(0, 0, 50, 0.1)
    mid = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(pts, pts[1:])]
    assert 50 - min(math.hypot(*m) for m in mid) <= 0.1 + 1e-9


# ---------------------------------------------------------------- üretim
def body(shapes, **kw):
    lines = generate(shapes, CFG, **kw).text.splitlines()
    return [x for x in lines if not x.startswith(";")]


def test_rectangle_gcode():
    assert body([rectangle((10, 10), (60, 40))], feed=1200) == [
        "M5", "G1 F1200", "G0 X10 Y10", "M3", "G1 X60 Y10", "G1 X60 Y40", "G1 X10 Y40",
        "G1 X10 Y10", "M5", "G0 X0 Y0"]
    assert body([rectangle((10, 10), (60, 40))], home=True)[0] == "G28"


def test_circle_is_one_g2_when_the_firmware_can_draw_it():
    lines = body([Circle(100, 100, 30)])
    assert [x for x in lines if x.startswith("G2")] in (["G2 I30 J0"], ["G2 I0 J30"])
    # X 409,575'i aşan daire: firmware'in yay hesabına sığmaz, G1'lere bölünür
    edge = body([Circle(395, 100, 25)])
    assert not any(x.startswith("G2") for x in edge) and sum(x.startswith("G1 X") for x in edge) > 12


def test_touching_lines_are_drawn_without_lifting_the_pen():
    a, b = Polyline(((10, 10), (50, 10)), "line"), Polyline(((50, 10), (50, 60)), "line")
    assert body([a, b]).count("M3") == 1


def test_paths_are_reordered_and_reversed_to_save_travel():
    far, near = Path(((300, 300), (200, 200))), Path(((90, 90), (10, 10)))
    assert order_paths([far, near]) == [(near, 1), (far, 1)]


def test_everything_generated_runs_on_the_firmware_without_errors():
    rnd = random.Random(4)
    shapes = [Circle(rnd.uniform(60, 360), rnd.uniform(60, 300), rnd.uniform(1, 59))
              for _ in range(12)]
    shapes += [Circle(210, 180, 180), Circle(390, 30, 30),
               rectangle((0, 0), (420, 360)), Text("Çağrı İĞÜŞÖ 0123456789 %?!", 5, 300, 12),
               Polyline(tuple((210 + t * .1 * math.cos(t * .05), 180 + t * .1 * math.sin(t * .05))
                              for t in range(1700)))]
    g = generate(shapes, CFG, home=True)
    p = load_program(g.text, CFG, HOME)
    assert p.issues == []                                       # hata da uyarı da yok
    assert all(protocol.check_line(x) == [] for x in p.lines)
    dev = MockDevice()
    for x in p.lines:
        dev.rx_isr((x + "\r").encode())
        dev.run_until_idle()
    assert len(dev.executed) == len(p.lines)
    assert [e for e in dev.executed if e[1]] == []
    assert not dev.pen_down and dev.position_mm == (0, 0)


def test_drawn_path_matches_the_shape():
    t = Text("Sağol", 50, 50, 20)
    p = load_program(generate([t], CFG, tolerance=0.2).text, CFG, HOME)
    drawn = [m.points for m in program_motions(p, CFG) if m.draws]
    worst = max(min(segment_distance(q, a, b) for s in drawn for a, b in zip(s, s[1:]))
                for line in t.outline for q in line)
    assert worst < 0.25
