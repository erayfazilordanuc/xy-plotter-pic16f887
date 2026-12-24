"""Telefon sayfasının fotoğraf -> çizgi dönüşümü (tarayıcı JS'i Node'da, sahte DOM ile).

Node yoksa atlanır. Resimler numpy ile üretilir: kağıda kalın kalemle çizilmiş bir
halka, yamuk ışık, kahverengi masa. Beklenen: halka tek çizgi olarak (iki kenarı değil)
alınır, kağıdın kenarı ve masa çizilmez, süre sınırına uyulur; elle silinen arka plan
çizilmez ve kalan kısım boyuta sığdırılır.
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
SQUARE = (40, 290, 90, 350)    # istenmeyen ikinci şekil: x0, y0, x1, y1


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


def with_square(img: np.ndarray) -> np.ndarray:
    """Kağıda bir de kare çizilmiş (arka planda istenmeyen şey)."""
    yy, xx = np.mgrid[0:H, 0:W]
    x0, y0, x1, y1 = SQUARE
    inside = (xx >= x0) & (xx <= x1) & (yy >= y0) & (yy <= y1)
    img[inside & ~((xx >= x0 + 6) & (xx <= x1 - 6) & (yy >= y0 + 6) & (yy <= y1 - 6))] = (25, 25, 30)
    return img


def in_square(paths) -> bool:
    x0, y0, x1, y1 = SQUARE
    return any(x0 - 4 < px < x1 + 4 and y0 - 4 < py < y1 + 4
               for p in paths for px, py in (to_px(x, y) for x, y in p))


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


def test_lasso_keeps_only_the_subject_and_enlarges_it(tmp_path):
    img = with_square(paper_photo(np.random.default_rng(4)))
    plain = run(tmp_path, img, preset="balanced", size=180)
    assert in_square(plain["paths"])                      # elle silmeden kare de çizilir
    lasso = [[70, 88], [232, 88], [232, 346], [70, 346]]  # yalnız halka ve sapın çevresi
    out = run(tmp_path, img, preset="balanced", size=180, lasso=lasso)
    assert 1 <= len(out["paths"]) <= 6, out["info"]
    cx, cy, r = RING
    # Kare yok; kırpılan kutu (uzun kenarı ~280 px) 180 mm'ye sığdırıldığı için halka büyür.
    # Kırpınca resim logo gibi (ara ton az) ve 6 px çizgi kağıtta ~3,9 mm: dış hattıyla çizilir.
    single = (2 * math.pi * r + (340 - cy - r))
    assert 1.3 * single * 180 / max(W, H) < length(out["paths"]) < 2.5 * single * 180 / 270
    xs = [x for p in out["paths"] for x, _ in p]
    assert max(xs) - min(xs) > 2 * r * 180 / max(W, H) * 1.3


def test_eraser_removes_an_unwanted_part(tmp_path):
    img = with_square(paper_photo(np.random.default_rng(5)))
    out = run(tmp_path, img, preset="balanced", size=180, erase=[[[65, 320]], 42])
    assert not in_square(out["paths"])
    cx, cy, r = RING
    mm = 180 / max(W, H)
    assert length(out["paths"]) > 0.8 * (2 * math.pi * r + (340 - cy - r)) * mm


def test_auto_finds_the_subject_and_fits_the_time_limit(tmp_path):
    out = run(tmp_path, paper_photo(np.random.default_rng(6)), preset="balanced", size=180, limit=5,
              auto=True, bg=True)                         # Konuyu bul, sonra Otomatik yap
    mw, mh, mask = out["MW"], out["MH"], out["mask"]
    assert mask is not None, out["info"]
    k = mw / W
    keep = lambda x, y: mask[int(y * k) * mw + int(x * k)]
    cx, cy, r = RING
    assert keep(cx + r, cy) and keep(cx, cy - r) and keep(cx, 330)       # halka ve sap kalır
    assert not keep(5, 5) and not keep(W - 5, H - 5)                     # masa ve köşeler gider
    assert sum(mask) < 0.6 * mw * mh
    assert out["paths"] and out["est"] <= 5 * 60
    assert out["set"]["det"] == 800 and 76 <= out["set"]["sens"] <= 90   # 180 mm kağıda göre


def planet_photo(rng) -> np.ndarray:
    """Lacivert uzay, beyaz yıldız noktaları, bantlı turuncu gezegen (düz renkli zemin)."""
    img = np.empty((H, W, 3)); img[:] = (12, 16, 32)
    yy, xx = np.mgrid[0:H, 0:W]
    cx, cy, r = 150, 200, 100
    disc = (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r
    img[disc] = (235, 150, 80)
    img[disc & ((yy // 22) % 2 == 0)] = (190, 80, 35)                  # bantlar
    stars = []
    while len(stars) < 70:
        x, y = int(rng.integers(3, W - 4)), int(rng.integers(3, H - 4))
        if math.hypot(x - cx, y - cy) > r + 20:
            img[y:y + 2, x:x + 2] = 255; stars.append((x, y))
    return img, (cx, cy, r), stars


def test_auto_on_plain_background_keeps_the_outline_and_drops_stars(tmp_path):
    img, (cx, cy, r), stars = planet_photo(np.random.default_rng(9))
    out = run(tmp_path, img, preset="balanced", size=180, limit=0, auto=True, bg=True)
    mw, mask = out["MW"], out["mask"]
    assert mask is not None, out["info"]
    k = mw / W
    keep = lambda x, y: mask[int(y * k) * mw + int(x * k)]
    assert keep(cx, cy) and keep(cx + r - 2, cy) and keep(cx, cy - r + 2)
    assert not keep(3, 3) and not any(keep(x, y) for x, y in stars)    # uzay ve yıldızlar gider
    pts = [q for p in out["paths"] for q in p]
    xs, ys = [x for x, _ in pts], [y for _, y in pts]
    mx, my = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    R = (max(xs) - min(xs)) / 2
    assert abs((max(ys) - min(ys)) / 2 - R) < 0.08 * R                # dışta yıldız kalmadı: çizim yuvarlak
    bins = {int((math.degrees(math.atan2(y - my, x - mx)) + 180) // 10)
            for x, y in pts if abs(math.hypot(x - mx, y - my) - R) < 0.06 * R}
    assert len(bins) >= 32, len(bins)                                  # gezegenin dış çemberi çizildi


def test_auto_does_not_crop_the_photo(tmp_path):
    out = run(tmp_path, paper_photo(np.random.default_rng(7)), preset="balanced", limit=10, auto=True)
    assert out["mask"] is None and out["paths"]


UNDO_STEPS = """(() => {
  const r = {n0: photoPaths.length};
  const k = MW / bitmap.width;
  maskLasso([[70, 88], [232, 88], [232, 346], [70, 346]].map(([x, y]) => [x * k, y * k])); maskChanged(); processPhoto();
  r.n1 = photoPaths.length; r.m1 = !!mask;
  $("sens").value = "60"; commit(); processPhoto();
  $("undo").onclick(); processPhoto(); r.sens = $("sens").value; r.m2 = !!mask;
  $("undo").onclick(); processPhoto(); r.n3 = photoPaths.length; r.m3 = !!mask; r.canRedo = !$("redo").disabled;
  $("redo").onclick(); processPhoto(); r.n4 = photoPaths.length; r.m4 = !!mask;
  return r;
})()"""


def test_undo_and_redo_cover_background_and_settings(tmp_path):
    out = run(tmp_path, with_square(paper_photo(np.random.default_rng(8))), preset="balanced", after=UNDO_STEPS)
    r = out["after"]
    assert r["m1"] and r["n1"] != r["n0"]
    assert str(r["sens"]) == "84" and r["m2"]              # ayar geri alındı, silme duruyor
    assert not r["m3"] and r["n3"] == r["n0"]         # silme de geri alındı: baştaki çizim
    assert r["canRedo"] and r["m4"] and r["n4"] == r["n1"]


SWEEP = """(() => {
  const run = v => { $("sens").value = String(v); processPhoto(); return JSON.stringify(photoPaths); };
  const a = run(84), up = [88, 92, 96].map(run), b = run(84);
  return {same: a === b, grows: up.every((s, i) => s.length >= (i ? up[i - 1] : a).length)};
})()"""


def test_slider_back_and_forth_gives_the_same_drawing(tmp_path):
    """Sürgü ileri geri oynatılıp aynı değere dönünce çizim birebir aynı; artırdıkça çizgi azalmaz."""
    out = run(tmp_path, paper_photo(np.random.default_rng(10)), preset="balanced", limit=0, after=SWEEP)
    assert out["after"]["same"] and out["after"]["grows"]


BODIES = (10, 70, 130, 190, 250)


def people_photo() -> np.ndarray:
    """Gri duvar önünde, alttan resmin kenarıyla kesilen beş koyu 'gövde' (grup fotoğrafı gibi)."""
    yy, xx = np.mgrid[0:H, 0:W]
    img = np.full((H, W, 3), 225.0)
    for x0 in BODIES:
        img[(xx >= x0) & (xx < x0 + 40) & (yy > 150)] = (40, 40, 45)
    return img


def test_big_parts_cut_by_the_photo_border_are_kept(tmp_path):
    """Kenar temizliği yalnız küçük parçaları siler: resmin altından kesilen gövdeler çizilir."""
    out = run(tmp_path, people_photo(), preset="balanced", limit=0, edges=True)
    xs = [to_px(x, y)[0] for p in out["paths"] for x, y in p]
    for x0 in BODIES:
        assert any(x0 - 4 < x < x0 + 44 for x in xs), x0


def faint_and_dark_photo() -> np.ndarray:
    """Uzun soluk çizgiler (açık gri), kısa koyu çizgiler (göz, ağız gibi) ve koyu bir leke
    (kontrast germe soluk griyi siyaha çekmesin: resimde gerçekten koyu yer de var)."""
    img = np.full((H, W, 3), 240.0)
    img[384:400, 0:120] = 30
    for y in range(30, 380, 25):
        img[y:y + 3, 20:280] = 205
    for k in range(6):
        x, y = 40 + 40 * k, 42 + 50 * k
        img[y:y + 4, x:x + 14] = 30
    return img


def test_time_limit_drops_faint_lines_before_short_dark_ones(tmp_path):
    img = faint_and_dark_photo()
    free = run(tmp_path, img, preset="balanced", limit=0, sens=92)
    capped = run(tmp_path, img, preset="balanced", limit=free["est"] / 60 * 0.5, sens=92)
    assert capped["note"] and len(capped["paths"]) < len(free["paths"])
    pts = [to_px(x, y) for p in capped["paths"] for x, y in p]
    for k in range(6):                                     # koyu kısa çizgilerin hepsi duruyor
        x, y = 40 + 40 * k, 42 + 50 * k
        assert any(x - 3 < px < x + 17 and y - 3 < py < y + 7 for px, py in pts), k


def logo_image() -> np.ndarray:
    """Beyaz üstüne simsiyah, kalın (14 px) bir halka: logo gibi, ara ton yok."""
    yy, xx = np.mgrid[0:H, 0:W]
    img = np.full((H, W, 3), 255.0)
    img[np.abs(np.hypot(xx - 150, yy - 200) - 100) < 7] = 0
    return img


def test_logo_thin_band_is_one_line_thick_band_is_outlined(tmp_path):
    """Logoda kağıtta 1,5 mm'den ince koyu bant tek orta çizgidir; kalın bandın (harf, kalın
    çizgi) iki kenarı, yani dış hattı çizilir."""
    for size, lines in ((30.0, 1), (120.0, 2)):            # 14 px = 1,05 mm / 4,2 mm
        out = run(tmp_path, logo_image(), preset="balanced", limit=0, size=size)
        expected = lines * 2 * math.pi * 100 * size / max(W, H)
        got = length(out["paths"])
        assert 0.85 * expected < got < 1.2 * expected, (size, got / expected)
