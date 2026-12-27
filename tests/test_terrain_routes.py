"""GET /terrain/low: rain times ground, null without a forecast, none found, an old result, open to a household and
carrying the notice, the licence gate, and no node coordinates in the body.

Run: PACKS_DIR=packs PYTHONPATH=app python3 tests/test_terrain_routes.py
The mounted module (what app/packs.py::routers() loaded) has its rain and its lines (the confirmed days and the alert line of each low point) replaced. Nothing here
opens a database.
"""
import json
import os
import tempfile
import time

OUT = tempfile.mkdtemp()
os.environ.update(PACKS_DIR="packs", ADMIN_TOKEN="admin-tok", NODE_LAT="-8.8277", NODE_LON="115.15418",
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
main._HOUSE["at"] = 1e12     # there is no database here to read the node's own sensors from
import packs  # noqa: E402

RT = packs.ROUTES["terrain"]
A = RT.pack
RAIN = {"source": "forecast-bmkg", "mm": 40.0, "steps": 8, "until": "2026-12-09T06:00:00+00:00"}
RT.rain = lambda: RAIN
RT.lines = lambda: {}
c = TestClient(main.app)
fails = []


def check(ok, msg):
    if not ok:
        fails.append(msg)


def keep(**more):
    d = {"lat": -8.8277, "lon": 115.15418, "radius_m": 5000, "computed_at": "2026-12-08T04:00:00+00:00",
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

# ---- confirmed days, the line and the open alert
LINE = {"lp1": {"yes_days": 3, "needed": 3, "line_mm": 40.0, "no_above": 1}}
RT.lines = lambda: LINE
RT.rain = lambda: {**RAIN, "mm": 41.0}
j = c.get("/terrain/low").json()
check(j["points"][0]["yes_days"] == 3 and j["points"][0]["needed"] == 3 and j["points"][0]["line_mm"] == 40.0
      and j["points"][0]["no_above"] == 1, f"lp1 carries its count, its line and the days above it, got {j['points'][0]}")
p2 = j["points"][1]
check((p2["yes_days"], p2["needed"], p2["line_mm"], p2["no_above"]) == (0, 3, None, 0), f"a point the lines do not hold, got {p2}")
check(j["alert"] == {"point": "lp1", "mm": 41, "line_mm": 40.0, "days": 3}, f"forecast over the line opens the alert, got {j['alert']}")
RT.rain = lambda: {**RAIN, "mm": 40.0}
check(c.get("/terrain/low").json()["alert"]["mm"] == 40, "forecast at the line opens it")
RT.rain = lambda: {**RAIN, "mm": 39.0}
check(c.get("/terrain/low").json()["alert"] is None, "forecast under the line: alert is null")
LINE_T = {"lp1": {"yes_days": 3, "needed": 3, "line_mm": 37.8, "no_above": 0}}
RT.lines = lambda: LINE_T
RT.rain = lambda: {**RAIN, "mm": 37.84}
a = c.get("/terrain/low").json()["alert"]
check(a is not None and a["mm"] == 38, f"37.84 against a line of 37.8 opens it and reads 38, got {a}")
LINE_F = {"lp1": {"yes_days": 3, "needed": 3, "line_mm": 40.0, "no_above": 0}}
RT.lines = lambda: LINE_F
RT.rain = lambda: {**RAIN, "mm": 39.96}
a = c.get("/terrain/low").json()["alert"]
check(a is not None and a["mm"] == 40, f"39.96 against a line of 40.0 opens it and reads 40, got {a}")
RT.rain = lambda: {**RAIN, "mm": 39.94}
check(c.get("/terrain/low").json()["alert"] is None, "39.94 against a line of 40.0 stays shut")
RT.rain = lambda: {**RAIN, "mm": 40.5}
a = c.get("/terrain/low").json()["alert"]
check(a is not None and a["mm"] == 41, f"40.5 reads 41, got {a}")
RT.lines = lambda: LINE
RT.rain = lambda: None
j = c.get("/terrain/low").json()
check("alert" in j and j["alert"] is None, "no forecast: alert is null, and the key is there")
RT.rain = lambda: {**RAIN, "mm": 90.0}
RT.lines = lambda: {"lp1": {"yes_days": 2, "needed": 3, "line_mm": None, "no_above": 0}}
check(c.get("/terrain/low").json()["alert"] is None, "no line: alert is null")
RT.lines = lambda: {}
j = c.get("/terrain/low").json()
check(all(p["needed"] == 3 and p["line_mm"] is None and p["yes_days"] == 0 and p["no_above"] == 0 for p in j["points"]) and j["alert"] is None,
      f"no lines: every point needed 3, no line, got {j['points']}")
RT.lines = lambda: LINE
RT.rain = lambda: {**RAIN, "mm": 41.0}
body = c.get("/terrain/low").text
check(not any(w in body for w in ('"who"', '"keeper"', '"day"')), "the body holds no who and no day")
RT.rain = lambda: RAIN
# the real lookup, with `water` and `psycopg` both stubbed: it passes whether or not app/water.py exists and never
# opens a connection
import contextlib  # noqa: E402
import sys  # noqa: E402
import types  # noqa: E402

real = {k: sys.modules.get(k) for k in ("water", "psycopg")}


@contextlib.contextmanager
def fake_cursor():
    yield types.SimpleNamespace(cursor=lambda: contextlib.nullcontext("cur"))


def stub(water_lines=None, connect=None):
    w = types.ModuleType("water")
    if water_lines:
        w.lines = water_lines
    pg = types.ModuleType("psycopg")
    pg.connect = connect or (lambda *a, **k: fake_cursor())
    sys.modules["water"], sys.modules["psycopg"] = w, pg


try:
    RT.lines = RT._lines
    stub()                                            # a water module with no `lines` yet
    check([p["yes_days"] for p in c.get("/terrain/low").json()["points"]] == [0, 0], "no water.lines: every point 0")
    stub(water_lines=lambda cur: {"lp2": {"yes_days": 2, "needed": 3, "line_mm": None, "no_above": 0}} if cur == "cur" else {})
    check([p["yes_days"] for p in c.get("/terrain/low").json()["points"]] == [0, 2], "water.lines(cur) is read")

    def down(*a, **k):
        raise OSError("no database")
    stub(water_lines=lambda cur: {"lp1": {"yes_days": 9}}, connect=down)
    check([p["yes_days"] for p in c.get("/terrain/low").json()["points"]] == [0, 0], "no database: every point 0")
finally:
    for k, v in real.items():
        if v is None:
            sys.modules.pop(k, None)
        else:
            sys.modules[k] = v
RT.lines = lambda: {}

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
