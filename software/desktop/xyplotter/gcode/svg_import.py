"""
gcode/svg_import.py - SVG dosyasından G-code (vpype + vpype-gcode ile).

Adımlar:
  1. read_svg(): vpype SVG'yi okur, eğrileri kısa doğrulara böler. Bir kez.
  2. convert(): döndür, ölçekle, çalışma alanına yerleştir; sonra vpype ile
       linemerge     uçları değen çizgileri birleştir (kalem daha az kalkar)
       linesort      çizim sırasını kalemin boşta gideceği yol kısalacak biçimde düzenle
       linesimplify  toleranstan az sapan noktaları at (RDP ile aynı amaç)
     ve gwrite_xyplotter.toml profiliyle G-code yaz.
Ayar değişince yalnızca 2. adım yeniden çalışır.

Üretilen metin, diskten açılmış bir dosya gibi load_program()'dan geçer: sınır
kontrolü ve süre hesabı tek yerde kalır.

SVG'den yalnızca ÇİZGİLER alınır: dolgu taranmaz, <text> ve <image> öğeleri
okunmaz (check_content uyarır).

vpype ve bağımlılıkları (numpy, scipy, shapely) ~1 saniyede yüklenir; uygulama
açılışını yavaşlatmasın diye ilk SVG açılırken, fonksiyon içinde yüklenir.
"""
from __future__ import annotations

import math
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Optional

from ..config import MachineConfig

if TYPE_CHECKING:
    import vpype as vp

PROFILE = Path(__file__).with_name("gwrite_xyplotter.toml")
MERGE_MM = 0.1               # bu kadar yakın uçlar aynı çizginin devamı sayılır
QUANTIZE_MM = 0.1            # eğriler okunurken parça boyu
MAX_CHORD_MM = 0.4           # alana sığacak kadar büyütülünce parça boyu bunu aşmasın
FIT_MM = 400.0


class SvgError(Exception):
    """Kullanıcıya gösterilecek okuma / çevirme hatası."""


@dataclass
class SvgDrawing:
    """Okunmuş SVG: çizgiler (vpype birimi: px, Y aşağı) ve uyarılar."""

    lines: "vp.LineCollection"
    width_mm: float                          # çizimin dosyadaki gerçek boyu
    height_mm: float
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class SvgOptions:
    fit: bool = True                         # çalışma alanına sığdır; değilse scale
    scale: float = 1.0                       # gerçek boyutun katı (fit kapalıyken)
    margin_mm: float = 10.0                  # makinenin kenar payı büyükse o kullanılır
    rotate: int = 0                          # saat yönünün tersine, 90'ın katı
    center: bool = True                      # değilse sol alta (kenar boşluğuyla)
    #: Hazır konum: satır b/m/t (alt, orta, üst) + sütun l/c/r (sol, orta, sağ),
    #: ör. "tl" = sol üst. Boşsa center kullanılır.
    anchor: str = ""
    #: Elle konum: çizimin sol alt köşesi (mm). Verilirse anchor ve center
    #: yok sayılır. Kenar payının dışına taşmasın diye içeri kırpılır.
    pos: Optional[tuple[float, float]] = None
    tolerance_mm: float = 0.2
    feed: float = 1500.0
    home: bool = False


@dataclass
class Converted:
    text: str                                # G-code
    polylines: list[list[tuple[float, float]]]   # önizleme, makine mm
    paths_before: int                        # birleştirmeden önceki çizgi sayısı
    scale: float                             # uygulanan ölçek
    origin: tuple[float, float] = (0.0, 0.0)  # çizimin sol alt köşesi, makine mm


def check_content(svg: str) -> list[str]:
    """vpype'ın sessizce atladığı öğeler için uyarılar."""
    out = []
    if re.search(r"<(?:\w+:)?text[\s>]", svg):
        out.append("Dosyada yazı (<text>) var, çizilmez. Çizim programında yazıyı yola "
                   "çevirin (Inkscape: Yol → Nesneyi Yola Dönüştür)")
    if re.search(r"<(?:\w+:)?image[\s>]", svg):
        out.append("Dosyada gömülü resim (<image>) var, çizilmez")
    return out


