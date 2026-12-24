"""app/frame.py's cut in PostGIS: nothing outside the cells held is in the answer, and no name, tag or place.

The place is made up, in the open sea, and every shape is laid out in metres from the middle of its cell. No assert
prints a coordinate or a cell id. Needs a Postgres with init.sql applied, at RHO_PG_URL; without it the suite skips.
One transaction, rolled back: nothing stays.
Run: RHO_PG_URL=postgresql://planetai:x@127.0.0.1:5432/planetai PYTHONPATH=app PACKS_DIR=packs python3 tests/test_frame_pg.py
"""
import json
import math
import os
import sys
import tempfile
import time
from pathlib import Path

url = os.getenv("RHO_PG_URL")
if not url:
    print("  - the cut to the cell skipped (set RHO_PG_URL to a Postgres with init.sql applied)")
    sys.exit(0)
LAT, LON = -21.53719, 80.26341
os.environ.update(NODE_LAT=str(LAT), NODE_LON=str(LON), NODE_NAME="test-node", PACK_OUT=tempfile.mkdtemp(),
                  PACKS_DIR="packs")
for key in ("TERRAIN_RADIUS_M", "TERRAIN_DEM_PATH", "TERRAIN_DEM_LICENCE", "HYDRO_RADIUS_KM"):
    os.environ.pop(key, None)
os.environ.setdefault("DATABASE_URL", url)
sys.path.insert(0, "app")
import h3                              # noqa: E402
import psycopg                         # noqa: E402
from psycopg.rows import dict_row      # noqa: E402
import settings                        # noqa: E402
settings._cache = {"at": time.time() + 1e9, "rows": {}}
import frame                           # noqa: E402
import packs                           # noqa: E402

HOME = h3.latlng_to_cell(LAT, LON, 8)
MID = h3.cell_to_latlng(HOME)
KY, KX = 111195.0, 111195.0 * math.cos(math.radians(MID[0]))


def ll(x, y):
    """[lon, lat] of a point x metres east and y north of the cell's middle."""
    return [MID[1] + x / KX, MID[0] + y / KY]


def xy(lat, lon):
    return (lon - MID[1]) * KX, (lat - MID[0]) * KY


def box(x, y, half):
    return [ll(x - half, y - half), ll(x + half, y - half), ll(x + half, y + half), ll(x - half, y + half),
            ll(x - half, y - half)]


def numbers(flat):
    def walk(v):
        if isinstance(v, (list, tuple)):
            for i in v:
                yield from walk(i)
        elif isinstance(v, dict):
            for i in v.values():
                yield from walk(i)
        elif isinstance(v, (int, float)):
            yield v
    return list(walk(json.loads(flat)))


def near(a, b):
    return abs(a - b) < 0.01


def area(ring):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:]))) / 2


def holds(got, x, y):
    """Is (x, y) filled by any polygon of the answer?"""
    hit = False
    for ring in got["polygons"]:
        odd = False
        for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                odd = not odd
        hit = hit or odd
    return hit


def all_inside(fr, got):
    return all(frame.inside(fr, x, y) for p in got["polygons"] + got["lines"] for x, y in p)


con = psycopg.connect(url, row_factory=dict_row)
cur = con.cursor()
cur.execute("DROP TABLE IF EXISTS place_features, place_buildings_sat")     # inside this transaction, rolled back
fr = frame.frame((LAT, LON), [HOME])

# ---------------------------------------------------------------- no table, then an empty one
for shape in ("buildings", "green", "roads"):
    assert frame.cut(cur, fr, shape) is None, "no table is no data, and nothing raises"
cur.execute("SELECT 1 AS ok")
assert cur.fetchone()["ok"] == 1, "the transaction is still usable"
cur.execute(packs.module("place", on_only=False).DDL)
for shape in ("buildings", "green", "roads"):
    assert frame.cut(cur, fr, shape) is None, "an empty table was never fetched"

N = [0]


def add(kind, geom, table="place_features"):
    N[0] += 1
    cur.execute("INSERT INTO place_features (osm_id, osm_type, kind, name, tags, geom) VALUES "
                "(%s, 'way', %s, 'home', '{\"name\": \"home\"}', ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326))",
                (N[0], kind, json.dumps(geom)))


def clear():
    cur.execute("DELETE FROM place_features")


def poly(*rings):
    return {"type": "Polygon", "coordinates": list(rings)}


def line(*pts):
    return {"type": "LineString", "coordinates": [ll(*p) for p in pts]}


# an edge of the cell: its two ends, the direction along it and the one out of the cell
b = [xy(*v) for v in h3.cell_to_boundary(HOME)]
(ax, ay), (bx, by) = b[0], b[1]
mx, my = (ax + bx) / 2, (ay + by) / 2
d = math.hypot(mx, my)
ox, oy = mx / d, my / d
tx, ty = -oy, ox


def on_edge(out_from, out_to, half=10):
    """A square along the edge, from `out_from` to `out_to` metres outwards."""
    pts = [(-half, out_from), (half, out_from), (half, out_to), (-half, out_to), (-half, out_from)]
    return poly([ll(mx + t * tx + o * ox, my + t * ty + o * oy) for t, o in pts])


