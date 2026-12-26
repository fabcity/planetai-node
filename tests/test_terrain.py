"""The terrain pack's arithmetic and its contract, offline: no bucket, no rasterio, no database.

numpy is imported without a guard, as in test_earth: the pack's only claim is arithmetic, and a run that prints
"skipped" would let a broken fill ship.
Run: PYTHONPATH=/tmp/stub:app python3 tests/test_terrain.py
"""
import importlib.util
import json
import math
import os
import sys
import tempfile
import types
from datetime import datetime, timezone

import numpy as np

os.environ.setdefault("NODE_LAT", "-8.8277")
os.environ.setdefault("NODE_LON", "115.15418")
os.environ.setdefault("NODE_NAME", "test-node")
os.environ["PACK_OUT"] = tempfile.mkdtemp()
os.environ.pop("TERRAIN_RADIUS_M", None)

spec = importlib.util.spec_from_file_location("terrainpack", "packs/terrain/adapter.py")
A = importlib.util.module_from_spec(spec); spec.loader.exec_module(A)
fails = []


def check(ok, msg):
    if not ok:
        fails.append(msg)


# ---------------------------------------------------------------- tiles
check(A.tile_name(-8.8277, 115.15418, 10) == "Copernicus_DSM_COG_10_S09_00_E115_00_DEM", "node #1's tile name")
check(A.tile_name(41.68, 44.03, 30) == "Copernicus_DSM_COG_30_N41_00_E044_00_DEM", "a 90 m tile name")
check(A.tile_name(51.5, -0.1, 10) == "Copernicus_DSM_COG_10_N51_00_W001_00_DEM", "west of Greenwich floors to W001")
check(len(A.tiles_for(-8.8277, 115.15418, 5000, 10)) == 1, "node #1's square is one tile")
check(len(A.tiles_for(0.01, 0.01, 5000, 10)) == 4, "a square on a tile corner touches four")

# ---------------------------------------------------------------- fill
# A bowl: rim at 10, floor at 4, one cell lower at 2. Every inner cell fills to the rim (plus EPS steps).
z = np.full((7, 7), 10.0)
z[1:6, 1:6] = 4.0
z[3, 3] = 2.0
sea = np.zeros(z.shape, dtype=bool)
f = A.fill(z, sea)
check(abs((f - z)[3, 3] - 8.0) < 0.01, f"the pit fills to the rim: {(f - z)[3, 3]:.3f} m, not 8")
check(np.all(f >= z), "a fill never lowers the ground")
k, drop = A.steepest(f, 30.0, 30.0)
check(A.stuck(f, sea, drop) == 0, "after the fill every inner land cell has a lower neighbour")
# and without the fill the pit is stuck: the check can fail
_, d0 = A.steepest(z, 30.0, 30.0)
check(A.stuck(z, sea, d0) > 0, "stuck() finds the unfilled pit")

# ---------------------------------------------------------------- accumulation
# A plane falling to the south edge: every cell drains straight down its column, so the cell above the
# bottom row carries the column above it. The top row is the window's edge, an outlet, and sends its water out.
H, W = 6, 5
plane = np.repeat(np.arange(H, 0, -1, dtype=float)[:, None] * 10, W, axis=1)
sea = np.zeros(plane.shape, dtype=bool)
fp = A.fill(plane, sea)
k, _ = A.steepest(fp, 30.0, 30.0)
acc = A.accumulate(fp, sea, k)
check(acc[H - 2, 2] == H - 2, f"a column of {H - 2} inner cells reaches the row above the edge, got {acc[H - 2, 2]}")
check(acc[0, 2] == 1, "the top cell drains only itself")
# The sea takes water and sends none on.
sea2 = np.zeros(plane.shape, dtype=bool)
sea2[H - 1, :] = True
acc2 = A.accumulate(A.fill(plane, sea2), sea2, A.steepest(A.fill(plane, sea2), 30.0, 30.0)[0])
check(acc2[H - 2, 2] == H - 2, "land above the sea accumulates the same")

# ---------------------------------------------------------------- compute at a point
p = A.compute(z, np.zeros(z.shape, dtype=bool), 30.0, 30.0, (3, 3))
check(abs(p["hollow_m"] - 8.0) < 0.01, "compute reports the pit's depth")
check(p["upslope_m2"] >= 900.0, "the point drains at least its own pixel")
check(p["upslope_near_m2"] >= p["upslope_m2"], "the largest flow near is at least the point's own")
check(p["stuck"] == 0, "compute's own stuck count is zero")
# The "within 60 m" figure is a circle. At 90 m a pixel no neighbour is within 60 m, so a huge flow next door
# must not count; at 30 m the cell beside it (30 m) does and the diagonal two out (85 m) does not.
flat = np.zeros((9, 9)) + 5.0
acc_big = np.ones((9, 9)); acc_big[4, 5] = 999; acc_big[6, 6] = 777
A_fill, A_steep, A_acc = A.fill, A.steepest, A.accumulate
A.accumulate = lambda f, sea, k: acc_big
p90 = A.compute(flat, np.zeros((9, 9), dtype=bool), 90.0, 90.0, (4.5, 4.5))
p30 = A.compute(flat, np.zeros((9, 9), dtype=bool), 30.0, 30.0, (4.5, 4.5))
A.accumulate = A_acc
check(p90["upslope_near_m2"] == 1 * 8100.0, f"at 90 m only the point itself is within 60 m, got {p90['upslope_near_m2']}")
check(p30["upslope_near_m2"] == 999 * 900.0, f"at 30 m the neighbour counts, got {p30['upslope_near_m2']}")
# Measured from the point, not its pixel: pixel (4, 6)'s centre is 45 m from the east corner of pixel (4, 4) and
# 76 m from its west corner. The pixel the point falls in is the same both times.
acc_far = np.ones((9, 9)); acc_far[4, 6] = 999
A.accumulate = lambda f, sea, k: acc_far
far = A.compute(flat, np.zeros((9, 9), dtype=bool), 30.0, 30.0, (4.99, 4.99))
near = A.compute(flat, np.zeros((9, 9), dtype=bool), 30.0, 30.0, (4.0, 4.0))
A.accumulate = A_acc
check(far["upslope_near_m2"] == 999 * 900.0, "an off-centre point near the neighbour reaches it")
check(near["upslope_near_m2"] < 999 * 900.0, "the same pixel, its other corner, does not")
try:
    A.compute(z, np.ones(z.shape, dtype=bool), 30.0, 30.0, (3, 3))
    fails.append("a point on the sea should refuse")
