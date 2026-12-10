"""Sayfanın okuduğu veri dosyalarını üretir.

Kullanım:
  uv run --with numpy --with shapely --with pyshp python -I 06_data.py \
      <config.json> <raw_osm> <raw_dem> <site_klasor>
Çıktı:
  <site>/data/base.json     Türkiye sınırı, il sınırları, göller (Natural Earth)
  <site>/data/resorts.json  merkezler: konum, lift/pist özeti, rakım, havalimanı, yakın yerleşim; 81 il merkezi
  <site>/data/r/<id>.json   merkez detayı: pist, lift, yol, yerleşim, göl, otel, zirve (OSM)
"""
import io
import json
import math
import sys
import zipfile
from pathlib import Path

import numpy as np
import shapefile
from shapely.geometry import LineString, Polygon, box, shape, mapping
from shapely.ops import unary_union

CFG = json.loads(Path(sys.argv[1]).read_text())
OSM = Path(sys.argv[2])
DEMR = Path(sys.argv[3])
SITE = Path(sys.argv[4])
(SITE / "data" / "r").mkdir(parents=True, exist_ok=True)


def hav(a, b):
    R = 6371.0
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    d = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R * math.asin(math.sqrt(d))


def rnd(c, k):
    return [round(c[0], k), round(c[1], k)]


def shp_reader(zp):
    zf = zipfile.ZipFile(zp)
    stem = [n for n in zf.namelist() if n.endswith(".shp")][0][:-4]
    return shapefile.Reader(shp=io.BytesIO(zf.read(stem + ".shp")), dbf=io.BytesIO(zf.read(stem + ".dbf")),
                            shx=io.BytesIO(zf.read(stem + ".shx")), encoding="utf-8")


def lines_latlon(geom, k):
    """shapely (lon,lat) çizgileri -> [[lat,lon],...] listeleri"""
    out = []
    gs = getattr(geom, "geoms", [geom])
    for g in gs:
        if g.is_empty:
            continue
        if g.geom_type in ("LineString", "LinearRing"):
            out.append([rnd((y, x), k) for x, y in g.coords])
        elif g.geom_type in ("MultiLineString", "GeometryCollection"):
            out += lines_latlon(g, k)
    return out


# ---------------- base.json ----------------
rd = shp_reader(DEMR / "ne" / "admin1.zip")
flds = [f[0] for f in rd.fields[1:]]
provs = []
for sr in rd.iterShapeRecords():
    rec = dict(zip(flds, sr.record))
    if rec.get("adm0_a3") == "TUR":
        provs.append(shape(sr.shape.__geo_interface__).buffer(0))
TR = unary_union(provs)
tr_polys = [p for p in getattr(TR, "geoms", [TR]) if p.area > 0.0004]
outline = [[rnd((y, x), 3) for x, y in p.simplify(0.003).exterior.coords] for p in tr_polys]
inner = unary_union([p.boundary for p in provs]).difference(TR.boundary.buffer(0.01))
inner = inner.simplify(0.004)
borders = [l for l in lines_latlon(inner, 3) if len(l) > 1]

lk = shp_reader(DEMR / "ne" / "lakes.zip")
lflds = [f[0] for f in lk.fields[1:]]
region = box(25.0, 35.0, 45.6, 42.9)
lakes = []
for sr in lk.iterShapeRecords():
    g = shape(sr.shape.__geo_interface__)
    if not g.intersects(region):
        continue
    g = g.intersection(region).simplify(0.002)
    for p in getattr(g, "geoms", [g]):
        if p.geom_type == "Polygon" and p.area > 0.0006:
            lakes.append([rnd((y, x), 3) for x, y in p.exterior.coords])
base = {"tr": outline, "borders": borders, "lakes": lakes,
        "relief": json.loads((DEMR / "relief_meta.json").read_text())["tr"]}
(SITE / "data" / "base.json").write_text(json.dumps(base, separators=(",", ":")))
print(f'base.json {(SITE / "data" / "base.json").stat().st_size/1e3:.0f} KB  sınır={len(borders)} göl={len(lakes)}')

