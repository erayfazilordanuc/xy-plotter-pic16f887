"""Gönderim kuyruğu ve durum makinesi testleri.

İki tür test var:
  * Sahte cihazla (MockTransport, threaded=False): uçtan uca, gerçek cevaplarla.
  * Elle beslenen satırlarla: zamanlamanın önemli olduğu durumlar (cevap
    gelmeden önce duraklatma, butondan gelen araya giren satırlar).
Saat sahte (FakeClock): zaman aşımı testleri gerçekten beklemez.
"""
import pytest

from xyplotter import protocol
from xyplotter.mock_device import MockDevice
from xyplotter.streamer import Source, State, Streamer
from xyplotter.transport import MockTransport


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class Recorder:
    """Streamer sinyallerini kaydeder."""

    def __init__(self, s: Streamer):
        self.sent, self.replies, self.unsolicited, self.timeouts = [], [], [], []
        self.states, self.progress, self.finished = [], [], []
        s.sent.connect(lambda item: self.sent.append(item.line))
        s.reply.connect(lambda item, r: self.replies.append((item.line, r)))
        s.unsolicited.connect(self.unsolicited.append)
        s.timeout.connect(lambda item: self.timeouts.append(item.line))
        s.state_changed.connect(self.states.append)
        s.job_progress.connect(lambda d, t: self.progress.append((d, t)))
        s.job_finished.connect(self.finished.append)


def make(device=None, timeout=5.0):
    """Streamer + anında çalışan sahte cihaz."""
    clock = FakeClock()
    s = Streamer(timeout_for=lambda line: timeout, clock=clock)
    rec = Recorder(s)
    t = MockTransport(device or MockDevice(), threaded=False, banner_on_open=False)
    splitter = protocol.LineSplitter()
    t.on_bytes = lambda data: [s.feed_line(l) for l in splitter.feed(data)]
    t.open()
    s.connect(t.write)
    return s, rec, clock, t


def make_manual(timeout=5.0):
    """Streamer + yazılanları biriktiren liste; cevapları test kendisi besler."""
    clock = FakeClock()
    s = Streamer(timeout_for=lambda line: timeout, clock=clock)
    rec = Recorder(s)
    written: list[bytes] = []
    s.connect(written.append)
    return s, rec, clock, written


def test_manual_command_roundtrip():
    s, rec, _, _ = make()
    s.submit("M114")
    assert rec.sent == ["M114"]
    line, reply = rec.replies[0]
    assert reply.ok and reply.info == ["X:0.00 Y:0.00"]
    assert rec.unsolicited == []            # echo cevap ya da yabancı satır sayılmadı
    assert s.state is State.IDLE


def test_only_one_line_in_flight():
    s, rec, _, written = make_manual()
    s.submit("M3")
    s.submit("M5")
    assert written == [b"M3\r"]             # ikinci satır ok gelmeden gitmez
    for rx in ("M3", "ok"):
        s.feed_line(rx)
    assert written == [b"M3\r", b"M5\r"]


def test_button_lines_before_echo_are_ignored():
    s, rec, _, written = make_manual()
    s.submit("G1 X10 Y10")
    # Araya karttaki butonun komutu girdi: firmware "G28" basıp çalıştırdı.
    for rx in ("G28", "ok", "G1 X10 Y10", "T=900 ms", "ok"):
        s.feed_line(rx)
    assert rec.unsolicited == ["G28", "ok"]
    assert rec.replies[0][0] == "G1 X10 Y10" and rec.replies[0][1].move_ms == 900


def test_invalid_line_rejected():
    s, _, _, _ = make()
    with pytest.raises(ValueError):
        s.submit("")
    with pytest.raises(ValueError):
        s.submit("G1 X" + "1" * 40)


def test_job_runs_to_completion():
    s, rec, _, _ = make()
    lines = ["G0 X10 Y10", "M3", "G1 X20 Y10", "G2 X30 Y10 I5 J0", "M5"]
    s.start_job(lines)
    assert rec.sent == lines
    assert rec.progress[-1] == (5, 5)
    assert rec.finished[-1].status == "done"
    assert s.state is State.IDLE


def test_job_stops_on_err():
    s, rec, _, t = make()
    s.start_job(["G0 X10 Y10", "G1 X999 Y10", "G1 X20 Y20"])
    res = rec.finished[-1]
    assert res.status == "error"
    assert res.item.index == 1 and res.item.line == "G1 X999 Y10"
    assert res.reply.code == 4
    # 3. satır gönderilmedi; firmware ayakta olduğu için kalem kaldırıldı
    assert rec.sent == ["G0 X10 Y10", "G1 X999 Y10", "M5"]
    assert s.state is State.ERROR
    s.clear_error()
    assert s.state is State.IDLE


def test_timeout_when_device_silent():
    dev = MockDevice()
    dev.mute_results = True                 # echo var, ok yok
    s, rec, clock, _ = make(dev, timeout=3.0)
    s.start_job(["G0 X10 Y10", "M3"])
    clock.t = 2.9
    s.poll()
    assert rec.timeouts == []
    clock.t = 3.1
    s.poll()
    assert rec.timeouts == ["G0 X10 Y10"]
    assert rec.finished[-1].status == "timeout"
    assert s.state is State.ERROR and s.inflight is None


