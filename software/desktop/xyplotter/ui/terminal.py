"""
ui/terminal.py - ham terminal: komut yazıp cevabı görme.

Her kayıt türü farklı renkte gösterilir: gönderilen satır, echo, bilgi satırı,
ok, ERR, cihazdan kendiliğinden gelen satırlar (butonlar, açılış mesajı) ve
uygulamanın kendi mesajları. Echo varsayılan olarak gizli: her satırın iki
kez görünmesi okumayı zorlaştırıyor. İstenirse "Echo'yu göster" ile açılır.
"""
from __future__ import annotations

import html

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QKeyEvent
from PySide6.QtWidgets import (QCheckBox, QHBoxLayout, QLineEdit, QPlainTextEdit,
                               QPushButton, QVBoxLayout, QWidget)

from .. import controller as c
from ..protocol import SAFE_LINE_MAX

# tür -> (önek, renk, kalın mı)
_STYLE = {
    c.LOG_SENT: ("→ ", "#1f5fbf", True),
    c.LOG_ECHO: ("  ", "#9a9a9a", False),
    c.LOG_INFO: ("  ", "#00838f", False),
    c.LOG_OK: ("  ", "#2e7d32", False),
    c.LOG_ERR: ("  ", "#c62828", True),
    c.LOG_DEVICE: ("◆ ", "#7b1fa2", False),
    c.LOG_SYSTEM: ("· ", "#616161", False),
    c.LOG_WARN: ("! ", "#e65100", False),
    c.LOG_ERROR: ("✖ ", "#c62828", True),
}

MAX_LINES = 5000          # terminal bellekte sınırsız büyümesin


class HistoryLineEdit(QLineEdit):
    """Yukarı/aşağı ok tuşlarıyla önceki komutları getiren giriş kutusu."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._history: list[str] = []
        self._index = 0

    def remember(self, text: str) -> None:
        if text and (not self._history or self._history[-1] != text):
            self._history.append(text)
        self._index = len(self._history)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 (Qt adı)
        if event.key() == Qt.Key_Up and self._history:
            self._index = max(0, self._index - 1)
            self.setText(self._history[self._index])
            return
        if event.key() == Qt.Key_Down and self._history:
            self._index = min(len(self._history), self._index + 1)
            self.setText(self._history[self._index] if self._index < len(self._history) else "")
            return
        super().keyPressEvent(event)


class TerminalWidget(QWidget):
    send_requested = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        mono = QFont("Consolas")
        mono.setStyleHint(QFont.Monospace)
        mono.setPointSize(10)

        self.view = QPlainTextEdit(readOnly=True)
        self.view.setFont(mono)
        self.view.setMaximumBlockCount(MAX_LINES)
        self.view.setUndoRedoEnabled(False)

        self.input = HistoryLineEdit()
        self.input.setFont(mono)
        self.input.setPlaceholderText("Komut yazıp Enter'a basın (ör. G1 X10 Y20 F1500)")
        # Firmware'e en fazla 30 karakter gidiyor (docs/protocol.md §9).
        self.input.setMaxLength(SAFE_LINE_MAX)
        self.input.returnPressed.connect(self._send)

        self.send_btn = QPushButton("Gönder")
        self.send_btn.clicked.connect(self._send)
        self.echo_box = QCheckBox("Echo'yu göster")
        self.echo_box.setToolTip("Firmware her karakteri geri yansıtır. Açıkken bu "
                                 "yansımalar gri olarak gösterilir.")
        clear_btn = QPushButton("Temizle")
        clear_btn.clicked.connect(self.view.clear)

        row = QHBoxLayout()
        row.addWidget(self.input, 1)
        row.addWidget(self.send_btn)
        row.addWidget(self.echo_box)
        row.addWidget(clear_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.view, 1)
        layout.addLayout(row)

    def set_input_enabled(self, enabled: bool) -> None:
        self.input.setEnabled(enabled)
        self.send_btn.setEnabled(enabled)

    def append(self, kind: str, text: str) -> None:
        if kind == c.LOG_ECHO and not self.echo_box.isChecked():
            return
        prefix, color, bold = _STYLE.get(kind, ("  ", "#000000", False))
        weight = "font-weight:600;" if bold else ""
        safe = html.escape(prefix + text).replace(" ", "&nbsp;")
        self.view.appendHtml(f'<span style="color:{color};{weight}">{safe}</span>')

    def plain_text(self) -> str:
        return self.view.toPlainText()

    def _send(self) -> None:
        text = self.input.text().strip()
        if not text:
            return
        self.input.remember(text)
        self.input.clear()
        self.send_requested.emit(text)
