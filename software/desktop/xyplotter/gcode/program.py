"""
gcode/program.py - bir G-code dosyasını firmware'e gönderilebilir hale getirir.

Dosyalar çoğu zaman başka bir programdan gelir (vpype, Inkscape eklentileri,
CNC programları). Firmware ise küçük bir alt kümeyi konuşur (docs/protocol.md
§6): satırda tek komut, en fazla 30 karakter, sayılarda en fazla 2 ondalık,
yalnızca G0-G3/G28/G92/M3/M5/M17/M18/M114/M119/M280/M800. load_program()
dosyayı satır satır okur ve her satır için şunu yapar:

  * yorumları, satır numarasını (N10), checksum'ı atar (parser.py)
  * komutsuz satırı ("X10 Y20") önceki hareket komutuyla tamamlar (modal)
  * firmware'in zaten varsaydığı komutları atlar (G21 mm, G90 mutlak, G17,
    G94, M2/M30 program sonu) ve satırı yeniden, kısa biçimde yazar
  * firmware'in yapamayacağı şeyleri HATA olarak işaretler (G91 göreli,
    G20 inç, Z ekseni, alan dışı hedef...). Hata varken dosya gönderilmez.
  * makinenin durumunu (konum, hız, kalem) satır satır izler: sınır kontrolü
    ve süre tahmini buradan
  * firmware'in yay sınırına (16 bit hesap: X 0..409,575 mm) sığmayan G2/G3'ü
    ~1 mm'lik G1 parçalarına böler (uyarı ile)

Sorunlar üç düzeydedir:
  ERROR   : gönderilmez. sendable=True olanları firmware de reddeder (ERR 1/3/4)
            ve hareket etmeden durur; "yine de gönder" ile durma davranışı
            denenebilir. sendable=False olanlar (Z, G91, çok uzun) gönderilemez.
  WARNING : satır değiştirildi ya da atlandı; sonuç büyük olasılıkla doğru
  INFO    : bilgi (atlanan G21/G90, eklenen M5)

Saf fonksiyonlardır: Qt'ye ve seri porta bağlı değildir.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, replace
from typing import Optional

from .. import protocol
from ..config import MachineConfig
from .machine import MachineState, apply, in_area, quantize, target_of
from .parser import GCodeSyntaxError, GCommand, parse_line, strip_comment
from .timing import arc_length, command_time

ERROR, WARNING, INFO = "error", "warning", "info"

#: Firmware'in zaten böyle çalıştığı için atlanan komutlar
_SKIP = {
    "G21": "mm birimi (firmware zaten mm kullanır)",
    "G90": "mutlak koordinat (firmware zaten mutlak çalışır)",
    "G17": "XY düzlemi (firmware yalnızca XY'de çalışır)",
    "G94": "dakikada hız (firmware F'yi zaten mm/dk okur)",
    "M2": "program sonu",
    "M30": "program sonu",
}
#: Karşılığı olan komutlar (diğer programların yazdığı)
_ALIAS = {"M84": "M18", "M4": "M3"}
#: Firmware'in yapamadığı ve sonucu bozacağı için gönderilemeyen komutlar
_UNSENDABLE = {
    "G91": "göreli koordinat (G91) desteklenmiyor; dosyayı mutlak koordinatla (G90) üretin",
    "G20": "inç birimi (G20) desteklenmiyor; dosyayı mm ile üretin",
}
_MOTION = ("G0", "G1", "G2", "G3")
ARC_IJ_MAX_MM = 250.0            # motion.c: ARC_IJ_MAX (20000 adım); fazlası ERR 3
_LINE_NUMBER = re.compile(r"^[Nn]\s*\d+\s*")
_BEFORE_COMMAND = re.compile(r"\s*(?=[GgMm]\s*[+-]?\d)")


def split_commands(body: str) -> list[str]:
    """Satırdaki komutları ayır: CAM programları "G21 G90 G17" ya da
    "G0 X10 M3" yazar, firmware satırda tek komut kabul eder."""
    body = _LINE_NUMBER.sub("", body)
    return [part for part in _BEFORE_COMMAND.split(body) if part.strip()]


@dataclass(frozen=True)
class Issue:
    line_no: int                 # dosyadaki satır (1'den), 0 = dosyanın tamamı
    level: str                   # ERROR | WARNING | INFO
    message: str
    sendable: bool = True        # ERROR için: firmware ERR verip güvenle durur mu
    count: int = 1               # aynı mesaj kaç satırda tekrarlandı (line_no ilki)


@dataclass
class Program:
    """Gönderilmeye hazır dosya."""

    name: str = ""
    lines: list[str] = field(default_factory=list)         # firmware'e gidecek satırlar
    source_lines: list[int] = field(default_factory=list)  # her satırın dosyadaki numarası
    issues: list[Issue] = field(default_factory=list)
    times: list[float] = field(default_factory=list)       # satır başına tahmini süre (s)
    states: list[MachineState] = field(default_factory=list)  # states[i] = i. satırdan ÖNCEKİ durum
    bbox: Optional[tuple[float, float, float, float]] = None  # hareketlerin kapladığı alan
    #: Kalem aşağıdayken gidilen yerlerin kapladığı alan (mürekkebin düştüğü yer).
    ink_bbox: Optional[tuple[float, float, float, float]] = None
    draw_mm: float = 0.0                                   # kalem aşağıdayken gidilen yol
    homes_first: bool = False    # ilk hareketten önce G28 ya da G92 var mı
    #: Konum bilinmeden yapılacak G28'lerin satır indeksleri. Süreleri taşıyıcının
    #: o anki yerine bağlı; times içinde en kötü durum (~94 s) yazar, ama toplam
    #: tahmine katılmaz (yoksa 35 saniyelik dosya "2 dk" görünüyor).
    uncertain: list[int] = field(default_factory=list)

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.level == ERROR]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.level == WARNING]

    @property
    def ok(self) -> bool:
        """Hatasız: doğrudan gönderilebilir."""
        return not self.errors

    @property
    def sendable_anyway(self) -> bool:
        """Hatalar var ama hepsi firmware'in de reddedeceği türden."""
        return bool(self.errors) and all(i.sendable for i in self.errors)

    @property
    def total_time(self) -> float:
        """Tahmini süre, süresi bilinemeyen G28 hariç."""
        return self.time_before(len(self.times))

    def time_before(self, index: int) -> float:
        """index. satıra kadar (o hariç) tahmini süre (bilinemeyen G28 hariç)."""
        return sum(self.times[:index]) - sum(self.times[i] for i in self.uncertain if i < index)

    def describe_total(self) -> str:
        """Örnek: "35 s", konum bilinmiyorsa "33 s + G28"."""
        return describe_time(self.total_time) + (" + G28" if self.uncertain else "")


