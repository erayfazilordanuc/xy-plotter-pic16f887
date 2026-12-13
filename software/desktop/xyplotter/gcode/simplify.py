"""
gcode/simplify.py - fareyle çizilen çizgiyi temizleme: yumuşatma ve nokta
seyreltme (Ramer-Douglas-Peucker, RDP).

Neden gerekli? Fareyle çizilen bir eğride milimetrede birkaç nokta olur. Her
nokta firmware'e ayrı bir G1 satırıdır: 9600 baud'da satır başına ~20-30 ms
seri hat süresi ve her parçada durup kalkma demek. Makine titrer, çizim uzar.

Yöntem: ilk ve son noktayı bir doğruyla birleştir. Aradaki noktalardan doğruya
en uzak olanı toleranstan yakınsa hepsi atılır. Değilse o nokta tutulur ve iki
yarıya aynı işlem uygulanır. Sonuçta hiçbir atılan nokta yeni çizgiden
toleranstan fazla uzakta kalmaz.

Önce yumuşatma: fare tam piksellerle ilerler, tuvalde 1 piksel ~0,8 mm
olabilir. Eğri çizginin basamakları bu yüzden toleranstan büyük kalır; RDP
onları gerçek köşe sanıp tutar ve kalem titrer. smooth() basamakları siler.
"""
from __future__ import annotations

import math

Point = tuple[float, float]


def segment_distance(p: Point, a: Point, b: Point) -> float:
    """p noktasının [a, b] doğru parçasına uzaklığı.

    Sonsuz doğruya değil parçaya: fare geri dönüp aynı hat üstünde daha ileri
    gittiyse o uç, doğruya uzaklığı 0 olsa da atılmamalı.
    """
    dx, dy = b[0] - a[0], b[1] - a[1]
    length2 = dx * dx + dy * dy
    if length2 == 0:
        return math.hypot(p[0] - a[0], p[1] - a[1])
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length2
    t = min(max(t, 0.0), 1.0)
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def rdp(points: list[Point] | tuple[Point, ...], tolerance: float) -> list[Point]:
    """Noktaları seyrelt; uçlar her zaman kalır.

    Özyineleme yerine yığın (stack) kullanır: uzun bir çizimde Python'un
    özyineleme sınırına takılmaz.
    """
    pts = list(points)
    if len(pts) < 3 or tolerance <= 0:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        first, last = stack.pop()
        far, far_d = -1, tolerance
        for i in range(first + 1, last):
            d = segment_distance(pts[i], pts[first], pts[last])
            if d > far_d:
                far, far_d = i, d
        if far >= 0:
            keep[far] = True
            stack.append((first, far))
            stack.append((far, last))
    return [p for p, k in zip(pts, keep) if k]


def resample(points: list[Point] | tuple[Point, ...], step: float) -> list[Point]:
    """Çizgi boyunca eşit aralıklı noktalar (uçlar korunur)."""
    pts = list(points)
    total = sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
    n = max(1, round(total / step)) if step > 0 else 1
    if total == 0:
        return pts[:1]
    out, need, gone = [pts[0]], total / n, 0.0
    target = need
    for a, b in zip(pts, pts[1:]):
        d = math.dist(a, b)
        while d > 0 and len(out) < n and gone + d >= target:
            t = (target - gone) / d
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
            target += need
        gone += d
    return out + [pts[-1]]


def smooth(points: list[Point] | tuple[Point, ...], pixel_mm: float,
           passes: int = 8) -> list[Point]:
    """Fare basamaklarını sil: piksel aralığında yeniden örnekle, sonra her
    noktayı komşularıyla ağırlıklı (1-2-1) ortala. Uçlar yerinde kalır.

    Etkisi yalnızca birkaç piksellik: 8 geçiş, yarıçapı ~2 piksel olan bir Gauss
    süzgecine denk. Eşit aralık şart: hızlı fare hareketinde noktalar seyrektir,
    doğrudan ortalansa büyük köşeler de yuvarlanırdı."""
    pts = resample(points, pixel_mm)
    for _ in range(passes):
        if len(pts) < 3:
            break
        pts = [pts[0],
               *(((a[0] + 2 * b[0] + c[0]) / 4, (a[1] + 2 * b[1] + c[1]) / 4)
                 for a, b, c in zip(pts, pts[1:], pts[2:])),
               pts[-1]]
    return pts


__all__ = ["Point", "rdp", "resample", "segment_distance", "smooth"]
