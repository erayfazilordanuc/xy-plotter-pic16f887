"""
ui/terminal.py - terminal: komut yazıp cevabı görme.

Üç görünüm var (sağ üstteki seçici):
  * Sade (varsayılan): her komut TEK satır. Gönderilince "→ G1 X10  …"
    görünür, cevap gelince aynı satır "✓ 436 ms" ya da kırmızı "✗ ERR 4: ..."
    olur. M114 gibi bilgi satırları altına girintili yazılır. Jog yaparken
    ekranın dolmasını önler (eskiden her komut 3 satırdı: komut, T=, ok).
  * Ayrıntılı: cihazdan gelen her satır ayrı ve renkli (echo hariç).
  * Ham: Ayrıntılı + firmware'in karakter karakter geri yansıttığı echo.
Kayıtlar bellekte tutulur; görünüm ya da tema değişince ekran baştan çizilir.

Sade görünümde cevabı beklenen satırın yanında noktalar gidip gelir
(". .. ... .."), 1 s'yi geçince geçen süre de yazılır: G28 gibi yarım dakika
süren komutlarda uygulamanın donmadığı, makinenin çalıştığı görünsün.
Aynı uyarı arka arkaya gelirse yeni satır açılmaz, sonuna "(×N)" eklenir.
Karttan kendiliğinden gelen komutlar (butonlar, M800 demosu) da Sade
görünümde tek satırdır: "◆ G1 X50 Y5   ✓ 1346 ms".
"""
from __future__ import annotations

import html
import re
import time
from collections import deque
from typing import Optional

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QKeyEvent, QTextCursor
from PySide6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QPushButton, QToolButton, QVBoxLayout,
                               QWidget)

from .. import controller as c
from ..protocol import SAFE_LINE_MAX, error_text
from . import theme
from .icons import bind_icon
from .theme import set_role

# tür -> (önek, paletteki renk adı, kalın mı). Renk temadan okunur (theme.current()).
_STYLE = {
    c.LOG_SENT: ("→ ", "t_sent", True),
    c.LOG_ECHO: ("  ", "t_echo", False),
    c.LOG_INFO: ("  ", "t_info", False),
    c.LOG_OK: ("  ", "t_ok", False),
    c.LOG_ERR: ("  ", "t_err", True),
    c.LOG_DEVICE: ("◆ ", "t_device", False),
    c.LOG_SYSTEM: ("· ", "t_system", False),
    c.LOG_WARN: ("! ", "t_warn", False),
    c.LOG_ERROR: ("✖ ", "t_err", True),
}
# İç kayıt: bekleyen satırın cevabı artık gelmeyecek (bağlantı kesildi)
_ABANDON = "abandon"
# Arka arkaya tekrarlanınca tek satırda sayılan türler
_COLLAPSE = {c.LOG_WARN, c.LOG_ERROR, c.LOG_SYSTEM, c.LOG_DEVICE}

# Bekleme animasyonu: ". .. ... .." (3 karakter genişlikte, satır oynamasın)
DOTS = (".  ", ".. ", "...", ".. ")
DOTS_MS = 300
SHOW_ELAPSED_AFTER_S = 1.0
# Karttan gelen satır bir komut mu (buton / demo): "G1 X50 Y5", "M5" ...
_DEVICE_CMD = re.compile(r"^[GM]\d+\b", re.IGNORECASE)
_DEVICE_ERR = re.compile(r"^ERR (\d+)$")


def _style(kind: str) -> tuple[str, str, bool]:
    prefix, color_name, bold = _STYLE.get(kind, ("  ", "text", False))
    return prefix, getattr(theme.current(), color_name), bold


def _color(name: str) -> str:
    return getattr(theme.current(), name)

MODE_SIMPLE, MODE_DETAIL, MODE_RAW = "simple", "detail", "raw"
MODES = [(MODE_SIMPLE, "Sade"), (MODE_DETAIL, "Ayrıntılı"), (MODE_RAW, "Ham (echo dahil)")]

MAX_LINES = 5000          # terminal bellekte sınırsız büyümesin
RESULT_COLUMN = 20        # Sade görünümde sonuç işaretinin başladığı sütun