except RuntimeError:
    pass

# ---------------------------------------------------------------- one rain source, never two
now = datetime(2026, 10, 23, tzinfo=timezone.utc)
check(A.pick([("forecast-om", 12.0, 24, now), ("forecast-bmkg", 30.0, 8, now)])["source"] == "forecast-bmkg",
      "BMKG first when both have rain rows")
check(A.pick([("forecast-om", 12.0, 24, now), ("forecast-bmkg", 30.0, 8, now)])["mm"] == 30.0, "and its sum alone")
check(A.pick([("forecast-om", 12.0, 24, now)])["source"] == "forecast-om", "Open-Meteo when it is the only one")
check(A.pick([]) is None, "no rows, no rain")

# ---------------------------------------------------------------- the contract
check(A.fetch(None) == ([], []), "nothing kept: no sensor, no readings")
lat, lon, radius = A.aoi()
kept = {"lat": lat, "lon": lon, "radius_m": radius, "computed_at": "2026-10-23T08:00:00+00:00",
        "dem": {"kind": "glo30", "tiles": ["x"], "missing": [], "why": "public 30 m tile"},
        "release": A.RELEASE, "attribution": A.ATTRIBUTION, "publish": True,
        "point": {"upslope_m2": 10400.0, "upslope_near_m2": 125000.0, "hollow_m": 0.32,
                  "pixel_m": [30.6, 30.9], "near_m": 60}}
A.cache().mkdir(parents=True, exist_ok=True)
A.result_file().write_text(json.dumps(kept))
A.rain = lambda: {"source": "forecast-bmkg", "mm": 40.0, "steps": 8, "until": now}
sensors, readings = A.fetch(None)
vals = {m: v for _, _, m, v in readings}
check(vals.get("water_24h_m3") == 416, f"40 mm on 1.04 ha is 416 m³, got {vals.get('water_24h_m3')}")
check(vals.get("terrain_upslope_ha") == 1.04 and vals.get("terrain_hollow_m") == 0.32, "the terrain rows")
check(sensors and sensors[0]["kind"] == "model" and not sensors[0]["local"], "a model row, never local")
check("Copernicus" in sensors[0]["meta"]["attribution"] and "liability" in sensors[0]["meta"]["attribution"],
      "the derived-data notice and the liability sentence travel with the row")
check(sensors[0]["meta"]["rain"]["source"] == "forecast-bmkg", "the rain's source is named")
# the water line: four more readings on the rain's own hour stamp, only when there is a forecast and a line
LINE = {"id": "lp2", "line_mm": 40.0, "days": 3, "sector": 5, "m": 300}
A.storm_line = lambda: LINE
_, readings = A.fetch(None)
at = {m: (t, v) for t, _, m, v in readings}
check(at.get("water_line_mm", (0, 0))[1] == 40.0 and at["water_line_days"][1] == 3
      and at["water_line_sector"][1] == 5 and at["water_line_m"][1] == 300, f"the four line readings, got {at}")
check({at[m][0] for m in ("water_line_mm", "water_line_days", "water_line_sector", "water_line_m")} == {at["rain_24h_mm"][0]},
      "the line is stamped on the rain's hour")
A.storm_line = lambda: None
_, readings = A.fetch(None)
check(not any(m.startswith("water_line") for _, _, m, _ in readings) and "rain_24h_mm" in {m for _, _, m, _ in readings},
      "no line: the rain, and none of the line")


class _Con:
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def cursor(self): return self


psycopg_stub = types.ModuleType("psycopg")
psycopg_stub.connect = lambda *a, **k: _Con()
rows_stub = types.ModuleType("psycopg.rows")
rows_stub.dict_row = object()
water_stub = types.ModuleType("water")
water_stub.lines = lambda cur: {"lp2": {"yes_days": 3, "needed": 3, "line_mm": 40.0, "no_above": 1},
                                "lp3": {"yes_days": 1, "needed": 3, "line_mm": None, "no_above": 0}}