class _Builder:
    def __init__(self, cfg: MachineConfig, start: MachineState, name: str) -> None:
        self.cfg = cfg
        self.state = start
        self.p = Program(name=name)
        self.moved = False
        self.xs: list[float] = []
        self.ys: list[float] = []
        self._seen: dict[tuple[str, str], int] = {}   # (düzey, mesaj) -> issues içindeki yeri
        self._oob_lines: set[int] = set()
        self._margin_lines: set[int] = set()
        self.ink: list[tuple[float, float, float, float]] = []   # kalem aşağıdaki parçaların kutuları
        self.offset: tuple[float, float] = (0.0, 0.0)            # load_program(offset=)
        self.scale: float = 1.0                                   # load_program(scale=)

    def issue(self, line_no: int, level: str, msg: str, sendable: bool = True) -> None:
        """Sorun ekle. Aynı mesaj başka satırda da çıkarsa yeni kayıt açılmaz,
        sayısı artar (ör. her satırdaki "M3 S1000" için tek uyarı)."""
        key = (level, msg)
        if key in self._seen:
            k = self._seen[key]
            self.p.issues[k] = replace(self.p.issues[k], count=self.p.issues[k].count + 1)
            return
        self._seen[key] = len(self.p.issues)
        self.p.issues.append(Issue(line_no, level, msg, sendable))

    def emit(self, line_no: int, cmd: GCommand, params: dict[str, float]) -> None:
        """Satırı firmware biçiminde yaz, durumu ilerlet."""
        if "F" in params:                          # firmware F'yi tam sayıya keser
            params = {**params, "F": float(math.trunc(params["F"]))}
        try:
            text = protocol.build_line(cmd.name, **params)
        except ValueError as exc:
            self.issue(line_no, ERROR, str(exc), sendable=False)
            return
        out = GCommand(cmd.name, params, text)
        before = self.state
        if cmd.name in ("G28", "G92") and not self.moved:
            self.p.homes_first = True
        if cmd.name in _MOTION:
            self.moved = True
        # Firmware'in sınır kontrolü: hedef (verilmeyen eksen yerinde kalır) alanda mı
        tx, ty = target_of(out, before, self.cfg)
        outside = cmd.name != "G28" and not in_area(tx, ty, self.cfg)
        if outside and line_no not in self._oob_lines:
            self._oob_lines.add(line_no)          # yay parçaları: satır başına tek hata
            a = self.cfg.area
            self.issue(line_no, ERROR, f"Hedef ({tx:g}, {ty:g}) çalışma alanının dışında "
                       f"(X 0–{a.width_mm:g}, Y 0–{a.height_mm:g} mm); firmware ERR 4 verir")
        # Firmware alan dışı satırı çalıştırmaz: konum ilerlemez (sonraki
        # satırlar bu yüzden ayrıca hata vermez).
        after = before if outside else apply(before, out, self.cfg)
        if not outside:
            self._check_ink(line_no, out, before, after)
        if cmd.name in _MOTION and not outside:
            self.xs.append(after.x)
            self.ys.append(after.y)
            if before.pen_down:
                if cmd.name in ("G2", "G3"):
                    self.p.draw_mm += arc_length(out, before, self.cfg)
                else:
                    self.p.draw_mm += math.hypot(after.x - before.x, after.y - before.y)
        if cmd.name == "G28" and not before.position_known:
            self.p.uncertain.append(len(self.p.lines))
        self.p.lines.append(text)
        self.p.source_lines.append(line_no)
        self.p.states.append(before)
        self.p.times.append(command_time(out, before, self.cfg))
        self.state = after

    def _check_ink(self, line_no: int, cmd: GCommand, before: MachineState,
                   after: MachineState) -> None:
        """Kalem kağıda değerken kenar payına girilmesin (config: area.margin_mm).

        Kalem kalkıkken alanın tamamı serbest: köşeye gidip konum tanımlamak ve
        işin sonunda (0, 0)'a dönmek kenardan geçer. Firmware bunu bilmez (kart
        kendi alanında her yere gider), bu yüzden "Yine de gönder" ile de
        gönderilmez."""
        box = None
        if cmd.name == "M3":
            box = (before.x, before.y, before.x, before.y)          # kalemin indiği yer
        elif cmd.name in _MOTION and before.pen_down:
            if cmd.name in ("G2", "G3"):
                cx = before.x + quantize(cmd.params.get("I", 0.0), self.cfg)
                cy = before.y + quantize(cmd.params.get("J", 0.0), self.cfg)
                r = math.hypot(cx - before.x, cy - before.y)
                box = (cx - r, cy - r, cx + r, cy + r)              # tam daire (güvenli taraf)
            else:
                box = (min(before.x, after.x), min(before.y, after.y),
                       max(before.x, after.x), max(before.y, after.y))
        if box is None:
            return
        self.ink.append(box)
        a = self.cfg.area
        if (a.in_drawable(box[0], box[1]) and a.in_drawable(box[2], box[3])) \
                or line_no in self._margin_lines:
            return
        self._margin_lines.add(line_no)
        what = "Kalem kenar payında iniyor" if cmd.name == "M3" else "Kalem aşağıdayken kenar payına giriyor"
        x0, y0, x1, y1 = a.drawable()
        self.issue(line_no, ERROR, f"{what}: kalem kağıtta X {x0:g}–{x1:g}, Y {y0:g}–{y1:g} mm "
                   f"arasında kalmalı (kenar payı {a.margin_mm:g} mm)", sendable=False)

    def raw(self, line_no: int, body: str) -> None:
        """Firmware'in reddedeceği satırı olduğu gibi ekle ("yine de gönder"
        seçilirse firmware ERR verip işi durdursun diye). Durum ilerlemez."""
        if protocol.check_line(body):
            return                                # gönderilemez biçim: zaten ayrıca hata var
        self.p.lines.append(body)
        self.p.source_lines.append(line_no)
        self.p.states.append(self.state)
        self.p.times.append(0.0)

    # ------------------------------------------------------------- yaylar
    def arc(self, line_no: int, cmd: GCommand, params: dict[str, float]) -> None:
        # Firmware I/J'yi de adıma çevirir (0,0125 mm): J-0.001 firmware'de J0 olur.
        i, j = quantize(params.get("I", 0.0), self.cfg), quantize(params.get("J", 0.0), self.cfg)
        if i == 0 and j == 0:
            self.issue(line_no, ERROR, "Yayda I ve J ikisi de 0 (merkez yok); firmware ERR 3 verir")
            try:
                self.raw(line_no, protocol.build_line(cmd.name, **params))
            except ValueError:
                pass                              # 30 karaktere sığmıyor: gönderilemez
            return
        s = self.state
        cx, cy = s.x + i, s.y + j
        r = math.hypot(i, j)
        xmax, ymax = self.cfg.area.arc_limits()
        fits = (cx - r >= 0 and cx + r <= xmax and cy - r >= 0 and cy + r <= ymax
                and abs(i) <= ARC_IJ_MAX_MM and abs(j) <= ARC_IJ_MAX_MM)
        if fits and self.cfg.stream.arc_mode != "segments":
            self.emit(line_no, cmd, params)
            return
        if self.cfg.stream.arc_mode != "segments":
            why = (f"yarıçap {ARC_IJ_MAX_MM:g} mm'den büyük" if max(abs(i), abs(j)) > ARC_IJ_MAX_MM
                   else f"dairenin tamamı firmware'in yay alanına (X 0–{xmax:g}, "
                        f"Y 0–{ymax:g} mm) sığmıyor")
            self.issue(line_no, WARNING, f"Yay G1 parçalarına bölündü: {why}. "
                       "Çizim aynı, parçalar arasında kısa duraklamalar olur")
        self._segments(line_no, cmd, params, cx, cy, r)

    def _segments(self, line_no: int, cmd: GCommand, params: dict[str, float],
                  cx: float, cy: float, r: float) -> None:
        s = self.state
        probe = GCommand(cmd.name, params)
        tx, ty = target_of(probe, s, self.cfg)
        a0 = math.atan2(s.y - cy, s.x - cx)
        a1 = math.atan2(ty - cy, tx - cx)
        ccw = cmd.name == "G3"
        sweep = (a1 - a0) % (2 * math.pi) if ccw else (a0 - a1) % (2 * math.pi)
        if sweep < 1e-9:
            sweep = 2 * math.pi
        n = max(2, math.ceil(r * sweep / max(self.cfg.stream.arc_segment_mm, 0.1)))
        g1 = GCommand("G1", {})
        for k in range(1, n + 1):
            if k == n:
                x, y = tx, ty                          # son parça tam hedefe
            else:
                a = a0 + (sweep if ccw else -sweep) * k / n
                x, y = cx + r * math.cos(a), cy + r * math.sin(a)
            seg = {"X": x, "Y": y}
            if k == 1 and "F" in params:
                seg["F"] = params["F"]
            self.emit(line_no, g1, seg)

    def finish(self) -> Program:
        if self.state.pen_down:
            self.emit(0, GCommand("M5"), {})
            self.issue(0, INFO, "Dosya kalem aşağıdayken bitiyordu: sonuna M5 eklendi")
        if self.xs:
            self.p.bbox = (min(self.xs), min(self.ys), max(self.xs), max(self.ys))
        if self.ink:
            self.p.ink_bbox = (min(b[0] for b in self.ink), min(b[1] for b in self.ink),
                               max(b[2] for b in self.ink), max(b[3] for b in self.ink))
        return self.p


