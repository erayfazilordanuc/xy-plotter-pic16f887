"""protocol modülünün testleri: satır biçimi, satıra bölme, cevap ayrıştırma, echo."""
import pytest

from xyplotter import protocol as p
from xyplotter.protocol import Exchange, Feed


class TestFormat:
    @pytest.mark.parametrize("value,text", [
        (10, "10"), (12.5, "12.5"), (3.14159, "3.14"), (1.999, "2"),
        (-0.001, "0"), (-12.25, "-12.25"), (0.1, "0.1"), (360, "360"),
    ])
    def test_format_number(self, value, text):
        assert p.format_number(value) == text

    def test_no_exponent(self):
        # Python 1e-05 yazardı; firmware bunu "1" ve bilinmeyen "e" diye okur.
        assert "e" not in p.format_number(0.00001)

    def test_build_line_readable(self):
        assert p.build_line("G1", X=10, Y=5.5, F=1500) == "G1 X10 Y5.5 F1500"

    def test_build_line_drops_spaces_when_long(self):
        line = p.build_line("G2", X=123.45, Y=234.56, I=-10.25, J=-20)
        assert line == "G2X123.45Y234.56I-10.25J-20"
        assert len(line) <= p.SAFE_LINE_MAX

    def test_build_line_too_long(self):
        with pytest.raises(ValueError):
            p.build_line("G2", X=123.45, Y=234.56, I=-100.25, J=-200.5, F=1500)

    def test_build_line_rejects_unknown(self):
        with pytest.raises(ValueError):
            p.build_line("G21")
        with pytest.raises(ValueError):
            p.build_line("G1", Z=5)


class TestCheckLine:
    def test_ok(self):
        assert p.check_line("G1 X10 Y20") == []

    def test_empty(self):
        assert p.check_line("   ")

    def test_non_ascii(self):
        assert p.check_line("G1 X10 ş")

    def test_too_long(self):
        assert p.check_line("G1 X" + "1" * 30)

    def test_encode_adds_cr(self):
        assert p.encode("M3") == b"M3\r"
        with pytest.raises(ValueError):
            p.encode("")


class TestSplitter:
    def test_chunks(self):
        s = p.LineSplitter()
        assert s.feed(b"o") == []
        assert s.feed(b"k\r") == []
        assert s.feed(b"\nERR 4\r\nT=1") == ["ok", "ERR 4"]
        assert s.pending() == "T=1"
        assert s.feed(b"0 ms\r\n") == ["T=10 ms"]

    def test_backspace_echo_removed(self):
        s = p.LineSplitter()
        assert s.feed(b"G1 X1\b \b2\r\n") == ["G1 X2"]


class TestReplies:
    def test_ok_err(self):
        assert p.parse_result("ok").ok
        r = p.parse_result("ERR 4")
        assert not r.ok and r.code == 4
        assert p.parse_result("okay") is None
        assert "alanı" in r.text

    def test_info_lines(self):
        assert p.parse_move_time("T=1121 ms") == 1121
        assert p.parse_position("X:10.00 Y:-5.25") == (10.0, -5.25)
        assert p.parse_endstops("X_MIN:0 Y_MIN:1 BTN1:0 BTN2:1") == {
            "X_MIN": False, "Y_MIN": True, "BTN1": False, "BTN2": True}
        assert p.parse_banner("XY Plotter B12 hazir") == "B12"
        assert p.parse_banner("G28") is None

    def test_error_texts_cover_all_codes(self):
        for code in range(1, 7):
            assert p.error_text(code) != f"Bilinmeyen hata kodu {code}"


class TestExchange:
    def test_echo_info_ok(self):
        ex = Exchange("G1 X10")
        assert ex.feed("G1 X10") is Feed.ECHO
        assert ex.feed("T=500 ms") is Feed.INFO
        assert ex.feed("ok") is Feed.DONE
        assert ex.reply.ok and ex.reply.move_ms == 500

    def test_ok_before_echo_is_not_ours(self):
        # Karttaki butona basıldı: firmware "G28" basıp çalıştırdı, sonra "ok".
        # Bizim satırımızın echo'su henüz gelmedi; bu ok bizim değil.
        ex = Exchange("M114")
        assert ex.feed("G28") is Feed.UNSOLICITED
        assert ex.feed("ok") is Feed.UNSOLICITED
        assert ex.feed("M114") is Feed.ECHO
        assert ex.feed("X:0.00 Y:0.00") is Feed.INFO
        assert ex.feed("ok") is Feed.DONE
        assert ex.reply.info == ["X:0.00 Y:0.00"]

    def test_err(self):
        ex = Exchange("G1 X999")
        ex.feed("G1 X999")
        assert ex.feed("ERR 4") is Feed.DONE
        assert not ex.reply.ok and ex.reply.code == 4

    def test_truncated_echo(self):
        line = "G1 X100.25 Y200.50 F1500 I12.5 J3.25"
        ex = Exchange(line)
        assert ex.feed(line[:31]) is Feed.ECHO
        assert ex.echo_truncated