water_stub.speaks = lambda lines: "lp2"
water_stub._low_points = lambda: [{"id": "lp2", "lat": -8.8, "lon": 115.1}, {"id": "lp3", "lat": -8.8, "lon": 115.1}]
water_stub.where = lambda p: (5, 300)
real_storm_line = importlib.util.module_from_spec(spec); spec.loader.exec_module(real_storm_line)
saved = {k: sys.modules.get(k) for k in ("psycopg", "psycopg.rows", "water")}
sys.modules.update({"psycopg": psycopg_stub, "psycopg.rows": rows_stub, "water": water_stub})
os.environ["DATABASE_URL"] = "postgresql://stub"
try:
    check(real_storm_line.storm_line() == LINE, f"storm_line names the point that speaks, got {real_storm_line.storm_line()}")
    water_stub.speaks = lambda lines: "gone"              # a line for an id the node no longer has
    check(real_storm_line.storm_line() is None, "a line for a point the node does not have says nothing")
    water_stub.speaks = lambda lines: None
    check(real_storm_line.storm_line() is None, "no point speaks, no line")
    water_stub.speaks = lambda lines: "lp2"

    def boom(cur):
        raise RuntimeError("database down")
    water_stub.lines = boom
    check(real_storm_line.storm_line() is None, "a database that cannot be read says nothing")
    A.rain = lambda: {"source": "forecast-bmkg", "mm": 40.0, "steps": 8, "until": now}
    A.storm_line = real_storm_line.storm_line
    _, readings = A.fetch(None)
    check({"rain_24h_mm", "water_24h_m3", "terrain_hollow_m"} <= {m for _, _, m, _ in readings},
          "a line that cannot be read never costs the other readings")
finally:
    for k, v in saved.items():
        if v is None:
            sys.modules.pop(k, None)
        else:
            sys.modules[k] = v
A.rain = lambda: None
_, readings = A.fetch(None)
check({m for _, _, m, _ in readings} == {"terrain_upslope_ha", "terrain_upslope_near_ha", "terrain_hollow_m"},
      "no forecast: terrain rows only, no water figure")
A.result_file().write_text(json.dumps(kept | {"dem": {"kind": "file", "path": "/x.tif", "tiles": [], "missing": []}}))
check(A.result() == {}, "a file's result is not this node's when TERRAIN_DEM_PATH is unset")
os.environ["TERRAIN_DEM_PATH"] = "/y.tif"
check(A.result() == {}, "nor when TERRAIN_DEM_PATH names another file")
os.environ["TERRAIN_DEM_PATH"] = "/x.tif"
os.environ.pop("TERRAIN_DEM_LICENCE", None)
check(A.fetch(None) == ([], []), "an operator's DEM with no licence is never shown")
os.environ["TERRAIN_DEM_LICENCE"] = "CC BY 4.0, our own drone survey"
sensors, _ = A.fetch(None)
check(sensors and sensors[0]["meta"]["attribution"] == "CC BY 4.0, our own drone survey",
      "with a licence typed in it is shown, under that licence, read at the poll and not at the fetch")
os.environ.pop("TERRAIN_DEM_LICENCE")
check(A.fetch(None) == ([], []), "clearing the licence stops the rows at the next poll")
A.result_file().write_text(json.dumps(kept))
check(A.result() == {}, "a Copernicus result is not this node's once TERRAIN_DEM_PATH names a file")
os.environ.pop("TERRAIN_DEM_PATH")
A.result_file().write_text(json.dumps(kept | {"lat": lat + 0.01}))
check(A.result() == {}, "a result kept around another point does not describe this one")

# ---------------------------------------------------------------- low points
def surface(cols, H=40, W=60, side=2.0, fall=0.2):
    """A plane falling south with a V-shaped valley at each column in `cols`; the window's edge is the outlet."""
    r, c = np.mgrid[0:H, 0:W]
    z = (H - r) * fall + 20.0 + np.min([np.abs(c - v) for v in cols], axis=0) * side
    return z.astype(float)


def picks(z, sea, inside, dx=30.0, dy=30.0):
    f = A.fill(z, sea)
    k, _ = A.steepest(f, dx, dy)
    return A.low_points(A.accumulate(f, sea, k), f - z, k, sea, inside, dx, dy)


def apart(pts, dx=30.0, dy=30.0):
    return all(np.hypot((a["row"] - b["row"]) * dy, (a["col"] - b["col"]) * dx) >= A.LOW_APART_M
               for i, a in enumerate(pts) for b in pts[i + 1:])


def box(W, r0=18, r1=30, c0=0, c1=None):
    m = np.zeros((40, W), dtype=bool)
    m[r0:r1, c0:c1] = True
    return m


def dry(W):
    return np.zeros((40, W), dtype=bool)


v1 = picks(surface([15], W=31), dry(31), box(31))
check(len(v1) == 1, f"one valley is one point, got {len(v1)}")
check(v1 and (v1[0]["row"], v1[0]["col"]) == (29, 15), f"at the mask's lowest valley pixel, got {v1 and v1[0]}")
check(v1 and v1[0]["id"] == "lp1" and v1[0]["upslope_m2"] > 0 and "hollow_m" in v1[0], "id, upslope and hollow are there")
v2 = picks(surface([12, 30], W=50), dry(50), box(50))
check([p["id"] for p in v2] == ["lp1", "lp2"], f"two valleys 540 m apart are two points, got {[p['id'] for p in v2]}")
check(v2 and v2[0]["upslope_m2"] >= v2[1]["upslope_m2"] and v2[0]["col"] == 30, "largest upslope first")
v3 = picks(surface([14, 24], W=40), dry(40), box(40))                              # 300 m apart
check(len(v3) == 2 and apart(v3), f"two valleys 300 m apart are two points, got {len(v3)}")
r_, c_ = np.mgrid[0:41, 0:41]
cone = 100.0 - np.hypot(r_ - 20, c_ - 20) * 2.0
top = np.zeros(cone.shape, dtype=bool); top[17:24, 17:24] = True
check(picks(cone, np.zeros(cone.shape, dtype=bool), top) == [], "a ridge has none")
v8 = picks(surface([5 + 10 * i for i in range(8)], W=90), dry(90), box(90))
check(len(v8) == 5, f"never more than five, got {len(v8)}")
check(apart(v8) and apart(v1) and apart(v2) and apart(v3), "points keep apart")
vo = picks(surface([12, 30], W=50), dry(50), box(50, c1=25))                       # the bigger valley is outside
check(len(vo) == 1 and vo[0]["col"] < 25, f"outside the cells is ignored, got {vo}")
sea_rows = np.zeros((40, 31), dtype=bool); sea_rows[26:, :] = True
zs = surface([15], W=31); zs[sea_rows] = 0.0
vs = picks(zs, sea_rows, box(31, r0=0, r1=40))
check(vs and all(not sea_rows[p["row"], p["col"]] for p in vs), "sea is never a point")