def load_program(text: str, cfg: MachineConfig, start: Optional[MachineState] = None,
                 name: str = "", offset: tuple[float, float] = (0.0, 0.0),
                 scale: float = 1.0) -> Program:
    """G-code metnini oku ve firmware'e gönderilebilir Program'a çevir.

    start: gönderim başladığındaki makine durumu (konum, hız, kalem). İlk
    hareketin süresi ve konumu bilinmeyen başlangıç buna göre hesaplanır.
    offset: çizimi kağıtta kaydır (mm). G0-G3'ün X/Y'sine eklenir; I/J göreli
    olduğu için, G28/G92 de konum tanımı olduğu için değişmez. Kalem kalkıkken
    kaydırılan hedef alanın dışına düşerse alanın kenarına çekilir (sondaki
    "G0 X0 Y0" gibi dönüşler): kalem orada kağıda değmez.
    scale: çizimi (0, 0)'a göre büyüt / küçült; kaydırmadan önce uygulanır
    (yeni = eski x scale + offset). Yayların I/J'si de ölçeklenir.
    """
    b = _Builder(cfg, start or MachineState.power_on(cfg), name)
    b.offset = offset
    b.scale = scale
    last_motion: Optional[str] = None
    for line_no, raw in enumerate(text.splitlines(), 1):
        whole = strip_comment(raw)
        if not whole or whole == "%":             # "%": CNC dosyalarının baş/son işareti
            continue
        for body in split_commands(whole):
            last_motion = _one(b, line_no, body, last_motion)
    if not b.p.lines and not b.p.errors:
        b.issue(0, ERROR, "Dosyada gönderilecek komut yok", sendable=False)
    return b.finish()


