"""GET /terrain/low: rain times ground, null without a forecast, none found, an old result, open to a household and
carrying the notice, the licence gate, and no node coordinates in the body.

Run: PACKS_DIR=packs PYTHONPATH=app python3 tests/test_terrain_routes.py
The mounted module (what app/packs.py::routers() loaded) has its rain and its confirmed-days replaced. Nothing here
opens a database.
"""
import json
import os
import tempfile
import time

OUT = tempfile.mkdtemp()
os.environ.update(PACKS_DIR="packs", ADMIN_TOKEN="admin-tok", NODE_LAT="-8.8271", NODE_LON="115.15709",
                  NODE_NAME="t", PACK_OUT=OUT, DATABASE_URL="postgresql://unused/never-connected")
for k in ("TERRAIN_RADIUS_M", "TERRAIN_DEM_PATH", "TERRAIN_DEM_LICENCE"):
    os.environ.pop(k, None)

try:
    from fastapi.testclient import TestClient
except ImportError:
    print("terrain routes: skipped (pip install -r app/requirements.txt)")
    raise SystemExit(0)

import settings  # noqa: E402
ROWS = {"PACKS_ENABLED": "", "SHARE_LEVEL": "open"}
settings._cache = {"at": time.time() + 1e9, "rows": ROWS}

import main  # noqa: E402
import packs  # noqa: E402

RT = packs.ROUTES["terrain"]
A = RT.pack
RAIN = {"source": "forecast-bmkg", "mm": 40.0, "steps": 8, "until": "2026-12-09T06:00:00+00:00"}
RT.rain = lambda: RAIN
RT.confirmed = lambda: {}
c = TestClient(main.app)
fails = []


def check(ok, msg):
    if not ok:
        fails.append(msg)


def keep(**more):
    d = {"lat": -8.8271, "lon": 115.15709, "radius_m": 5000, "computed_at": "2026-12-08T04:00:00+00:00",
         "dem": {"kind": "glo30", "tiles": [], "missing": [], "why": ""}, "publish": True, "point": {},
         "low_points": [{"id": "lp1", "lat": -8.8123, "lon": 115.1654, "upslope_ha": 3.2, "hollow_m": 0.4},
                        {"id": "lp2", "lat": -8.83, "lon": 115.15, "upslope_ha": 0.5, "hollow_m": 0.0}],
         "low_cells": ["8a6a4c2a1b7ffff"]} | more
    d = {k: v for k, v in d.items() if v is not None}
    A.result_file().parent.mkdir(parents=True, exist_ok=True)
    A.result_file().write_text(json.dumps(d))


# ---- rain times ground
keep()
r = c.get("/terrain/low")
j = r.json()
check(r.status_code == 200 and j["schema"] == "low-points-v0", f"200 and the schema, got {r.status_code} {r.text[:200]}")
p1, p2 = j["points"]
check(p1["water_24h_m3"] == 1280 and isinstance(p1["water_24h_m3"], int), f"40 mm on 3.2 ha is 1280, got {p1}")
check(p2["water_24h_m3"] == 200, f"40 mm on 0.5 ha is 200, got {p2}")
check(p1["id"] == "lp1" and p1["lat"] == -8.8123 and p1["lon"] == 115.1654 and p1["upslope_ha"] == 3.2
      and p1["hollow_m"] == 0.4 and p1["yes_days"] == 0, p1)
check(j["rain"] == {"mm": 40.0, "source": "forecast-bmkg", "until": "2026-12-09T06:00:00+00:00"}, j["rain"])
check(j["model"] == "a 30 m surface model: it sees the street, not the yard", j["model"])
check(j["computed_at"] == "2026-12-08T04:00:00+00:00" and "none" not in j, j)

# ---- no forecast is null, not zero
RT.rain = lambda: None
j = c.get("/terrain/low").json()
check(j["rain"] is None and all(p["water_24h_m3"] is None for p in j["points"]), f"no forecast: null, got {j}")
RT.rain = lambda: RAIN

# ---- confirmed days
RT.confirmed = lambda: {"lp1": 3}
j = c.get("/terrain/low").json()
check([p["yes_days"] for p in j["points"]] == [3, 0], f"yes_days from water.confirmed, got {j['points']}")
# the real lookup, with `water` and `psycopg` both stubbed: it passes whether or not app/water.py exists and never
# opens a connection
import contextlib  # noqa: E402
import sys  # noqa: E402
import types  # noqa: E402

real = {k: sys.modules.get(k) for k in ("water", "psycopg")}