# ---------------- iller & havalimanları ----------------
il_raw = json.loads((OSM / "iller.json").read_text())["elements"]
nodes = {e["id"]: e for e in il_raw if e["type"] == "node"}
iller = []
for e in il_raw:
    if e["type"] != "relation":
        continue
    t = e.get("tags", {})
    if not t.get("ISO3166-2", "").startswith("TR-"):
        continue
    name = t.get("name:tr") or t.get("name")
    ac = [m["ref"] for m in e.get("members", []) if m.get("role") == "admin_centre" and m["type"] == "node"]
    if not ac or ac[0] not in nodes:
        print("  il merkezi yok:", name)
        continue
    n = nodes[ac[0]]
    name = name.replace(" İli", "").replace(" ili", "")
    iller.append({"n": name, "lat": round(n["lat"], 4), "lon": round(n["lon"], 4)})
iller.sort(key=lambda x: x["n"])
print("il:", len(iller))

# tarifeli yolcu uçuşu olan sivil havalimanları (askeri/eğitim/kapalı olanlar dışarıda)
COMMERCIAL = set("""ADB ADF AJI AOE ASR AYT BAL BGG BJV BZI CKZ COV DIY DLM DNZ EDO ERC ERZ ESB EZS GNY GZP GZT HTY IGD
ISE IST KCM KCO KFS KSY KYA KZR MLX MQM MSR MZH NAV NKT NOP OGU ONQ RZV SAW SXZ SZF TEQ TJK TZX USQ VAN VAS YEI YKO""".split())
ap_raw = json.loads((OSM / "airports.json").read_text())["elements"]
airports = []
for e in ap_raw:
    t = e.get("tags", {})
    iata = t.get("iata", "").strip().upper()
    if iata not in COMMERCIAL or t.get("disused:aeroway") or iata in {a["iata"] for a in airports}:
        continue
    lat = e.get("lat") or e.get("center", {}).get("lat")
    lon = e.get("lon") or e.get("center", {}).get("lon")
    nm = t.get("name:tr") or t.get("name") or iata
    airports.append({"iata": iata, "n": nm, "lat": lat, "lon": lon})
print("havalimanı:", len(airports), sorted(a["iata"] for a in airports))

# ---------------- kayak verisi ----------------
ski = json.loads((OSM / "ski.json").read_text())["elements"]
clusters = json.loads((OSM / "clusters.json").read_text())
byid = {f'{e["type"][0]}{e["id"]}': e for e in ski}
meta = json.loads((DEMR / "relief_meta.json").read_text())


def way_coords(e):
    return [(p["lat"], p["lon"]) for p in e.get("geometry", []) if p]


def length_km(c):
    return sum(hav(c[i], c[i + 1]) for i in range(len(c) - 1))


def simplify_ll(c, tol, k):
    if len(c) < 3:
        return [rnd(p, k) for p in c]
    ls = LineString([(p[1], p[0]) for p in c]).simplify(tol)
    return [rnd((y, x), k) for x, y in ls.coords]


DIFF = {"novice": "n", "easy": "e", "intermediate": "i", "advanced": "a", "expert": "x", "freeride": "f"}
LIFT = {"cable_car": "teleferik", "gondola": "gondol", "mixed_lift": "gondol", "chair_lift": "telesiyej",
        "drag_lift": "teleski", "t-bar": "teleski", "j-bar": "teleski", "platter": "teleski",
        "rope_tow": "ip", "magic_carpet": "yürüyen bant"}
ROAD = {"motorway": 0, "trunk": 0, "motorway_link": 0, "trunk_link": 0, "primary": 1, "primary_link": 1,
        "secondary": 2, "secondary_link": 2, "tertiary": 3, "tertiary_link": 3, "unclassified": 4,
        "residential": 5, "living_street": 5, "service": 5}
PLACE = {"city": 0, "town": 1, "suburb": 2, "village": 3, "quarter": 4, "neighbourhood": 4, "hamlet": 5}

