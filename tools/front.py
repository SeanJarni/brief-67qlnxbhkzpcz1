#!/usr/bin/env python3
"""Build map/front.json for The Brief's Ukraine map.

Source: DeepState occupied-territory polygons, archived daily at
github.com/cyterat/deepstate-map-data (data/deepstatemap_data_YYYYMMDD.geojson).

Usage:  python3 front.py OUT_PATH [DATA_DIR]
  DATA_DIR (optional) holds already-downloaded geojson files; otherwise
  files are fetched from raw.githubusercontent.com with curl.
Needs: shapely>=2, numpy  (pip install shapely --break-system-packages)
"""
import datetime as dt, json, math, os, subprocess, sys, tempfile
import numpy as np
import shapely
from shapely.geometry import shape

# Must match map/base.json "proj"
LON0, LAT1, K = 22.0, 52.45, 82.0
C = math.cos(math.radians(48.5))
UA_KM2 = 603628  # Ukraine's internationally recognized area, incl. Crimea
RAW = "https://raw.githubusercontent.com/cyterat/deepstate-map-data/main/data/deepstatemap_data_{}.geojson"

def fetch(day, ddir):
    tag = day.strftime("%Y%m%d")
    p = os.path.join(ddir, f"deepstatemap_data_{tag}.geojson")
    if not os.path.exists(p):
        r = subprocess.run(["curl", "-sSfL", "-m", "60", "-o", p, RAW.format(tag)], capture_output=True)
        if r.returncode != 0:
            if os.path.exists(p): os.remove(p)
            return None
    try:
        g = shape(json.load(open(p))["features"][0]["geometry"]).buffer(0)
        return g if not g.is_empty else None
    except Exception:
        return None

def latest(start, ddir, back=6):
    for i in range(back + 1):
        d = start - dt.timedelta(days=i)
        g = fetch(d, ddir)
        if g is not None: return d, g
    return None, None

def ea(g):  # sinusoidal equal-area, km
    return shapely.transform(g, lambda a: np.c_[a[:, 0] * 111.32 * np.cos(np.radians(a[:, 1])), a[:, 1] * 110.574])

def P(lon, lat): return ((lon - LON0) * C * K, (LAT1 - lat) * K)

def path(g, tol):
    if g is None or g.is_empty: return ""
    g = g.simplify(tol, preserve_topology=True) if tol else g
    polys = [g] if g.geom_type == "Polygon" else [p for p in getattr(g, "geoms", []) if p.geom_type == "Polygon"]
    out = []
    for p in polys:
        for ring in [p.exterior, *p.interiors]:
            pts = [P(x, y) for x, y in ring.coords][:-1]
            if len(pts) < 3: continue
            out.append("M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in pts) + "Z")
    return "".join(out)

def change(now, then, min_km2=0.05):
    gain = now.difference(then).buffer(0)
    loss = then.difference(now).buffer(0)
    # drop slivers from redrawing noise
    def clean(g):
        parts = [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and ea(p).area >= min_km2]
        return shapely.MultiPolygon(parts) if parts else None
    gain, loss = clean(gain), clean(loss)
    ga = ea(gain).area if gain else 0.0
    la = ea(loss).area if loss else 0.0
    def spots(g):  # centroids of the biggest changed patches, for markers
        if not g: return []
        ps = sorted(g.geoms, key=lambda p: -ea(p).area)[:12]
        return [{"x": round(P(p.centroid.x, p.centroid.y)[0], 1), "y": round(P(p.centroid.x, p.centroid.y)[1], 1),
                 "km2": round(ea(p).area, 1)} for p in ps]
    return gain, loss, round(ga, 1), round(la, 1), spots(gain), spots(loss)

def main():
    out = sys.argv[1]
    ddir = sys.argv[2] if len(sys.argv) > 2 else tempfile.mkdtemp()
    today = dt.datetime.now(dt.timezone.utc).date()
    d0, now = latest(today, ddir)
    if now is None: sys.exit("no recent DeepState file found")
    d7, w = latest(d0 - dt.timedelta(days=7), ddir, 3)
    d30, m = latest(d0 - dt.timedelta(days=30), ddir, 3)
    dy, y = None, None
    for i in range(4):  # first file of the year
        dy, y = dt.date(d0.year, 1, 1) + dt.timedelta(days=i), fetch(dt.date(d0.year, 1, 1) + dt.timedelta(days=i), ddir)
        if y is not None: break
    occ = ea(now).area
    res = {"asof": d0.isoformat(), "source": "DeepState (Ukrainian OSINT map), daily archive by cyterat/deepstate-map-data",
           "source_url": "https://deepstatemap.live/", "occupied": path(now, 0.004),
           "stats": {"occupied_km2": round(occ), "occupied_pct": round(100 * occ / UA_KM2, 1)}}
    if w is not None:
        g, l, ga, la, gs, ls = change(now, w)
        res["d7"] = {"since": d7.isoformat(), "ru_km2": ga, "ua_km2": la, "ru": path(g, 0.001), "ua": path(l, 0.001), "ru_spots": gs, "ua_spots": ls}
    if m is not None:
        g, l, ga, la, gs, ls = change(now, m)
        res["d30"] = {"since": d30.isoformat(), "ru_km2": ga, "ua_km2": la, "ru": path(g, 0.001), "ua": path(l, 0.001), "ru_spots": gs, "ua_spots": ls}
    if y is not None and dy != d0:
        _, _, ga, la, _, _ = change(now, y)
        res["ytd"] = {"since": dy.isoformat(), "ru_km2": round(ga), "ua_km2": round(la), "net_km2": round(ga - la)}
    json.dump(res, open(out, "w"), separators=(",", ":"))
    print(json.dumps({k: v for k, v in res.items() if k in ("asof", "stats", "ytd")}),
          {k: {kk: res[k][kk] for kk in ("since", "ru_km2", "ua_km2")} for k in ("d7", "d30") if k in res})

if __name__ == "__main__":
    main()
