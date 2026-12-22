"""gcode/program.py: dosyayı firmware biçimine çevirme ve doğrulama testleri."""
from pathlib import Path

import pytest

from fullarea import full_area_config  # noqa: E402
from xyplotter.config import MachineConfig
from xyplotter.gcode import MachineState, load_program, resume_lines
from xyplotter.gcode.program import ERROR, INFO, WARNING, split_commands
from xyplotter.mock_device import MockDevice

CFG = full_area_config()
HOMED = MachineState(position_known=True, homed=True)
EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def load(text, start=HOMED):
    return load_program(text, CFG, start)


def levels(p, level):
    return [i for i in p.issues if i.level == level]


def test_clean_file_is_rewritten_short():
    p = load("G28\nG0 X10.000 Y20.5000\nM3\nG1 X30 Y20.5 F1200.75\nM5\n")
    assert p.ok and not p.warnings
    assert p.lines == ["G28", "G0 X10 Y20.5", "M3", "G1 X30 Y20.5 F1200", "M5"]
    assert p.source_lines == [1, 2, 3, 4, 5]
    assert p.homes_first


def test_comments_numbers_checksums_and_percent():
    p = load("%\n(baslik; noktalı virgüllü)\nN10 G0 X5 Y5*71 ; yorum\n%\n")
    assert p.lines == ["G0 X5 Y5"] and p.ok


def test_multiple_commands_on_one_line_are_split():
    assert split_commands("N5 G21 G90 G17") == ["G21", "G90", "G17"]
    p = load("G0 X10 Y10 M3\nG1 X20\nM5")
    assert p.lines == ["G0 X10 Y10", "M3", "G1 X20", "M5"]


def test_modal_lines_without_command():
    p = load("G1 X10 Y10 F900\nX20 Y10\nY30\n")
    assert p.lines == ["G1 X10 Y10 F900", "G1 X20 Y10", "G1 Y30"]


def test_skipped_and_aliased_commands_are_info():
    p = load("G21\nG90\nM84\nM2\n")
    assert p.lines == ["M18"]
    assert len(levels(p, INFO)) == 4 and p.ok


def test_unsendable_errors():
    p = load("G91\nG1 Z5\nG1 X1 E2\nG20\n")
    assert len(p.errors) == 4
    assert not p.ok and not p.sendable_anyway


def test_out_of_area_is_sendable_error_and_does_not_cascade():
    p = load("G0 X10 Y10\nG1 X500 Y10\nM3\nG1 X20\nM5\n")
    assert len(p.errors) == 1 and p.errors[0].line_no == 2
    assert p.sendable_anyway
    assert "G1 X500 Y10" in p.lines                # "yine de gönder"de firmware ERR 4 versin


def test_unknown_command_kept_for_send_anyway():
    p = load("G0 X10 Y10\nM6\nM5\n")
    assert p.errors[0].message.startswith("M6") and p.sendable_anyway
    assert p.lines == ["G0 X10 Y10", "M6", "M5"]


def test_extra_params_dropped_with_one_warning():
    p = load("M3 S1000\nM5\nM3 S1000\nM5\n")
    assert p.lines == ["M3", "M5", "M3", "M5"]
    (w,) = levels(p, WARNING)
    assert w.count == 2 and w.line_no == 1


def test_arc_inside_limits_kept():
    p = load("G0 X100 Y100\nG2 X100 Y100 I10 J0\n")
    assert p.lines[-1] == "G2 X100 Y100 I10 J0" and not p.warnings


def test_arc_beyond_firmware_arc_area_is_split_into_g1():
    # X 395..415: alan içinde ama firmware yayı 409.575'e kadar hesaplayabiliyor.
    p = load("G0 X395 Y200\nG2 X395 Y200 I10 J0 F900\n")
    assert len(levels(p, WARNING)) == 1 and p.ok
    segs = p.lines[1:]
    assert len(segs) > 30 and all(s.startswith("G1") for s in segs)
    assert segs[0].endswith("F900") and segs[-1] == "G1 X395 Y200"
    assert max(float(s.split("X")[1].split()[0]) for s in segs) <= 415.01


def test_tiny_ij_rounds_to_zero_like_firmware():
    p = load("G0 X10 Y10\nG2 X10 Y10 I0 J0.001\n")
    assert p.errors and "I ve J" in p.errors[0].message


def test_pen_left_down_gets_m5():
    p = load("G0 X10 Y10\nM3\nG1 X20\n")
    assert p.lines[-1] == "M5" and p.source_lines[-1] == 0


def test_m280_range():
    assert load("M280 S90\n").ok
    assert load("M280 S200\n").sendable_anyway


def test_states_times_and_bbox():
    p = load("G0 X10 Y10\nM3\nG1 X50 Y10 F1500\nM5\n")
    assert p.states[2].pen_down and (p.states[2].x, p.states[2].y) == (10, 10)
    assert p.bbox == (10, 10, 50, 10)
    assert p.draw_mm == pytest.approx(40)
    assert p.times[2] == pytest.approx(1.7, abs=0.2)
    assert p.time_before(2) == pytest.approx(p.times[0] + p.times[1])


def test_resume_lines_restore_pen_and_position():
    p = load("G0 X10 Y10\nM3\nG1 X50 Y10\nG1 X50 Y50\nM5\n")
    # 3. satırdan sonra duraklatıldı (sıradaki: index 3), jog yapıldı, kalem kaldırıldı
    jogged = MachineState(x=60, y=20, pen_down=False, position_known=True)
    assert resume_lines(p, 3, jogged, CFG) == ["G0 X50 Y10", "M3"]
    same = MachineState(x=50, y=10, pen_down=True, position_known=True)
    assert resume_lines(p, 3, same, CFG) == []
    lifted = MachineState(x=50, y=10, pen_down=False, position_known=True)
    assert resume_lines(p, 3, lifted, CFG) == ["M3"]
    moved_pen_down = MachineState(x=55, y=10, pen_down=True, position_known=True)
    assert resume_lines(p, 3, moved_pen_down, CFG) == ["M5", "G0 X50 Y10", "M3"]


def test_empty_file():
    assert load("; sadece yorum\n\n").errors


@pytest.mark.parametrize("name", sorted(p.name for p in EXAMPLES.glob("*.gcode")))
def test_example_files_match_their_description(name):
    p = load_program((EXAMPLES / name).read_text(encoding="utf-8"), CFG, HOMED, name)
    if name.startswith(("01", "02", "03", "06")):
        assert p.ok
    elif name.startswith("04"):
        assert not p.ok and not p.sendable_anyway
    elif name.startswith("05"):
        assert p.sendable_anyway


@pytest.mark.parametrize("name", ["01_kare_daire.gcode", "02_yildiz.gcode",
                                  "06_baska_program.gcode"])
def test_clean_examples_run_on_mock_without_err(name):
    """Uygulamanın 'hatasız' dediği dosyayı sanal cihaz (firmware B12 taklidi) da
    hatasız çalıştırmalı: doğrulama ile firmware aynı kuralları uyguluyor mu."""
    p = load_program((EXAMPLES / name).read_text(encoding="utf-8"), CFG, HOMED, name)
    dev = MockDevice()
    out = bytearray()
    dev.on_output = out.extend
    dev.power_on(emit=False)
    for line in ["G28", *p.lines]:
        dev.rx_isr((line + "\r").encode())
        dev.run_until_idle()
    text = out.decode()
    assert "ERR" not in text
    assert text.count("ok\r\n") == len(p.lines) + 1
