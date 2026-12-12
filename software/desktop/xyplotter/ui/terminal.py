"""
ui/terminal.py - terminal: komut yazıp cevabı görme.

Üç görünüm var (sağ üstteki seçici):
  * Sade (varsayılan): her komut TEK satır. Gönderilince "→ G1 X10  …"
    görünür, cevap gelince aynı satır "✓ 436 ms" ya da kırmızı "✗ ERR 4: ..."
    olur. M114 gibi bilgi satırları altına girintili yazılır. Jog yaparken
    ekranın dolmasını önler (eskiden her komut 3 satırdı: komut, T=, ok).
  * Ayrıntılı: cihazdan gelen her satır ayrı ve renkli (echo hariç).
  * Ham: Ayrıntılı + firmware'in karakter karakter geri yansıttığı echo.
Kayıtlar bellekte tutulur; görünüm değişince ekran baştan çizilir.
"""
from __future__ import annotations

import html
from collections import deque
from typing import Optional

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QFont, QKeyEvent, QTextCursor
from PySide6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QPushButton, QToolButton, QVBoxLayout,
                               QWidget)

from .. import controller as c
from ..protocol import SAFE_LINE_MAX
from .icons import icon
from .theme import set_role

# tür -> (önek, renk, kalın mı)
_STYLE = {
    c.LOG_SENT: ("→ ", "#1d4ed8", True),
    c.LOG_ECHO: ("  ", "#9ca3af", False),
    c.LOG_INFO: ("  ", "#0f766e", False),
    c.LOG_OK: ("  ", "#15803d", False),
    c.LOG_ERR: ("  ", "#dc2626", True),
    c.LOG_DEVICE: ("◆ ", "#7e22ce", False),
    c.LOG_SYSTEM: ("· ", "#6b7280", False),
    c.LOG_WARN: ("! ", "#c2410c", False),
    c.LOG_ERROR: ("✖ ", "#dc2626", True),
}
OK_COLOR, ERR_COLOR, MUTED_COLOR = "#15803d", "#dc2626", "#9ca3af"

MODE_SIMPLE, MODE_DETAIL, MODE_RAW = "simple", "detail", "raw"
MODES = [(MODE_SIMPLE, "Sade"), (MODE_DETAIL, "Ayrıntılı"), (MODE_RAW, "Ham (echo dahil)")]

MAX_LINES = 5000          # terminal bellekte sınırsız büyümesin
RESULT_COLUMN = 20        # Sade görünümde sonuç işaretinin başladığı sütun


def _span(text: str, color: str, bold: bool = False) -> str:
    weight = "font-weight:600;" if bold else ""
    safe = html.escape(text).replace(" ", "&nbsp;")
    return f'<span style="color:{color};{weight}">{safe}</span>'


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


class _Pending:
    """Sade görünümde cevabı beklenen komut satırı."""

    def __init__(self, line: str, cursor: QTextCursor) -> None:
        self.line = line
        self.cursor = cursor          # satırın başında; üstteki satırlar silinse de kayar
        self.move_ms: Optional[int] = None
        self.info: list[str] = []


