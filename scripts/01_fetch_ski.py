"""Türkiye'deki kayak altyapısını (pist, lift, kış sporları alanı) OpenStreetMap Overpass API'den çeker.

Kullanım:  uv run --with requests python -I 01_fetch_ski.py <cikti_klasoru>
Çıktı:     <cikti_klasoru>/ski.json  (ham Overpass yanıtı)
Veri lisansı: © OpenStreetMap katkıcıları, ODbL.
"""
import json
import sys
import time
from pathlib import Path

import requests

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)

ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
HEADERS = {"User-Agent": "ski-map-builder/0.1 (personal, non-commercial)"}

QUERY = """
[out:json][timeout:240];
area["ISO3166-1"="TR"][admin_level=2]->.tr;
(
  way["piste:type"="downhill"](area.tr);
  relation["piste:type"="downhill"](area.tr);
  way["aerialway"~"^(cable_car|gondola|mixed_lift|chair_lift|drag_lift|t-bar|j-bar|platter|rope_tow|magic_carpet)$"](area.tr);
  way["landuse"="winter_sports"](area.tr);
  relation["landuse"="winter_sports"](area.tr);
  relation["site"="piste"](area.tr);
);
out geom tags;
"""


def run(query: str) -> dict:
    last = None
    for url in ENDPOINTS:
        for attempt in range(2):
            try:
                r = requests.post(url, data={"data": query}, headers=HEADERS, timeout=300)
                if r.status_code == 200:
                    return r.json()
                last = f"{url} -> HTTP {r.status_code}: {r.text[:200]}"
            except Exception as e:  # noqa: BLE001
                last = f"{url} -> {e}"
            time.sleep(5)
    raise SystemExit(f"Overpass başarısız: {last}")


data = run(QUERY)
(OUT / "ski.json").write_text(json.dumps(data))
els = data.get("elements", [])
kinds = {}
for e in els:
    t = e.get("tags", {})
    k = "piste" if "piste:type" in t else ("lift" if "aerialway" in t else ("area" if t.get("landuse") == "winter_sports" else ("site" if t.get("site") else "other")))
    kinds[k] = kinds.get(k, 0) + 1
print("eleman:", len(els), kinds)