def ink_paths(text: str, cfg: MachineConfig, offset: tuple[float, float] = (0.0, 0.0),
              scale: float = 1.0) -> list[tuple[tuple[float, float], ...]]:
    """Kalemin kağıda değerek çizdiği yollar (dosyayı Çizim sayfasına parça
    olarak eklemek için). load_program'ın okumasının aynısı: yaylar kısa
    doğrulara bölünür, offset / scale aynı anlamda. Alan sınırına bakılmaz:
    dosya başka bir makine ya da kağıt için yazılmış olabilir, yeri Çizim
    sayfasında ayarlanır."""
    free = replace(cfg, area=replace(cfg.area, width_mm=1e5, height_mm=1e5, margin_mm=0.0,
                                     arc_max_mm=1e5),
                   stream=replace(cfg.stream, arc_mode="segments"))
    p = load_program(text, free, offset=offset, scale=scale)
    out: list[tuple[tuple[float, float], ...]] = []
    cur: list[tuple[float, float]] = []
    for i, line in enumerate(p.lines[:-1]):        # son satır hareket olamaz (finish M5 ekler)
        before, after = p.states[i], p.states[i + 1]
        moving = line.split(" ", 1)[0] in ("G0", "G1")
        if moving and before.pen_down and (after.x, after.y) != (before.x, before.y):
            if not cur:
                cur.append((before.x, before.y))
            cur.append((after.x, after.y))
        elif cur and (not after.pen_down or (moving and not before.pen_down)
                      or (after.x, after.y) != cur[-1]):
            out.append(tuple(cur))
            cur = []
    if cur:
        out.append(tuple(cur))
    return out


