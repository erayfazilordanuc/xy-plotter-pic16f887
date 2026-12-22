"""Qt köprüsü (controller) ve ana pencerenin testleri. Ekransız (offscreen) çalışır.

Sahte cihaz threaded=False kullanılır: cevaplar aynı thread'de hemen gelir,
Qt sinyalleri doğrudan çağrılır; olay döngüsü beklemek gerekmez.
"""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

from fullarea import full_area_config  # noqa: E402
from xyplotter.config import MachineConfig  # noqa: E402
from xyplotter.controller import LOG_ERR, LOG_WARN, PlotterController  # noqa: E402
from xyplotter.mock_device import MockDevice  # noqa: E402
from xyplotter.transport import MOCK_PORT_NAME, MockTransport  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def ctrl(qapp):
    c = PlotterController(full_area_config())
    c.logs = []
    c.log.connect(lambda kind, text: c.logs.append((kind, text)))
    t = MockTransport(MockDevice(), threaded=False)
    assert c.connect_to(MOCK_PORT_NAME, transport=t)
    c.mock = t
    yield c
    c.disconnect()


def kinds(c, kind):
    return [text for k, text in c.logs if k == kind]


def test_connect_syncs_position(ctrl):
    # Bağlanınca açılış mesajı işlendi ve M114 ile konum okundu.
    assert ctrl.firmware_version == "B12"
    assert any("X:0.00 Y:0.00" in t for _, t in ctrl.logs)
    assert not ctrl._syncing


def test_jog_moves_and_tracks_position(ctrl):
    ctrl.set_position(100, 100)
    assert ctrl.jog(10, -5)
    assert (ctrl.confirmed.x, ctrl.confirmed.y) == (110, 95)
    assert ctrl.mock.device.position_mm == (110, 95)


def test_jog_refuses_negative_when_position_unknown(ctrl):
    assert not ctrl.jog(-10, 0)
    assert any("Konum bilinmiyor" in t for t in kinds(ctrl, LOG_WARN))


def test_jog_clamps_to_area(ctrl):
    ctrl.send_line("G28")
    assert ctrl.confirmed.homed
    assert ctrl.jog(1000, 0)
    assert ctrl.confirmed.x == 420
    assert not ctrl.jog(10, 0)             # kenarda: gidecek yer yok


def test_err_reported_with_text(ctrl):
    ctrl.send_line("G1 X500")
    assert any("ERR 4" in t and "alanı" in t for t in kinds(ctrl, LOG_ERR))
    assert ctrl.planned == ctrl.confirmed


def test_unsupported_command_warns(ctrl):
    ctrl.send_line("G21")
    assert any("G21" in t for t in kinds(ctrl, LOG_WARN))


def test_button_press_tracked(ctrl):
    ctrl.mock.press_button("pen")           # karttaki BTN2: kalemi indirir
    assert ctrl.confirmed.pen_down


def test_timeout_is_reported(ctrl, monkeypatch):
    ctrl.mock.device.mute_results = True
    ctrl.send_line("M3")
    item = ctrl.streamer.inflight
    assert item is not None
    monkeypatch.setattr(ctrl.streamer, "_clock", lambda: item.deadline + 1)
    ctrl.streamer.poll()
    assert any("Zaman aşımı" in t for _, t in ctrl.logs)


def test_timeout_scales_with_move_length(ctrl):
    short = ctrl._timeout_for("G1 X1 Y0 F1500")
    long_ = ctrl._timeout_for("G1 X300 Y400 F600")
    home = ctrl._timeout_for("G28")
    assert short < long_ < home
    assert home > 100                       # G28 en kötü durum ~100 s x 1,5


def test_main_window_smoke(qapp):
    from xyplotter.ui.main_window import MainWindow
    w = MainWindow(full_area_config())
    w.ctrl.connect_to(MOCK_PORT_NAME, transport=MockTransport(MockDevice(), threaded=False))
    assert w.connect_btn.text() == "Bağlantıyı kes"
    w.panel.findChild(QPushButton, "quick_G28").click()
    w.panel.findChild(QPushButton, "jog_xp").click()        # X+ 10 mm
    text = w.terminal.plain_text()
    assert "→ G28" in text and "✓" in text      # Sade görünüm: komut + sonuç tek satır
    assert w.ctrl.confirmed.x == 10
    w.close()
    assert not w.ctrl.connected


