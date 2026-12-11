"""
transport/mock.py - sahte cihaza (mock_device.MockDevice) bağlanan sanal port.

İki çalışma biçimi var:
  * threaded=True  (uygulamada "Sanal cihaz"): cihaz kendi thread'inde çalışır,
    hareketler gerçek süreleri kadar (time_scale ile ölçeklenmiş) sürer.
    Seri port gibi davranır: write() hemen döner, cevap sonra gelir.
  * threaded=False (birim testleri): write() cihazı hemen çalıştırır ve cevap
    write() dönmeden gelir. Testler böylece belirlenimci (deterministic) olur,
    thread ya da bekleme gerekmez.
"""
from __future__ import annotations

import threading
from typing import Optional

from ..mock_device import MockDevice
from .base import Transport

MOCK_PORT_NAME = "SANAL"       # port listesinde gösterilen ad


class MockTransport(Transport):
    def __init__(self, device: Optional[MockDevice] = None, threaded: bool = True,
                 banner_on_open: bool = True) -> None:
        super().__init__()
        self.device = device or MockDevice(time_scale=1.0 if threaded else 0.0)
        self.threaded = threaded
        self.banner_on_open = banner_on_open
        self._open = False
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._worker: Optional[threading.Thread] = None

    @property
    def name(self) -> str:
        return "Sanal cihaz (firmware B12 taklidi)"

    @property
    def is_open(self) -> bool:
        return self._open

    def open(self) -> None:
        self.device.on_output = self._emit_bytes
        self._open = True
        self._stop.clear()
        if self.banner_on_open:
            # Gerçek kartta port açmak PIC'i resetlemez (doğrulanmadı: USB-TTL'nin
            # DTR'si MCLR'ye bağlı değilse). Sanal cihazda açılış mesajını
            # göstermek, uygulamanın bu mesajı işleyişini denemek için yararlı.
            # Cihaz thread'i başlamadan önce: durum sıfırlanırken thread çalışmasın.
            self.device.power_on(emit=True)
        if self.threaded:
            self._worker = threading.Thread(target=self._run, name="mock-device", daemon=True)
            self._worker.start()

    def close(self) -> None:
        if not self._open:
            return
        self._open = False
        self._stop.set()
        self._wake.set()
        if self._worker is not None and self._worker is not threading.current_thread():
            self._worker.join(timeout=2.0)
        self.device.on_output = None
        self._emit_closed("Bağlantı kapatıldı")

    def write(self, data: bytes) -> None:
        if not self._open:
            return
        if self.threaded:
            self.device.rx_isr(data)
            self._wake.set()
        else:
            # Boştaki firmware gelen her baytı hemen işler; tampon dolmaz.
            for b in data:
                self.device.rx_isr(bytes([b]))
                self.device.run_until_idle()

    def press_button(self, which: str) -> None:
        """Karttaki butona basmayı taklit et (testler ve deneme için)."""
        self.device.press_button(which)
        if self.threaded:
            self._wake.set()
        else:
            self.device.run_until_idle()

    def _run(self) -> None:
        while not self._stop.is_set():
            if not self.device.step():
                self._wake.wait(timeout=0.05)
                self._wake.clear()