def _keep_spaces(m: re.Match) -> str:
    return "&nbsp;" * len(m.group(0))


def _span(text: str, color: str, bold: bool = False) -> str:
    weight = "font-weight:600;" if bold else ""
    # HTML ardışık boşlukları tek boşluğa indirir: hizalama için birden fazla
    # boşluk ve satır başı boşluğu bölünmez boşluk yapılır. Tek boşluklar
    # olduğu gibi kalır; yoksa uzun satır kelimenin ortasından bölünüyordu.
    safe = re.sub(r"^ +| {2,}", _keep_spaces, html.escape(text))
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
    """Sade görünümde cevabı beklenen komut satırı (bizim ya da kartın)."""

    def __init__(self, line: str, cursor: QTextCursor, sent_at: float,
                 device: bool = False) -> None:
        self.line = line
        # Satırın başını gösterir; üstteki satırlar silinse de kayar. Satır
        # yeniden yazılırken (animasyon) imleç yazılanın sonuna KAYMAMALI:
        # kayınca sona eklenen bir sonraki satıra atlıyor, animasyon o satırın
        # (ör. bir uyarının) üstüne yazıyordu.
        cursor.setKeepPositionOnInsert(True)
        self.cursor = cursor
        self.sent_at = sent_at        # time.monotonic(); geçen süre gösterimi için
        self.device = device          # True: karttan gelen komut (◆)
        self.move_ms: Optional[int] = None
        self.info: list[str] = []


