"""
remote/server.py - telefondan çizim göndermek için küçük web sunucusu.

Uygulama açıkken aynı ağdaki bir telefon QR kodundaki adresi açar; sayfa
(static/index.html) fotoğrafı ya da elle çizimi telefonda çizgilere çevirir ve
sadece mm cinsinden yolları buraya yollar. Görüntü işleme telefonda yapıldığı
için masaüstüne ağır bir kütüphane eklenmedi.

Güvenlik: adres rastgele bir anahtar (k) taşır; anahtarı olmayan istek
reddedilir. Gelen çizim doğrudan makineye gitmez, Çizim sayfasına eklenir ve
gönderim yine masaüstünden onaylanır.

Bilgisayardan resim: masaüstünde "Aç" ile seçilen resim offer_image ile burada
tutulur, aynı sayfa bilgisayarın tarayıcısında local_url(image=True) adresiyle
açılır ve resmi /api/image'dan alır. Dönüşüm telefondakiyle aynı koddur.

Sunucu ayrı bir thread'de çalışır; Qt sinyalleri ana thread'e kuyrukla geçer.
"""
from __future__ import annotations

import json
import math
import secrets
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from typing import Callable, Optional
from urllib.parse import quote

from PySide6.QtCore import QObject, Signal

DEFAULT_PORT = 8765
MAX_BODY = 4 * 1024 * 1024           # 4 MB JSON
MAX_PATHS = 20000
MAX_POINTS = 300000
NAME_MAX = 40
MAX_IMAGE = 30 * 1024 * 1024          # bilgisayardan açılan resim
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
               ".bmp": "image/bmp", ".webp": "image/webp", ".gif": "image/gif"}

Paths = list[list[tuple[float, float]]]


class DrawingError(ValueError):
    pass


def parse_drawing(body: bytes, width: float, height: float) -> tuple[str, Paths]:
    """İstek gövdesini doğrula: {"name": str, "paths": [[[x, y], ...], ...]} (mm).

    Alan dışındaki noktalar kenara kırpılır; tek noktalık yollar atılır."""
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise DrawingError("JSON okunamadı") from e
    if not isinstance(data, dict) or not isinstance(data.get("paths"), list):
        raise DrawingError("'paths' listesi yok")
    name = str(data.get("name") or "Telefon")[:NAME_MAX].strip() or "Telefon"
    raw = data["paths"]
    if len(raw) > MAX_PATHS:
        raise DrawingError(f"En çok {MAX_PATHS} yol gönderilebilir")
    paths: Paths = []
    total = 0
    for path in raw:
        if not isinstance(path, list):
            raise DrawingError("Yol bir nokta listesi olmalı")
        pts: list[tuple[float, float]] = []
        for p in path:
            if (not isinstance(p, list) or len(p) != 2
                    or not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in p)
                    or not all(math.isfinite(v) for v in p)):
                raise DrawingError("Nokta [x, y] sayı çifti olmalı")
            x = min(max(float(p[0]), 0.0), width)
            y = min(max(float(p[1]), 0.0), height)
            pts.append((round(x, 2), round(y, 2)))
        total += len(pts)
        if total > MAX_POINTS:
            raise DrawingError(f"En çok {MAX_POINTS} nokta gönderilebilir")
        if len(pts) > 1:
            paths.append(pts)
    if not paths:
        raise DrawingError("Çizilecek yol yok")
    return name, paths


def estimate_paths(paths: Paths, cfg) -> dict:
    """Yollar Çizim sayfasından gönderilseydi ne kadar sürerdi: aynı G-code
    üretimi ve aynı süre hesabı (Qt'siz, sunucu thread'inde çalışabilir)."""
    from ..gcode.drawing import Group, generate
    from ..gcode.program import load_program
    g = generate([Group(tuple(tuple(p) for p in paths))], cfg, tolerance=cfg.draw.tolerance_mm)
    program = load_program(g.text, cfg)
    return {"seconds": round(program.total_time, 1), "lines": len(program.lines),
            "paths": g.paths}