# compute() is unchanged: its keys and values equal the kept fixture
rng = np.random.default_rng(7)
zf = np.cumsum(rng.normal(0, 0.4, (40, 40)), axis=0) + np.cumsum(rng.normal(0, 0.4, (40, 40)), axis=1) + 30
sf = np.zeros(zf.shape, dtype=bool); sf[:, :4] = True; zf[sf] = 0
want = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "terrain_compute_2026-12-08.json")))
got = A.compute(zf, sf, 30.0, 30.0, (20.4, 20.6))
check(set(got) == set(want) and all(abs(got[key] - want[key]) < 1e-9 if isinstance(want[key], float) else got[key] == want[key]
                                     for key in want), "compute()'s existing keys and values equal the fixture")

# ids stay with their places when the fetch runs again
check(A.keep_ids([{"lat": -8.80, "lon": 115.10}, {"lat": -8.81, "lon": 115.11}], []) == ["lp1", "lp2"], "no old file: rank order")
OLD = [{"id": "lp1", "lat": -8.80, "lon": 115.10}, {"id": "lp2", "lat": -8.81, "lon": 115.11},
       {"id": "lp3", "lat": -8.82, "lon": 115.12}]
NEW = [{"lat": -8.8200, "lon": 115.1200},                   # old lp3, now the largest
       {"lat": -8.7000, "lon": 115.0000},                   # a new place
       {"lat": -8.8100 + 0.0008, "lon": 115.1100},          # old lp2, moved about 90 m
       {"lat": -8.80, "lon": 115.10}]                       # old lp1
ids = A.keep_ids(NEW, OLD)
check(ids == ["lp3", "lp4", "lp2", "lp1"], f"old ids stay, the new place takes an unused one, got {ids}")
check(len(set(ids)) == len(ids), "nothing is duplicated")
check(A.keep_ids([{"lat": -8.9, "lon": 115.2}], OLD) == ["lp4"], "a place far from every old one takes a fresh id, never a reused one")
check(A.keep_ids([{"lat": -8.80 + 0.0027, "lon": 115.10}], OLD) == ["lp4"], "more than 150 m away is a new place")

# ---------------------------------------------------------------- the drawing: contour lines and streams
def height(zz, r, c):
    """The height at a fractional (row, col) on a grid line, straight between the two pixel centres."""
    r0, c0 = int(np.floor(r)), int(np.floor(c))
    a = zz[r0, c0]
    if r != r0:
        return a + (r - r0) * (zz[r0 + 1, c0] - a)
    return a + (c - c0) * (zz[r0, c0 + 1] - a) if c != c0 else a


r_, c_ = np.mgrid[0:41, 0:41]
round_hill = np.maximum(40.0 - np.hypot(r_ - 20, c_ - 20) * 3.0, 0.0)
# a stepped pyramid: every level passes exactly through pixel centres
stepped = 20.0 - np.maximum(np.abs(r_ - 20), np.abs(c_ - 20)) * 2.5
for name, hill, levels in (("cone", round_hill, [5, 10, 15, 20, 25, 30, 35]), ("pyramid", stepped, None)):
    got = A.contours(hill, np.zeros(hill.shape, dtype=bool), 5.0)
    if levels:
        check(sorted(q["m"] for q in got) == levels, f"{name}: one line a level, got {sorted(q['m'] for q in got)}")
    else:
        closed = [q["m"] for q in got if q["line"][0] == q["line"][-1]]
        check({5.0, 10.0, 15.0} <= set(closed) and all(closed.count(m) == 1 for m in (5.0, 10.0, 15.0)),
              f"{name}: a height exactly on a level does not break its line, got {closed}")
    check(all(q["line"][0] == q["line"][-1] and len(q["line"]) > 3 for q in got if q["m"] > 0), f"{name}: every line closes")
    check(all(abs(height(hill, r, c) - q["m"]) < 1e-9 for q in got for r, c in q["line"]), f"{name}: stands at its height")
slope = np.tile(np.arange(10.0)[:, None], (1, 6))
got = A.contours(slope, np.zeros(slope.shape, dtype=bool), 2.0)
check(sorted(q["m"] for q in got) == [2, 4, 6, 8] and all(len(q["line"]) == 6 and q["line"][0] != q["line"][-1] for q in got),
      "on a slope each line runs from edge to edge, one line, not one per pixel")
check(A.contours(np.full((5, 5), 4.0), np.zeros((5, 5), dtype=bool), 2.0) == [], "flat ground has no line")
half = np.zeros(round_hill.shape, dtype=bool); half[:, :22] = True
got = A.contours(round_hill, half, 5.0)
check(got and all(c >= 22 for q in got for r, c in q["line"]), "no contour through the sea")