def test_theme_applies_and_arrow_images_exist(qapp):
    from pathlib import Path
    from xyplotter.ui.theme import apply_theme, build_qss
    qss = build_qss()
    assert "{" in qss and "{ACCENT}" not in qss        # tüm yer tutucular dolduruldu
    for line in qss.splitlines():
        if 'url("' in line:
            assert Path(line.split('url("')[1].split('")')[0]).is_file()
    apply_theme(qapp)
    from xyplotter.ui.theme import ACCENT
    assert ACCENT in qapp.styleSheet()


# ---------------------------------------------------------------- terminal
def _term(qapp):
    from xyplotter.ui.terminal import TerminalWidget
    return TerminalWidget()


def _lines(term):
    return [l.rstrip() for l in term.plain_text().splitlines()]


def test_terminal_simple_mode_one_line_per_command(qapp):
    from xyplotter import controller as c
    t = _term(qapp)
    t.append(c.LOG_SENT, "G1 X10 Y0 F1500")
    assert _lines(t)[-1].endswith(".")                 # cevap beklenirken nokta animasyonu
    for kind, text in ((c.LOG_ECHO, "G1 X10 Y0 F1500"), (c.LOG_INFO, "T=436 ms"), (c.LOG_OK, "ok")):
        t.append(kind, text)
    assert _lines(t) == ["→ G1 X10 Y0 F1500      ✓ 436 ms"]


def test_terminal_simple_mode_info_and_error(qapp):
    from xyplotter import controller as c
    t = _term(qapp)
    for kind, text in ((c.LOG_SENT, "M114"), (c.LOG_INFO, "X:1.00 Y:2.00"), (c.LOG_OK, "ok"),
                       (c.LOG_SENT, "G1 X500"),
                       (c.LOG_ERR, "ERR 4: Çalışma alanı dışında  ← G1 X500")):
        t.append(kind, text)
    lines = _lines(t)
    assert lines[0].startswith("→ M114") and lines[0].endswith("✓")
    assert lines[1].strip() == "X:1.00 Y:2.00"        # bilgi satırı altında, girintili
    assert lines[2].endswith("✗ ERR 4: Çalışma alanı dışında")
    assert "←" not in lines[2]                         # satır zaten solda yazıyor


def test_terminal_device_line_while_waiting(qapp):
    # Cevap beklenirken karttaki buton satırı gelirse bekleyen satır yine güncellenir.
    from xyplotter import controller as c
    t = _term(qapp)
    t.append(c.LOG_SENT, "G28")
    t.append(c.LOG_DEVICE, "M800")
    t.append(c.LOG_OK, "ok")
    lines = _lines(t)
    assert lines[0].startswith("→ G28") and lines[0].endswith("✓")
    assert lines[1].startswith("◆ M800")               # kartın komutu, kendi sonucunu bekliyor


def test_terminal_mode_switch_rerenders(qapp):
    from xyplotter import controller as c
    from xyplotter.ui.terminal import MODE_DETAIL, MODE_RAW, MODE_SIMPLE
    t = _term(qapp)
    for kind, text in ((c.LOG_SENT, "M3"), (c.LOG_ECHO, "M3"), (c.LOG_OK, "ok")):
        t.append(kind, text)
    t.set_mode(MODE_DETAIL)
    assert _lines(t) == ["→ M3", "  ok"]
    t.set_mode(MODE_RAW)
    assert _lines(t) == ["→ M3", "  M3", "  ok"]
    t.set_mode(MODE_SIMPLE)
    assert len(_lines(t)) == 1
    t.clear()
    assert t.plain_text() == ""


