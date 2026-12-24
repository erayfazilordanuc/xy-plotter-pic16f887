"""
config.py - makine ayarları (çalışma alanı, hızlar, baud, gönderim ayarları).

Ayarlar bir TOML dosyasında durur: Windows'ta %APPDATA%/xyplotter/machine.toml.
Dosya yoksa varsayılan değerlerle yorumlu olarak oluşturulur. Kullanıcı dosyayı
elle düzenleyebilir; eksik anahtarlar varsayılan değeri alır.

Varsayılanlar firmware B12 ile aynı (kaynak: firmware/firmware_ccs/inc/config.h).
Tek fark çalışma alanı: varsayılan makinenin gerçekten gidebildiği X 200 x Y 200 mm,
firmware'inki 420 x 360.
Firmware değişirse önce buradaki DEFAULTS güncellenmeli. Her değerin hangi
firmware sabitinden geldiği yanında yazıyor.
"""
from __future__ import annotations

import os
import tomllib
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any


PEN_WIDTH_RANGE = (0.05, 5.0)         # mm
AREA_RANGE = (50.0, 2000.0)           # mm, ayarlar penceresinin izin verdiği
MARGIN_RANGE = (0.0, 50.0)            # mm, kenar payı
#: Mekaniğin ölçülen yolu (G28 köşesinden): kalem X'te de Y'de de 200 mm gidebiliyor.
MACHINE_TRAVEL_MM = (200.0, 200.0)


@dataclass
class SerialConfig:
    baud: int = 9600                  # config.h: #use rs232(baud=9600)


@dataclass
class AreaConfig:
    # X: X motorundan avara kulesine uzanan çift destekli raylar (uzun eksen).
    # Y: kalemi taşıyan kol; tek taraftan tutulduğu için kısa eksen o.
    # Varsayılan alan makinenin gerçek yolu: X 200 x Y 200 mm (MACHINE_TRAVEL_MM),
    # (0, 0) sıfırlama (G28) köşesi. Kağıt (A4) bu alanı kaplayacak şekilde konur.
    # Firmware'in kendi sınırı daha büyük (config.h: X_MAX_MM = 420,
    # Y_MAX_MM = 360; protocol.FIRMWARE_AREA_MM); uygulama bu alanın dışına
    # komut göndermez. Makine ayarlarından değiştirilebilir.
    width_mm: float = 200.0
    height_mm: float = 200.0
    #: Kenar payı: kalem kağıda değerken kenardan bu kadar içeride kalınır
    #: (X 10-190, Y 10-190). Kalem kalkıkken (köşeye gidip konum tanımlamak,
    #: işin sonunda (0, 0)'a dönmek) alanın tamamı kullanılabilir. Mekaniğin
    #: uçlarında ve anahtar köşesinde çizilmesin diye.
    margin_mm: float = 10.0
    #: G2/G3 yaylarının tam dairesi hiçbir eksende bu değeri aşamaz: firmware
    #: yay hesabını 16 bitle yapıyor (16383 x 2 = 32766 adım = 409,575 mm).
    #: 420 mm'lik X'te üst kenara ~10 mm kalan yaylar bu yüzden ERR 4 verir.
    arc_max_mm: float = 409.575

    def drawable(self) -> tuple[float, float, float, float]:
        """Kalemin kağıda değebileceği dikdörtgen (x0, y0, x1, y1), mm."""
        m = self.margin_mm
        return (m, m, self.width_mm - m, self.height_mm - m)

    def in_drawable(self, x: float, y: float, eps: float = 1e-6) -> bool:
        x0, y0, x1, y1 = self.drawable()
        return x0 - eps <= x <= x1 + eps and y0 - eps <= y <= y1 + eps

    def arc_limits(self) -> tuple[float, float]:
        """Yayın tam dairesinin sığması gereken alan (X, Y üst sınırı, mm)."""
        return (min(self.width_mm, self.arc_max_mm), min(self.height_mm, self.arc_max_mm))


