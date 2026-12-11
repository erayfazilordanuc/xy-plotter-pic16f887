"""
transport/base.py - bayt taşıyan bağlantıların ortak arayüzü.

Bu katman protokolü bilmez: yalnızca bayt yazar ve gelen baytları bildirir.
Satır, echo, "ok" gibi kavramlar protocol modülündedir.

Gerçeklemeler:
  * SerialTransport : USB-TTL ve HC-05 gibi COM portu olarak görünen her şey
  * MockTransport   : bilgisayardaki sahte firmware (donanım olmadan test)
  * (ileride) BLE   : HM-10 gibi BLE modülleri Windows'ta COM portu olarak
                      görünmez; aynı arayüzle ayrı bir sınıf yazılabilir.

Okuma ayrı bir thread'de yapılır, böylece arayüz kilitlenmez. Callback'ler o
thread'den çağrılır. Arayüz tarafı (controller.py) bunları Qt sinyaliyle ana
thread'e taşır.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Callable, Optional

BytesCallback = Callable[[bytes], None]
TextCallback = Callable[[str], None]


class Transport(ABC):
    """Bir bayt bağlantısı. Kullanım:

        t = SerialTransport("COM5", 9600)
        t.on_bytes = lambda data: ...      # okuma thread'inden çağrılır
        t.on_closed = lambda reason: ...   # bağlantı koptuğunda (sebep metniyle)
        t.open()
        t.write(b"M114\\r")
        t.close()
    """

    def __init__(self) -> None:
        self.on_bytes: Optional[BytesCallback] = None
        self.on_closed: Optional[TextCallback] = None

    @property
    @abstractmethod
    def name(self) -> str:
        """Kullanıcıya gösterilecek ad ("COM5 @ 9600")."""

    @property
    @abstractmethod
    def is_open(self) -> bool: ...

    @abstractmethod
    def open(self) -> None:
        """Bağlantıyı aç. Açılamazsa OSError (ya da alt sınıfı) atar."""

    @abstractmethod
    def close(self) -> None:
        """Bağlantıyı kapat. Zaten kapalıysa bir şey yapmaz."""

    @abstractmethod
    def write(self, data: bytes) -> None:
        """Baytları gönder. Çağıranı bekletmez (yazma kuyruğa alınır)."""

    # Alt sınıflar için yardımcılar -------------------------------------------
    def _emit_bytes(self, data: bytes) -> None:
        if self.on_bytes and data:
            self.on_bytes(data)

    def _emit_closed(self, reason: str) -> None:
        if self.on_closed:
            self.on_closed(reason)