def test_terminal_waiting_dots_animate_and_show_elapsed(qapp):
    from xyplotter import controller as c
    t = _term(qapp)
    t.append(c.LOG_SENT, "G28")
    assert t._anim.isActive()
    frames = []
    for _ in range(4):
        frames.append(_lines(t)[-1].split("G28")[1].strip())
        t._animate()
    assert frames == [".", "..", "...", ".."]          # . .. ... .. gidip gelir
    t._pending.sent_at -= 12                          # 12 s önce gönderilmiş gibi
    t._animate()
    assert _lines(t)[-1].endswith("12 s")
    t.append(c.LOG_OK, "ok")
    assert not t._anim.isActive() and _lines(t) == ["→ G28                  ✓"]


def test_terminal_animation_does_not_overwrite_later_lines(qapp):
    # Hata (kullanıcı testi): animasyon karesi satırı yeniden yazınca imleç
    # satır sonuna kayıyordu; altına uyarı gelince imleç uyarıya atlıyor,
    # sonraki kare uyarının üstüne yazıyordu: G28 iki kez görünüyor, uyarı yok oluyordu.
    from xyplotter import controller as c
    t = _term(qapp)
    t.append(c.LOG_SENT, "G28")
    t._animate()
    t.append(c.LOG_WARN, "Sıfırlama (G28) sürüyor; bitince tekrar deneyin")
    t._animate()
    t._animate()
    t.append(c.LOG_WARN, "Sıfırlama (G28) sürüyor; bitince tekrar deneyin")
    t._animate()
    t.append(c.LOG_OK, "ok")
    assert _lines(t) == ["→ G28                  ✓",
                         "! Sıfırlama (G28) sürüyor; bitince tekrar deneyin  (×2)"]


def test_terminal_device_commands_one_line_each(qapp):
    # M800 demosu / kart butonları: "◆ T=..", "◆ ok" ayrı satırlar değil, komut başına tek satır.
    from xyplotter import controller as c
    t = _term(qapp)
    for kind, text in ((c.LOG_SENT, "M800"), (c.LOG_INFO, "DEMO"), (c.LOG_OK, "ok"),
                       (c.LOG_DEVICE, "G0 X5 Y5"), (c.LOG_DEVICE, "T=192 ms"), (c.LOG_DEVICE, "ok"),
                       (c.LOG_DEVICE, "M3"), (c.LOG_DEVICE, "ok"),
                       (c.LOG_DEVICE, "G1 X999"), (c.LOG_DEVICE, "ERR 4"),
                       (c.LOG_DEVICE, "DEMO hata")):
        t.append(kind, text)
    lines = _lines(t)
    assert lines[0].startswith("→ M800") and lines[1].strip() == "DEMO"
    from xyplotter.ui.terminal import RESULT_COLUMN
    assert lines[2] == "◆ " + "G0 X5 Y5".ljust(RESULT_COLUMN) + " ✓ 192 ms"
    assert lines[3] == "◆ " + "M3".ljust(RESULT_COLUMN) + " ✓"
    assert lines[4].startswith("◆ G1 X999") and "✗ ERR 4:" in lines[4]
    assert lines[5] == "◆ DEMO hata"
    assert not t._anim.isActive()


def test_terminal_abandon_pending_stops_animation(qapp):
    from xyplotter import controller as c
    t = _term(qapp)
    t.append(c.LOG_SENT, "G28")
    t.abandon_pending()
    assert not t._anim.isActive() and _lines(t)[-1].endswith("…")
    t._rerender()                                     # yeniden çizilince de bekliyor görünmez
    assert not t._anim.isActive() and _lines(t)[-1].endswith("…")


def test_terminal_collapses_repeated_warnings(qapp):
    from xyplotter import controller as c
    t = _term(qapp)
    for _ in range(4):
        t.append(c.LOG_WARN, "Çalışma alanının kenarındasınız")
    t.append(c.LOG_WARN, "başka")
    assert _lines(t) == ["! Çalışma alanının kenarındasınız  (×4)", "! başka"]


