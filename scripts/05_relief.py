"""Terrarium yükseklik karolarından 'kış haritası' kabartma görselleri üretir.

Kullanım:
  uv run --with numpy --with pillow --with shapely --with pyshp python -I 05_relief.py \
      <config.json> <raw_dem_klasor> <site_klasor> <raw_cikti_klasor>
Çıktı:
  <site>/img/tr.webp, tr-d.webp   ulusal kabartma (Web Mercator, z7), açık ve karanlık tema; kenarlar saydam
  <site>/img/r/<id>.webp, -d.webp merkez kabartması (z12 / z11, eş yükselti eğrili), kenarı dairesel saydam
  Karanlık sürüm ve kenar yumuşatma görsele gömülü: tarayıcıda CSS filter/mask yok, pinch zoom akıcı kalır.
  <raw_cikti>/relief_meta.json    her görselin enlem/boylam sınırları
  <raw_cikti>/dem_<id>.npz        örnekleme için yükseklik dizisi + konum bilgisi
"""
import io
import json
import math
import sys
import zipfile
from pathlib import Path

import numpy as np
import shapefile  # pyshp
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter
from shapely.geometry import shape
from shapely.ops import unary_union

CFG = json.loads(Path(sys.argv[1]).read_text())
DEM = Path(sys.argv[2])
SITE = Path(sys.argv[3])
OUTRAW = Path(sys.argv[4])
(SITE / "img" / "r").mkdir(parents=True, exist_ok=True)


def gx(lon, z):
    return (lon + 180) / 360 * 256 * 2 ** z


def gy(lat, z):
    return (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * 256 * 2 ** z


def lon_of(x, z):
    return x / (256 * 2 ** z) * 360 - 180


def lat_of(y, z):
    n = math.pi - 2 * math.pi * y / (256 * 2 ** z)
    return math.degrees(math.atan(math.sinh(n)))


def mosaic(s, w, n, e, z):
    x0, x1 = int(gx(w, z)), int(math.ceil(gx(e, z)))
    y0, y1 = int(gy(n, z)), int(math.ceil(gy(s, z)))
    tx0, tx1, ty0, ty1 = x0 // 256, (x1 - 1) // 256, y0 // 256, (y1 - 1) // 256
    big = np.zeros(((ty1 - ty0 + 1) * 256, (tx1 - tx0 + 1) * 256), np.float32)
    for tx in range(tx0, tx1 + 1):
        for ty in range(ty0, ty1 + 1):
            p = DEM / "dem" / f"{z}_{tx}_{ty}.png"
            a = np.asarray(Image.open(p).convert("RGB"), np.float32)
            el = a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768
            big[(ty - ty0) * 256:(ty - ty0 + 1) * 256, (tx - tx0) * 256:(tx - tx0 + 1) * 256] = el
    crop = big[y0 - ty0 * 256:y1 - ty0 * 256, x0 - tx0 * 256:x1 - tx0 * 256]
    bounds = [[lat_of(y1, z), lon_of(x0, z)], [lat_of(y0, z), lon_of(x1, z)]]  # [[s,w],[n,e]]
    return crop, bounds, (z, x0, y0)


def hex2rgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32)


# kış rampası: alçaklar soğuk adaçayı, 1800 m üstü kar
RAMP = [(-1, "#cfd8cc"), (400, "#d3dbcf"), (900, "#dce2d9"), (1400, "#e9ece9"), (1800, "#f6f8f9"), (2400, "#ffffff")]
SEA = hex2rgb("#2a5f8f")
SHADOW = hex2rgb("#6f8fb3")


def colorize(el, pix_m, zf, contours=False):
    ys, xs = np.gradient(el, pix_m)
    ys, xs = ys * zf, xs * zf
    slope = np.pi / 2 - np.arctan(np.hypot(xs, ys))
    aspect = np.arctan2(-xs, ys)
    az, alt = math.radians(315), math.radians(42)
    hs = np.sin(alt) * np.sin(slope) + np.cos(alt) * np.cos(slope) * np.cos(az - aspect)
    flat = math.sin(alt)
    L = np.clip(hs / flat, 0, 1.25)  # düz zemin = 1
    # renk rampası
    rgb = np.zeros(el.shape + (3,), np.float32)
    ks = [k for k, _ in RAMP]
    cs = [hex2rgb(c) for _, c in RAMP]
    e = np.clip(el, ks[0], ks[-1])
    for i in range(len(ks) - 1):
        m = (e >= ks[i]) & (e <= ks[i + 1])
        t = ((e - ks[i]) / (ks[i + 1] - ks[i]))[m][:, None]
        rgb[m] = cs[i] * (1 - t) + cs[i + 1] * t
    shade = np.clip(1 - L, 0, 1)[..., None]
    light = np.clip(L - 1, 0, 0.25)[..., None]
    out = rgb * (1 - 0.72 * shade) + SHADOW * (0.72 * shade) * 0.5
    out = out + (255 - out) * light * 1.6
    if contours:
        c = np.floor(el / 100)
        edge = np.zeros(el.shape, bool)
        edge[:, 1:] |= c[:, 1:] != c[:, :-1]
        edge[1:, :] |= c[1:, :] != c[:-1, :]
        idx = np.zeros(el.shape, bool)
        c5 = np.floor(el / 500)
        idx[:, 1:] |= c5[:, 1:] != c5[:, :-1]
        idx[1:, :] |= c5[1:, :] != c5[:-1, :]
        out[edge & (el > 0)] *= 0.9
        out[idx & (el > 0)] *= 0.8
    sea = el <= 0.5
    depth = np.clip(-el / 2500, 0, 1)[..., None]
    out[sea] = (SEA * (1 - 0.25 * depth) + 0)[sea]
    return np.clip(out, 0, 255).astype(np.uint8)


