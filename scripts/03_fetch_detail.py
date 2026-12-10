"""Her kayak merkezinin çevresini (yollar, yerleşimler, göller, oteller, zirveler),
havalimanlarını ve 81 il merkezini OpenStreetMap Overpass API'den çeker.

Kullanım:  uv run --with requests python -I 03_fetch_detail.py <config.json> <raw_klasor>
Çıktı:     <raw_klasor>/detail/<id>.json, airports.json, iller.json
Veri lisansı: © OpenStreetMap katkıcıları, ODbL.
"""
import json
import sys
import time
from pathlib import Path

import requests

CFG = json.loads(Path(sys.argv[1]).read_text())
RAW = Path(sys.argv[2])
(RAW / "detail").mkdir(parents=True, exist_ok=True)

ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
HEADERS = {"User-Agent": "ski-map-builder/0.1 (personal, non-commercial)"}


def run(query: str) -> dict:
    last = None
    for attempt in range(4):
        for url in ENDPOINTS:
            try:
                r = requests.post(url, data={"data": query}, headers=HEADERS, timeout=300)
                if r.status_code == 200 and r.text.lstrip().startswith("{"):
                    d = r.json()
                    if not d.get("remark", "").lower().startswith(("runtime error", "error")):
                        return d
                    last = f"{url} -> remark {d.get('remark')[:120]}"
                else:
                    last = f"{url} -> HTTP {r.status_code} {r.text[:120]!r}"
            except Exception as e:  # noqa: BLE001
                last = f"{url} -> {e}"
            print("  yeniden:", last, flush=True)
            time.sleep(10 + 15 * attempt)
    raise RuntimeError(last)


def detail_query(lat, lon, tier):
    big = tier == 1
    r_trunk = 25000 if big else 18000
    r_major = 12000 if big else 8000
    r_minor = 4000 if big else 2500
    r_town = 35000 if big else 25000
    r_vill = 12000 if big else 8000
    r_hotel = 7000 if big else 4000
    a = lambda r: f"(around:{r},{lat},{lon})"  # noqa: E731
    return f"""
[out:json][timeout:200];
(
  way{a(r_trunk)}["highway"~"^(motorway|trunk|primary|secondary|motorway_link|trunk_link|primary_link|secondary_link)$"];
  way{a(r_major)}["highway"~"^(tertiary|tertiary_link|unclassified)$"];
  way{a(r_minor)}["highway"~"^(residential|living_street|service)$"]["service"!~"parking_aisle|driveway|drive-through|emergency_access"]["access"!~"private|no"];
  node{a(r_town)}["place"~"^(city|town)$"]["name"];
  node{a(r_vill)}["place"~"^(village|hamlet|suburb|neighbourhood|quarter)$"]["name"];
  nwr{a(r_hotel)}["tourism"~"^(hotel|chalet|guest_house|hostel|apartment|motel|alpine_hut)$"];
  way{a(r_vill)}["natural"="water"];
  relation{a(r_vill)}["natural"="water"];
  node{a(r_major)}["natural"="peak"]["name"];
);
out geom tags;
"""


only = set(sys.argv[3:])
for i, r in enumerate(CFG):
    if only and r["id"] not in only:
        continue
    out = RAW / "detail" / f'{r["id"]}.json'
    if out.exists() and out.stat().st_size > 100:
        print("var:", r["id"])
        continue
    t0 = time.time()
    data = run(detail_query(r["lat"], r["lon"], r["tier"]))
    out.write_text(json.dumps(data))
    print(f'{r["id"]}: {len(data["elements"])} eleman, {out.stat().st_size/1e6:.2f} MB, {time.time()-t0:.0f}s', flush=True)
    time.sleep(3)

if not only:
    if not (RAW / "airports.json").exists():
        q = """
[out:json][timeout:120];
area["ISO3166-1"="TR"][admin_level=2]->.tr;
nwr["aeroway"="aerodrome"]["iata"](area.tr);
out center tags;
"""
        (RAW / "airports.json").write_text(json.dumps(run(q)))
        print("havalimanları alındı")
        time.sleep(3)
    if not (RAW / "iller.json").exists():
        # 'out body' üyeleri (admin_centre rolüyle) verir; düğümlerle id üzerinden eşleşir
        q = """
[out:json][timeout:180];
area["ISO3166-1"="TR"][admin_level=2]->.tr;
relation["boundary"="administrative"]["admin_level"="4"](area.tr)->.r;
.r out body;
node(r.r:"admin_centre");
out;
"""
        (RAW / "iller.json").write_text(json.dumps(run(q)))
        print("il merkezleri alındı")