# ---------------------------------------------------------------- the brief's six
add("building", poly(box(0, 0, 10)))                                                     # inside
add("building", on_edge(-10, 10))                                                        # across the edge
add("building", on_edge(5, 25))                                                          # 5 m outside
add("building", poly([ll(80, 80), ll(120, 120), ll(120, 80), ll(80, 120), ll(80, 80)]))  # crosses itself
v = h3.cell_to_boundary(HOME)[0]
va = math.hypot(ax, ay)
ux, uy = ax / va, ay / va
add("building", poly([[v[1], v[0]], ll(ax + 20 * ux - 8 * uy, ay + 20 * uy + 8 * ux),
                      ll(ax + 20 * ux + 8 * uy, ay + 20 * uy - 8 * ux), [v[1], v[0]]]))  # touches a corner
add("building", poly([ll(0, 50), ll(0, 50), ll(0, 50), ll(0, 50)]))                       # no shape at all
add("road", line((-100, 0), (900, 0), (900, 100), (-100, 100)))                          # leaves and comes back
add("poi", {"type": "Point", "coordinates": [LON, LAT]})                                 # the house

got = frame.cut(cur, fr, "buildings")
assert len(got["polygons"]) == 4, "inside, the half inside, and the crossed one, which repairs into two"
assert all_inside(fr, got), "nothing outside the cell"
assert sorted(round(area(p), -1) for p in got["polygons"])[-1] == 400, "the whole one is whole"
assert any(150 <= area(p) <= 250 for p in got["polygons"]), "the one across the edge is cut in half"
roads = frame.cut(cur, fr, "roads")
assert len(roads["lines"]) == 2 and roads["polygons"] == [] and all_inside(fr, roads)
for answer in (got, roads):
    flat = json.dumps(answer)
    assert "home" not in flat and all(abs(n) < 1500 for n in numbers(flat)), "metres, never degrees"
    assert not any(near(n, LAT) or near(n, LON) for n in numbers(flat))
    assert all(isinstance(n, int) for n in numbers(flat))
    assert HOME not in flat and set(answer) == {"schema", "shape", "unit", "cells", "outline", "polygons", "lines",
                                                "note", "credit"}
assert got["credit"] == "© OpenStreetMap contributors (ODbL)" and got["cells"] == 1
assert frame.cut(cur, fr, "green")["polygons"] == [], "fetched and none here is an empty list"

# a line or an area that rounds away is dropped
clear()
add("road", line((10, 10), (10.1, 10.1)))
add("building", poly(box(0, 0, 0.3)))
assert frame.cut(cur, fr, "roads")["lines"] == [] and frame.cut(cur, fr, "buildings")["polygons"] == []
# and one long enough to keep, which the rounding to a metre then folds onto itself
clear()
add("road", line((-0.45, -0.45), (0.45, 0.45)))
add("building", poly([ll(0, -0.1), ll(30, -0.1), ll(30, 0.1), ll(0, 0.1), ll(0, -0.1)]))
assert frame.cut(cur, fr, "roads")["lines"] == [] and frame.cut(cur, fr, "buildings")["polygons"] == []

# ---------------------------------------------------------------- a hole stays empty
clear()
add("green", poly(box(0, 0, 100), box(0, 0, 40)[::-1]))
add("green", poly(box(200, 0, 60), box(180, 0, 10)[::-1], box(220, 0, 10)[::-1]))
got = frame.cut(cur, fr, "green")
assert not holds(got, 0, 0) and not holds(got, 180, 0) and not holds(got, 220, 0), "nothing inside a hole is filled"
assert holds(got, 70, 0) and holds(got, -70, 0) and holds(got, 0, 70) and holds(got, 200, 0) and holds(got, 250, 30)
whole = (200 ** 2 - 80 ** 2) + (120 ** 2 - 2 * 20 ** 2)
assert abs(sum(area(p) for p in got["polygons"]) - whole) < whole * 0.03, "and nothing of the area is lost"

# ---------------------------------------------------------------- satellite footprints beside mapped ones
sat = packs.module("place", "satellite", on_only=False)
clear()
add("building", poly(box(0, 0, 10)))
cur.execute(sat.DDL)


def footprint(x, y, source="open_buildings_v3"):
    cur.execute("INSERT INTO place_buildings_sat (source, confidence, geom) VALUES "
                "(%s, 0.9, ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326))", (source, json.dumps(poly(box(x, y, 8)))))


footprint(1, 1)                                     # the mapped one, seen from above
footprint(100, 0, source="something-else")
got = frame.cut(cur, fr, "buildings")
assert len(got["polygons"]) == 1 and "Google" not in got["credit"], "no satellite credit without a satellite footprint"
footprint(-100, 0)
footprint(900, 0)
got = frame.cut(cur, fr, "buildings")
assert len(got["polygons"]) == 2 and all_inside(fr, got)
assert got["credit"] == "© OpenStreetMap contributors (ODbL) · Google Open Buildings (CC BY 4.0)"
clear()
got = frame.cut(cur, fr, "buildings")
assert len(got["polygons"]) == 2 and got["credit"] == "Google Open Buildings (CC BY 4.0)", "the satellite alone"

