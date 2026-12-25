"""Read this node's square of elevation, fill it, route it, and keep the result.  planetai run terrain fetch

About half a megabyte over HTTPS and a second of arithmetic for a 10 km square at 30 m. Run it again only when
the node moves or TERRAIN_RADIUS_M changes: the surface does not change between releases.
"""
import json
import os
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(__file__))
import adapter as A                                                              # noqa: E402

A.require("numpy", "rasterio")
lat, lon, radius = A.aoi()
cov = A.coverage()
if cov["kind"] == "none":
    raise SystemExit(f"terrain: {cov['why']}. planetai run terrain coverage says more.")
licence = os.getenv("TERRAIN_DEM_LICENCE") or ""
t0 = time.time()
z, sea, dx, dy, rc = A.read(cov)
t1 = time.time()
p = A.compute(z, sea, dx, dy, rc)
t2 = time.time()
if p["stuck"]:
    raise SystemExit(f"terrain: {p['stuck']} land cells have nowhere to drain after the fill. That is a bug in the "
                     f"fill, not in the data; nothing was written.")
own = A.node_cells()
low = A.lows(z, sea, dx, dy, own)
lls = [A.pixel_latlon(z.shape, lat, lon, radius, q["row"], q["col"]) for q in low]
try:
    old_low = json.loads(A.result_file().read_text()).get("low_points") or []
except (OSError, ValueError, AttributeError):
    old_low = []
for q, new_id in zip(low, A.keep_ids([{"lat": ll[0], "lon": ll[1]} for ll in lls], old_low)):
    q["id"] = new_id
out = {"lat": lat, "lon": lon, "radius_m": radius, "computed_at": datetime.now(timezone.utc).isoformat(),
       "dem": {k: cov[k] for k in ("kind", "tiles", "missing", "why")} | ({"path": cov["path"]} if "path" in cov else {}),
       "release": A.RELEASE if cov["kind"] != "file" else None,
       "attribution": A.ATTRIBUTION if cov["kind"] != "file" else licence,
       "publish": cov["kind"] != "file" or bool(licence), "point": p,
       "low_points": [{"id": q["id"], "lat": round(ll[0], 4), "lon": round(ll[1], 4),
                       "upslope_ha": round(q["upslope_m2"] / 1e4, 1), "hollow_m": round(q["hollow_m"], 1)}
                      for q, ll in zip(low, lls)],
       "low_cells": sorted(own)}
A.cache().mkdir(parents=True, exist_ok=True)
A.result_file().write_text(json.dumps(out, indent=1, sort_keys=True))
# The lines a picture of the cells is drawn from, stamped with this run so an older one is never read beside it.
lines_file = A.cache() / "drawing.json"
try:
    drawn = A.drawing(cov, own) if out["publish"] else None
except Exception as e:                  # the class alone: the error's own words can hold a place
    drawn = None
    print(f"terrain · the contour lines and streams were not drawn ({type(e).__name__}); the numbers are kept")
if drawn:
    lines_file.write_text(json.dumps({"computed_at": out["computed_at"], **drawn}))
else:
    lines_file.unlink(missing_ok=True)

print(f"terrain · {cov['kind']} · {p['shape'][0]} x {p['shape'][1]} px of {p['pixel_m'][0]} x {p['pixel_m'][1]} m · "
      f"read {t1 - t0:.1f} s, computed {t2 - t1:.1f} s")
print(f"  square: land {p['z_min']:.1f} to {p['z_max']:.1f} m, {p['sea_frac'] * 100:.1f} % sea, "
      f"{p['filled_frac'] * 100:.1f} % of the land in hollows (deepest {p['max_fill_m']:.1f} m)")
print(f"  this point: {p['height_m']:.1f} m high, {p['upslope_m2'] / 1e4:.2f} ha drains through it, "
      f"hollow {p['hollow_m']:.2f} m; the largest flow within {p['near_m']} m drains {p['upslope_near_m2'] / 1e4:.1f} ha")
print(f"  low points: {len(low)} inside the node's {len(own)} cells" +
      "".join(f"; {q['id']} {q['upslope_ha']} ha, hollow {q['hollow_m']} m" for q in out["low_points"]))
if drawn:
    print(f"  drawing: {len(drawn['contours']['features'])} contour lines every {drawn['step_m']} m, "
          f"{len(drawn['streams']['features'])} streams")
if not out["publish"]:
    print("\n  Computed and kept, and not shown: TERRAIN_DEM_LICENCE is blank, so nothing says this DEM may be published.")
print(f"\n  {out['attribution']}")