resorts = []
for r in CFG:
    ctr = (r["lat"], r["lon"])
    cl = min(clusters, key=lambda c: hav(ctr, (c["lat"], c["lon"])))
    assert hav(ctr, (cl["lat"], cl["lon"])) < 1.0, r["id"]
    feats = [byid[i] for i in cl["ids"]]
    lifts, pistes = [], []
    for e in feats:
        t = e.get("tags", {})
        if e["type"] != "way":
            continue
        c = way_coords(e)
        if len(c) < 2:
            continue
        if "aerialway" in t:
            lifts.append({"t": LIFT.get(t["aerialway"], t["aerialway"]), "n": t.get("name", ""), "raw": c,
                          "len": length_km(c), "k": t["aerialway"]})
        elif t.get("piste:type") == "downhill":
            pistes.append({"d": DIFF.get(t.get("piste:difficulty", ""), "?"), "n": t.get("name", "") or t.get("piste:name", ""),
                           "raw": c, "len": length_km(c)})
    # rakım: DEM örneklemesi
    dem = np.load(DEMR / f'dem_{r["id"]}.npz')
    el, (z, x0, y0) = dem["el"], dem["gt"]

    def elev(p):
        x = (p[1] + 180) / 360 * 256 * 2 ** z - x0
        y = (1 - math.asinh(math.tan(math.radians(p[0]))) / math.pi) / 2 * 256 * 2 ** z - y0
        xi, yi = int(round(x)), int(round(y))
        if 0 <= yi < el.shape[0] and 0 <= xi < el.shape[1]:
            return float(el[yi, xi])
        return None

    ski_lifts = [l for l in lifts if not (l["k"] in ("cable_car", "gondola") and l["len"] > 3.5)]
    ends = []
    for l in ski_lifts:
        ends += [elev(l["raw"][0]), elev(l["raw"][-1])]
    pends = []
    for p in pistes:
        pends += [elev(p["raw"][0]), elev(p["raw"][-1])]
    ends = [e for e in ends if e is not None]
    pends = [e for e in pends if e is not None]
    top = max(ends + pends) if (ends or pends) else None
    # taban: pist uçları varsa onlardan (vadiden kalkan gondol tabanı yanıltmasın), yoksa liftlerin alt istasyonu
    lows = []
    for l in ski_lifts:
        if l["k"] not in ("cable_car", "gondola"):
            v = elev(l["raw"][0])
            if v is not None:
                lows.append(v)
    base_el = min(pends) if pends else (min(lows) if lows else (min(ends) if ends else None))
    r10 = lambda v: int(round(v / 10) * 10) if v is not None else None  # noqa: E731

    pts = [p for l in ski_lifts for p in l["raw"]] + [p for p in pistes for p in p["raw"]]  # vadiden gelen uzun teleferikler hariç
    bb = [min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)]
    sk_ctr = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))

    # detay
    dp = OSM / "detail" / f'{r["id"]}.json'
    det = json.loads(dp.read_text())["elements"] if dp.exists() else []
    if not dp.exists():
        print("  !! detay henüz yok:", r["id"])
    roads, places, water, hotels, peaks = [], [], [], [], []
    seen_pl = set()
    for e in det:
        t = e.get("tags", {})
        if e["type"] == "way" and t.get("highway") in ROAD:
            c = way_coords(e)
            if len(c) >= 2:
                roads.append({"k": ROAD[t["highway"]], "c": simplify_ll(c, 0.00008, 5)})
        elif e["type"] == "node" and t.get("place") in PLACE and t.get("name"):
            key = (t["name"], round(e["lat"], 2), round(e["lon"], 2))
            if key in seen_pl:
                continue
            seen_pl.add(key)
            places.append({"n": t.get("name:tr") or t["name"], "t": PLACE[t["place"]], "p": rnd((e["lat"], e["lon"]), 5),
                           "km": round(hav(sk_ctr, (e["lat"], e["lon"])), 1)})
        elif t.get("natural") == "water":
            rings = []
            if e["type"] == "way":
                c = way_coords(e)
                if len(c) > 3:
                    rings.append(c)
            elif e["type"] == "relation":
                for m in e.get("members", []):
                    if m.get("role") == "outer" and m.get("geometry"):
                        rings.append([(p["lat"], p["lon"]) for p in m["geometry"] if p])
            for c in rings:
                if len(c) < 4:
                    continue
                pg = Polygon([(p[1], p[0]) for p in c])
                if not pg.is_valid:
                    pg = pg.buffer(0)
                if pg.area < 2e-6:
                    continue
                pg = pg.simplify(0.00015)
                for g in getattr(pg, "geoms", [pg]):
                    if g.geom_type == "Polygon":
                        water.append([rnd((y, x), 5) for x, y in g.exterior.coords])
        elif t.get("tourism") in ("hotel", "chalet", "guest_house", "hostel", "apartment", "motel", "alpine_hut"):
            if e["type"] == "node":
                p = (e["lat"], e["lon"])
            else:
                c = way_coords(e) if e["type"] == "way" else [(q["lat"], q["lon"]) for m in e.get("members", []) for q in (m.get("geometry") or []) if q]
                if not c:
                    continue
                p = (sum(q[0] for q in c) / len(c), sum(q[1] for q in c) / len(c))
            hotels.append({"n": t.get("name", ""), "t": t["tourism"], "p": rnd(p, 5)})
        elif e["type"] == "node" and t.get("natural") == "peak" and t.get("name"):
            ele = t.get("ele", "")
            try:
                ele = int(float(str(ele).replace(",", ".").split()[0]))
            except Exception:  # noqa: BLE001
                ele = None
            peaks.append({"n": t["name"], "e": ele, "p": rnd((e["lat"], e["lon"]), 5)})

    detail = {
        "pistes": [{"d": p["d"], "n": p["n"], "c": simplify_ll(p["raw"], 0.00003, 5)} for p in pistes],
        "lifts": [{"t": l["t"], "n": l["n"], "c": simplify_ll(l["raw"], 0.00003, 5)} for l in lifts],
        "roads": roads, "places": places, "water": water, "hotels": hotels, "peaks": peaks,
    }
    p = SITE / "data" / "r" / f'{r["id"]}.json'
    p.write_text(json.dumps(detail, ensure_ascii=False, separators=(",", ":")))

    aps = sorted(airports, key=lambda a: hav(sk_ctr, (a["lat"], a["lon"])))[:2]
    cities = sorted([q for q in places if q["t"] == 0], key=lambda q: q["km"])[:1]
    towns = cities + sorted([q for q in places if q["t"] == 1 and q["n"] not in {c["n"] for c in cities}], key=lambda q: q["km"])[:2]
    near = sorted([q for q in places if q["t"] >= 2], key=lambda q: q["km"])[:2]
    diff_km = {}
    for pz in pistes:
        diff_km[pz["d"]] = round(diff_km.get(pz["d"], 0) + pz["len"], 1)
    lift_types = {}
    for l in lifts:
        lift_types[l["t"]] = lift_types.get(l["t"], 0) + 1
    rec = {
        "id": r["id"], "ad": r["ad"], "il": r["il"], "tier": r["tier"],
        "p": rnd(sk_ctr, 5), "bb": [round(v, 5) for v in bb],
        "relief": meta[r["id"]],
        "lift": len(lifts), "liftTypes": lift_types,
        "pistKm": round(sum(p["len"] for p in pistes), 1), "pistN": len(pistes), "diffKm": diff_km,
        "taban": r10(base_el), "zirve": r10(top),
        "hava": [{"iata": a["iata"], "n": a["n"], "km": round(hav(sk_ctr, (a["lat"], a["lon"])))} for a in aps],
        "kasaba": [{"n": q["n"], "km": q["km"]} for q in towns],
        "koy": [{"n": q["n"], "km": q["km"]} for q in near],
        "otel": len([h for h in hotels if hav(sk_ctr, h["p"]) <= 7]),
    }
    resorts.append(rec)
    print(f'{r["id"]:12s} lift={rec["lift"]:2d} pist={rec["pistKm"]:5.1f} {rec["taban"]}-{rec["zirve"]} m '
          f'hava={[a["iata"]+":"+str(a["km"]) for a in rec["hava"]]} kasaba={[q["n"]+":"+str(q["km"]) for q in towns]} '
          f'otel={rec["otel"]} detay={p.stat().st_size/1e3:.0f}KB yol={len(roads)}')

out = {"resorts": resorts, "iller": iller}
(SITE / "data" / "resorts.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
print(f'resorts.json {(SITE / "data" / "resorts.json").stat().st_size/1e3:.0f} KB')