@dataclass
class MotionConfig:
    steps_per_mm: float = 80.0        # config.h: MM(x) = x * 80
    feed_min: float = 10.0            # config.h: F_MIN (mm/dk)
    feed_max: float = 3000.0          # config.h: F_MAX (mm/dk) = G0 hızı
    feed_default: float = 1500.0      # config.h: F_DEFAULT (açılıştaki F)
    accel_mm_s2: float = 500.0        # config.h: ACCEL_MM_S2 (ACC_DINC = 262)
    start_speed_mm_s: float = 5.0     # config.h: START_MM_S (START_INC = 2621)
    max_step_rate: float = 5000.0     # motion.c: faz artışı en fazla 32768 -> 5000 adım/s


@dataclass
class PenConfig:
    servo_wait_s: float = 0.25        # config.h: SERVO_WAIT_MS
    #: Kalem ucunun çizdiği çizginin kalınlığı. Firmware bilmez; önizlemelerde
    #: çizgi kalınlığı ve telefonda tarama aralığının alt sınırı olarak kullanılır.
    width_mm: float = 0.4


@dataclass
class HomingConfig:
    fast_mm_min: float = 600.0        # config.h: HOME_FAST
    slow_mm_min: float = 60.0         # config.h: HOME_SLOW
    max_mm: float = 450.0             # config.h: HOME_MAX_MM (B12)
    back_mm: float = 2.0              # config.h: HOME_BACK_MM
    pull_mm: float = 1.0              # config.h: HOME_PULL_MM


@dataclass
class StreamConfig:
    #: Zaman aşımı = tahmini süre x timeout_factor + timeout_margin_s + seri hat süresi.
    #: Sabit bir süre değil: her satırın kendi tahmini süresinden hesaplanır.
    timeout_factor: float = 1.5
    timeout_margin_s: float = 2.0
    #: "g2g3": yaylar firmware'e G2/G3 olarak gider (firmware B11+ destekliyor).
    #: "segments": PC yayları kısa G1 parçalarına böler.
    arc_mode: str = "g2g3"
    #: "segments" modunda (ya da yay firmware sınırına sığmadığında) parça boyu.
    arc_segment_mm: float = 1.0


@dataclass
class JogConfig:
    feed_mm_min: float = 1500.0
    steps_mm: list[float] = field(default_factory=lambda: [0.1, 1.0, 10.0, 50.0])


@dataclass
class DrawConfig:
    #: Serbest çizim seyreltilirken çizginin en çok sapması (RDP toleransı).
    #: Fineliner ucu ~0,4 mm; yarısı kadar sapma kağıtta görünmez.
    tolerance_mm: float = 0.2


@dataclass
class MachineConfig:
    serial: SerialConfig = field(default_factory=SerialConfig)
    area: AreaConfig = field(default_factory=AreaConfig)
    motion: MotionConfig = field(default_factory=MotionConfig)
    pen: PenConfig = field(default_factory=PenConfig)
    homing: HomingConfig = field(default_factory=HomingConfig)
    stream: StreamConfig = field(default_factory=StreamConfig)
    jog: JogConfig = field(default_factory=JogConfig)
    draw: DrawConfig = field(default_factory=DrawConfig)

    def validate(self) -> list[str]:
        """Ayarlardaki açık hataları listele (boş liste = sorun yok)."""
        problems = []
        if self.area.width_mm <= 0 or self.area.height_mm <= 0:
            problems.append("Çalışma alanı pozitif olmalı")
        elif not (0 <= self.area.margin_mm and 2 * self.area.margin_mm < min(self.area.width_mm,
                                                                          self.area.height_mm)):
            problems.append("Kenar payı 0 ile alanın yarısı arasında olmalı")
        if not (self.motion.feed_min <= self.motion.feed_default <= self.motion.feed_max):
            problems.append("feed_default, feed_min ile feed_max arasında olmalı")
        if self.stream.arc_mode not in ("g2g3", "segments"):
            problems.append("arc_mode 'g2g3' ya da 'segments' olmalı")
        if self.serial.baud <= 0:
            problems.append("baud pozitif olmalı")
        if not (PEN_WIDTH_RANGE[0] <= self.pen.width_mm <= PEN_WIDTH_RANGE[1]):
            problems.append(f"Kalem kalınlığı {PEN_WIDTH_RANGE[0]:g}–{PEN_WIDTH_RANGE[1]:g} mm "
                            "arasında olmalı")
        return problems