valley = surface([15], W=31)
f = A.fill(valley, dry(31))
k, _ = A.steepest(f, 20.0, 20.0)
acc = A.accumulate(f, dry(31), k)
got = A.streams(acc, k, dry(31), 400.0)
check(len(got) == 1 and all(c == 15 for r, c in got[0]) and got[0][-1][0] == 39 and len(got[0]) > 30,
      f"one stream, down the middle to the edge, got {len(got)}")
sea_rows = np.zeros((40, 31), dtype=bool); sea_rows[30:, :] = True
got = A.streams(acc, k, sea_rows, 400.0)
check(len(got) == 1 and got[0][-1] == (29, 15), "it ends at the sea and nothing is drawn in it")
check(A.streams(acc, k, dry(31), 400.0, least_ha=100.0) == [], "no ground to drain, no stream")
# two heads that meet: the second ends on the point where it joins
yk = np.full((6, 5), 6); yk[0, 1] = 7; yk[0, 3] = 5
yacc = np.zeros((6, 5))
for r, c in ((0, 1), (0, 3), (1, 2), (2, 2), (3, 2), (4, 2), (5, 2)):
    yacc[r, c] = 100.0
got = A.streams(yacc, yk, np.zeros((6, 5), dtype=bool), 900.0)
steps = [(a, b) for line in got for a, b in zip(line, line[1:])]
check(len(got) == 2 and len(steps) == len(set(steps)) == 6 and sorted(line[-1] for line in got) == [(1, 2), (5, 2)],
      f"no doubled stretch, got {got}")

# directions that go round in a ring: the path ends where it comes back on itself
ring = np.full((3, 4), 4)                            # east
ring[1, 2] = 3                                       # and back west
rings = np.zeros((3, 4))
rings[1, :3] = 100.0
got = A.streams(rings, ring, np.zeros((3, 4), dtype=bool), 900.0)
check(got == [[(1, 0), (1, 1), (1, 2)]], f"no point twice, got {got}")

# a stand-in for rasterio: it lays its grid on the bounds asked for and keeps its own pixel size, as rasterio.merge
# does, so the grid ends a part of a pixel past them or short of them. Each height is taken from the place, never from
# the pixel. The grid is in degrees, or in metres and turned against north

import h3

HOME = h3.latlng_to_cell(-21.53719, 80.26341, 8)
MID = h3.cell_to_latlng(HOME)
DEGREES = types.SimpleNamespace(is_geographic=True)
METRES = types.SimpleNamespace(is_geographic=False, linear_units_factor=("metre", 1.0))
TURN = math.radians(1.2)
ASKED, PLACES = [], []


def rolling(x, y):
    return 300.0 + 0.04 * np.abs(x - 40) - 0.02 * y + 6.0 * np.sin(x / 170.0) * np.sin(y / 230.0)


class Grid:
    def __init__(self, a, e, west, north):
        self.a, self.e, self.west, self.north = a, -e, west, north

    def __mul__(self, cr):
        return self.west + cr[0] * self.a, self.north + cr[1] * self.e

    def __invert__(self):
        class Back:
            def __mul__(_, xy):
                return (xy[0] - self.west) / self.a, (xy[1] - self.north) / self.e
        return Back()


class Source:
    crs, res, height, nodata = DEGREES, 1 / 3600, staticmethod(rolling), None

    def close(self):
        pass


def metres_from_mid(lon, lat):
    return (np.asarray(lon) - MID[1]) * 103500.0, (np.asarray(lat) - MID[0]) * 111195.0


def warp(a, b, x, y):
    if METRES not in (a, b):
        return list(x), list(y)
    cos, sin = math.cos(TURN), math.sin(TURN)
    if b is METRES:
        x, y = metres_from_mid(x, y)
        return list(5e5 + x * cos - y * sin), list(7e6 + x * sin + y * cos)
    x, y = np.asarray(x) - 5e5, np.asarray(y) - 7e6
    return list(MID[1] + (x * cos + y * sin) / 103500.0), list(MID[0] + (y * cos - x * sin) / 111195.0)


def warp_bounds(a, b, w, s_, e, n):
    x, y = warp(a, b, [w, w, e, e], [s_, n, s_, n])
    return min(x), min(y), max(x), max(y)


def merge(dss, bounds, nodata, dtype=None):
    ASKED.append(bounds)
    w, s_, e, n = bounds
    res = Source.res
    x, y = np.meshgrid(w + (np.arange(round((e - w) / res)) + 0.5) * res,
                       n - (np.arange(round((n - s_) / res)) + 0.5) * res)
    lon, lat = warp(Source.crs, "EPSG:4326", x.ravel(), y.ravel())
    PLACES.append(np.column_stack((lat, lon)).reshape(*x.shape, 2))
    return Source.height(*metres_from_mid(lon, lat)).reshape(x.shape)[None], Grid(res, res, w, n)


fake = types.ModuleType("rasterio")
fake.open = lambda path: Source()
for name, attrs in (("merge", {"merge": merge}), ("warp", {"transform": warp, "transform_bounds": warp_bounds})):
    sub = types.ModuleType(f"rasterio.{name}")
    sub.__dict__.update(attrs)
    setattr(fake, name, sub)
    sys.modules[f"rasterio.{name}"] = sub
sys.modules["rasterio"] = fake

