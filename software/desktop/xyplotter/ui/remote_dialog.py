"""
ui/remote_dialog.py - "Telefondan gönder" penceresi: QR kod ve adres.

Sunucu pencere kapanınca da açık kalır (telefon sonra gönderebilsin);
"Sunucuyu kapat" ile durur. "Yeni adres" eski QR'ı geçersiz kılar.
"""
from __future__ import annotations

import html

import segno
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QToolButton, QVBoxLayout)

from ..remote import RemoteServer
from .icons import bind_icon
from .theme import set_role

QR_PX = 260


def qr_pixmap(text: str, size: int = QR_PX) -> QPixmap:
    """Metnin QR kodu, beyaz kenarlı kare resim (koyu temada da okunur)."""
    rows = [list(r) for r in segno.make(text, error="m").matrix_iter(scale=1, border=3)]
    n = len(rows)
    img = QImage(n, n, QImage.Format_RGB32)
    img.fill(QColor("white"))
    for y, row in enumerate(rows):
        for x, dark in enumerate(row):
            if dark:
                img.setPixel(x, y, 0xFF000000)
    out = QPixmap(size, size)
    out.fill(QColor("white"))
    p = QPainter(out)
    k = size // n
    off = (size - k * n) // 2
    p.drawImage(off, off, img.scaled(k * n, k * n, Qt.IgnoreAspectRatio, Qt.FastTransformation))
    p.end()
    return out


class RemoteDialog(QDialog):
    def __init__(self, server: RemoteServer, parent=None) -> None:
        super().__init__(parent)
        self.server = server
        self.setWindowTitle("Telefondan gönder")

        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        head = QLabel("Telefonun kamerasıyla QR kodu okutun. Telefon bu bilgisayarla "
                      "aynı Wi-Fi ağında olmalı.")
        head.setWordWrap(True)
        lay.addWidget(head)

        self.qr = QLabel()
        self.qr.setAlignment(Qt.AlignCenter)
        self.qr.setFixedSize(QR_PX + 8, QR_PX + 8)
        lay.addWidget(self.qr, 0, Qt.AlignHCenter)

        row = QHBoxLayout()
        self.url = QLineEdit()
        self.url.setReadOnly(True)
        row.addWidget(self.url, 1)
        copy = QToolButton()
        bind_icon(copy, "file-text", 18)
        copy.setToolTip("Adresi kopyala")
        set_role(copy, "icon")
        copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.server.url))
        row.addWidget(copy)
        lay.addLayout(row)

        self.note = QLabel()
        self.note.setWordWrap(True)
        set_role(self.note, "muted")
        lay.addWidget(self.note)

        self.last = QLabel("")
        self.last.setWordWrap(True)
        lay.addWidget(self.last)

        btns = QHBoxLayout()
        self.btn_new = QPushButton("Yeni adres")
        self.btn_new.setToolTip("Eski QR'ı okutmuş telefonlar artık gönderemez")
        self.btn_new.clicked.connect(self._new_token)
        self.btn_toggle = QPushButton()
        self.btn_toggle.clicked.connect(self._toggle)
        close = QPushButton("Kapat")
        close.setDefault(True)
        close.clicked.connect(self.accept)
        btns.addWidget(self.btn_new)
        btns.addWidget(self.btn_toggle)
        btns.addStretch(1)
        btns.addWidget(close)
        lay.addLayout(btns)

        server.running_changed.connect(self._show)
        server.drawing_received.connect(self._received)
        server.error.connect(lambda msg: self.note.setText(msg))
        self._show()

    def _show(self, *_args) -> None:
        on = self.server.running
        if on:
            self.qr.setPixmap(qr_pixmap(self.server.url))
            self.url.setText(self.server.url)
            self.note.setText("Gelen çizim Çizim sayfasına eklenir; makineye göndermeyi "
                              "buradan siz başlatırsınız. Windows güvenlik duvarı sorarsa "
                              "özel ağa izin verin.")
        else:
            self.qr.setPixmap(QPixmap())
            self.qr.setText("Sunucu kapalı")
            self.url.clear()
        self.btn_toggle.setText("Sunucuyu kapat" if on else "Sunucuyu aç")
        self.btn_new.setEnabled(on)

    def _toggle(self) -> None:
        if self.server.running:
            self.server.stop()
        else:
            self.server.start()

    def _new_token(self) -> None:
        self.server.new_token()
        self._show()

    def _received(self, name: str, paths) -> None:
        self.last.setText(f"Son gelen: <b>{html.escape(name)}</b> ({len(paths)} yol)")
