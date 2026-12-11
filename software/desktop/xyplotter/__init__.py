"""
xyplotter - PIC16F887 tabanlı XY plotter için masaüstü kontrol uygulaması.

Katmanlar (alttan üste):
  protocol   firmware'in seri protokolü (satır biçimi, echo, ok/ERR, hata kodları)
  transport  bayt taşıyan bağlantılar (seri port, sanal cihaz), ayrı thread
  streamer   gönderim kuyruğu ve durum makinesi
  gcode      ayrıştırma, makine durumu, süre tahmini (saf fonksiyonlar)
  controller arayüz ile alt katmanlar arasındaki Qt köprüsü
  ui         PySide6 arayüzü
"""
__version__ = "0.1.0"
FIRMWARE_VERSION = "B12"

#: GitHub reposu. Kullanıcı adı henüz belli değil (doğrulanmadı).
REPO_URL = "https://github.com/KULLANICI/xy-plotter-pic16f887"
PROTOCOL_URL = REPO_URL + "/blob/main/docs/protocol.md"