@contextlib.contextmanager
def fake_cursor():
    yield types.SimpleNamespace(cursor=lambda: contextlib.nullcontext("cur"))


def stub(water_confirmed=None, connect=None):
    w = types.ModuleType("water")
    if water_confirmed:
        w.confirmed = water_confirmed
    pg = types.ModuleType("psycopg")
    pg.connect = connect or (lambda *a, **k: fake_cursor())
    sys.modules["water"], sys.modules["psycopg"] = w, pg


try:
    RT.confirmed = RT._confirmed
    stub()                                            # a water module with no `confirmed` yet
    check([p["yes_days"] for p in c.get("/terrain/low").json()["points"]] == [0, 0], "no water.confirmed: every point 0")
    stub(water_confirmed=lambda cur: {"lp2": 2} if cur == "cur" else {})
    check([p["yes_days"] for p in c.get("/terrain/low").json()["points"]] == [0, 2], "water.confirmed(cur) is read")

    def down(*a, **k):
        raise OSError("no database")
    stub(water_confirmed=lambda cur: {"lp1": 9}, connect=down)
    check([p["yes_days"] for p in c.get("/terrain/low").json()["points"]] == [0, 0], "no database: every point 0")
finally:
    for k, v in real.items():
        if v is None:
            sys.modules.pop(k, None)
        else:
            sys.modules[k] = v
RT.confirmed = lambda: {}

# ---- a terrain.json without `dem`, and points with holes in them
keep(dem=None)
r = c.get("/terrain/low")
check(r.status_code == 200 and len(r.json()["points"]) == 2 and r.json()["attribution"] == A.ATTRIBUTION,
      f"no dem is an unknown source, not a 500: {r.status_code} {r.text[:150]}")
keep(low_points=[{"id": "lp1", "lat": -8.8, "lon": 115.1, "upslope_ha": None, "hollow_m": None}, {"id": "lp2"}], computed_at=None)
r = c.get("/terrain/low")
check(r.status_code == 200 and [p["water_24h_m3"] for p in r.json()["points"]] == [None, None],
      f"a point with no upslope has null water: {r.status_code} {r.text[:150]}")
keep()

# ---- none found
keep(low_points=[])
j = c.get("/terrain/low").json()
check(j["points"] == [] and j["none"] is True and j["schema"] == "low-points-v0", f"none found says so, got {j}")

# ---- an old result
keep(low_points=None, low_cells=None)
r = c.get("/terrain/low")
check(r.status_code == 200 and r.json() == {"schema": "low-points-v0", "state": "not fetched"}, f"old result, got {r.text}")
A.result_file().unlink()
check(c.get("/terrain/low").json() == {"schema": "low-points-v0", "state": "not fetched"}, "no file at all is not fetched")

# ---- open, with the notice, and no node point in the body
keep()
r = c.get("/terrain/low")                                        # no token
check(r.status_code == 200 and r.json()["attribution"] == A.ATTRIBUTION, "open: 200 and the notice")
for v in (os.environ["NODE_LAT"], os.environ["NODE_LON"], "5000", "low_cells", "8a6a4c2a1b7ffff"):
    check(v not in r.text, f"the body must not carry {v}")
ROWS["SHARE_LEVEL"] = "off"
check(c.get("/terrain/low").status_code in (401, 403), "off: no token, no answer")
check(c.get("/terrain/low", headers={"Authorization": "Bearer admin-tok"}).status_code == 200, "off: a token still answers")
ROWS["SHARE_LEVEL"] = "open"
ROWS["PACKS_ENABLED"] = "forecast"
check(c.get("/terrain/low").status_code == 404, "the pack left out of PACKS_ENABLED is a 404")
ROWS["PACKS_ENABLED"] = ""

# ---- licence gate
keep(dem={"kind": "file", "path": "/data/dem.tif", "tiles": [], "missing": [], "why": ""})
os.environ["TERRAIN_DEM_PATH"] = "/data/dem.tif"
j = c.get("/terrain/low").json()
check(j == {"schema": "low-points-v0", "state": "not shown"}, f"own DEM, no licence: not shown, got {j}")
os.environ["TERRAIN_DEM_LICENCE"] = "CC-BY 4.0, the survey team"
j = c.get("/terrain/low").json()
check(j["schema"] == "low-points-v0" and len(j["points"]) == 2 and j["attribution"] == "CC-BY 4.0, the survey team", j)

if fails:
    print("FAIL terrain routes:\n  " + "\n  ".join(fails))
    raise SystemExit(1)
print("terrain routes: ok")
