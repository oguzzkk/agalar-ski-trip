"""Ham kayak verisini (ski.json) merkezlere kümeler ve özetini yazdırır / kaydeder.

Kullanım: uv run python -I 02_cluster.py <raw_klasor>
Çıktı:    <raw_klasor>/clusters.json
"""
import json
import math
import sys
from pathlib import Path

RAW = Path(sys.argv[1])
data = json.loads((RAW / "ski.json").read_text())


def hav(a, b):
    R = 6371.0
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    d = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R * math.asin(math.sqrt(d))


def coords(e):
    if e["type"] == "way":
        return [(p["lat"], p["lon"]) for p in e.get("geometry", []) if p]
    if e["type"] == "relation":
        out = []
        for m in e.get("members", []):
            for p in m.get("geometry", []) or []:
                if p:
                    out.append((p["lat"], p["lon"]))
        return out
    return []


feats = []
for e in data["elements"]:
    c = coords(e)
    if not c:
        continue
    t = e.get("tags", {})
    lat = sum(p[0] for p in c) / len(c)
    lon = sum(p[1] for p in c) / len(c)
    length = sum(hav(c[i], c[i + 1]) for i in range(len(c) - 1)) if e["type"] == "way" else 0.0
    feats.append({"id": f'{e["type"][0]}{e["id"]}', "type": e["type"], "tags": t, "c": c, "ctr": (lat, lon), "len": length})

# single-linkage kümeleme: herhangi iki nokta arası < 4 km ise aynı merkez
TH = 4.0
n = len(feats)
parent = list(range(n))


def find(i):
    while parent[i] != i:
        parent[i] = parent[parent[i]]
        i = parent[i]
    return i


def close(f, g):
    # hızlı ön eleme
    if hav(f["ctr"], g["ctr"]) > 60:
        return False
    fs = f["c"][:: max(1, len(f["c"]) // 25)] + [f["c"][-1]]
    gs = g["c"][:: max(1, len(g["c"]) // 25)] + [g["c"][-1]]
    return any(hav(p, q) < TH for p in fs for q in gs)


for i in range(n):
    for j in range(i + 1, n):
        if find(i) != find(j) and close(feats[i], feats[j]):
            parent[find(i)] = find(j)

groups = {}
for i, f in enumerate(feats):
    groups.setdefault(find(i), []).append(f)

clusters = []
for fs in groups.values():
    lifts = [f for f in fs if "aerialway" in f["tags"]]
    pistes = [f for f in fs if f["tags"].get("piste:type") == "downhill" and f["type"] == "way"]
    names = sorted({f["tags"].get("name") for f in fs if f["tags"].get("landuse") == "winter_sports" or f["tags"].get("site")} - {None})
    lnames = sorted({f["tags"].get("name") for f in lifts if f["tags"].get("name")})
    pts = [p for f in fs for p in f["c"]]
    lat = sum(p[0] for p in pts) / len(pts)
    lon = sum(p[1] for p in pts) / len(pts)
    diff = {}
    for p in pistes:
        d = p["tags"].get("piste:difficulty", "?")
        diff[d] = diff.get(d, 0) + p["len"]
    clusters.append({
        "lat": round(lat, 5), "lon": round(lon, 5),
        "bbox": [min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)],
        "n_lift": len(lifts),
        "lift_types": sorted({f["tags"]["aerialway"] for f in lifts}),
        "piste_km": round(sum(p["len"] for p in pistes), 1),
        "diff_km": {k: round(v, 1) for k, v in diff.items()},
        "area_names": names,
        "lift_names": lnames[:6],
        "ids": [f["id"] for f in fs],
    })

clusters.sort(key=lambda c: (-c["n_lift"], -c["piste_km"]))
(RAW / "clusters.json").write_text(json.dumps(clusters, ensure_ascii=False))
for k, c in enumerate(clusters):
    print(f'{k:2d} {c["lat"]:.4f},{c["lon"]:.4f} lift={c["n_lift"]:2d} pist={c["piste_km"]:5.1f}km {c["area_names"]} {c["lift_names"][:3]} {c["diff_km"]}')
