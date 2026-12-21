"""
protocol.py - XY plotter firmware'inin (B12) seri protokolü.

Firmware'e özgü bütün ayrıntılar yalnızca bu modülde durur:
  * satır biçimi: en uzun satır, satır sonu, sayı yazımı
  * firmware'in tanıdığı komutlar ve parametre harfleri
  * gelen baytları satırlara bölme
  * echo'yu (yansıtmayı) cevaptan ayırma
  * "ok" / "ERR n" ayrıştırma ve hata kodlarının metinleri
  * bilgi satırları: T=, M114, M119, açılış mesajı

Protokol değişirse yalnızca bu dosya (ve testleri) değişmeli. Kaynak doküman:
docs/protocol.md. Bölüm numaraları yorumlarda "(§n)" diye geçer.

Bu modül saf Python'dur: Qt'ye, seri porta ve saate bağlı değildir. Bu yüzden
birim testleriyle tamamen sınanabilir.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Optional

# ---------------------------------------------------------------------------
# Satır biçimi (§2)
# ---------------------------------------------------------------------------

#: Firmware'in satır tamponu 32 bayt (LINE_MAX). Biri sondaki 0 için ayrılıyor,
#: yani en fazla 31 karakter kabul ediliyor. Fazlası B12'de ERR 6 verir.
FIRMWARE_LINE_MAX = 31

# Firmware'in derlendiği çalışma alanı (config.h: X_MAX_MM, Y_MAX_MM). Hedef bu
# alanın dışındaysa kart ERR 4 verir. Uygulamadaki alan bundan küçük olabilir;
# büyükse firmware de değiştirilip yeniden derlenmeli.
FIRMWARE_AREA_MM = (420.0, 360.0)
FIRMWARE_HOME_MAX_MM = 450.0          # config.h: HOME_MAX_MM (G28'in arama boyu)

#: PC'nin göndereceği en uzun satır. Firmware'in halka tamponu en fazla 31 bayt
#: tutar. 31 karakter + '\r' = 32 bayt, firmware meşgulken '\r' düşebilir.
#: Bir karakter pay bırakıyoruz (§9).
SAFE_LINE_MAX = 30

#: Satır sonu: yalnızca '\r'. Firmware '\n' görünce echo'ya yeni satır basmıyor,
#: cevap echo'ya yapışıyor ("M3ok"). '\r' ile her şey ayrı satıra düşer (§2).
EOL = b"\r"

#: Firmware'in tanıdığı parametre harfleri (§6). Başka harf ERR 3 verir.
PARAM_LETTERS = frozenset("XYIJFS")

#: Firmware'in tanıdığı komutlar ve anlamlı parametreleri (§6).
#: Firmware aslında her komutta altı harfin hepsini kabul ediyor. Buradaki liste,
#: PC tarafının "bu parametre bu komutta işe yaramaz" uyarısı için.
SUPPORTED_COMMANDS: dict[str, frozenset[str]] = {
    "G0": frozenset("XYF"),     # F G0'da hızı değiştirmez ama kaydedilir
    "G1": frozenset("XYF"),
    "G2": frozenset("XYIJF"),
    "G3": frozenset("XYIJF"),
    "G28": frozenset(),
    "G92": frozenset("XY"),
    "M3": frozenset(),
    "M5": frozenset(),
    "M17": frozenset(),
    "M18": frozenset(),
    "M114": frozenset(),
    "M119": frozenset(),
    "M280": frozenset("S"),
    "M800": frozenset(),
}

#: Hata kodları (§5). Firmware yalnızca numarayı gönderir; metni biz ekliyoruz.
ERROR_TEXT: dict[int, str] = {
    1: "Bilinmeyen komut",
    2: "Sayı okunamadı",
    3: "Geçersiz parametre",
    4: "Çalışma alanı dışında",
    5: "Sıfırlama hatası (limit anahtarı bulunamadı)",
    6: "Satır çok uzun (31 karakteri aştı)",
}


def error_text(code: int) -> str:
    """ERR koduna karşılık gelen Türkçe açıklama."""
    return ERROR_TEXT.get(code, f"Bilinmeyen hata kodu {code}")


def format_number(value: float) -> str:
    """Sayıyı firmware'in okuyabileceği biçimde yaz.

    Firmware ondalık kısmın yalnızca ilk iki hanesini okur ve gerisini
    yuvarlamadan atar (1.999 -> 1.99). Bu yüzden biz önce 2 haneye
    *yuvarlıyoruz*. Üslü gösterim (1e-05) firmware'de ERR 3 verir, bu yüzden
    sabit noktalı yazıyoruz. Gereksiz sıfırları atmak satırı kısaltır;
    satır en fazla 30 karakter olabiliyor.
    """
    text = f"{round(value, 2):.2f}".rstrip("0").rstrip(".")
    if text in ("-0", ""):
        text = "0"
    return text


def build_line(command: str, **params: float) -> str:
    """Firmware'e gidecek bir satır oluştur: build_line("G1", X=10, Y=5.5).

    Önce okunaklı biçim ("G1 X10 Y5.5") denenir. 30 karakteri aşarsa
    boşluklar atılır ("G1X10Y5.5"); firmware boşluksuz yazımı da kabul ediyor.
    Hâlâ sığmıyorsa ValueError atılır.
    """
    command = command.upper()
    if command not in SUPPORTED_COMMANDS:
        raise ValueError(f"Firmware {command} komutunu tanımıyor")
    words = [command]
    for letter, value in params.items():
        letter = letter.upper()
        if letter not in PARAM_LETTERS:
            raise ValueError(f"Firmware {letter} parametresini tanımıyor")
        words.append(letter + format_number(value))
    line = " ".join(words)
    if len(line) > SAFE_LINE_MAX:
        line = "".join(words)
    if len(line) > SAFE_LINE_MAX:
        raise ValueError(f"Satır {SAFE_LINE_MAX} karaktere sığmıyor: {line}")
    return line


def check_line(line: str) -> list[str]:
    """Bir satırın protokol açısından gönderilebilir olup olmadığına bak.

    Yalnızca biçim kontrolü yapar: boş mu, ASCII mi, uzunluk. Komutun anlamı
    (desteklenen komut mu, alan içinde mi) gcode modülünün işi.
    Boş liste dönerse satır gönderilebilir.
    """
    problems: list[str] = []
    if not line.strip():
        # Firmware boş satıra hiç cevap vermez; gönderen sonsuza dek bekler.
        problems.append("Boş satır gönderilemez (firmware cevap vermez)")
    if any(not (0x20 <= ord(ch) <= 0x7E) for ch in line):
        # Firmware bu karakterleri sessizce atar; echo farklı çıkar.
        problems.append("Satırda ASCII dışı ya da kontrol karakteri var")
    if len(line) > SAFE_LINE_MAX:
        problems.append(f"Satır {len(line)} karakter; en fazla {SAFE_LINE_MAX} olabilir")
    return problems


def encode(line: str) -> bytes:
    """Satırı seri porta yazılacak baytlara çevir (satır sonu eklenir)."""
    problems = check_line(line)
    if problems:
        raise ValueError("; ".join(problems))
    return line.encode("ascii") + EOL


# ---------------------------------------------------------------------------
# Gelen baytları satırlara bölme
# ---------------------------------------------------------------------------

class LineSplitter:
    """Seri porttan parça parça gelen baytları tam satırlara böler.

    Firmware her satırı "\\r\\n" ile bitirir. Seri port ise baytları istediği
    gibi bölerek verebilir ("o", "k\\r\\n" gibi). Bu sınıf yarım satırı
    saklar ve yalnızca tamamlanan satırları döndürür.
    """

    def __init__(self) -> None:
        self._buf = bytearray()

    def feed(self, data: bytes) -> list[str]:
        self._buf.extend(data)
        lines: list[str] = []
        while True:
            idx = self._buf.find(b"\n")
            if idx < 0:
                break
            raw = bytes(self._buf[:idx])
            del self._buf[: idx + 1]
            lines.append(self._clean(raw))
        return lines

    @staticmethod
    def _clean(raw: bytes) -> str:
        # Terminalden elle geri silme yapılırsa firmware "\b \b" yansıtır.
        # Ekrandaki sonucu üretmek için her \b'yi bir terminal gibi işliyoruz:
        # önceki karakteri siler ("G1 X1\b \b2" -> "G1 X2").
        out: list[str] = []
        for ch in raw.decode("ascii", errors="replace"):
            if ch == "\b":
                if out:
                    out.pop()
            else:
                out.append(ch)
        return "".join(out).rstrip("\r")

    def pending(self) -> str:
        """Henüz satır sonu gelmemiş kısım (terminalde göstermek için)."""
        return self._buf.decode("ascii", errors="replace")

    def reset(self) -> None:
        self._buf.clear()


# ---------------------------------------------------------------------------
# Cevap satırları (§4)
# ---------------------------------------------------------------------------

_RE_OK = re.compile(r"^ok$")
_RE_ERR = re.compile(r"^ERR (\d+)$")
_RE_T = re.compile(r"^T=(\d+) ms$")
_RE_POS = re.compile(r"^X:(-?\d+\.\d+) Y:(-?\d+\.\d+)$")
_RE_ENDSTOPS = re.compile(r"^X_MIN:([01]) Y_MIN:([01]) BTN1:([01]) BTN2:([01])$")
_RE_BANNER = re.compile(r"^XY Plotter (\S+) hazir$")


@dataclass
class Reply:
    """Bir satırın sonucu: ok ya da ERR n, artı varsa bilgi satırları."""

    ok: bool
    code: Optional[int] = None              # ERR kodu (ok ise None)
    info: list[str] = field(default_factory=list)

    @property
    def move_ms(self) -> Optional[int]:
        """G0/G1/G2/G3'ün bildirdiği hareket süresi (ms) ya da None."""
        for line in self.info:
            ms = parse_move_time(line)
            if ms is not None:
                return ms
        return None

    @property
    def text(self) -> str:
        return "ok" if self.ok else f"ERR {self.code}: {error_text(self.code or 0)}"


