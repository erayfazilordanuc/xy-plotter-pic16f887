"""
gcode/parser.py - G-code satırlarını ayrıştırma (saf fonksiyonlar).

Genel G-code okur: başka programların ürettiği dosyalarda yorum (";", "( )"),
satır numarası ("N10") ve checksum ("*57") olabilir. Bunlar burada ayıklanır.
Bir komutun firmware'de desteklenip desteklenmediği burada değil, doğrulama
aşamasında kontrol edilir; ayrıştırıcı yalnızca satırı parçalarına ayırır.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional


class GCodeSyntaxError(ValueError):
    """Satır G-code olarak okunamadı."""


@dataclass(frozen=True)
class GCommand:
    """Ayrıştırılmış tek bir komut.

    name   : "G1", "M3" gibi; numara normalleştirilir ("G01" -> "G1")
    params : {"X": 10.0, "Y": 5.0, ...}
    raw    : dosyadaki satırın orijinal hâli
    """

    name: str
    params: dict[str, float] = field(default_factory=dict)
    raw: str = ""

    def get(self, letter: str, default: Optional[float] = None) -> Optional[float]:
        return self.params.get(letter, default)

    def has(self, letter: str) -> bool:
        return letter in self.params


# "X-12.5", "Y .5", "G01": harf, isteğe bağlı boşluk, işaretli ondalık sayı
_WORD = re.compile(r"\s*([A-Za-z])\s*([+-]?(?:\d+\.?\d*|\.\d+))")
_PAREN_COMMENT = re.compile(r"\([^)]*\)")
_CHECKSUM = re.compile(r"\*\d+\s*$")


def strip_comment(line: str) -> str:
    """Yorumları ve checksum'ı sil, kenar boşluklarını kırp.

    Parantez yorumları önce silinir: "(kare; 40 mm)" içindeki ';' satırı
    ortadan bölmesin."""
    line = _PAREN_COMMENT.sub(" ", line)
    line = line.split(";", 1)[0]
    line = _CHECKSUM.sub("", line)
    return line.strip()


def _command_name(letter: str, number: str) -> str:
    value = float(number)
    if value.is_integer():
        return f"{letter}{int(value)}"
    return f"{letter}{number}"        # "G1.5" gibi: desteklenmez, olduğu gibi kalsın


def parse_line(line: str) -> Optional[GCommand]:
    """Bir satırı ayrıştır. Boş satır ya da yalnızca yorumsa None döndür.

    Hatalı satırda GCodeSyntaxError atar.
    """
    body = strip_comment(line)
    if not body:
        return None
    pos = 0
    name: Optional[str] = None
    params: dict[str, float] = {}
    while pos < len(body):
        m = _WORD.match(body, pos)
        if not m:
            rest = body[pos:].strip()
            if not rest:
                break
            raise GCodeSyntaxError(f"Okunamayan kısım: '{rest}'")
        pos = m.end()
        letter, number = m.group(1).upper(), m.group(2)
        if letter == "N" and name is None and not params:
            continue                      # satır numarası: firmware tanımaz, atıyoruz
        if letter in "GM":
            if name is not None:
                raise GCodeSyntaxError(
                    f"Bir satırda birden fazla komut var ({name}, {letter}{number}); "
                    "firmware her satırda tek komut kabul eder")
            name = _command_name(letter, number)
            continue
        if letter in params:
            raise GCodeSyntaxError(f"{letter} parametresi iki kez yazılmış")
        params[letter] = float(number)
    if name is None:
        raise GCodeSyntaxError("Satırda G ya da M komutu yok")
    return GCommand(name=name, params=params, raw=line.rstrip("\r\n"))