def lan_address() -> str:
    """Bu bilgisayarın yerel ağdaki IP'si. UDP connect paket göndermez, sadece
    hangi arayüzden çıkılacağını seçtirir."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            ip = s.getsockname()[0]
            if not ip.startswith("127."):
                return ip
    except OSError:
        pass
    try:
        return socket.gethostbyname(socket.gethostname())
    except OSError:
        return "127.0.0.1"


def page_html() -> bytes:
    return resources.files(__package__).joinpath("static/index.html").read_bytes()


class RemoteServer(QObject):
    """Telefon sayfasını sunar, gelen çizimi drawing_received ile bildirir."""

    drawing_received = Signal(str, object)   # (ad, Paths)
    running_changed = Signal(bool)
    error = Signal(str)

    def __init__(self, area: tuple[float, float],
                 status: Optional[Callable[[], dict]] = None,
                 machine: Optional[dict] = None,
                 estimate: Optional[Callable[[Paths], dict]] = None, parent=None) -> None:
        super().__init__(parent)
        self.area = area
        self.status = status or (lambda: {})
        self.machine = machine or {}          # telefonun yerel süre tahmini için hızlar
        # Yolların kesin süresi. Sunucu thread'inde çağrılır: Qt'ye dokunmamalı.
        self.estimate = estimate
        self.token = secrets.token_urlsafe(9)
        self._httpd: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None
        self.host = ""
        self.port = 0
        self._image: Optional[tuple[str, bytes, str]] = None   # (ad, bayt, tür)
        self.image_seq = 0

    @property
    def running(self) -> bool:
        return self._httpd is not None

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}/?k={self.token}" if self.running else ""

    def local_url(self, image: bool = False) -> str:
        """Aynı bilgisayarın tarayıcısı için adres; image: sayfa sunulan resmi açar."""
        if not self.running:
            return ""
        url = f"http://127.0.0.1:{self.port}/?k={self.token}"
        return url + f"&img={self.image_seq}" if image else url

    def offer_image(self, name: str, data: bytes) -> None:
        """Sayfanın /api/image ile alacağı resmi ayarla (son seçilen geçerli)."""
        ctype = IMAGE_TYPES.get(("." + name.rsplit(".", 1)[-1].lower()) if "." in name else "")
        if ctype is None:
            raise ValueError("Desteklenmeyen resim türü (PNG, JPG, BMP, WEBP, GIF)")
        if not data or len(data) > MAX_IMAGE:
            raise ValueError(f"Resim boş ya da {MAX_IMAGE // (1024 * 1024)} MB'tan büyük")
        self._image = (name, bytes(data), ctype)
        self.image_seq += 1

    def start(self, port: int = DEFAULT_PORT, bind: str = "0.0.0.0") -> bool:
        if self.running:
            return True
        handler = _make_handler(self)
        httpd = None
        for p in (port, 0):                   # port doluysa boş bir tane al
            try:
                httpd = ThreadingHTTPServer((bind, p), handler)
                break
            except OSError as e:
                last = e
        if httpd is None:
            self.error.emit(f"Sunucu açılamadı: {last}")
            return False
        httpd.daemon_threads = True
        self._httpd = httpd
        self.port = httpd.server_address[1]
        self.host = "127.0.0.1" if bind.startswith("127.") else lan_address()
        self._thread = threading.Thread(target=httpd.serve_forever, name="remote-http",
                                        daemon=True)
        self._thread.start()
        self.running_changed.emit(True)
        return True

    def stop(self) -> None:
        if self._httpd is None:
            return
        self._httpd.shutdown()
        self._httpd.server_close()
        self._httpd = None
        if self._thread:
            self._thread.join(timeout=2)
        self._thread = None
        self.running_changed.emit(False)

    def new_token(self) -> None:
        """Adresi değiştir: eski QR'ı bilen telefonlar artık gönderemez."""
        self.token = secrets.token_urlsafe(9)


def _make_handler(server: RemoteServer):
    class Handler(BaseHTTPRequestHandler):
        server_version = "XYPlotter"
        protocol_version = "HTTP/1.1"

        def log_message(self, *_args) -> None:     # konsola yazma (exe'de konsol yok)
            pass

        def _send(self, code: int, body: bytes, ctype: str = "application/json") -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, obj: dict) -> None:
            self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

        def _authorized(self) -> bool:
            key = self.headers.get("X-Key", "")
            if not key and "?" in self.path:
                from urllib.parse import parse_qs, urlsplit
                key = parse_qs(urlsplit(self.path).query).get("k", [""])[0]
            return secrets.compare_digest(key, server.token)

        def do_GET(self) -> None:  # noqa: N802 (http.server adı)
            route = self.path.split("?", 1)[0]
            if route == "/favicon.ico":
                self._send(404, b"", "text/plain")
                return
            if not self._authorized():
                self._send(403, "Geçersiz adres: masaüstündeki QR kodu yeniden okutun."
                           .encode("utf-8"), "text/plain; charset=utf-8")
                return
            if route == "/":
                self._send(200, page_html(), "text/html; charset=utf-8")
            elif route == "/api/info":
                w, h = server.area
                self._json(200, {"area": {"w": w, "h": h}, "machine": server.machine,
                                 **server.status()})
            elif route == "/api/image":
                image = server._image
                if image is None:
                    self._json(404, {"error": "Resim yok"})
                    return
                name, data, ctype = image
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("X-Name", quote(name, safe=""))   # başlıkta yalnız ASCII
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(data)
            else:
                self._send(404, b"", "text/plain")

        def do_POST(self) -> None:  # noqa: N802 (http.server adı)
            route = self.path.split("?", 1)[0]
            if route not in ("/api/drawing", "/api/estimate") or (
                    route == "/api/estimate" and server.estimate is None):
                self._send(404, b"", "text/plain")
                return
            if not self._authorized():
                self._json(403, {"error": "Geçersiz anahtar"})
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                size = -1
            if size <= 0 or size > MAX_BODY:
                self._json(413, {"error": "Çizim çok büyük"})
                self.close_connection = True
                return
            body = self.rfile.read(size)
            try:
                name, paths = parse_drawing(body, *server.area)
            except DrawingError as e:
                self._json(400, {"error": str(e)})
                return
            if route == "/api/estimate":
                try:
                    self._json(200, server.estimate(paths))
                except Exception as e:                      # noqa: BLE001 (telefona bildir)
                    self._json(500, {"error": f"Süre hesaplanamadı: {e}"})
                return
            server.drawing_received.emit(name, paths)
            self._json(200, {"ok": True, "paths": len(paths),
                             "points": sum(len(p) for p in paths)})

    return Handler


__all__ = ["DEFAULT_PORT", "DrawingError", "IMAGE_TYPES", "RemoteServer", "estimate_paths", "lan_address", "page_html",
           "parse_drawing"]