# ---------------------------------------------------------------- two cells, one road; a ring; nineteen cells
beside = sorted(set(h3.grid_disk(HOME, 1)) - {HOME})[0]
two = frame.frame((LAT, LON), [HOME, beside])
nx, ny = xy(*h3.cell_to_latlng(beside))
add("road", line((0, 0), (nx, ny)))
got = frame.cut(cur, two, "roads")
assert len(got["lines"]) == 1 and len(got["outline"]) == 2 and got["cells"] == 2, "not broken where the cells meet"
assert all_inside(two, got)

six = frame.frame((LAT, LON), sorted(set(h3.grid_disk(HOME, 1)) - {HOME}))
clear()
add("building", poly(box(0, 0, 10)))
add("green", poly(box(0, 0, 3000)))
got = frame.cut(cur, six, "green")
assert not holds(got, 0, 0) and not holds(got, 150, 100) and holds(got, round(nx), round(ny))
assert all_inside(six, got) and len(got["outline"]) == 6
cur.execute("DELETE FROM place_buildings_sat")
assert frame.cut(cur, six, "buildings")["polygons"] == [], "the cell not held is left empty"

nineteen = frame.frame((LAT, LON), sorted(h3.grid_disk(HOME, 2)))
clear()
zigzag = [(x, 0.6 if i % 2 else 0.0) for i, x in enumerate(range(-200, 201, 10))]
add("road", line(*zigzag))
add("road", line((-9000, 30), (9000, 30)))
house = sorted(frame.cut(cur, fr, "roads")["lines"], key=len)
many = sorted(frame.cut(cur, nineteen, "roads")["lines"], key=len)
assert len(house[-1]) == len(zigzag), "a house's shapes are not thinned"
assert [len(p) for p in many] == [2, 2], "a community's are, to 2 m, before the cut"
width = max(math.hypot(x, y) for ring in nineteen.outline for x, y in ring)
assert len(nineteen.outline) == 19 and all(abs(n) <= width + 1 for n in numbers(json.dumps(many))), "the group's width"
assert max(abs(p[0]) for line_ in many for p in line_) > 1500
assert all(frame.inside(nineteen, x, y) for p in many for x, y in p)

# ---------------------------------------------------------------- water and the drawn lines
out = Path(os.environ["PACK_OUT"])
assert frame.cut(cur, fr, "water") is None and frame.cut(cur, fr, "contours") is None


def feature(*pts):
    return {"type": "Feature", "properties": {"name": "home", "dis_av_cms": 3}, "geometry": line(*pts)}


(out / "hydro" / "test-node").mkdir(parents=True)
RIVERS = {"lat": LAT, "lon": LON, "radius_km": 25, "attribution": "made-up rivers",
          "rivers": {"type": "FeatureCollection", "features": [feature((-2000, -20), (2000, -20)),
                                                              feature((0, 0)), feature((3000, 0), (4000, 0))]}}
(out / "hydro" / "test-node" / "hydro.json").write_text(json.dumps(RIVERS))
got = frame.cut(cur, fr, "water")
assert len(got["lines"]) == 1 and all_inside(fr, got) and got["credit"] == "made-up rivers"
assert "home" not in json.dumps(got)
far = h3.cell_to_latlng(sorted(set(h3.grid_disk(HOME, 3)) - set(h3.grid_disk(HOME, 2)))[0])
(out / "hydro" / "test-node" / "hydro.json").write_text(json.dumps({**RIVERS, "lat": far[0], "lon": far[1]}))
assert frame.cut(cur, fr, "water") is None, "rivers fetched round another cell are not this one's"

terrain = out / "terrain" / "test-node"
terrain.mkdir(parents=True)
(terrain / "terrain.json").write_text(json.dumps({"lat": LAT, "lon": LON, "radius_m": 5000, "computed_at": "then",
                                                  "publish": True, "dem": {"kind": "glo30"},
                                                  "attribution": "made-up heights"}))
(terrain / "drawing.json").write_text(json.dumps({
    "computed_at": "then", "cells": [HOME],
    "contours": {"type": "FeatureCollection", "features": [feature((-2000, 40), (2000, 40))]},
    "streams": {"type": "FeatureCollection", "features": [feature((60, -2000), (60, 2000))]}}))
for shape in ("contours", "streams"):
    got = frame.cut(cur, fr, shape)
    assert got["shape"] == shape and len(got["lines"]) == 1 and all_inside(fr, got)
    assert got["credit"] == "made-up heights" and got["polygons"] == []
    assert all(abs(n) < 700 for n in numbers(json.dumps(got["lines"])))

con.rollback()
con.close()
print("  ✓ frame on PostGIS: cut to the cells held, holes and a ring left empty, repaired shapes, satellite, water, contours")
