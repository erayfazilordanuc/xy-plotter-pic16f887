"""Sahte cihazın firmware B12 gibi davrandığının testleri.

Bu testler aynı zamanda docs/protocol.md'deki davranışları belgeliyor. Sahte
cihaz bu davranışlarda firmware'den saparsa, ona karşı yazılmış uygulama
testleri de yanlış güven verir.
"""
import pytest

from xyplotter.mock_device import MockDevice
from xyplotter.transport import MockTransport


@pytest.fixture
def dev():
    """Anında çalışan (time_scale=0) sahte cihaz + çıktıyı biriktiren sanal port."""
    t = MockTransport(MockDevice(), threaded=False, banner_on_open=False)
    out = bytearray()
    t.on_bytes = out.extend
    t.open()

    def send(text: bytes) -> str:
        out.clear()
        t.write(text)
        return out.decode()

    send.transport = t
    send.device = t.device
    return send


def test_banner_on_open():
    t = MockTransport(MockDevice(), threaded=False)
    out = bytearray()
    t.on_bytes = out.extend
    t.open()
    assert out.decode() == "XY Plotter B12 hazir\r\n"


def test_echo_and_ok(dev):
    assert dev(b"M3\r") == "M3\r\nok\r\n"


def test_lf_only_sticks_reply_to_echo(dev):
    # docs/protocol.md §2: '\n' ile bitirilirse yeni satır basılmaz.
    assert dev(b"M3\n") == "M3ok\r\n"


def test_empty_line_no_reply(dev):
    assert dev(b"\r") == "\r\n"
    assert dev(b"\n") == ""


def test_move_prints_time(dev):
    assert dev(b"G1 X10 Y5 F600\r") == "G1 X10 Y5 F600\r\nT=1121 ms\r\nok\r\n"
    assert dev.device.position_mm == (10, 5)


@pytest.mark.parametrize("line,code", [
    (b"Q1", 1), (b"G21", 1), (b"N10 G1 X1", 1), (b"   ", 1), (b"G4", 1),
    (b"G1 X", 2), (b"G", 2), (b"G1 X 10", 2),
    (b"G1 X1 ;c", 2),         # ';' parametre harfi sayılır, ardından sayı yok
    (b"G1 Z5", 3), (b"G1 X1 *57", 3), (b"M280", 3), (b"M280 S200", 3), (b"G2 I0 J0", 3),
    # 420.01 mm adıma çevrilirken 33600'e kesilir (= 420.00), sınırın içinde kalır;
    # 420.02 -> 33601 adım -> ERR 4.
    (b"G1 X420.02", 4), (b"G1 X-1", 4), (b"G1 Y360.1", 4), (b"M3 X999", 4),
])
def test_error_codes(dev, line, code):
    assert dev(line + b"\r").endswith(f"ERR {code}\r\n")


def test_area_edges_ok(dev):
    assert dev(b"G0 X420 Y360\r").endswith("ok\r\n")
    assert dev(b"G0 X420.01 Y360\r").endswith("ok\r\n")   # kesme yüzünden kabul
    assert dev(b"G0 X0 Y0\r").endswith("ok\r\n")


def test_long_line_err6(dev):
    line = b"G1 X100.25 Y200.50 F1500 I12.5 J3.25"
    out = dev(line + b"\r")
    assert out == line[:31].decode() + "\r\nERR 6\r\n"
    assert dev.device.position_mm == (0, 0)          # çalıştırılmadı


def test_number_truncation(dev):
    # 1.999 -> 1.99 (yuvarlanmaz) -> 159 adım -> M114 "1.98"
    dev(b"G92 X1.999\r")
    assert "X:1.98 Y:0.00" in dev(b"M114\r")


def test_feed_saved_even_on_error(dev):
    dev(b"G1 X999 F600\r")                            # ERR 4
    assert dev.device.feed == 600


def test_m119(dev):
    assert "X_MIN:0 Y_MIN:0 BTN1:0 BTN2:0\r\n" in dev(b"M119\r")


def test_g28(dev):
    out = dev(b"G28\r")
    assert out == "G28\r\nok\r\n"
    assert dev.device.position_mm == (0, 0)
    assert dev.device.virtual_time > 10              # 120 ve 150 mm uzaktan arama


def test_g28_switch_too_far():
    d = MockDevice(physical_start_mm=(460, 10))
    t = MockTransport(d, threaded=False, banner_on_open=False)
    out = bytearray()
    t.on_bytes = out.extend
    t.open()
    t.write(b"G28\r")
    assert out.decode().endswith("ERR 5\r\n")


def test_m280_then_m5_moves_servo(dev):
    # B12 düzeltmesi: M280'den sonra M5 servoyu yine hareket ettirir.
    dev(b"M280 S90\r")
    t0 = dev.device.virtual_time
    dev(b"M5\r")
    assert dev.device.virtual_time - t0 == pytest.approx(0.25)
    t1 = dev.device.virtual_time
    dev(b"M5\r")                                      # zaten yukarıda: bekleme yok
    assert dev.device.virtual_time == t1


def test_arc_ok_and_top_edge_limit(dev):
    dev(b"G92 X40 Y10\r")
    out = dev(b"G2 X60 Y10 I10 J0 F600\r")
    assert "T=" in out and out.endswith("ok\r\n")
    # Yayın tam dairesi X'te 409,575 mm'yi aşarsa ERR 4 (16 bit yay hesabı)
    dev(b"G92 X400 Y100\r")
    assert dev(b"G2 I5 J0\r").endswith("ERR 4\r\n")
    assert dev(b"G1 X415\r").endswith("ok\r\n")      # düz hareket 420'ye kadar serbest
    # Kısa eksen Y'de (360 mm) yay sınırı eksenin kendisi: daire tam 360'a değer
    dev(b"G92 X100 Y350\r")
    assert dev(b"G2 I0 J5\r").endswith("ok\r\n")
    dev(b"G92 X100 Y350.5\r")
    assert dev(b"G2 I0 J5\r").endswith("ERR 4\r\n")


def test_button_presets_are_unsolicited(dev):
    dev.device.press_button("pen")
    dev.device.run_until_idle()
    assert dev.device.pen_down


def test_rx_buffer_drops_when_full():
    d = MockDevice()
    d.rx_isr(b"x" * 40)
    assert len(d.rx) == 31 and d.rx_dropped == 9


def test_demo(dev):
    out = dev(b"M800\r")
    assert out.startswith("M800\r\nDEMO\r\nok\r\n")
    assert "G0 X5 Y5\r\nT=" in out and out.endswith("DEMO son\r\n")
