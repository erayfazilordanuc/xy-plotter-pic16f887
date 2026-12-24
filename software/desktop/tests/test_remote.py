"""Telefondan gönderme: istek doğrulama, sunucu, Group şekli, hızlı yol sıralama."""
import json
import os
import random
import time
import urllib.error
import urllib.parse
import urllib.request

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from fullarea import full_area_config  # noqa: E402
from xyplotter.config import MachineConfig  # noqa: E402
from xyplotter.gcode import drawing  # noqa: E402
from xyplotter.gcode.drawing import Group, Path, generate, keep_inside  # noqa: E402
from xyplotter.gcode.program import load_program  # noqa: E402
from xyplotter.remote import DrawingError, RemoteServer, estimate_paths, parse_drawing  # noqa: E402

CFG = full_area_config()      # gönderim mekaniği; A4 + kenar payı ayrı sınanır
W, H = CFG.area.width_mm, CFG.area.height_mm


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def body(obj) -> bytes:
    return json.dumps(obj).encode()


# ------------------------------------------------------------------ doğrulama
def test_parse_valid_and_clamped():
    name, paths = parse_drawing(body({"name": "kedi", "paths": [[[1, 2], [500, -3]], [[5, 5]]]}),
                                W, H)
    assert name == "kedi"
    assert paths == [[(1.0, 2.0), (W, 0.0)]]          # kırpıldı, tek noktalı yol atıldı


@pytest.mark.parametrize("raw", [
    b"not json",
    body({"paths": "x"}),
    body({"paths": [[[1, "a"], [2, 2]]]}),
    body({"paths": [[[1, True], [2, 2]]]}),
    body({"paths": [[[1, 2, 3], [2, 2]]]}),
    b'{"paths": [[[1, NaN], [2, 2]]]}',
    body({"paths": [[[1, 1]]]}),                      # çizilecek yol yok
])
def test_parse_rejects(raw):
    with pytest.raises(DrawingError):
        parse_drawing(raw, W, H)


def test_parse_name_default_and_limit():
    name, _ = parse_drawing(body({"name": "", "paths": [[[0, 0], [1, 1]]]}), W, H)
    assert name == "Telefon"
    name, _ = parse_drawing(body({"name": "x" * 100, "paths": [[[0, 0], [1, 1]]]}), W, H)
    assert len(name) == 40


# ------------------------------------------------------------------ sunucu
@pytest.fixture
def server(qapp):
    s = RemoteServer((W, H), status=lambda: {"connected": True, "state": "hazır", "busy": False},
                     machine={"feed": 1500.0}, estimate=lambda paths: estimate_paths(paths, CFG))
    assert s.start(port=0, bind="127.0.0.1")
    yield s
    s.stop()


def request(url, data=None, key=None):
    req = urllib.request.Request(url, data=data, method="POST" if data is not None else "GET")
    if key:
        req.add_header("X-Key", key)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_server_requires_key(server):
    base = f"http://127.0.0.1:{server.port}"
    assert request(base + "/")[0] == 403
    assert request(base + "/?k=yanlis")[0] == 403
    code, page = request(server.url)
    assert code == 200 and b"XY Plotter" in page
    code, info = request(base + "/api/info", key=server.token)
    assert code == 200
    assert json.loads(info) == {"area": {"w": W, "h": H}, "machine": {"feed": 1500.0},
                                "connected": True, "state": "hazır", "busy": False}
    assert request(base + "/api/drawing", body({"paths": [[[0, 0], [1, 1]]]}), "yanlis")[0] == 403


def test_server_delivers_drawing(server, qapp):
    got = []
    server.drawing_received.connect(lambda name, paths: got.append((name, paths)))
    url = f"http://127.0.0.1:{server.port}/api/drawing"
    code, reply = request(url, body({"name": "ev", "paths": [[[10, 10], [20, 30], [40, 10]]]}),
                          server.token)
    assert code == 200 and json.loads(reply) == {"ok": True, "paths": 1, "points": 3}
    end = time.time() + 3
    while not got and time.time() < end:
        qapp.processEvents()
    assert got == [("ev", [[(10.0, 10.0), (20.0, 30.0), (40.0, 10.0)]])]
    code, reply = request(url, b"{}", server.token)
    assert code == 400 and "paths" in json.loads(reply)["error"]


def test_estimate_matches_draw_page(server):
    paths = [[[10, 10], [110, 10]], [[10, 20], [110, 20]]]
    code, reply = request(f"http://127.0.0.1:{server.port}/api/estimate", body({"paths": paths}),
                          server.token)
    r = json.loads(reply)
    assert code == 200 and r["paths"] == 2
    group = Group((((10.0, 10.0), (110.0, 10.0)), ((10.0, 20.0), (110.0, 20.0))))
    expected = load_program(generate([group], CFG).text, CFG)
    assert r["seconds"] == pytest.approx(expected.total_time, abs=0.1)
    assert request(f"http://127.0.0.1:{server.port}/api/estimate", body({"paths": paths}),
                   "yanlis")[0] == 403