def _one(b: _Builder, line_no: int, body: str, last_motion: Optional[str]) -> Optional[str]:
    """Tek komutu işle; geçerli modal hareket komutunu döndür."""
    try:
        cmd = parse_line(body)
    except GCodeSyntaxError as exc:
        # Komutsuz satır: G-code'da önceki hareket komutu geçerli kalır (modal).
        if last_motion and body[:1].upper() in "XYIJF":
            try:
                cmd = parse_line(f"{last_motion} {body}")
            except GCodeSyntaxError as exc2:
                b.issue(line_no, ERROR, f"Okunamadı: {exc2}", sendable=False)
                return last_motion
        else:
            b.issue(line_no, ERROR, f"Okunamadı: {exc}", sendable=False)
            return last_motion
    if cmd is None:
        return last_motion
    name_ = _ALIAS.get(cmd.name, cmd.name)
    if name_ != cmd.name:
        b.issue(line_no, INFO, f"{cmd.name} yerine {name_} gönderilecek")
        cmd = GCommand(name_, cmd.params, cmd.raw)
    if cmd.name in _SKIP:
        b.issue(line_no, INFO, f"{cmd.name} atlandı: {_SKIP[cmd.name]}")
        return last_motion
    if cmd.name in _UNSENDABLE:
        b.issue(line_no, ERROR, _UNSENDABLE[cmd.name], sendable=False)
        return last_motion
    if cmd.name == "G4":
        b.issue(line_no, WARNING, "G4 (bekleme) firmware'de yok, atlandı")
        return last_motion
    if cmd.name not in protocol.SUPPORTED_COMMANDS:
        b.issue(line_no, ERROR, f"{cmd.name} firmware'de yok; firmware ERR 1 verir")
        b.raw(line_no, body)
        return last_motion
    if cmd.name in _MOTION:
        last_motion = cmd.name
    params = dict(cmd.params)
    if "Z" in params:
        b.issue(line_no, ERROR, "Z ekseni yok: bu plotter kalemi M3 (indir) / M5 (kaldır) "
                "ile kullanır. Dosyayı kalem komutlarıyla üretin (aşama 5: SVG içe aktarma)",
                sendable=False)
        return last_motion
    if "E" in params:
        b.issue(line_no, ERROR, "E (ekstrüder) parametresi var: bu bir 3B yazıcı dosyası",
                sendable=False)
        return last_motion
    allowed = protocol.SUPPORTED_COMMANDS[cmd.name]
    extra = sorted(k for k in params if k not in allowed)
    if extra:
        for k in extra:
            del params[k]
        b.issue(line_no, WARNING, f"{cmd.name} için anlamsız parametre atıldı: "
                + ", ".join(extra))
    if cmd.name == "M280":
        sv = params.get("S")
        if sv is None or not 0 <= sv <= 180:
            b.issue(line_no, ERROR, "M280 için S 0–180 olmalı; firmware ERR 3 verir")
            b.raw(line_no, body)
            return last_motion
    if cmd.name in _MOTION and (b.offset != (0.0, 0.0) or b.scale != 1.0):
        _shift(b, cmd.name, params)
    if cmd.name in ("G2", "G3"):
        b.arc(line_no, cmd, params)
    else:
        b.emit(line_no, cmd, params)
    return last_motion