# Dosyadaki bölüm adı -> MachineConfig alanı. Sıra, yazılan dosyadaki sıradır.
_SECTIONS = ("serial", "area", "motion", "pen", "homing", "stream", "jog", "draw")

_HEADER = """\
# XY Plotter masaüstü uygulaması - makine ayarları
# Varsayılan değerler firmware B12 ile aynıdır (firmware/firmware_ccs/inc/config.h).
# Firmware'deki bir sabiti değiştirirseniz buradaki karşılığını da değiştirin.
# Silinen anahtarlar varsayılan değeri alır. Birimler: mm, mm/dk, s.
"""


def default_config_path() -> Path:
    """Ayar dosyasının yeri: %APPDATA%/xyplotter/machine.toml (yoksa ~/.xyplotter)."""
    base = os.environ.get("APPDATA")
    root = Path(base) / "xyplotter" if base else Path.home() / ".xyplotter"
    return root / "machine.toml"


def _merge(section_obj: Any, values: dict[str, Any]) -> list[str]:
    """TOML'dan okunan değerleri dataclass'a yaz; bilinmeyen anahtarları bildir."""
    unknown = []
    names = {f.name: f for f in fields(section_obj)}
    for key, value in values.items():
        if key not in names:
            unknown.append(key)
            continue
        current = getattr(section_obj, key)
        # Tamsayı yazılmış bir float alanı (width_mm = 360) float'a çevir.
        if isinstance(current, float) and isinstance(value, int):
            value = float(value)
        if isinstance(current, list):
            value = [float(v) for v in value]
        if type(value) is not type(current):
            raise ValueError(f"{key}: {type(current).__name__} bekleniyordu, {value!r} geldi")
        setattr(section_obj, key, value)
    return unknown


def load_config(path: Path | None = None, create: bool = True) -> tuple[MachineConfig, list[str]]:
    """Ayar dosyasını oku. (ayarlar, uyarılar) döndürür.

    Dosya yoksa ve create=True ise varsayılanlarla oluşturulur.
    """
    path = path or default_config_path()
    cfg = MachineConfig()
    warnings: list[str] = []
    if not path.exists():
        if create:
            save_config(cfg, path)
        return cfg, warnings
    with path.open("rb") as fh:
        data = tomllib.load(fh)
    for name, values in data.items():
        if name not in _SECTIONS or not isinstance(values, dict):
            warnings.append(f"Bilinmeyen bölüm: [{name}]")
            continue
        for key in _merge(getattr(cfg, name), values):
            warnings.append(f"Bilinmeyen anahtar: [{name}] {key}")
    warnings.extend(cfg.validate())
    return cfg, warnings


def _toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    return repr(value)


def save_config(cfg: MachineConfig, path: Path | None = None) -> Path:
    """Ayarları TOML olarak yaz. (tomllib yalnızca okur; yazıcıyı kendimiz yazdık,
    dosya düz bölümlerden oluştuğu için birkaç satır yetiyor.)"""
    path = path or default_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    out = [_HEADER]
    data = asdict(cfg)
    for name in _SECTIONS:
        out.append(f"\n[{name}]")
        for key, value in data[name].items():
            out.append(f"{key} = {_toml_value(value)}")
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    return path
