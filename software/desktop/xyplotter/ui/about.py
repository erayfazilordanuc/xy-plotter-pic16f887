"""
ui/about.py - "Hakkında" penceresi: donanım, protokol, yazılım mimarisi, repo.
"""
from __future__ import annotations

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTextBrowser, QVBoxLayout

from .. import FIRMWARE_VERSION, PROTOCOL_URL, REPO_URL, __version__
from ..config import MachineConfig
from ..protocol import ERROR_TEXT


def about_html(cfg: MachineConfig) -> str:
    errors = "".join(f"<tr><td><code>ERR {k}</code></td><td>{v}</td></tr>"
                     for k, v in ERROR_TEXT.items())
    a = cfg.area
    return f"""
<h2>XY Plotter Kontrol</h2>
<p>Sürüm {__version__} · firmware {FIRMWARE_VERSION} için ·
Mikroişlemciler dersi projesi</p>
<p>PC'den PIC16F887 tabanlı XY plottera UART üzerinden çizim gönderen masaüstü
uygulaması.</p>

<h3>Donanım</h3>
<ul>
<li>PIC16F887, 20 MHz kristal; firmware CCS C ile yazıldı</li>
<li>İki NEMA17 step motor, A4988 sürücü, 1/16 mikro adım</li>
<li>GT2 kayış, 20 dişli kasnak → {cfg.motion.steps_per_mm:g} adım/mm (1 adım = 0,0125 mm)</li>
<li>SG90 servo ile kalem kaldırma (her konum değişiminde {cfg.pen.servo_wait_s * 1000:g} ms bekleme)</li>
<li>İki limit anahtarı (X ve Y'nin eksi ucunda), iki buton, durum LED'i</li>
<li>Çalışma alanı: X 0–{a.width_mm:g} mm, Y 0–{a.height_mm:g} mm</li>
<li>Bağlantı: USB-TTL, {cfg.serial.baud} baud 8N1 (ileride HC-05 Bluetooth, aynı protokol)</li>
</ul>

<h3>Protokol</h3>
<p>Satır tabanlı, G-code'a benzeyen bir protokol. Her satır <code>\\r</code> ile biter,
en fazla 31 karakterdir. Firmware her karakteri geri yansıtır (echo); satır
çalışıp bitince tek bir sonuç satırı gönderir: <code>ok</code> ya da <code>ERR n</code>.
Hareket komutları öncesinde <code>T=… ms</code>, M114 ve M119 bilgi satırı basar.
Uygulama aynı anda yalnızca bir satır gönderir ve cevabını bekler.</p>
<p>Komutlar: G0, G1, G2, G3, G28, G92, M3, M5, M17, M18, M114, M119, M280, M800.</p>
<table cellspacing="6">{errors}</table>
<p>Ayrıntı: <a href="{PROTOCOL_URL}">docs/protocol.md</a></p>

<h3>Yazılım mimarisi</h3>
<pre style="font-family: Consolas, 'Courier New', monospace;">
 ui (PySide6)         pencereler, terminal, jog, önizleme
   │
 controller           Qt köprüsü: thread → ana thread, makine durumu
   │
 streamer             tek satırlık gönderim kuyruğu, durum makinesi,
   │                  satır başına zaman aşımı
 protocol             satır biçimi, echo ayıklama, ok/ERR, hata kodları
   │
 transport            seri port (pyserial, ayrı thread) · sanal cihaz

 gcode                ayrıştırma, makine durumu, süre tahmini
                      (saf fonksiyonlar; her katman kullanabilir)
</pre>

<h3>Kaynak kod</h3>
<p><a href="{REPO_URL}">{REPO_URL}</a></p>

<h3>Kullanılan kütüphaneler</h3>
<ul>
<li>PySide6-Essentials (Qt for Python) — LGPLv3</li>
<li>pyserial — BSD</li>
<li>vpype, vpype-gcode (SVG) — MIT</li>
<li>Lucide ikonları — ISC (bazıları Feather, MIT)</li>
</ul>
"""


class AboutDialog(QDialog):
    def __init__(self, cfg: MachineConfig, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Hakkında")
        self.resize(640, 700)
        browser = QTextBrowser()
        browser.setOpenExternalLinks(True)
        browser.setHtml(about_html(cfg))
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        # Qt'nin hazır buton metni çeviri yüklenmeden İngilizce kalıyor.
        buttons.button(QDialogButtonBox.Close).setText("Kapat")
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(browser)
        layout.addWidget(buttons)
