"""Havalimanları ve 81 il merkezini Overpass'tan çeker (03'ün son adımı; ayrı da çalıştırılabilir).
Kullanım: uv run --with requests python -I 03b_fetch_meta.py <raw_klasor>
"""
import json, sys, time
from pathlib import Path
import requests
RAW = Path(sys.argv[1])
EP = ["https://maps.mail.ru/osm/tools/overpass/api/interpreter", "https://overpass-api.de/api/interpreter"]
H = {"User-Agent": "ski-map-builder/0.1 (personal, non-commercial)"}
Q = {
 "airports.json": '[out:json][timeout:120];area["ISO3166-1"="TR"][admin_level=2]->.tr;nwr["aeroway"="aerodrome"]["iata"](area.tr);out center tags;',
 "iller.json": '[out:json][timeout:180];area["ISO3166-1"="TR"][admin_level=2]->.tr;relation["boundary"="administrative"]["admin_level"="4"](area.tr)->.r;.r out body;node(r.r:"admin_centre");out;',
}
for fn, q in Q.items():
    if (RAW / fn).exists():
        continue
    for attempt in range(4):
        ok = False
        for url in EP:
            try:
                r = requests.post(url, data={"data": q}, headers=H, timeout=240)
                if r.status_code == 200 and r.text.lstrip().startswith("{"):
                    (RAW / fn).write_text(r.text); ok = True; break
                print(" ", url, r.status_code)
            except Exception as e:
                print(" ", url, e)
            time.sleep(10)
        if ok:
            break
    print(fn, "tamam" if (RAW / fn).exists() else "BAŞARISIZ")
