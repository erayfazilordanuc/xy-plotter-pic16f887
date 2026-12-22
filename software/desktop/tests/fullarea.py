"""Testlerin çoğu firmware'in tüm alanıyla (X 420 x Y 360 mm) yazıldı: kenar,
yay sınırı ve kamera denemeleri o sayılara göre. Uygulamanın varsayılan alanı
A4 (X 297 x Y 210); A4'ü sınayan testler MachineConfig() kullanır."""
from xyplotter.config import MachineConfig
from xyplotter.protocol import FIRMWARE_AREA_MM


def full_area_config() -> MachineConfig:
    cfg = MachineConfig()
    cfg.area.width_mm, cfg.area.height_mm = FIRMWARE_AREA_MM
    cfg.area.margin_mm = 0.0          # eski testler kenara kadar çizer; kenar payı ayrı sınanır
    return cfg
