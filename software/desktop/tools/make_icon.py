"""
tools/make_icon.py - packaging/xyplotter.ico üretir (exe'nin ikonu).

Uygulama ikonunu (ui/icons.py: app_icon) her boyutta PNG olarak alır ve ICO
kabına koyar. ICO biçimi basit: 6 baytlık başlık, her resim için 16 baytlık
kayıt, ardından PNG verileri (Windows Vista'dan beri destekleniyor).
"""
from __future__ import annotations

import os
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QBuffer, QByteArray, QIODevice  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from xyplotter.ui.icons import app_icon  # noqa: E402

SIZES = (16, 24, 32, 48, 64, 128, 256)


def main() -> None:
    app = QApplication([])                       # QPixmap için gerekli
    icon, images = app_icon(), []
    for size in SIZES:
        data = QByteArray()
        buf = QBuffer(data)
        buf.open(QIODevice.WriteOnly)
        icon.pixmap(size, size).toImage().save(buf, "PNG")
        images.append(bytes(data))
    out = struct.pack("<HHH", 0, 1, len(SIZES))
    offset = 6 + 16 * len(SIZES)
    for size, png in zip(SIZES, images):
        # 256 bir bayta sığmaz: 0 yazılır
        out += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(png), offset)
        offset += len(png)
    path = ROOT / "packaging" / "xyplotter.ico"
    path.write_bytes(out + b"".join(images))
    print("yazıldı:", path)
    del app


if __name__ == "__main__":
    main()