def test_timeout_uses_per_line_estimate():
    clock = FakeClock()
    s = Streamer(timeout_for=lambda line: 100.0 if line == "G28" else 2.0, clock=clock)
    s.connect(lambda data: None)
    s.submit("G28")
    clock.t = 50
    s.poll()
    assert s.inflight is not None           # G28 için 50 s erken değil


def test_pause_and_resume():
    s, rec, _, written = make_manual()
    s.start_job(["M3", "M5", "M3"])
    assert written == [b"M3\r"]
    s.pause()
    assert s.state is State.PAUSED
    s.feed_line("M3")
    s.feed_line("ok")                       # çalışan satır biter...
    assert written == [b"M3\r"]             # ...ama yenisi gitmez
    s.resume()
    assert written == [b"M3\r", b"M5\r"]
    assert s.state is State.RUNNING


def test_manual_commands_allowed_while_paused():
    s, rec, _, written = make_manual()
    s.start_job(["G1 X1 Y1", "G1 X2 Y2"])
    s.pause()
    s.feed_line("G1 X1 Y1")
    s.feed_line("ok")
    s.submit("M5")                          # kalem değiştirmek için kaldır
    assert written[-1] == b"M5\r"


def test_stop_clears_queue_and_lifts_pen():
    s, rec, _, written = make_manual()
    s.start_job(["M3", "G1 X10 Y10", "G1 X20 Y20"])
    s.feed_line("M3")
    s.feed_line("ok")
    assert written[-1] == b"G1 X10 Y10\r"
    s.stop()
    assert written[-1] == b"G1 X10 Y10\r"   # çalışan satır kesilemez, bitmesi beklenir
    s.feed_line("G1 X10 Y10")
    s.feed_line("ok")
    assert written[-1] == b"M5\r"           # sonra kalem kalkar
    s.feed_line("M5")
    s.feed_line("ok")
    assert rec.finished[-1].status == "stopped"
    assert b"G1 X20 Y20\r" not in written
    assert s.state is State.IDLE


def test_disconnect_during_job():
    s, rec, _, _ = make_manual()
    s.start_job(["M3", "M5"])
    s.disconnect()
    assert rec.finished[-1].status == "disconnected"
    assert s.state is State.DISCONNECTED


def test_stop_item_source():
    s, rec, _, written = make_manual()
    seen = []
    s.sent.connect(lambda item: seen.append(item.source))
    s.start_job(["M3"])
    s.stop()
    s.feed_line("M3")
    s.feed_line("ok")
    assert seen == [Source.JOB, Source.STOP]


def test_long_job_on_sync_transport_no_recursion():
    # Senkron sahte cihazda her cevap write() içinden gelir; yeniden giriş
    # koruması olmasa 3000 satır RecursionError verirdi.
    s, rec, _, _ = make()
    lines = [f"G0 X{1 + i % 2} Y1" for i in range(3000)]
    s.start_job(lines)
    assert rec.finished[-1].status == "done"
    assert rec.sent == lines


# ------------------------------------------------- kart yeniden başlarsa
def test_restart_before_echo_resends_query():
    # Arduino Uno port açılınca resetlenir: M114 firmware'e ulaşmadan kaybolur,
    # ardından açılış mesajı gelir. Satır yeniden gönderilmeli.
    s, rec, _, written = make_manual()
    s.submit("M114")
    s.feed_line("XY Plotter B12 hazir")          # echo'dan önce: yabancı satır
    what, item = s.device_restarted()
    assert what == "resent" and item.line == "M114"
    assert written == [b"M114\r", b"M114\r"]
    for rx in ("M114", "X:0.00 Y:0.00", "ok"):
        s.feed_line(rx)
    assert rec.replies[-1][1].ok and s.state is State.IDLE


def test_restart_does_not_resend_motion():
    # Hareket eski konuma göre hesaplanmıştı; resetten sonra tekrar gönderilmez.
    s, rec, _, written = make_manual()
    s.submit("G1 X10 Y10")
    s.submit("M3")
    what, item = s.device_restarted()
    assert what == "interrupted" and item.line == "G1 X10 Y10"
    assert written == [b"G1 X10 Y10\r"]          # M3 de silindi
    assert s.state is State.IDLE and s.pending_manual == 0


def test_restart_during_job_ends_job():
    s, rec, _, written = make_manual()
    s.start_job(["G0 X10 Y10", "G1 X20 Y20"])
    s.feed_line("G0 X10 Y10")                    # echo geldi, firmware çalıştırıyordu
    what, _ = s.device_restarted()
    assert what == "interrupted"
    assert rec.finished[-1].status == "reset"
    assert s.state is State.ERROR


def test_restart_when_idle():
    s, _, _, _ = make_manual()
    assert s.device_restarted() == ("idle", None)