class TerminalWidget(QWidget):
    send_requested = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        mono = QFont("Consolas")
        mono.setStyleHint(QFont.Monospace)
        mono.setPointSize(10)

        self._entries: deque[tuple[str, str]] = deque(maxlen=MAX_LINES)
        self._pending: Optional[_Pending] = None

        # --- kayıt kartı: başlık + görünüm seçici + temizle, altında metin
        card = QFrame()
        card.setObjectName("card")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(14, 10, 8, 8)
        cl.setSpacing(6)
        head = QHBoxLayout()
        title = QLabel("TERMİNAL")
        set_role(title, "section")
        head.addWidget(title)
        head.addStretch(1)
        self.mode_combo = QComboBox()
        for key, label in MODES:
            self.mode_combo.addItem(label, key)
        self.mode_combo.setToolTip("Sade: her komut tek satır. Ayrıntılı: cihazın her "
                                   "satırı. Ham: echo dahil, hata ayıklamak için.")
        self.mode_combo.currentIndexChanged.connect(self._rerender)
        head.addWidget(self.mode_combo)
        clear_btn = QToolButton()
        clear_btn.setIcon(icon("trash-2", size=18))
        clear_btn.setToolTip("Terminali temizle")
        set_role(clear_btn, "icon")
        clear_btn.clicked.connect(self.clear)
        head.addWidget(clear_btn)
        cl.addLayout(head)

        self.view = QPlainTextEdit(readOnly=True)
        self.view.setObjectName("log")
        self.view.setFont(mono)
        self.view.setMaximumBlockCount(MAX_LINES)
        self.view.setUndoRedoEnabled(False)
        self.view.setFrameShape(QFrame.NoFrame)
        cl.addWidget(self.view, 1)

        # --- komut satırı
        self.input = HistoryLineEdit()
        self.input.setFont(mono)
        self.input.setPlaceholderText("Komut yazıp Enter'a basın (ör. G1 X10 Y20 F1500)   ↑↓ geçmiş")
        # Firmware'e en fazla 30 karakter gidiyor (docs/protocol.md §9).
        self.input.setMaxLength(SAFE_LINE_MAX)
        self.input.returnPressed.connect(self._send)
        self.send_btn = QPushButton("Gönder")
        self.send_btn.setIcon(icon("send-horizontal", "#ffffff", 18))
        self.send_btn.setIconSize(QSize(18, 18))
        set_role(self.send_btn, "primary")
        self.send_btn.clicked.connect(self._send)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.input, 1)
        row.addWidget(self.send_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 12, 12, 12)
        layout.setSpacing(10)
        layout.addWidget(card, 1)
        layout.addLayout(row)

    # ------------------------------------------------------------ dış arayüz
    def set_input_enabled(self, enabled: bool) -> None:
        self.input.setEnabled(enabled)
        self.send_btn.setEnabled(enabled)

    def mode(self) -> str:
        return self.mode_combo.currentData()

    def set_mode(self, mode: str) -> None:
        self.mode_combo.setCurrentIndex(self.mode_combo.findData(mode))

    def append(self, kind: str, text: str) -> None:
        self._entries.append((kind, text))
        self._render(kind, text)

    def clear(self) -> None:
        self._entries.clear()
        self._pending = None
        self.view.clear()

    def plain_text(self) -> str:
        return self.view.toPlainText()

    # ------------------------------------------------------------ çizim
    def _rerender(self) -> None:
        self._pending = None
        self.view.clear()
        for kind, text in self._entries:
            self._render(kind, text)

    def _render(self, kind: str, text: str) -> None:
        if self.mode() == MODE_SIMPLE:
            self._render_simple(kind, text)
            return
        if kind == c.LOG_ECHO and self.mode() != MODE_RAW:
            return
        prefix, color, bold = _STYLE.get(kind, ("  ", "#111827", False))
        self.view.appendHtml(_span(prefix + text, color, bold))

    def _render_simple(self, kind: str, text: str) -> None:
        p = self._pending
        if kind == c.LOG_ECHO:
            return
        if kind == c.LOG_SENT:
            self._finish(None)                    # cevapsız kalan önceki satır (olmamalı)
            self.view.appendHtml(self._line_html(text, None))
            self._pending = _Pending(text, QTextCursor(self.view.document().lastBlock()))
            return
        if p is not None and kind == c.LOG_INFO:
            if text.startswith("T=") and text.endswith(" ms"):
                try:
                    p.move_ms = int(text[2:-3])
                    return
                except ValueError:
                    pass
            p.info.append(text)
            return
        if p is not None and kind == c.LOG_OK:
            self._finish(("ok", ""))
            return
        if p is not None and kind in (c.LOG_ERR, c.LOG_ERROR):
            # Controller ERR metnini "ERR 4: açıklama  ← satır" diye yazar; satır zaten solda.
            self._finish(("err", text.split("  ← ")[0]))
            return
        prefix, color, bold = _STYLE.get(kind, ("  ", "#111827", False))
        self.view.appendHtml(_span(prefix + text, color, bold))

    def _line_html(self, line: str, result: Optional[tuple[str, str]], move_ms=None) -> str:
        # Komut sabit genişliğe tamamlanır: sonuç işaretleri alt alta hizalı
        # bir sütun oluşturur, göz taraması kolaylaşır (yazı tipi eşit genişlikli).
        out = _span("→ " + line.ljust(RESULT_COLUMN), _STYLE[c.LOG_SENT][1], True)
        if result is None:
            return out + _span(" …", MUTED_COLOR)
        status, msg = result
        if status == "ok":
            out += _span(" ✓", OK_COLOR, True)
            if move_ms is not None:
                out += _span(f" {move_ms} ms", MUTED_COLOR)
            return out
        return out + _span(f" ✗ {msg}", ERR_COLOR, True)

    def _finish(self, result: Optional[tuple[str, str]]) -> None:
        """Bekleyen satırı sonucuyla yeniden yaz; bilgi satırlarını altına ekle."""
        p = self._pending
        if p is None:
            return
        self._pending = None
        if result is None:
            return                                # sonuçsuz: "…" olarak kalsın
        bar = self.view.verticalScrollBar()
        at_bottom = bar.value() >= bar.maximum() - 2
        cur = QTextCursor(p.cursor)
        cur.movePosition(QTextCursor.StartOfBlock)
        cur.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
        cur.insertHtml(self._line_html(p.line, result, p.move_ms))
        for info in p.info:
            cur.movePosition(QTextCursor.EndOfBlock)
            cur.insertBlock()
            cur.insertHtml(_span("    " + info, _STYLE[c.LOG_INFO][1]))
        if at_bottom:
            bar.setValue(bar.maximum())

    def _send(self) -> None:
        text = self.input.text().strip()
        if not text:
            return
        self.input.remember(text)
        self.input.clear()
        self.send_requested.emit(text)
