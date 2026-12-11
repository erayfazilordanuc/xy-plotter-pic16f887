"""
transport/serial_port.py - pyserial ile gerçek seri port.

İki thread çalışır:
  * okuma thread'i: porttan gelen baytları on_bytes ile bildirir
  * yazma thread'i: write() ile kuyruğa konan baytları porta yazar

Neden yazma için de thread: USB-TTL çıkarılırsa ya da sürücü takılırsa
serial.write() bir süre bekleyebilir. Arayüz thread'i bu sırada donmasın.
"""
from __future__ import annotations

import queue
import threading
from dataclasses import dataclass

import serial
from serial.tools import list_ports

from .base import Transport


@dataclass(frozen=True)
class PortInfo:
    device: str          # "COM5"
    description: str     # "USB-SERIAL CH340 (COM5)"

    @property
    def label(self) -> str:
        return f"{self.device} - {self.description}" if self.description else self.device


def list_serial_ports() -> list[PortInfo]:
    """Bilgisayardaki seri portları listele (COM numarasına göre sıralı)."""
    ports = [PortInfo(p.device, p.description or "") for p in list_ports.comports()]

    def key(p: PortInfo) -> tuple[int, str]:
        digits = "".join(ch for ch in p.device if ch.isdigit())
        return (int(digits) if digits else 9999, p.device)

    return sorted(ports, key=key)


class SerialTransport(Transport):
    _STOP = object()     # yazma kuyruğuna konunca yazma thread'i biter

    def __init__(self, port: str, baud: int = 9600) -> None:
        super().__init__()
        self.port = port
        self.baud = baud
        self._ser: serial.Serial | None = None
        self._tx: queue.Queue = queue.Queue()
        self._reader: threading.Thread | None = None
        self._writer: threading.Thread | None = None
        self._closing = threading.Event()

    @property
    def name(self) -> str:
        return f"{self.port} @ {self.baud}"

    @property
    def is_open(self) -> bool:
        return self._ser is not None and self._ser.is_open

    def open(self) -> None:
        # 8N1 ve akış kontrolü yok: firmware'in ayarı (docs/protocol.md §1).
        # timeout=0.05: okuma thread'i en geç 50 ms'de bir kapanma isteğine bakar.
        self._ser = serial.Serial(self.port, self.baud, bytesize=8, parity="N",
                                  stopbits=1, timeout=0.05, write_timeout=2)
        self._ser.reset_input_buffer()
        self._closing.clear()
        self._tx = queue.Queue()
        self._reader = threading.Thread(target=self._read_loop, name="serial-rx", daemon=True)
        self._writer = threading.Thread(target=self._write_loop, name="serial-tx", daemon=True)
        self._reader.start()
        self._writer.start()

    def close(self) -> None:
        self._shutdown(reason=None)

    def write(self, data: bytes) -> None:
        if self.is_open:
            self._tx.put(data)

    # ----------------------------------------------------------------------
    def _read_loop(self) -> None:
        ser = self._ser
        while not self._closing.is_set() and ser is not None:
            try:
                data = ser.read(ser.in_waiting or 1)   # en az 1 bayt ya da 50 ms bekle
            except (serial.SerialException, OSError) as exc:
                self._shutdown(reason=f"Seri port hatası: {exc}")
                return
            if data:
                self._emit_bytes(data)

    def _write_loop(self) -> None:
        while True:
            item = self._tx.get()
            if item is self._STOP:
                return
            try:
                assert self._ser is not None
                self._ser.write(item)
                self._ser.flush()
            except (serial.SerialException, OSError, AssertionError) as exc:
                self._shutdown(reason=f"Seri porta yazılamadı: {exc}")
                return

    def _shutdown(self, reason: str | None) -> None:
        if self._closing.is_set():
            return
        self._closing.set()
        self._tx.put(self._STOP)
        ser, self._ser = self._ser, None
        if ser is not None:
            try:
                ser.close()
            except (serial.SerialException, OSError):
                pass
        current = threading.current_thread()
        for th in (self._reader, self._writer):
            if th is not None and th is not current:
                th.join(timeout=1.0)
        self._emit_closed(reason or "Bağlantı kapatıldı")