# cells_mask: the pixels whose centres lie in the node's cells, and only those
cell = h3.latlng_to_cell(lat, lon, 8)
dlat, dlon = A.degrees(lat, 5000)
square = Grid(2 * dlon / 334, 2 * dlat / 334, lon - dlon, lat + dlat), DEGREES
m = A.cells_mask((334, 334), *square, {cell})
check(m.shape == (334, 334) and m[167, 167] and not m[0, 0], "the node's own pixel is in, the corner is not")
inside = int(m.sum()) * (10000 / 334) ** 2
check(0.6 * h3.cell_area(cell, "m^2") < inside < 1.4 * h3.cell_area(cell, "m^2"), f"the mask covers about one cell, {inside:.0f} m²")
check(A.cells_mask((334, 334), *square, set()).sum() == 0, "no cells, no mask")
check(A.cells_mask((334, 334), *square, {HOME}).sum() == 0, "a cell outside the square has no pixels")

# fetch.py writes the drawing beside its result, for the square round the node's cells, in the same run
import contextlib
import io
import runpy

was = {key: os.environ[key] for key in ("NODE_LAT", "NODE_LON")}
os.environ.update(NODE_LAT="-21.53719", NODE_LON="80.26341")                 # made up, open sea
lat2, lon2, radius2 = A.aoi()
own = {h3.latlng_to_cell(lat2, lon2, 8)}
rr, cc = np.mgrid[0:200, 0:200]
low = 10.0 + rr * 0.3 + np.abs(cc - 100) * 0.2
cov = {"kind": "glo30", "tiles": ["x"], "missing": [], "why": "public 30 m tile"}
sys.modules["adapter"] = A
real_raster = A.raster
A.require, A.node_cells = (lambda *m: None), (lambda: own)
drawing = A.cache() / "drawing.json"


def heights(zz, at=None):
    """What raster() answers when these heights fill the square asked for."""
    lat, lon, radius = at or A.aoi()
    dlat, dlon = A.degrees(lat, radius)
    H, W = zz.shape
    return (zz, np.zeros(zz.shape, dtype=bool), 50.0, 50.0, (100.5, 100.5),
            Grid(2 * dlon / W, 2 * dlat / H, lon - dlon, lat + dlat), DEGREES)


def run(zz, cover):
    A.coverage, A.raster = (lambda: cover), (lambda c, at=None: heights(zz, at))
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        runpy.run_path("packs/terrain/fetch.py")
    return said.getvalue()


said = run(low, cov)
d = json.loads(drawing.read_text())
kept = json.loads(A.result_file().read_text())
check(d["computed_at"] == kept["computed_at"] and d["cells"] == sorted(own), "the same run, for these cells")
check(d["step_m"] == 2 and d["contours"]["features"] and d["streams"]["features"], "2 m on low ground, with streams")
check(f"{len(d['contours']['features'])} contour lines every 2 m" in said
      and f"{len(d['streams']['features'])} streams" in said, "the summary says how many lines")
check(not any(t in said for t in ("21.5", "80.2", *own)), "and no place")
pts = [p for key in ("contours", "streams") for q in d[key]["features"] for p in q["geometry"]["coordinates"]]
mid2 = h3.cell_to_latlng(*own)
bound = [p for c in own for p in h3.cell_to_boundary(c)]
bound += [(mid2[0] + a * 600 / 111195.0, mid2[1] + b * 600 / 103500.0) for a in (-1, 1) for b in (-1, 1)]
pad = 100 / 111320.0 * 1.2
check(all(min(p[0] for p in bound) - pad <= la <= max(p[0] for p in bound) + pad
          and min(p[1] for p in bound) - pad <= lo <= max(p[1] for p in bound) + pad for lo, la in pts),
      "nothing past the square around the cells, or 600 m each way from the middle, and 100 m")
check(d["half_m"] == 600, "and the file says it holds the square the node's own page is drawn on")
check(all(q["geometry"]["type"] == "LineString" and "m" in q["properties"] for q in d["contours"]["features"]),
      "GeoJSON lines with their height")
run(low * 8, cov)
check(json.loads(drawing.read_text())["step_m"] == 5, "5 m where the square rises over 60 m")
# the second read of the heights fails: the numbers are kept, the older drawing goes, and one line says so
run(low, cov)


def broken(c, at=None):
    if at:
        raise OSError("made-up words from inside the read, 21.5 80.2")
    return heights(low)


A.raster = broken
said = io.StringIO()
A.result_file().unlink()
try:
    with contextlib.redirect_stdout(said):
        runpy.run_path("packs/terrain/fetch.py")
except OSError:
    check(False, "a second read that fails must not end the run")
said = said.getvalue()
check(A.result_file().exists() and not drawing.exists(), "the numbers are written and the older drawing is removed")
told = [line for line in said.splitlines() if "not drawn" in line]
check(len(told) == 1 and "OSError" in told[0], f"one line says the lines were not drawn, got {told}")
check("made-up words" not in said and "21.5" not in said, "the error's own text is never printed")
check("terrain · " in said and "low points:" in said and "Copernicus" in said, "and the summary still comes")
run(low, {**cov, "kind": "file", "path": "/made-up.tif"})
check(not drawing.exists(), "a height file without a licence: no drawing, and the older one is removed")
os.environ.update(was)

# the drawing does not know where in its cell the house stands, and draws each line where the ground has that height
TILES = {"kind": "glo30", "tiles": [A.tile_name(*MID, 10)], "missing": [], "why": "public 30 m tile"}