# --- Türkiye maskesi (komşuları soldurmak için) ---
zf = zipfile.ZipFile(DEM / "ne" / "admin1.zip")
shp = [n for n in zf.namelist() if n.endswith(".shp")][0][:-4]
rd = shapefile.Reader(shp=io.BytesIO(zf.read(shp + ".shp")), dbf=io.BytesIO(zf.read(shp + ".dbf")),
                      shx=io.BytesIO(zf.read(shp + ".shx")), encoding="utf-8")
flds = [f[0] for f in rd.fields[1:]]
tr = []
for sr in rd.iterShapeRecords():
    rec = dict(zip(flds, sr.record))
    if rec.get("adm0_a3") == "TUR" or rec.get("iso_a2") == "TR":
        tr.append(shape(sr.shape.__geo_interface__))
TR = unary_union(tr)
print("Türkiye il poligonu:", len(tr))

meta = {}


def save_pair(rgb, alpha, stem):
    """Açık + karanlık WebP, alfa kanallı. Karanlık = eski CSS filtresinin (brightness .56, saturate .85) aynısı."""
    a = Image.fromarray(np.clip(alpha * 255, 0, 255).astype(np.uint8), "L")
    light = Image.fromarray(rgb)
    dark = ImageEnhance.Brightness(ImageEnhance.Color(light).enhance(0.85)).enhance(0.56)
    out = []
    for im, suf in ((light, ""), (dark, "-d")):
        im = im.convert("RGBA")
        im.putalpha(a)
        f = stem.parent / f"{stem.name}{suf}.webp"
        im.save(f, "WEBP", quality=80, method=6)
        out.append(f.stat().st_size)
    return out

# --- ulusal ---
S_, W_, N_, E_ = 35.0, 25.0, 42.9, 45.6
el, b, gt = mosaic(S_, W_, N_, E_, 7)
pix = 156543.03 * math.cos(math.radians(39)) / 2 ** 7
img = colorize(el, pix, zf=5.5)
mask = Image.new("L", (el.shape[1], el.shape[0]), 0)
dr = ImageDraw.Draw(mask)
z, x0, y0 = gt
polys = TR.geoms if TR.geom_type == "MultiPolygon" else [TR]
for p in polys:
    ring = [(gx(lon, z) - x0, gy(lat, z) - y0) for lon, lat in p.exterior.coords]
    dr.polygon(ring, fill=255)
mask = np.asarray(mask.filter(ImageFilter.GaussianBlur(1.2)), np.float32)[..., None] / 255
land = (el > 0.5)[..., None]
fade = np.array([236, 239, 242], np.float32)
outside = img.astype(np.float32) * 0.35 + fade * 0.65
res = np.where(land, img * mask + outside * (1 - mask), img).astype(np.uint8)
hh, ww = res.shape[:2]
ax = np.clip(np.minimum(np.arange(ww), ww - 1 - np.arange(ww)) / (ww * 0.05), 0, 1)
ay = np.clip(np.minimum(np.arange(hh), hh - 1 - np.arange(hh)) / (hh * 0.08), 0, 1)
sizes = save_pair(res, ay[:, None] * ax[None, :], SITE / "img" / "tr")
meta["tr"] = b
print("tr.webp", res.shape, [f"{x/1e3:.0f} KB" for x in sizes], b)

# --- merkezler ---
for r in CFG:
    z = 12 if r["tier"] == 1 else 11
    dlat = 0.14 if r["tier"] == 1 else 0.115
    dlon = dlat / math.cos(math.radians(r["lat"]))
    el, b, gt = mosaic(r["lat"] - dlat, r["lon"] - dlon, r["lat"] + dlat, r["lon"] + dlon, z)
    pix = 156543.03 * math.cos(math.radians(r["lat"])) / 2 ** z
    img = colorize(el, pix, zf=2.6 if z == 12 else 3.0, contours=True)
    hh, ww = img.shape[:2]
    yy, xx = np.mgrid[0:hh, 0:ww]
    rr = np.hypot((xx - (ww - 1) / 2) / ((ww - 1) / 2), (yy - (hh - 1) / 2) / ((hh - 1) / 2))
    sizes = save_pair(img, np.clip((1 - rr) / 0.18, 0, 1), SITE / "img" / "r" / r["id"])
    np.savez_compressed(OUTRAW / f'dem_{r["id"]}.npz', el=el, gt=np.array(gt))
    meta[r["id"]] = b
    print(r["id"], img.shape, [f"{x/1e3:.0f} KB" for x in sizes], f"{el.min():.0f}..{el.max():.0f} m")

(OUTRAW / "relief_meta.json").write_text(json.dumps(meta))
