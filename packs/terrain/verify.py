"""Check the pack against the bucket, the arithmetic and the node, and say which line failed.  planetai run terrain verify

Six checks: the libraries import, the node's tile answers without a key, the kept result describes this point,
every land cell in it drains (the one check that fails if the fill breaks), the low points sit inside the node's cells
apart from each other and off the sea, and the reading reached the database.
"""
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(__file__))
import adapter as A                                                              # noqa: E402

fails = []


def step(n, ok, msg):
    print(f"  {'✓' if ok else '✗'} {n}: {msg}")
    if not ok:
        fails.append(f"{n}: {msg}")


try:
    import h3
    import numpy as np
    import rasterio
    step(1, True, f"numpy {np.__version__}, rasterio {rasterio.__version__}")
except ImportError as e:
    step(1, False, f"{e}. planetai packs install, then planetai restart")
    sys.exit(1)

cov = A.coverage()
step(2, cov["kind"] != "none", f"{cov['kind']}: {cov['why']}")

r = A.result()
step(3, bool(r), "the kept result is around this point" if r else
     "nothing kept for this point and radius: planetai run terrain fetch")

if r and cov["kind"] != "none":
    z, sea, dx, dy, rc, tr, crs = A.raster(cov)
    f = A.fill(z, sea)
    _, drop = A.steepest(f, dx, dy)
    n = A.stuck(f, sea, drop)
    step(4, n == 0, f"{n} land cells with nowhere to drain after the fill" if n else
         f"every one of {int((~sea).sum())} land cells drains to the edge or the sea")

    # 5. the low points: in the node's cells, apart from each other, never on the sea.
    try:
        if "low_points" not in r:
            raise LookupError("terrain.json is from before low points; re-run the fetch: planetai run terrain fetch")
        own = A.node_cells()
        low = A.lows(z, sea, dx, dy, tr, crs, own)
        for q, kept_id in zip(low, A.keep_ids(low, r["low_points"])):     # as fetch gives them, not by their rank
            q["id"] = kept_id
        ll = [(q["lat"], q["lon"]) for q in low]
        gaps = [A.metres(*a, *b) for i, a in enumerate(ll) for b in ll[i + 1:]]
        wet = [q["id"] for q in low if sea[q["row"], q["col"]]]
        outside = [q["id"] for q, (la, lo) in zip(low, ll) if h3.latlng_to_cell(la, lo, 8) not in own]
        kept = [(q["id"], q["lat"], q["lon"]) for q in r.get("low_points", [])]
        same = kept == [(q["id"], round(a, 4), round(b, 4)) for q, (a, b) in zip(low, ll)] and sorted(own) == r.get("low_cells")
        ok = not wet and not outside and all(g >= A.LOW_APART_M - 5 for g in gaps) and same
        step(5, ok, f"{len(low)} low points, all inside the node's cells, at least {A.LOW_APART_M} m apart, none on the sea"
             if ok else f"low points: on the sea {wet}, outside the cells {outside}, closest pair {min(gaps, default=0):.0f} m, "
                        f"kept file matches {same}: planetai run terrain fetch")
    except LookupError as e:
        step(5, False, str(e))
    except Exception as e:  # noqa: BLE001
        step(5, False, f"the low points could not be checked ({type(e).__name__})")

try:
    import psycopg
    with psycopg.connect(os.environ["DATABASE_URL"]) as con, con.cursor() as cur:
        # Only rows of THIS fetch: the terrain rows carry the fetch's own timestamp, so an older fetch's rows
        # still in the database do not pass for this one.
        cur.execute("SELECT metric, value, ts FROM observations WHERE sensor_id = 'terrain-point' ORDER BY metric")
        rows = cur.fetchall()
    t = r and datetime.fromisoformat(r["computed_at"])
    mine = [(m, v) for m, v, ts in rows if t and (ts == t or (m in ("rain_24h_mm", "water_24h_m3") and ts > t))]
    step(6, any(m == "terrain_upslope_ha" for m, _ in mine), ", ".join(f"{m} {v:g}" for m, v in mine) if mine else
         "no terrain-point rows from this fetch yet: is terrain in PACKS_ENABLED, and has the node polled since?")
except Exception as e:  # noqa: BLE001
    step(6, False, f"the database did not answer ({type(e).__name__})")

print(f"\n{A.ATTRIBUTION}")
sys.exit(1 if fails else 0)