def test_estimate_off_without_callback(qapp):
    s = RemoteServer((W, H))
    assert s.start(port=0, bind="127.0.0.1")
    try:
        assert request(f"http://127.0.0.1:{s.port}/api/estimate",
                       body({"paths": [[[0, 0], [1, 1]]]}), s.token)[0] == 404
    finally:
        s.stop()


def test_new_token_invalidates_old(server):
    old = server.url
    server.new_token()
    assert request(old)[0] == 403
    assert request(server.url)[0] == 200


def test_server_serves_the_image_opened_on_the_pc(server):
    """Masaüstünde 'Aç' ile seçilen resim: sayfa onu /api/image'dan alır."""
    base = f"http://127.0.0.1:{server.port}"
    assert request(base + "/api/image", key=server.token)[0] == 404        # henüz resim yok
    assert "img=" not in server.local_url() and server.local_url().startswith("http://127.0.0.1:")
    data = b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 10
    server.offer_image("gül çizimi.png", data)
    assert server.local_url(image=True).endswith(f"&img={server.image_seq}")
    assert request(base + "/api/image")[0] == 403                           # anahtarsız
    req = urllib.request.Request(base + "/api/image", headers={"X-Key": server.token})
    with urllib.request.urlopen(req, timeout=5) as r:
        assert r.read() == data and r.headers["Content-Type"] == "image/png"
        assert urllib.parse.unquote(r.headers["X-Name"]) == "gül çizimi.png"
    code, page = request(server.local_url(image=True))
    assert code == 200 and b"loadOffered" in page
    with pytest.raises(ValueError):
        server.offer_image("not.txt", b"abc")
    with pytest.raises(ValueError):
        server.offer_image("bos.jpg", b"")


def test_opening_an_image_on_the_pc_opens_the_page_in_the_browser(qapp, tmp_path, monkeypatch):
    from xyplotter.ui import main_window
    from xyplotter.ui.main_window import MainWindow
    opened = []
    monkeypatch.setattr(main_window.QDesktopServices, "openUrl", lambda url: opened.append(url))
    w = MainWindow(CFG)
    start = w.remote.start
    monkeypatch.setattr(w.remote, "start", lambda: start(port=0, bind="127.0.0.1"))
    img = tmp_path / "foto.JPG"
    img.write_bytes(b"\xff\xd8\xff" + b"0" * 100)
    try:
        assert w.job_panel.open_path(img)                  # Aç ve sürükle-bırak aynı yoldan
        assert len(opened) == 1 and opened[0].toString() == w.remote.local_url(image=True)
        assert w.remote._image == ("foto.JPG", img.read_bytes(), "image/jpeg")
        assert w.job_panel.program is None                 # G-code olarak açılmadı
    finally:
        w.remote.stop()
        w.close()


def test_stop_and_restart(qapp):
    s = RemoteServer((W, H))
    assert s.start(port=0, bind="127.0.0.1")
    port = s.port
    s.stop()
    assert not s.running and s.url == ""
    with pytest.raises(OSError):
        urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=1)


# ------------------------------------------------------------------ çizim
def test_group_moves_scales_and_generates():
    g = Group((((0.0, 0.0), (10.0, 0.0)), ((0.0, 5.0), (10.0, 5.0), (10.0, 15.0))), "foto")
    assert g.bounds == (0.0, 0.0, 10.0, 15.0)
    assert g.moved(5, 5).bounds == (5.0, 5.0, 15.0, 20.0)
    assert g.scaled(2, 0, 0).bounds == (0.0, 0.0, 20.0, 30.0)
    assert keep_inside(g.moved(-3, 0), CFG).bounds[0] == pytest.approx(0.0)
    program = load_program(generate([g.moved(50, 50)], CFG).text, CFG)
    assert program.ok


def test_grid_order_matches_simple_order(monkeypatch):
    random.seed(7)
    paths = []
    for _ in range(400):
        a = (random.randint(0, 30) * 4.0, random.randint(0, 30) * 4.0)     # bol eşit uzaklık
        b = (random.randint(0, 30) * 4.0, random.randint(0, 30) * 4.0)
        paths.append(Path((a, b)))
    paths.append(Path(((13.0, 10.0), (10.0, 13.0)), circle=(10.0, 10.0, 3.0)))
    fast = drawing.order_paths(paths)
    monkeypatch.setattr(drawing, "GRID_ORDER_MIN", 10 ** 9)
    slow = drawing.order_paths(paths)
    assert [(id(p), k) for p, k in fast] == [(id(p), k) for p, k in slow]
