"""Çevre verisi (03) henüz inmemiş merkezleri TEK Overpass sorgusunda çeker, sonra merkez merkez ayırır.
Overpass kuyruğu doluyken 13 ayrı sorgu yerine 1 sorgu çok daha hızlı biter.

Kullanım:  uv run --with requests python -I 03c_fetch_detail_batch.py <config.json> <raw_klasor>
Çıktı:     <raw_klasor>/detail/<id>.json (03 ile aynı biçim)
"""
import json
import math
import sys
import time
from pathlib import Path

import requests

CFG = json.loads(Path(sys.argv[1]).read_text())
RAW = Path(sys.argv[2])
EP = ["https://overpass-api.de/api/interpreter", "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
      "https://overpass.private.coffee/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
H = {"User-Agent": "ski-map-builder/0.1 (personal, non-commercial)"}

todo = [r for r in CFG if not (RAW / "detail" / f'{r["id"]}.json').exists()]
print("eksik:", [r["id"] for r in todo])
if not todo:
    raise SystemExit


def stmts(r):
    big = r["tier"] == 1
    R = dict(trunk=25000 if big else 18000, major=12000 if big else 8000, minor=4000 if big else 2500,
             town=35000 if big else 25000, vill=12000 if big else 8000, hotel=7000 if big else 4000)
    a = lambda k: f'(around:{R[k]},{r["lat"]},{r["lon"]})'  # noqa: E731
    return f"""
  way{a('trunk')}["highway"~"^(motorway|trunk|primary|secondary|motorway_link|trunk_link|primary_link|secondary_link)$"];
  way{a('major')}["highway"~"^(tertiary|tertiary_link|unclassified)$"];
  way{a('minor')}["highway"~"^(residential|living_street|service)$"]["service"!~"parking_aisle|driveway|drive-through|emergency_access"]["access"!~"private|no"];
  node{a('town')}["place"~"^(city|town)$"]["name"];
  node{a('vill')}["place"~"^(village|hamlet|suburb|neighbourhood|quarter)$"]["name"];
  nwr{a('hotel')}["tourism"~"^(hotel|chalet|guest_house|hostel|apartment|motel|alpine_hut)$"];
  way{a('vill')}["natural"="water"];
  relation{a('vill')}["natural"="water"];
  node{a('major')}["natural"="peak"]["name"];"""


q = "[out:json][timeout:600];\n(" + "".join(stmts(r) for r in todo) + "\n);\nout geom tags;"
data = None
for attempt in range(5):
    for url in EP:
        try:
            t0 = time.time()
            r = requests.post(url, data={"data": q}, headers=H, timeout=700)
            if r.status_code == 200 and r.text.lstrip().startswith("{"):
                d = r.json()
                if not str(d.get("remark", "")).lower().startswith(("runtime error", "error")):
                    data = d
                    print(f"{url}: {len(d['elements'])} eleman, {time.time()-t0:.0f}s")
                    break
            print("  yeniden:", url, r.status_code, r.text[:100].replace("\n", " "), flush=True)
        except Exception as e:  # noqa: BLE001
            print("  yeniden:", url, e, flush=True)
        time.sleep(15)
    if data:
        break
if not data:
    raise SystemExit("Overpass yanıt vermedi")


def hav(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    x = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(x))


def pts(e):
    if e["type"] == "node":
        return [(e["lat"], e["lon"])]
    if e["type"] == "way":
        return [(p["lat"], p["lon"]) for p in e.get("geometry", []) if p]
    return [(p["lat"], p["lon"]) for m in e.get("members", []) for p in (m.get("geometry") or []) if p]


for r in todo:
    c = (r["lat"], r["lon"])
    lim = 26 if r["tier"] == 2 else 36
    els = [e for e in data["elements"] if any(hav(c, p) <= lim for p in pts(e)[::3] + pts(e)[-1:])]
    (RAW / "detail" / f'{r["id"]}.json').write_text(json.dumps({"elements": els}))
    print(f'{r["id"]}: {len(els)} eleman')