def test_terminal_single_spaces_stay_breakable(qapp):
    # Tek boşluklar bölünmez boşluğa çevrilmemeli; yoksa satır kelime ortasından kırılır.
    from xyplotter.ui.terminal import _span
    html = _span("! X 0–420, Y 0–360 mm)", "#000")
    assert "X 0–420, Y 0–360 mm)" in html
    assert _span("    girinti", "#000").count("&nbsp;") == 4


def test_jog_refused_while_homing(ctrl):
    ctrl.mock.device.mute_results = True              # G28 cevabı gelmesin: sürüyor say
    ctrl.send_line("G28")
    assert not ctrl.jog(10, 0)
    assert any("G28" in t and "sürüyor" in t for t in kinds(ctrl, LOG_WARN))


def test_jog_queue_is_limited(ctrl):
    ctrl.set_position(100, 100)
    ctrl.mock.device.mute_results = True              # hareketler bitmesin
    assert ctrl.jog(10, 0)                            # çalışıyor
    assert ctrl.jog(10, 0)                            # sırada bekliyor
    assert not ctrl.jog(10, 0)                        # fazlası birikmez
    assert any("sıraya" in t for t in kinds(ctrl, LOG_WARN))


def test_terminal_send_button_needs_text(qapp):
    from xyplotter.ui.terminal import TerminalWidget
    t = TerminalWidget()
    t.set_input_enabled(True)
    got = []
    t.send_requested.connect(got.append)
    assert not t.send_btn.isEnabled() and t.send_btn.text() == ""     # dosyanın Gönder'iyle karışmasın
    t.input.setText("M114")
    t.send_btn.click()
    assert got == ["M114"] and not t.send_btn.isEnabled()
    t.input.setText("M3")
    t.set_input_enabled(False)
    assert not t.send_btn.isEnabled()


def test_dark_theme_switch_repaints(qapp, monkeypatch):
    from PySide6.QtWidgets import QToolButton
    from xyplotter.ui import theme
    from xyplotter.ui.icons import bind_icon
    from xyplotter.ui.main_window import MainWindow
    saved = []
    monkeypatch.setattr(theme, "save_mode", saved.append)   # kullanıcının ayarına yazma
    theme.apply_theme(qapp, theme.LIGHT)
    btn = QToolButton()
    bind_icon(btn, "house", 18)
    before = btn.icon().cacheKey()
    w = MainWindow(full_area_config())
    assert w.theme_action.text() == "Koyu temaya geç"
    w.toggle_theme()
    try:
        assert theme.current_name() == theme.DARK and saved == [theme.DARK]
        assert theme.PALETTES[theme.DARK].bg in qapp.styleSheet()
        assert btn.icon().cacheKey() != before        # ikon yeni renkle boyandı
        assert w.theme_action.text() == "Açık temaya geç"
        w.terminal.append("warn", "deneme")             # terminal koyu renklerle çizer
        assert w.terminal.plain_text().endswith("! deneme")
    finally:
        w.toggle_theme()
        w.close()
    assert theme.current_name() == theme.LIGHT


def test_connect_survives_arduino_style_reset(qapp):
    # Uno gibi port açılınca resetlenen kart: ilk M114'ü kaçırır, açılış
    # mesajını basar. Uygulama M114'ü tekrar göndermeli, zaman aşımı olmamalı.
    from xyplotter.controller import PlotterController

    class LossyTransport(MockTransport):
        """İlk satırı yutar (bootloader), sonra açılış mesajı basar."""
        def __init__(self):
            super().__init__(MockDevice(), threaded=False, banner_on_open=False)
            self.swallowed = False

        def write(self, data: bytes) -> None:
            if not self.swallowed:
                self.swallowed = True
                self.device.power_on()             # reset: açılış mesajı basılır
                return
            super().write(data)

    c = PlotterController(full_area_config())
    logs = []
    c.log.connect(lambda k, t: logs.append((k, t)))
    c.connect_to(MOCK_PORT_NAME, transport=LossyTransport())
    assert any("tekrar gönderildi" in t for _, t in logs)
    assert not c._syncing                        # M114 cevabı geldi
    assert c.streamer.state.value == "hazır"
    c.disconnect()
