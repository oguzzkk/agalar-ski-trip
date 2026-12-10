"""Natural Earth (kamu malı) il sınırları + göller ve AWS Open Data 'terrarium'
yükseklik karolarını indirir.

Kullanım:  uv run --with requests python -I 04_fetch_dem.py <config.json> <raw_klasor>
Çıktı:     <raw_klasor>/ne/*.zip, <raw_klasor>/dem/{z}_{x}_{y}.png
Kaynaklar: naturalearthdata.com (public domain);
           registry.opendata.aws/terrain-tiles (Mapzen/Nextzen terrain tiles; SRTM, GMTED, ETOPO1 vb.)
"""
import json
import math
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

CFG = json.loads(Path(sys.argv[1]).read_text())
RAW = Path(sys.argv[2])
(RAW / "ne").mkdir(parents=True, exist_ok=True)
(RAW / "dem").mkdir(parents=True, exist_ok=True)
S = requests.Session()
S.headers["User-Agent"] = "ski-map-builder/0.1 (personal, non-commercial)"

NE = {
    "admin1.zip": "https://naciscdn.org/naturalearth/10m/cultural/ne_10m_admin_1_states_provinces.zip",
    "lakes.zip": "https://naciscdn.org/naturalearth/10m/physical/ne_10m_lakes.zip",
}
for name, url in NE.items():
    p = RAW / "ne" / name
    if not p.exists():
        r = S.get(url, timeout=300)
        r.raise_for_status()
        p.write_bytes(r.content)
    print(name, f"{p.stat().st_size/1e6:.1f} MB")


def tile_xy(lat, lon, z):
    n = 2 ** z
    x = int((lon + 180) / 360 * n)
    y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    return x, y


def tiles_for_bbox(s, w, n_, e, z):
    x0, y0 = tile_xy(n_, w, z)
    x1, y1 = tile_xy(s, e, z)
    return [(z, x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]


want = set()
# ulusal kabartma: Türkiye ve komşuları, z=7
want.update(tiles_for_bbox(35.0, 25.0, 42.9, 45.6, 7))
# merkez kabartmaları: büyükler z=12 (~±16 km), küçükler z=11 (~±13 km)
for r in CFG:
    z = 12 if r["tier"] == 1 else 11
    dlat = 0.145 if r["tier"] == 1 else 0.12
    dlon = dlat / math.cos(math.radians(r["lat"]))
    want.update(tiles_for_bbox(r["lat"] - dlat, r["lon"] - dlon, r["lat"] + dlat, r["lon"] + dlon, z))


def get(t):
    z, x, y = t
    p = RAW / "dem" / f"{z}_{x}_{y}.png"
    if p.exists() and p.stat().st_size > 0:
        return 0
    url = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
    for attempt in range(3):
        try:
            r = S.get(url, timeout=60)
            if r.status_code == 200 and r.content[:8] == b"\x89PNG\r\n\x1a\n":
                p.write_bytes(r.content)
                return len(r.content)
        except Exception:  # noqa: BLE001
            pass
        time.sleep(2)
    print("başarısız:", url)
    return 0


with ThreadPoolExecutor(8) as ex:
    total = sum(ex.map(get, sorted(want)))
print(f"karo: {len(want)}, indirilen: {total/1e6:.1f} MB")