def _shift(b: _Builder, name: str, params: dict[str, float]) -> None:
    """Hareketin hedefini b.scale ile ölçekle, b.offset kadar kaydır (yerinde değiştirir)."""
    dx, dy = b.offset
    k = b.scale
    a = b.cfg.area
    if k != 1.0:
        for letter in ("I", "J"):                 # yay merkezi göreli: yalnız ölçeklenir
            if letter in params:
                params[letter] = round(params[letter] * k, 2)
    for letter, d, top in (("X", dx, a.width_mm), ("Y", dy, a.height_mm)):
        if letter not in params:
            continue
        v = round(params[letter] * k + d, 2)
        if not b.state.pen_down and name in ("G0", "G1"):
            v = min(max(v, 0.0), top)             # kalem kalkık: alanın içine çek
        params[letter] = v


def describe_time(seconds: float) -> str:
    """Süreyi okunaklı yaz: 45 s, 3 dk 05 s, 1 sa 02 dk."""
    s = int(round(seconds))
    if s < 60:
        return f"{s} s"
    m, s = divmod(s, 60)
    if m < 60:
        return f"{m} dk {s:02d} s"
    h, m = divmod(m, 60)
    return f"{h} sa {m:02d} dk"


def resume_lines(program: Program, index: int, now: MachineState,
                 cfg: MachineConfig) -> list[str]:
    """Duraklatmadan sonra index. satırdan devam etmeden önce gönderilecekler.

    Duraklatıldığında elle hareket edildiyse ya da kalem kaldırıldıysa,
    dosyanın beklediği duruma dönülür: kalem kalkar, beklenen noktaya G0 ile
    gidilir, kalem eski haline getirilir. Yoksa sıradaki satır jog yapılan
    yerden hedefe bir çizgi çizerdi.
    """
    if index >= len(program.states):
        return []
    want = program.states[index]
    out: list[str] = []
    pen_down = now.pen_down if now.pen_known else None
    moved = (abs(quantize(now.x, cfg) - want.x) > 1e-6
             or abs(quantize(now.y, cfg) - want.y) > 1e-6)
    if moved:
        if pen_down is not False:
            out.append("M5")
            pen_down = False
        out.append(protocol.build_line("G0", X=want.x, Y=want.y))
    if pen_down is None or pen_down != want.pen_down:
        out.append("M3" if want.pen_down else "M5")
    return out


def frame_lines(bbox: tuple[float, float, float, float], feed: float) -> list[str]:
    """Çizimin kapladığı dikdörtgeni kalem kalkıkken gezen satırlar.

    Çizmeden önce kağıdın ve kalemin yeri, makinenin bir yere çarpıp
    çarpmadığı görülsün diye. Kalem önce kalkar; köşelere G1 ile (feed hızında,
    G0'ın tam hızıyla değil) gidilir ve başlanan köşede durulur.
    """
    x0, y0, x1, y1 = bbox
    out = ["M5", protocol.build_line("G1", X=x0, Y=y0, F=feed)]
    for x, y in ((x1, y0), (x1, y1), (x0, y1), (x0, y0)):
        out.append(protocol.build_line("G1", X=x, Y=y))
    return out


__all__ = ["ERROR", "INFO", "WARNING", "Issue", "Program", "describe_time",
           "frame_lines", "load_program", "resume_lines"]