def parse_result(line: str) -> Optional[Reply]:
    """Satır bir sonuç satırıysa ("ok", "ERR n") Reply döndür, değilse None."""
    if _RE_OK.match(line):
        return Reply(ok=True)
    m = _RE_ERR.match(line)
    if m:
        return Reply(ok=False, code=int(m.group(1)))
    return None


def parse_move_time(line: str) -> Optional[int]:
    """'T=1121 ms' -> 1121."""
    m = _RE_T.match(line)
    return int(m.group(1)) if m else None


def parse_position(line: str) -> Optional[tuple[float, float]]:
    """M114 bilgi satırı: 'X:10.00 Y:5.00' -> (10.0, 5.0)."""
    m = _RE_POS.match(line)
    return (float(m.group(1)), float(m.group(2))) if m else None


def parse_endstops(line: str) -> Optional[dict[str, bool]]:
    """M119 bilgi satırı -> {'X_MIN': False, 'Y_MIN': True, 'BTN1': ..., 'BTN2': ...}."""
    m = _RE_ENDSTOPS.match(line)
    if not m:
        return None
    keys = ("X_MIN", "Y_MIN", "BTN1", "BTN2")
    return {k: v == "1" for k, v in zip(keys, m.groups())}


def parse_banner(line: str) -> Optional[str]:
    """Açılış mesajı ise firmware sürümünü döndür ('B12'), değilse None.

    Açılış mesajı firmware'in yeniden başladığını gösterir: konum (0, 0)'a
    döner, kalem yukarıdadır.
    """
    m = _RE_BANNER.match(line)
    return m.group(1) if m else None