def house(east, north, cells=(HOME,), radius=None):
    """fetch.py for a house `east`, `north` metres from the middle of the cell: (terrain.json, drawing.json)."""
    os.environ.update(NODE_LAT=str(MID[0] + north / 111195.0), NODE_LON=str(MID[1] + east / 103500.0))
    os.environ.pop("TERRAIN_RADIUS_M", None)
    if radius:
        os.environ["TERRAIN_RADIUS_M"] = str(radius)
    A.require, A.node_cells = (lambda *m: None), (lambda: set(cells))
    A.coverage, A.raster = (lambda: TILES), real_raster
    with contextlib.redirect_stdout(io.StringIO()):
        runpy.run_path("packs/terrain/fetch.py")
    got = json.loads(drawing.read_text()) if drawing.exists() else None
    return json.loads(A.result_file().read_text()), got


was = {key: os.environ[key] for key in ("NODE_LAT", "NODE_LON")}
first, one = house(170, 90)
asked = ASKED[0]
lat_, lon_, radius_ = A.aoi()
dlat_, dlon_ = A.degrees(lat_, radius_)
check(asked == (lon_ - dlon_, lat_ - dlat_, lon_ + dlon_, lat_ + dlat_),
      "the node's own numbers still come from the square round the node")
a, b = A.read(TILES), A.read(TILES, A.aoi())
check(len(a) == 5, "read() answers five values")
check(np.array_equal(a[0], b[0]) and a[2:] == b[2:] and A.compute(*a) == A.compute(*b) == first["point"],
      "read() with no place is read() round the node")
second, two = house(-210, -130)
check(first["point"] != second["point"], "the two houses do read different squares")
check(one["cells"] == two["cells"] == [HOME] and one["contours"]["features"] and one["streams"]["features"],
      "a drawing with lines, for the cell")
check({k: v for k, v in one.items() if k != "computed_at"} == {k: v for k, v in two.items() if k != "computed_at"},
      "two houses in one cell, one drawing")
away = sorted(set(h3.grid_disk(HOME, 3)) - set(h3.grid_disk(HOME, 2)))[0]
_, got = house(170, 90, cells=(HOME, away), radius=2400)
check(got and got["cells"] == [HOME], "a cell the window does not cover wholly is not listed")
_, got = house(170, 90, radius=1250)
check(got and got["cells"] == [HOME] and got["half_m"] is None, "a window that ends short of the square says so")
_, got = house(170, 90, radius=900)
check(got is None, "a square too small to cover the cell: no drawing, and the older one is removed")

# every line lies where the ground has that height, whatever the grid: on a plane that falls to the south and on one
# that falls to the west, in a window that is no whole number of pixels, with the grid in degrees and in metres
FILE = {"kind": "file", "path": "/made-up.tif", "tiles": [], "missing": [], "why": "a file"}
os.environ.update(NODE_LAT=str(MID[0]), NODE_LON=str(MID[1]), TERRAIN_RADIUS_M="2060")
corners = metres_from_mid(*zip(*[(o, a) for a, o in h3.cell_to_boundary(HOME)]))
for crs, res, cover in ((DEGREES, 1 / 3600, TILES), (METRES, 23.0, FILE)):
    for way in (0, 1):
        Source.crs, Source.res, Source.height = crs, res, staticmethod(lambda x, y: 300.0 + 0.05 * (x, y)[way])
        got = A.drawing(cover, {HOME})
        w, s_, e, n = ASKED[-1]
        name = f"{'degrees' if crs is DEGREES else 'metres'}, falling {('west', 'south')[way]}"
        check(all(0.3 < (side / res) % 1 < 0.7 for side in (e - w, n - s_)), f"{name}: the window rounds unevenly")
        off, ends = [], []
        for q in got["contours"]["features"]:
            at_ = metres_from_mid(*zip(*q["geometry"]["coordinates"]))
            off += list(np.abs(at_[way] - (q["properties"]["m"] - 300.0) / 0.05))
            if abs(q["properties"]["m"] - 300.0) / 0.05 <= 600:      # one farther out may leave by the window's side
                ends.append((at_[1 - way].min(), at_[1 - way].max()))
        check(off and max(off) < 0.5, f"{name}: a line is {max(off, default=0):.1f} m from where the ground has its height")
        across = corners[1 - way]
        check(ends and all(a <= across.min() and b >= across.max() for a, b in ends), f"{name}: and it crosses the cell")
        check(got["half_m"] == 600 and all(a <= -600 and b >= 600 for a, b in ends), f"{name}: and the whole square")

# the file says it holds the square only when the heights fill it: a height file can cover the cell and end inside the
# square, or hold no height in a part of it. In the public tiles 0 m is the sea, so there it is never a missing height
east, north = np.abs(corners[0]).max(), np.abs(corners[1]).max()


def drawn(cover, height, crs=METRES, res=23.0):
    Source.crs, Source.res, Source.height = crs, res, staticmethod(height)
    got = A.drawing(cover, {HOME})
    x, y = metres_from_mid(*zip(*[p for q in got["contours"]["features"] for p in q["geometry"]["coordinates"]]))
    return got, x, y


plane = lambda x, y: 300.0 + 0.03 * y
for crs, res in ((DEGREES, 1 / 3600), (METRES, 23.0)):
    name = "degrees" if crs is DEGREES else "metres"
    got, x, _ = drawn(FILE, lambda x, y: np.where(x > east + 40, np.nan, plane(x, y)), crs, res)
    check(got["half_m"] is None, f"{name}: a height file that ends {x.max():.0f} m east says it holds the square, 600 m")
    check(x.min() <= -east and x.max() >= east, f"{name}: and its lines still cross the cell")
    got, x, _ = drawn(FILE, lambda x, y: np.where(x > 660, np.nan, plane(x, y)), crs, res)
    check(got["half_m"] == 600 and x.max() >= 600, f"{name}: a height file that ends just past the square holds it")
    for end in range(580, 632, 4):          # wherever the file ends, 600 is only said when the lines reach it
        got, x, _ = drawn(FILE, lambda x, y: np.where(x > end, np.nan, plane(x, y)), crs, res)
        check(got["half_m"] is None or x.max() >= 600, f"{name}: a file to {end} m says 600 m, its lines end at {x.max():.0f}")
