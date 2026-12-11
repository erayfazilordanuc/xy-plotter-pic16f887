"""
transport paketi - bayt taşıyan bağlantılar (seri port, sanal cihaz).

Protokolden habersizdir; yalnızca bayt gönderir ve alır. Okuma ayrı thread'de
yapılır, arayüzü kilitlemez.
"""
from .base import Transport
from .mock import MOCK_PORT_NAME, MockTransport
from .serial_port import PortInfo, SerialTransport, list_serial_ports

__all__ = ["MOCK_PORT_NAME", "MockTransport", "PortInfo", "SerialTransport", "Transport",
           "list_serial_ports"]