# ---------------------------------------------------------------------------
# Echo ayıklama: gönderilen bir satırın cevabını toplamak (§3)
# ---------------------------------------------------------------------------

class Feed(Enum):
    """Exchange.feed() sonucunun türü."""

    ECHO = auto()          # gönderdiğimiz satırın yansıması
    INFO = auto()          # echo'dan sonra, sonuçtan önce gelen bilgi satırı
    DONE = auto()          # sonuç geldi (ok / ERR)
    UNSOLICITED = auto()   # bize ait değil: buton, demo, açılış mesajı...


class Exchange:
    """Gönderilen tek bir satırın cevabını toplar.

    Neden gerekli: firmware her karakteri geri yansıtıyor ve kart üzerindeki
    butonlar da kendi komutlarını basıp "ok" üretebiliyor. Bir "ok"un bizim
    satırımıza ait olduğunu, ancak o satırın echo'sunu gördükten sonra
    söyleyebiliriz. Firmware satırları sırayla işlediği için echo'dan sonra
    gelen ilk sonuç satırı bizimdir (§3, kural 2).
    """

    def __init__(self, line: str) -> None:
        self.line = line
        self.echo_seen = False
        self.echo_truncated = False   # echo 31 karakterde kesildi (ERR 6 gelecek)
        self.info: list[str] = []
        self.reply: Optional[Reply] = None

    def feed(self, rx: str) -> Feed:
        if not self.echo_seen:
            if rx == self.line:
                self.echo_seen = True
                return Feed.ECHO
            if (len(rx) == FIRMWARE_LINE_MAX and len(self.line) > FIRMWARE_LINE_MAX
                    and self.line.startswith(rx)):
                # Normalde olmaz (biz 30 karakteri aşmayız); terminalden elle
                # uzun satır yazılırsa firmware ilk 31 karakteri yansıtır.
                self.echo_seen = True
                self.echo_truncated = True
                return Feed.ECHO
            return Feed.UNSOLICITED
        result = parse_result(rx)
        if result is not None:
            result.info = list(self.info)
            self.reply = result
            return Feed.DONE
        self.info.append(rx)
        return Feed.INFO