class TerminalWidget(QWidget):
    send_requested = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        mono = QFont("Consolas")
        mono.setStyleHint(QFont.Monospace)
        mono.setPointSize(10)

        self._entries: deque[tuple[str, str, float]] = deque(maxlen=MAX_LINES)
        self._pending: Optional[_Pending] = None    # gönderdiğimiz, cevabı beklenen satır
        self._dev: Optional[_Pending] = None        # karttan gelen, sonucu beklenen komut
        self._last_key: Optional[tuple[str, str]] = None   # son satır (tekrar sayımı için)
        self._last_count = 0
        self._frame = 0
        self._anim = QTimer(self)
        self._anim.setInterval(DOTS_MS)
        self._anim.timeout.connect(self._animate)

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
        bind_icon(clear_btn, "trash-2", 18)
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
        # En alttayken alta yapışık kal: dosya kartı büyüyüp terminal
        # kısaldığında son satırlar görünmez olmasın. Kullanıcı yukarı
        # kaydırdıysa yerinde bırak.
        bar = self.view.verticalScrollBar()
        self._stick = True
        bar.valueChanged.connect(lambda v: setattr(self, "_stick", v >= bar.maximum() - 2))
        bar.rangeChanged.connect(lambda _lo, hi: bar.setValue(hi) if self._stick else None)

        # --- komut satırı
        self.input = HistoryLineEdit()
        self.input.setFont(mono)
        self.input.setPlaceholderText("Komut yazıp Enter'a basın (ör. G1 X10 Y20 F1500)   ↑↓ geçmiş")
        # Firmware'e en fazla 30 karakter gidiyor (docs/protocol.md §9).
        self.input.setMaxLength(SAFE_LINE_MAX)
        self.input.returnPressed.connect(self._send)
        # Yazısız ikon ve kutu boşken pasif: "Gönder" yazan mavi düğme, dosyayı
        # gönderen düğmeyle karışıyordu (boş kutuda basılınca hiçbir şey olmuyordu).
        self.send_btn = QPushButton()
        self.send_btn.setObjectName("terminal_send")
        bind_icon(self.send_btn, "send-horizontal", 18)
        self.send_btn.setIconSize(QSize(18, 18))
        self.send_btn.setToolTip("Kutuya yazılan komutu gönder (Enter)\n"
                                 "Dosya ya da çizim göndermek için Dosya kartındaki Gönder")
        self.send_btn.clicked.connect(self._send)
        self.input.textChanged.connect(self._update_send)
        self._update_send()

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.input, 1)
        row.addWidget(self.send_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 12, 12, 12)
        layout.setSpacing(10)
        layout.addWidget(card, 1)
        layout.addLayout(row)

        theme.signals.changed.connect(self._rerender)    # renkler HTML'in içinde

    # ------------------------------------------------------------ dış arayüz
    def set_input_enabled(self, enabled: bool) -> None:
        self.input.setEnabled(enabled)
        self._update_send()

    def _update_send(self, *_args) -> None:
        self.send_btn.setEnabled(self.input.isEnabled() and bool(self.input.text().strip()))

    def mode(self) -> str:
        return self.mode_combo.currentData()

    def set_mode(self, mode: str) -> None:
        self.mode_combo.setCurrentIndex(self.mode_combo.findData(mode))

    def append(self, kind: str, text: str) -> None:
        now = time.monotonic()
        self._entries.append((kind, text, now))
        self._render(kind, text, now)

    def abandon_pending(self) -> None:
        """Bağlantı kesildi: bekleyen satırın cevabı gelmeyecek, animasyonu
        durdur. Kayda da yazılır; görünüm yeniden çizilince satır tekrar
        bekliyor gibi görünmesin."""
        if self._pending is not None or self._dev is not None:
            self.append(_ABANDON, "")

    def clear(self) -> None:
        self._entries.clear()
        self._pending = self._dev = None
        self._update_anim()
        self._reset_view()

    def plain_text(self) -> str:
        return self.view.toPlainText()

    # ------------------------------------------------------------ çizim
    def _reset_view(self) -> None:
        self.view.clear()
        self._last_key = None
        self._last_count = 0

    def _rerender(self, *_args) -> None:
        self._pending = self._dev = None
        self._update_anim()
        self._reset_view()
        for kind, text, at in self._entries:
            self._render(kind, text, at)

    def _append(self, kind: str, text: str) -> None:
        """Satırı sona ekle. Aynı uyarı arka arkaya geldiyse yeni satır açma,
        son satırı "(×N)" ile yeniden yaz: jog düğmesine art arda basınca
        ekran aynı uyarıyla dolmasın."""
        prefix, color, bold = _style(kind)
        key = (kind, text)
        if kind in _COLLAPSE and key == self._last_key:
            self._last_count += 1
            cur = QTextCursor(self.view.document().lastBlock())
            cur.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
            cur.insertHtml(_span(prefix + text, color, bold)
                           + _span(f"  (×{self._last_count})", _color("muted")))
            return
        self.view.appendHtml(_span(prefix + text, color, bold))
        self._last_key, self._last_count = key, 1

    def _render(self, kind: str, text: str, at: float) -> None:
        if kind == _ABANDON:
            self._finish(None)
            self._finish(None, device=True)
            return
        if self.mode() == MODE_SIMPLE:
            self._render_simple(kind, text, at)
            return
        if kind == c.LOG_ECHO and self.mode() != MODE_RAW:
            return
        self._append(kind, text)

    def _update_anim(self) -> None:
        if self._pending is None and self._dev is None:
            self._anim.stop()
        elif not self._anim.isActive():
            self._frame = 0
            self._anim.start()

    def _animate(self) -> None:
        """Bekleyen satırların noktalarını bir adım ilerlet (yalnızca o satırlar yeniden yazılır)."""
        if self._pending is None and self._dev is None:
            self._anim.stop()
            return
        self._frame = (self._frame + 1) % len(DOTS)
        now = time.monotonic()
        for p in (self._pending, self._dev):
            if p is not None:
                self._rewrite(p, self._line_html(p.line, None, waited=now - p.sent_at,
                                                 device=p.device))

    @staticmethod
    def _rewrite(p: _Pending, html_text: str) -> QTextCursor:
        """p'nin satırını html_text ile değiştir; satır sonundaki imleci döndür."""
        cur = QTextCursor(p.cursor)
        cur.setKeepPositionOnInsert(False)     # kopya ayarı da alır; bu imleç yazdıkça ilerlemeli
        cur.movePosition(QTextCursor.StartOfBlock)
        cur.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
        cur.insertHtml(html_text)
        return cur

    def _start_line(self, line: str, at: float, device: bool) -> _Pending:
        self.view.appendHtml(self._line_html(line, None, waited=time.monotonic() - at,
                                             device=device))
        self._last_key = None
        p = _Pending(line, QTextCursor(self.view.document().lastBlock()), at, device)
        if device:
            self._dev = p
        else:
            self._pending = p
        self._update_anim()
        return p

    def _render_simple(self, kind: str, text: str, at: float) -> None:
        p = self._pending
        if kind == c.LOG_ECHO:
            return
        if kind == c.LOG_SENT:
            self._finish(None)                    # cevapsız kalan önceki satır (olmamalı)
            self._start_line(text, at, device=False)
            return
        if kind == c.LOG_DEVICE:
            self._render_device(text, at)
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
        self._append(kind, text)

    def _render_device(self, text: str, at: float) -> None:
        """Karttan kendiliğinden gelen satır. Firmware buton/demo komutunu
        önce yazar, sonra kendi T= / ok / ERR satırlarını basar: bunlar
        bizim komutlarımız gibi tek satırda toplanır."""
        d = self._dev
        if d is not None:
            if text == "ok":
                self._finish(("ok", ""), device=True)
                return
            m = _DEVICE_ERR.match(text)
            if m:
                code = int(m.group(1))
                self._finish(("err", f"ERR {code}: {error_text(code)}"), device=True)
                return
            if text.startswith("T=") and text.endswith(" ms") and text[2:-3].isdigit():
                d.move_ms = int(text[2:-3])
                return
        if _DEVICE_CMD.match(text):
            self._finish(None, device=True)       # sonucu gelmeyen önceki (olmamalı)
            self._start_line(text, at, device=True)
            return
        if d is not None:                         # komutun bilgi satırı (M114, "DEMO")
            d.info.append(text)
            return
        self._append(c.LOG_DEVICE, text)

    def _line_html(self, line: str, result: Optional[tuple[str, str]], move_ms=None,
                   waited: float = 0.0, device: bool = False) -> str:
        # Komut sabit genişliğe tamamlanır: sonuç işaretleri alt alta hizalı
        # bir sütun oluşturur, göz taraması kolaylaşır (yazı tipi eşit genişlikli).
        prefix, color = ("◆ ", _color("t_device")) if device else ("→ ", _color("t_sent"))
        out = _span(prefix + line.ljust(RESULT_COLUMN), color, True)
        muted = _color("muted")
        if result is None:
            out += _span(" " + DOTS[self._frame], _color("accent_text"), True)
            if waited >= SHOW_ELAPSED_AFTER_S:
                out += _span(f" {int(waited)} s", muted)
            return out
        status, msg = result
        if status == "lost":                      # cevabı hiç gelmeyecek
            return out + _span(" …", muted)
        if status == "ok":
            out += _span(" ✓", _color("t_ok"), True)
            if move_ms is not None:
                out += _span(f" {move_ms} ms", muted)
            return out
        return out + _span(f" ✗ {msg}", _color("t_err"), True)

    def _finish(self, result: Optional[tuple[str, str]], device: bool = False) -> None:
        """Bekleyen satırı sonucuyla yeniden yaz; bilgi satırlarını altına ekle.
        result None: cevap gelmeyecek, duran "…" kalır."""
        p = self._dev if device else self._pending
        if p is None:
            return
        if device:
            self._dev = None
        else:
            self._pending = None
        self._update_anim()
        if result is None:
            self._rewrite(p, self._line_html(p.line, ("lost", ""), device=device))
            return
        bar = self.view.verticalScrollBar()
        at_bottom = bar.value() >= bar.maximum() - 2
        cur = self._rewrite(p, self._line_html(p.line, result, p.move_ms, device=device))
        for info in p.info:
            cur.movePosition(QTextCursor.EndOfBlock)
            cur.insertBlock()
            cur.insertHtml(_span("    " + info, _color("t_info")))
        if at_bottom:
            bar.setValue(bar.maximum())

    def _send(self) -> None:
        text = self.input.text().strip()
        if not text:
            return
        self.input.remember(text)
        self.input.clear()
        self.send_requested.emit(text)