got, _, _ = drawn(FILE, lambda x, y: np.where((np.abs(x - 560) < 30) & (np.abs(y) < 30), np.nan, plane(x, y)))
check(got["half_m"] is None, "a part of the square with no height in the file: it does not hold the square")
got, _, _ = drawn(TILES, lambda x, y: np.where(x > east + 40, 0.0, plane(x, y)), DEGREES, 1 / 3600)
check(got["half_m"] == 600, "the sea in the public tiles is not a missing height")

# how far apart the lines are comes from the ground round the cells and 100 m, as in the files a household has saved:
# high ground farther out in the square does not change it, high ground in the cell does
for crs, res, cover in ((DEGREES, 1 / 3600, TILES), (METRES, 23.0, FILE)):
    name = "degrees" if crs is DEGREES else "metres"
    got, x, _ = drawn(cover, lambda x, y: plane(x, y) + 70.0 * (np.abs(x) > east + 130), crs, res)
    check(got["step_m"] == 2, f"{name}: high ground past the cell turns the step to {got['step_m']} m")
    check(got["half_m"] == 600 and x.min() <= -600 and x.max() >= 600, f"{name}: and the lines still fill the square")
    got, _, _ = drawn(cover, lambda x, y: plane(x, y) + 70.0 * (np.abs(x) < 100), crs, res)
    check(got["step_m"] == 5, f"{name}: high ground in the cell gives 5 m")
os.environ.pop("TERRAIN_RADIUS_M", None)
os.environ.update(was)

# the low points, and the pixels counted as the node's cells, lie where their heights were read, whatever the grid: for
# a node with a claimed cell near the edge of a window that is no whole number of pixels
cells = {HOME, away}
os.environ.update(NODE_LAT=str(MID[0]), NODE_LON=str(MID[1]))
os.environ.pop("DATABASE_URL", None)
fake.__version__ = "made up"
Source.height = staticmethod(rolling)
A.node_cells, A.raster, real_low_points, seen = (lambda: cells), real_raster, A.low_points, []


def low_points(acc, depth, k, sea, inside, dx, dy):
    seen.append((inside, real_low_points(acc, depth, k, sea, inside, dx, dy)))
    return seen[-1][1]


def verified():
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        try:
            runpy.run_path("packs/terrain/verify.py")
        except SystemExit:
            pass
    return said.getvalue()


A.low_points = low_points
for crs, res, cover, radius in ((DEGREES, 1 / 3600, TILES, 3070), (METRES, 23.0, FILE, 3050)):
    name = "degrees" if crs is DEGREES else "metres"
    Source.crs, Source.res, A.coverage = crs, res, lambda: cover
    os.environ.update(TERRAIN_RADIUS_M=str(radius), TERRAIN_DEM_PATH=cover.get("path", ""))
    ASKED.clear(), PLACES.clear(), seen.clear()
    A.result_file().unlink()
    with contextlib.redirect_stdout(io.StringIO()):
        runpy.run_path("packs/terrain/fetch.py")
    w, s_, e, n = ASKED[0]
    check(all(0.3 < (side / res) % 1 < 0.7 for side in (e - w, n - s_)), f"{name}: the window rounds unevenly")
    place, (inside, picked) = PLACES[0], seen[0]
    true = np.array([[h3.latlng_to_cell(la, lo, 8) in cells for la, lo in row] for row in place])
    check(true.any() and np.array_equal(inside, true),
          f"{name}: {int((inside != true).sum())} of {int(true.sum())} pixels of the cells are taken from another place")
    kept = json.loads(A.result_file().read_text())["low_points"]
    where = [place[q["row"], q["col"]] for q in picked]
    off = [A.metres(q["lat"], q["lon"], *p) for q, p in zip(kept, where)]
    check(len(kept) > 2 and [(q["lat"], q["lon"]) for q in kept] == [(round(la, 4), round(lo, 4)) for la, lo in where],
          f"{name}: a low point is kept {max(off, default=0):.1f} m from the place its height was read")
    check("✓ 5: " in verified(), f"{name}: verify finds the low points fetch kept")
    # a point keeps its id through a later fetch, so the ids need not follow the order of the ground they drain
    result = json.loads(A.result_file().read_text())
    one, two = result["low_points"][:2]
    one["id"], two["id"] = two["id"], one["id"]
    A.result_file().write_text(json.dumps(result))
    check("✓ 5: " in verified(), f"{name}: and finds them when their ids are in another order")
    one["lat"] = round(one["lat"] + 2e-4, 4)
    A.result_file().write_text(json.dumps(result))
    check("✗ 5: " in verified(), f"{name}: and says so when a kept point is not where the grid puts it")
A.low_points = real_low_points
for key in ("TERRAIN_RADIUS_M", "TERRAIN_DEM_PATH"):
    os.environ.pop(key, None)
os.environ.update(was)

if fails:
    print("\n".join(f"  ✗ {f}" for f in fails))
    sys.exit(1)
print("  ✓ terrain: tiles, fill, accumulation, one rain source, low points, the contract, the drawing")
