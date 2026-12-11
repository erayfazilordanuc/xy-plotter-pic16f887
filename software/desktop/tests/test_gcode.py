"""gcode paketinin testleri: ayrıştırma, makine durumu, süre tahmini."""
import random

import pytest

from xyplotter.config import MachineConfig
from xyplotter.gcode import (GCodeSyntaxError, MachineState, apply, command_time, homing_time,
                             move_time, parse_line, quantize)
from xyplotter.mock_device import firmware_move_ms

CFG = MachineConfig()


class TestParser:
    def test_basic(self):
        c = parse_line("G1 X10 Y-5.5 F1500")
        assert c.name == "G1" and c.params == {"X": 10, "Y": -5.5, "F": 1500}

    def test_normalize_and_case(self):
        assert parse_line("g01 x1").name == "G1"
        assert parse_line("M05").name == "M5"

    def test_comments_line_numbers_checksum(self):
        assert parse_line("N10 G1 X1 ; yorum").params == {"X": 1}
        assert parse_line("G0 (hızlı) X2 Y3").params == {"X": 2, "Y": 3}
        assert parse_line("N3 G28*57").name == "G28"

    def test_empty(self):
        assert parse_line("") is None
        assert parse_line("   ; sadece yorum") is None

    def test_compact(self):
        assert parse_line("G1X12.5Y.5").params == {"X": 12.5, "Y": 0.5}

    @pytest.mark.parametrize("bad", ["G90 G21", "X10 Y10", "G1 X10 X20", "G1 X10 @"])
    def test_errors(self, bad):
        with pytest.raises(GCodeSyntaxError):
            parse_line(bad)


class TestMachine:
    def test_moves_and_feed(self):
        s = MachineState.power_on(CFG)
        s = apply(s, parse_line("G1 X10 F600"), CFG)
        assert (s.x, s.y, s.feed) == (10, 0, 600)
        s = apply(s, parse_line("G0 Y5"), CFG)        # G0 F'yi değiştirmez
        assert (s.x, s.y, s.feed) == (10, 5, 600)

    def test_feed_clamped_like_firmware(self):
        s = apply(MachineState.power_on(CFG), parse_line("G1 X1 F9000"), CFG)
        assert s.feed == 3000
        s = apply(s, parse_line("G1 X1 F5.9"), CFG)
        assert s.feed == 10

    def test_g28_g92_pen(self):
        s = apply(MachineState(x=5, y=5, pen_down=True), parse_line("G28"), CFG)
        assert (s.x, s.y, s.pen_down, s.homed) == (0, 0, False, True)
        s = apply(s, parse_line("G92 X100"), CFG)
        assert (s.x, s.y) == (100, 0)
        s = apply(s, parse_line("M280 S90"), CFG)
        assert not s.pen_known
        s = apply(s, parse_line("M3"), CFG)
        assert s.pen_known and s.pen_down

    def test_quantize(self):
        # 1 adım = 0,0125 mm; firmware 1.999'u 1.99 okur -> 159 adım -> 1.9875
        assert quantize(10.15, CFG) == 10.15
        assert quantize(0.01, CFG) == 0.0


class TestTiming:
    # simulation/plotter_sim.py ile hesaplanan değerler (docs/protocol.md §11)
    @pytest.mark.parametrize("dx,dy,f,ms", [
        (20, 10, 3000, 518), (20, 0, 600, 2005), (10, 5, 600, 1121)])
    def test_against_simulation(self, dx, dy, f, ms):
        assert abs(move_time(dx, dy, f, CFG) * 1000 - ms) <= 3

    def test_against_firmware_tick_model(self):
        # Kapalı formül, firmware'in tik tik modeline karşı (mock_device).
        rng = random.Random(42)
        for _ in range(150):
            dx = rng.choice([rng.uniform(-360, 360), rng.uniform(-5, 5)])
            dy = rng.choice([rng.uniform(-420, 420), rng.uniform(-5, 5), 0.0])
            f = rng.choice([60, 300, 600, 1500, 3000])
            est = move_time(dx, dy, f, CFG)
            ref = firmware_move_ms(abs(round(dx * 80)), abs(round(dy * 80)), f, CFG) / 1000
            # Kısa hızlı hareketlerde firmware'in 1 ms'lik hız basamakları yüzünden
            # ±10 ms fark olabilir (timing.py başındaki not).
            assert est == pytest.approx(ref, rel=0.01, abs=0.010), (dx, dy, f)

    def test_zero_move(self):
        assert move_time(0, 0, 1500, CFG) == 0

    def test_homing_worst_case(self):
        # docs/protocol.md §8: ~100 s
        assert 95 < homing_time(CFG) < 105

    def test_command_time(self):
        up = MachineState()
        down = MachineState(pen_down=True)
        assert command_time(parse_line("M3"), up, CFG) == CFG.pen.servo_wait_s
        assert command_time(parse_line("M3"), down, CFG) == 0
        assert command_time(parse_line("M3"), down, CFG, worst_case=True) > 0
        assert command_time(parse_line("M114"), up, CFG) == 0
        half_circle = command_time(parse_line("G2 X20 Y0 I10 J0 F600"), up, CFG)
        assert half_circle == pytest.approx(3.14, abs=0.05)
