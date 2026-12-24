"""Testlerin çoğu firmware'in tüm alanıyla (X 420 x Y 360 mm) yazıldı: kenar,
yay sınırı ve kamera denemeleri o sayılara göre. Uygulamanın varsayılan alanı
makinenin yolu (X 200 x Y 200, pay 10); kenar payı ve yerleşim mekaniği A4 dikey
(X 210 x Y 297, pay 20) sayılarıyla yazıldı: a4_config()."""
from xyplotter.config import MachineConfig
from xyplotter.protocol import FIRMWARE_AREA_MM


def full_area_config() -> MachineConfig:
    cfg = MachineConfig()
    cfg.area.width_mm, cfg.area.height_mm = FIRMWARE_AREA_MM
    cfg.area.margin_mm = 0.0          # eski testler kenara kadar çizer; kenar payı ayrı sınanır
    return cfg


def a4_config() -> MachineConfig:
    cfg = MachineConfig()
    cfg.area.width_mm, cfg.area.height_mm, cfg.area.margin_mm = 210.0, 297.0, 20.0
    return cfg