def read_svg(path: Path) -> SvgDrawing:
    """SVG dosyasını oku. Okunamazsa ya da çizgi yoksa SvgError."""
    import vpype as vp

    try:
        svg = path.read_bytes().decode("utf-8", errors="replace")
    except OSError as exc:
        raise SvgError(f"Dosya açılamadı: {exc}") from exc
    warnings = check_content(svg)
    mm = vp.convert_length("1mm")

    def read(chord_mm: float) -> "vp.LineCollection":
        try:
            # crop=False: sayfa sınırının dışına taşan çizgiler kesilmesin;
            # alana yerleştirmeyi biz yapıyoruz.
            return vp.read_svg(str(path), quantization=chord_mm * mm, crop=False)[0]
        except Exception as exc:                  # noqa: BLE001 (bozuk dosya her hatayı verebilir)
            raise SvgError(f"SVG okunamadı: {exc}") from exc

    lines = read(QUANTIZE_MM)
    box = lines.bounds()
    if box is None or lines.length() == 0:
        raise SvgError("Dosyada çizilecek çizgi yok. " + " ".join(warnings))
    # Küçük çizim (6 mm'lik ikon) alana sığdırılınca 60 kat büyür; 0,1 mm'lik
    # parçalar 6 mm olur ve daire köşeli çıkar. Gerekiyorsa daha ince oku.
    grow = FIT_MM / max(box[2] - box[0], box[3] - box[1]) * mm
    if QUANTIZE_MM * grow > MAX_CHORD_MM:
        lines = read(MAX_CHORD_MM / grow)
        box = lines.bounds()
    return SvgDrawing(lines, (box[2] - box[0]) / mm, (box[3] - box[1]) / mm, warnings)


def convert(drawing: SvgDrawing, opt: SvgOptions, cfg: MachineConfig,
            name: str = "svg") -> Converted:
    """Çizimi yerleştir, yolları düzenle, G-code yaz."""
    import vpype as vp
    import vpype_cli

    mm = vp.convert_length("1mm")
    lines = drawing.lines.clone()                     # clone() yalnızca ayarları kopyalar
    lines.extend(drawing.lines)
    # SVG'de Y aşağı, makinede yukarı: ayna + döndürme
    lines.scale(1 / mm, -1 / mm)                      # bundan sonra 1 birim = 1 mm
    lines.rotate(math.radians(opt.rotate))
    x0, y0, x1, y1 = lines.bounds()
    area_w, area_h = cfg.area.width_mm, cfg.area.height_mm
    margin = max(opt.margin_mm, cfg.area.margin_mm)   # kalem kenar payına girmesin
    room_w, room_h = area_w - 2 * margin, area_h - 2 * margin
    k = opt.scale
    if opt.fit:
        k = min(room_w / max(x1 - x0, 1e-6), room_h / max(y1 - y0, 1e-6))
    dx, dy = place(opt, (x1 - x0) * k, (y1 - y0) * k, area_w, area_h, margin)
    lines.translate(-x0, -y0)
    lines.scale(k)
    lines.translate(dx, dy)

    before = len(lines)
    lines.scale(mm)                                   # vpype komutları px bekler
    doc = vp.Document()
    doc.add(lines, 1)
    vp.config_manager.load_config_file(str(PROFILE))
    with tempfile.TemporaryDirectory(prefix="xyplotter-") as tmp:
        out = Path(tmp) / "out.gcode"
        steps = [f"linemerge --tolerance {MERGE_MM}mm", "linesort"]
        if opt.tolerance_mm > 0:
            steps.append(f"linesimplify --tolerance {opt.tolerance_mm:g}mm")
        steps.append(f'gwrite --profile xyplotter --default feed {opt.feed:.0f} "{out.as_posix()}"')
        try:
            doc = vpype_cli.execute(" ".join(steps), doc)
            body = out.read_text(encoding="utf-8")
        except Exception as exc:                      # noqa: BLE001
            raise SvgError(f"SVG çevrilemedi: {exc}") from exc
    polylines = [[(float(p.real / mm), float(p.imag / mm)) for p in line]
                 for layer in doc.layers.values() for line in layer]
    head = (f"; {name} - XY Plotter Kontrol (vpype) ile çevrildi\n"
            f"; {len(polylines)} yol (birleştirmeden önce {before}), ölçek {k * 100:.1f}%, "
            f"tolerans {opt.tolerance_mm:g} mm\n")
    return Converted(head + ("G28\n" if opt.home else "") + body, polylines, before, k, (dx, dy))


def place(opt: SvgOptions, w: float, h: float, area_w: float, area_h: float,
          margin: float) -> tuple[float, float]:
    """w x h mm'lik çizimin sol alt köşesi nereye gelsin (kenar payının içinde)."""
    lo_x, hi_x = margin, max(area_w - margin - w, margin)
    lo_y, hi_y = margin, max(area_h - margin - h, margin)
    if opt.pos is not None:
        return (min(max(opt.pos[0], lo_x), hi_x), min(max(opt.pos[1], lo_y), hi_y))
    if opt.anchor:
        row, col = opt.anchor[0], opt.anchor[1]
        x = {"l": lo_x, "c": (area_w - w) / 2, "r": hi_x}[col]
        y = {"b": lo_y, "m": (area_h - h) / 2, "t": hi_y}[row]
        return x, y
    if opt.center:
        return (area_w - w) / 2, (area_h - h) / 2
    return margin, margin


__all__ = ["Converted", "SvgDrawing", "SvgError", "SvgOptions", "check_content", "convert",
           "place", "read_svg"]
