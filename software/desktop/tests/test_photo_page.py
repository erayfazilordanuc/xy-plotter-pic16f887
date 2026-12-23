"""Telefon sayfasının fotoğraf -> çizgi dönüşümü (tarayıcı JS'i Node'da, sahte DOM ile).

Node yoksa atlanır. Resimler numpy ile üretilir: kağıda kalın kalemle çizilmiş bir
halka, yamuk ışık, kahverengi masa. Beklenen: halka tek çizgi olarak (iki kenarı değil)
alınır, kağıdın kenarı ve masa çizilmez, süre sınırına uyulur.
"""
import json
import math
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "xyplotter" / "remote" / "static" / "index.html"
HARNESS = Path(__file__).with_name("photo_page_harness.js")
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js yok")

W, H = 300, 400
RING = (150, 170, 70)          # merkez x, y, yarıçap (px)


def paper_photo(rng) -> np.ndarray:
    """Masada (kahverengi) kağıt, üstünde kalın kalemle halka ve çizgi; ışık yamuk."""
    yy, xx = np.mgrid[0:H, 0:W].astype(float)
    img = np.zeros((H, W, 3))
    img[:] = (120, 90, 60)
    paper = (xx > 25) & (xx < 275) & (yy > 20) & (yy < 380)
    light = 245 - 70 * (xx / W + yy / H) / 2                  # sağ alta doğru kararır
    for c in range(3):
        img[..., c] = np.where(paper, light, img[..., c])
    cx, cy, r = RING
    ink = np.abs(np.hypot(xx - cx, yy - cy) - r) < 3.0          # 6 px kalınlık
    ink |= (np.abs(xx - cx) < 3) & (yy > cy + r) & (yy < 340)  # sap
    img[ink] = (25, 25, 30)
    img += rng.normal(0, 5, img.shape)
    return np.clip(img, 0, 255)


def run(tmp_path, img: np.ndarray, **opt) -> dict:
    rgba = np.dstack([img, np.full(img.shape[:2], 255)]).astype(int).ravel().tolist()
    (tmp_path / "img.json").write_text(json.dumps({"W": img.shape[1], "H": img.shape[0], "rgba": rgba}))
    (tmp_path / "opt.json").write_text(json.dumps(opt))
    subprocess.run([NODE, str(HARNESS), str(PAGE), str(tmp_path / "img.json"), str(tmp_path / "opt.json"),
                    str(tmp_path / "out.json")], check=True, timeout=120)
    return json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))


def length(paths) -> float:
    return sum(math.dist(p[i], p[i + 1]) for p in paths for i in range(len(p) - 1))


def to_px(x, y, size=180.0, area=(210.0, 297.0)):
    mm = size / max(W, H)
    ox, oy = (area[0] - W * mm) / 2, (area[1] - H * mm) / 2
    return (x - ox) / mm, H - (y - oy) / mm


def test_thick_pen_drawing_becomes_single_lines_without_paper_edge(tmp_path):
    out = run(tmp_path, paper_photo(np.random.default_rng(1)), preset="balanced", size=180)
    paths = out["paths"]
    assert 1 <= len(paths) <= 6, out["info"]
    cx, cy, r = RING
    for p in paths:                                         # kağıt kenarı / masa yok
        for x, y in p:
            px, py = to_px(x, y)
            assert cx - r - 8 < px < cx + r + 8 and cy - r - 8 < py < 345, (px, py)
    mm = 180 / max(W, H)
    expected = (2 * math.pi * r + (340 - cy - r)) * mm        # halka + sap, TEK çizgi
    assert 0.8 * expected < length(paths) < 1.25 * expected


def test_without_background_cleanup_the_paper_edge_comes_back(tmp_path):
    out = run(tmp_path, paper_photo(np.random.default_rng(2)), preset="balanced", edges=False)
    xs = [to_px(x, y)[0] for p in out["paths"] for x, y in p]
    assert min(xs) < 40 and max(xs) > 260                   # kağıdın sol ve sağ kenarı


def test_time_limit_is_kept_by_dropping_shade_then_short_lines(tmp_path):
    rng = np.random.default_rng(3)
    img = np.clip(rng.normal(128, 70, (H, W, 1)).repeat(3, axis=2), 0, 255)   # gürültü: çok çizgi
    free = run(tmp_path, img, preset="detailed", limit=0)
    capped = run(tmp_path, img, preset="detailed", limit=5)
    assert free["est"] > 5 * 60
    assert capped["est"] <= 5 * 60 and capped["note"]
    assert len(capped["paths"]) < len(free["paths"])
