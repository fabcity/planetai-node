"""app/frame.py's cut in PostGIS: nothing outside the cells held is in the answer, and no name, tag or place.

The place is made up, in the open sea, and every shape is laid out in metres from the middle of its cell. No assert
prints a coordinate or a cell id. Needs a Postgres with init.sql applied, at RHO_PG_URL; without it the suite skips.
One transaction, rolled back: nothing stays.
Run: RHO_PG_URL=postgresql://planetai:x@127.0.0.1:5432/planetai PYTHONPATH=app PACKS_DIR=packs python3 tests/test_frame_pg.py
"""
import contextlib
import io
import json
import math
import os
import runpy
import sys
import tempfile
import time
import types
import xml.etree.ElementTree as ET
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
import ground                          # noqa: E402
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
cur.execute("DROP TABLE IF EXISTS place_features, place_buildings_sat, place_runs, place_cell_features, place_cell_buildings_sat")     # in this transaction only
fr = frame.frame((LAT, LON), [HOME])

# ---------------------------------------------------------------- no table, then an empty one
for shape in ("buildings", "green", "roads"):
    assert frame.cut(cur, fr, shape) is None, "no table is no data, and nothing raises"
cur.execute("SELECT 1 AS ok")
assert cur.fetchone()["ok"] == 1, "the transaction is still usable"
cur.execute(packs.module("place", on_only=False).DDL)


def fetched(radius, at=(LAT, LON), later=False):
    """What the place pack leaves of a fetch: how far it reached and from where."""
    cur.execute("INSERT INTO place_runs (run_at, radius_m, n_features, source, lat, lon) VALUES "
                "(now() + %s * interval '1 hour', %s, 0, 'overpass', %s, %s)", (int(later), radius, *at))


def refetched(radius, at=(LAT, LON)):
    cur.execute("DELETE FROM place_runs")
    fetched(radius, at)


fetched(10000)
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


# ------------- six buildings: inside, across the edge, outside, crossing itself, touching a corner, of no shape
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
two = two_ = frame.frame((LAT, LON), [HOME, beside])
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
HALF = 600                                  # of the square only the node's own page reads: its side is twice this
TERRAIN, DRAWING = (json.loads((terrain / name).read_text()) for name in ("terrain.json", "drawing.json"))
for shape in ("contours", "streams"):
    got = frame.cut(cur, fr, shape)
    assert got["shape"] == shape and len(got["lines"]) == 1 and all_inside(fr, got)
    assert got["credit"] == "made-up heights" and got["polygons"] == []
    assert all(abs(n) < 700 for n in numbers(json.dumps(got["lines"])))

# ---------------------------------------------------------------- the same cell, two houses in it, one answer
def sat_row(ring, confidence=0.9):
    cur.execute("INSERT INTO place_buildings_sat (source, confidence, area_m2, geom) VALUES "
                "('open_buildings_v3', %s, 0, ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326))",
                (confidence, json.dumps(poly([ll(*p) for p in ring]))))


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]


def pieces(box_, at, gap=0.0):
    """A footprint as the place pack stores it: cut along the parallel and the meridian through `at`."""
    x0, y0, x1, y1 = box_
    xs, ys = [x0, *([at[0]] if x0 < at[0] < x1 else []), x1], [y0, *([at[1]] if y0 < at[1] < y1 else []), y1]
    return [rect(a + (gap / 2 if i else 0), c + (gap / 2 if j else 0), b - (gap / 2 if i + 2 < len(xs) else 0),
                 d - (gap / 2 if j + 2 < len(ys) else 0))
            for i, (a, b) in enumerate(zip(xs, xs[1:])) for j, (c, d) in enumerate(zip(ys, ys[1:]))]


def wipe():
    cur.execute("DELETE FROM place_features")
    cur.execute("DELETE FROM place_buildings_sat")


class Grid:
    def __init__(self, res, west, north):
        self.a, self.e, self.west, self.north = res, -res, west, north

    def __mul__(self, at):
        return self.west + at[0] * self.a, self.north - at[1] * self.a

    def __invert__(self):
        class Back:
            def __mul__(_, xy_):
                return (xy_[0] - self.west) / self.a, (self.north - xy_[1]) / self.a
        return Back()


def merge(dss, bounds, nodata):
    """A stand-in for rasterio.merge: the grid is laid on the bounds asked for, each height comes from the place."""
    import numpy as np
    w, s_, e, n = bounds
    res = 1 / 3600
    lons = w + (np.arange(round((e - w) / res)) + 0.5) * res
    lats = n - (np.arange(round((n - s_) / res)) + 0.5) * res
    x, y = np.meshgrid((lons - MID[1]) * KX, (lats - MID[0]) * KY)
    z = 300.0 + 0.04 * np.abs(x - 40) - 0.02 * y + 6.0 * np.sin(x / 170.0) * np.sin(y / 230.0)
    return z[None], Grid(res, w, n)


fake = types.ModuleType("rasterio")
fake.open = lambda path: types.SimpleNamespace(crs=types.SimpleNamespace(is_geographic=True), nodata=None,
                                               close=lambda: None)
for name, attrs in (("merge", {"merge": merge}), ("warp", {"transform": lambda a, b_, x, y: (x, y),
                                                          "transform_bounds": lambda a, b_, *bounds: bounds})):
    sub_ = types.ModuleType(f"rasterio.{name}")
    sub_.__dict__.update(attrs)
    setattr(fake, name, sub_)
    sys.modules[f"rasterio.{name}"] = sub_
sys.modules["rasterio"] = fake
sys.path.insert(0, "packs/terrain")
import adapter as T                    # noqa: E402

TILES = {"kind": "glo30", "tiles": [T.tile_name(*MID, 10)], "missing": [], "why": "public 30 m tile"}
T.require, T.node_cells, T.coverage = (lambda *m: None), (lambda: {HOME}), (lambda: TILES)


def everything(at, held=(HOME,)):
    """Every shape as a node in a house `at` (metres from the middle) holds and cuts it, for the cells `held`."""
    T.node_cells = lambda: set(held)
    lat, lon = ll(*at)[::-1]
    os.environ.update(NODE_LAT=str(lat), NODE_LON=str(lon))
    wipe()
    refetched(5000, (lat, lon))
    add("building", poly(box(0, -100, 12)))
    add("green", poly(box(-60, 120, 90), box(-60, 120, 30)[::-1]))
    add("road", line((-900, 10), (900, 40)))
    for building in ((130, 60, 170, 100), (-215, -135, -185, -105), (200, -200, 220, -180)):
        for ring in pieces(building, at):
            sat_row(ring)
    (out / "hydro" / "test-node" / "hydro.json").write_text(json.dumps({**RIVERS, "lat": lat, "lon": lon}))
    with contextlib.redirect_stdout(io.StringIO()):
        runpy.run_path("packs/terrain/fetch.py")
    mine, sheet = frame.frame((lat, lon), list(held)), frame.frame((lat, lon), list(held), HALF)
    lines = ("buildings", "green", "roads", "water", "contours", "streams")
    return ({shape: frame.cut(cur, mine, shape) for shape in lines}
            | {f"{shape}, the square": frame.cut(cur, sheet, shape) for shape in lines})


one, two = everything((150, 80)), everything((-200, -120))
for shape in one:
    assert one[shape]["polygons"] + one[shape]["lines"], f"{shape}: something to compare"
    assert one[shape] == two[shape], f"{shape}: the answer depends on where in the cell the house is"
community = sorted(h3.grid_disk(HOME, 2))
one, two = everything((150, 80), community), everything((-200, -120), community)
for shape in one:
    assert one[shape]["polygons"] + one[shape]["lines"], f"{shape}: something to compare"
    assert "square" in shape or one[shape]["cells"] == 19, f"{shape}: nineteen to compare"
    assert one[shape] == two[shape], f"{shape}: a community's answer depends on where in the home cell the house is"

# two houses of one cell, one beside a made-up river and one far from it: the rivers are the cell's, not the house's
beside_it, far_off = (-200, -20), (250, 100)
(out / "hydro" / "test-node" / "hydro.json").write_text(json.dumps(
    {**RIVERS, "lat": ll(*beside_it)[1], "lon": ll(*beside_it)[0]}))
rivers = []
for at in (beside_it, far_off):
    lat, lon = ll(*at)[::-1]
    os.environ.update(NODE_LAT=str(lat), NODE_LON=str(lon))
    assert h3.latlng_to_cell(lat, lon, 8) == HOME
    rivers.append(frame.cut(cur, frame.frame((lat, lon), [HOME]), "water"))
assert rivers[0] and rivers[0]["lines"] and rivers[0] == rivers[1], "one answer for both houses"
os.environ.update(NODE_LAT=str(LAT), NODE_LON=str(LON))
refetched(10000)

# ---------------------------------------------------------------- footprints stored in pieces come out whole
CORNERS = sorted([[-10, -10], [10, -10], [10, 10], [-10, 10]])


def footprints(*rings):
    wipe()
    for ring in rings:
        sat_row(ring)
    return frame.cut(cur, fr, "buildings")["polygons"]


def corners(ring):
    return sorted(ring[:-1])


for gap in (0.0, 0.8):
    for at, n in (((3, -4), 4), ((3, 40), 2), ((40, -4), 2)):
        cut_up = pieces((-10, -10, 10, 10), at, gap)
        assert len(cut_up) == n
        got = footprints(*cut_up)
        assert len(got) == 1 and corners(got[0]) == CORNERS, f"{n} pieces, {gap} m apart: one ring, no point on a cut"
got = footprints([(3, -10), (10, -10), (10, 10), (-10, 10), (-10, -10), (3, -10)])
assert corners(got[0]) == CORNERS, "nor when the leftover point is where the ring starts"
got = footprints(rect(-10, -10, 10, 10), rect(14, -10, 34, 10))
assert len(got) == 2, "two buildings a few metres apart stay two"
wipe()
sat_row(rect(-10, -10, 10, 10), 0.7)
sat_row(rect(10, -10, 30, 10), 0.8)
assert len(frame.cut(cur, fr, "buildings")["polygons"]) == 2, "and two confidences are two buildings"
wipe()
for ring in pieces((-10, -10, 30, 10), (10, 40)):
    sat_row(ring)
add("building", poly(box(-4, 0, 5)))                                                     # mapped on the west half
got = frame.cut(cur, fr, "buildings")
assert len(got["polygons"]) == 1 and "Google" not in got["credit"], "a mapped building on one half removes the whole"

# ---------------------------------------------------------------- only cells the fetch reached
wipe()
far = max(h3.great_circle_distance((LAT, LON), v, unit="m") for v in h3.cell_to_boundary(HOME))
add("building", poly(box(0, 0, 10)))
add("green", poly(box(0, 0, 3000)))
add("road", line((0, 0), (nx, ny)))
sat_row(rect(30, 30, 40, 40))
whole = {shape: frame.cut(cur, fr, shape) for shape in ("buildings", "green", "roads")}
def limit(metres_):
    """The smallest fetch radius that reaches `metres_`: what is fetched ends a little short of what was asked."""
    return int(metres_ / 0.98)


# the longest way across a cell, over cells on every part of the globe
longest = max(h3.great_circle_distance(a, b, unit="m") for top in h3.get_res0_cells()
              for c in h3.cell_to_children(top, 2) for ring in [h3.cell_to_boundary(h3.cell_to_center_child(c, 8))]
              for a in ring for b in ring)
assert longest <= packs.module("place", on_only=False).shapes_radius(0) * frame.FETCH_REACH, \
    "what the place pack fetches reaches the whole of the home cell"
refetched(limit(far) - 4)
for shape in whole:
    assert frame.cut(cur, fr, shape) is None and frame.cut(cur, two_, shape) is None, "the home cell is not covered"
    said = frame.missing(shape)
    assert "for the whole of this node's cell" in said and "planetai run place refresh" in said, said
    assert "PLACE_RADIUS_M" not in said, "a fetch reaches the whole of the node's own cell whatever that is set to"
refetched(limit(far) + 4)
MORE = {"en": "There are shapes for 1 of the 2 cells.", "id": "Bentuk hanya tersedia untuk 1 dari 2 sel.",
        "es": "Hay formas para 1 de las 2 celdas."}
for shape in whole:
    got = frame.cut(cur, two_, shape)
    for key in ("polygons", "lines"):
        assert got[key] == whole[shape][key], f"{shape}: the home cell complete and nothing of the other"
    assert got["note"] == {k: f"{frame.NOTE[k]} {v}" for k, v in MORE.items()}, "and the note says for how many"
    assert got["partly"] == MORE and "partly" not in whole[shape], "and by itself, where some cells have none"
    assert got["cells"] == 2 and len(got["outline"]) == 2
    assert got.held_at == [two_.cells.index(HOME)] and "held_at" not in got, "which cell is held, beside the answer"
refetched(limit(max(h3.great_circle_distance((LAT, LON), v, unit="m") for v in h3.cell_to_boundary(beside))) + 4)
got = frame.cut(cur, two_, "roads")
assert got["lines"] == whole["roads"]["lines"], "a neighbour in reach of this house but not of every house: left out"
assert got["note"]["en"].endswith(MORE["en"])
refetched(limit(far) + 4)
got = frame.cut(cur, six, "roads")
assert got["lines"] == [] and got["note"]["en"].endswith("for 0 of the 6 cells."), "none of those held is covered"
refetched(10000)
got = frame.cut(cur, two_, "roads")
assert got["note"] == frame.NOTE and max(abs(v_) for v_ in numbers(json.dumps(got["lines"]))) > 700
cur.execute("DELETE FROM place_runs")
assert frame.cut(cur, fr, "roads") is None, "no record of the fetch: not covered"
cur.execute("INSERT INTO place_runs (run_at, radius_m, n_features, source) VALUES (now(), 10000, 0, 'overpass')")
assert frame.cut(cur, fr, "roads") is None, "nor a record with no point"
refetched(int(far) - 5)
fetched(10000, later=True)
assert frame.cut(cur, fr, "roads") is None, "a fetch after the rows were written is not theirs"
cur.execute("DROP TABLE place_runs")
assert frame.cut(cur, fr, "roads") is None
cur.execute(packs.module("place", on_only=False).DDL)
fetched(10000)

# ---------------------------------------------------------------- the order the rows are in says nothing
FILL = [("building", poly(box(x, 0, 8))) for x in (-90, 0, 90)] + [("road", line((-90, y), (90, y))) for y in (50, -50)]
SATS = [ring for at in ((0, 100), (90, 100)) for ring in pieces((at[0] - 9, 91, at[0] + 9, 109), at)]


def in_order(step):
    wipe()
    for kind, geom in FILL[::step]:
        add(kind, geom)
    for ring in SATS[::step]:
        sat_row(ring)
    return [frame.cut(cur, fr, shape) for shape in ("buildings", "roads")]


def one_way(ring):
    wipe()
    add("building", poly([ll(*p) for p in ring]))
    return frame.cut(cur, fr, "buildings")["polygons"]


SQUARE = rect(-10, -10, 10, 10)
assert one_way(SQUARE) == one_way(SQUARE[2:] + SQUARE[1:3]) == one_way(SQUARE[::-1]), \
    "nor where a ring was stored from, or which way round"

forward, backward = in_order(1), in_order(-1)
assert len(forward[0]["polygons"]) == 5 and len(forward[1]["lines"]) == 2
assert forward == backward, "rows in another order, the same answer"

# ---------------------------------------------------------------- the square, which only the node's own page reads
wide = frame.frame((LAT, LON), [HOME], HALF)
assert frame.SHEET_M == HALF and wide.half == HALF and wide.outline == fr.outline, "the outline is still the cell"
PLAIN = set(frame.cut(cur, fr, "roads"))


def to_the_edge(got, tol=1.0):
    """Every point of the answer is in the square, and the answer reaches all four of its sides."""
    pts = [p for part in got["polygons"] + got["lines"] for p in part]
    assert all(max(abs(x), abs(y)) <= HALF + tol for x, y in pts), "nothing past the square"
    return {side for side, hit in (("w", min(x for x, _ in pts) < tol - HALF), ("e", max(x for x, _ in pts) > HALF - tol),
                                   ("s", min(y for _, y in pts) < tol - HALF), ("n", max(y for _, y in pts) > HALF - tol))
            if hit}


wipe()
refetched(10000)
for x, y in ((560, 560), (600, 0), (700, 0), (0, 0)):
    add("building", poly(box(x, y, 10)))
sat_row(rect(-570, -570, -560, -560))
add("green", poly(box(0, 0, 3000)))
add("road", line((-3000, 100), (3000, 100)))
got = frame.cut(cur, wide, "buildings")
assert holds(got, 560, 560) and not holds(frame.cut(cur, fr, "buildings"), 560, 560), "a building outside the cell"
assert holds(got, -565, -565), "and one the satellite saw there"
assert holds(got, 595, 0) and not holds(got, 605, 0) and not holds(got, 700, 0), "cut at the edge of the square"
to_the_edge(got)
got = frame.cut(cur, wide, "green")
assert abs(sum(area(r + r[:1]) for r in got["polygons"]) - (2 * HALF) ** 2) < 3000, "the whole square is filled"
assert to_the_edge(got) == set("wesn")
got = frame.cut(cur, wide, "roads")
assert to_the_edge(got) == {"w", "e"}, "a road runs to both sides"
assert set(got) == PLAIN | {"half"} and got["half"] == HALF and got["cells"] == 1 and got["note"] == frame.NOTE
assert got["outline"] == frame.cut(cur, fr, "roads")["outline"] and set(frame.cut(cur, fr, "roads")) == PLAIN, \
    "the cut to the cells says nothing of a square"
several = frame.frame((LAT, LON), [HOME, beside], HALF)
for shape in ("buildings", "green", "roads"):
    one_, more = frame.cut(cur, wide, shape), frame.cut(cur, several, shape)
    assert all(one_[k] == more[k] for k in ("polygons", "lines", "half")), "the square is round the home cell alone"
    assert more["cells"] == 2 and len(more["outline"]) == 2 and more["note"] == frame.NOTE

# how far a fetch has to reach is worked out from the cell, never from the house in it
corner_ = h3.cell_to_boundary(HOME)[0]
in_a_corner = tuple(m + 0.95 * (c - m) for m, c in zip(MID, corner_))
assert h3.latlng_to_cell(*in_a_corner, 8) == HOME
need = math.hypot(HALF, HALF) + ground.centre(*MID)[2]
for at in (MID, (LAT, LON), in_a_corner):
    for radius, reached in ((limit(need) + 4, True), (limit(need) - 4, False)):
        refetched(radius, at)
        for shape in ("buildings", "green", "roads"):
            got = frame.cut(cur, wide, shape)
            assert (got is not None) == reached, f"{shape}: the same answer wherever in the cell the fetch began"
            assert frame.cut(cur, fr, shape) is not None, "and the cell itself is covered either way"
away = h3.cell_to_latlng(sorted(set(h3.grid_disk(HOME, 3)) - set(h3.grid_disk(HOME, 2)))[0])
refetched(limit(need) + 4, away)
assert frame.cut(cur, wide, "roads") is None, "a fetch begun three cells away has to reach the square itself"
refetched(10000, away)
assert frame.cut(cur, wide, "roads") is not None
cur.execute("DELETE FROM place_runs")
assert frame.cut(cur, wide, "roads") is None, "never fetched, no square"
# the home cell's own map, kept from when the node held more, ends at its outline: no square from it
cur.execute("INSERT INTO node_cells (cell, claimed_by, fetched_at) VALUES (%s, 'home', now()) "
            "ON CONFLICT (cell) DO UPDATE SET fetched_at = now()", (HOME,))
assert frame.cut(cur, wide, "roads") is None, "a cell's own fetch fills no square"
assert frame.cut(cur, fr, "roads") is not None, "and it still draws the cell"
refetched(10000)
cur.execute("INSERT INTO place_cell_features (cell, osm_id, osm_type, kind, tags, geom) VALUES "
            "(%s, 999999, 'way', 'road', '{}', ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326))",
            (HOME, json.dumps(line((-3000, -300), (3000, -300)))))
assert len(frame.cut(cur, wide, "roads")["lines"]) == 1, "the square is the circle's fetch alone"
cur.execute("DELETE FROM place_cell_features")

# one thing on the map is a type and an id: its newest fetch says what it is now, whichever table holds it
PUT = ("INSERT INTO {} (osm_id, osm_type, kind, tags, geom, fetched_at{}) VALUES (7, %s, %s, '{{}}', "
       "ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326), now() - make_interval(days => %s){})")
street, lawn = line((-100, 10), (100, 10)), poly([ll(*p) for p in ((-40, -40), (40, -40), (40, 40), (-40, 40), (-40, -40))])


def held(of_circle, of_cell):
    """What `fr` draws when the circle's table holds one row and the cell's the other: (roads, green areas)."""
    clear()
    cur.execute("DELETE FROM place_cell_features")
    cur.execute(PUT.format("place_features", "", ""), (*of_circle[:2], json.dumps(of_circle[2]), 40))
    cur.execute(PUT.format("place_cell_features", ", cell", ", %s"), (*of_cell[:2], json.dumps(of_cell[2]), 0, HOME))
    return len(frame.cut(cur, fr, "roads")["lines"]), len(frame.cut(cur, fr, "green")["polygons"])


assert held(("way", "road", street), ("way", "green", lawn)) == (0, 1), "a road mapped as a lawn since is a lawn"
assert held(("way", "road", street), ("relation", "road", line((-100, -10), (100, -10))))[0] == 2, \
    "a way and a relation with one number are two things"
moved = line((-100, 5000), (100, 5000))
assert held(("way", "road", street), ("way", "road", moved)) == (0, 0), "a road moved out of the drawing since is gone"
built = poly([ll(*p) for p in ((20, 20), (40, 20), (40, 40), (20, 40), (20, 20))])
held(("way", "building", built), ("way", "green", lawn))
sat_row(rect(20, 20, 40, 40))
assert holds(frame.cut(cur, fr, "buildings"), 30, 30), "a footprint is not hidden by a building the map has since dropped"
cur.execute("DELETE FROM place_buildings_sat")
clear()
cur.execute("DELETE FROM place_cell_features")
cur.execute("DELETE FROM node_cells")
refetched(10000)

hydro = out / "hydro" / "test-node" / "hydro.json"
hydro.write_text(json.dumps(RIVERS))
assert to_the_edge(frame.cut(cur, wide, "water")) == {"w", "e"} and frame.cut(cur, wide, "water")["half"] == HALF
assert 1 < (HALF * math.sqrt(2) + ground.centre(*MID)[2]) / 1000 < 2, "what reaches the corners from anywhere in the cell"
for km, reached in ((1, False), (2, True)):
    os.environ["HYDRO_RADIUS_KM"] = str(km)
    hydro.write_text(json.dumps({**RIVERS, "radius_km": km}))
    assert (frame.cut(cur, wide, "water") is not None) == reached, "the rivers were read as far as the square's corners"
    assert frame.cut(cur, fr, "water") is not None
del os.environ["HYDRO_RADIUS_KM"]
hydro.write_text(json.dumps(RIVERS))

(terrain / "terrain.json").write_text(json.dumps(TERRAIN))
for half, cells_, reached in ((HALF, [HOME], True), (HALF + 100, [HOME], True), (HALF - 1, [HOME], False),
                              (None, [HOME], False), (str(HALF), [HOME], False), (True, [HOME], False),
                              (HALF, [beside], False)):
    (terrain / "drawing.json").write_text(json.dumps({**DRAWING, "cells": cells_, "half_m": half}))
    for shape, sides in (("contours", {"w", "e"}), ("streams", {"s", "n"})):
        got = frame.cut(cur, wide, shape)
        assert (got is not None) == reached, f"{shape}: only a drawing that says it holds the square"
        assert not reached or (to_the_edge(got) == sides and got["half"] == HALF)
        assert (frame.cut(cur, fr, shape) is not None) == (cells_ == [HOME]), "the cut to the cell asks for less"
(terrain / "drawing.json").write_text(json.dumps({**DRAWING, "half_m": HALF}))
assert frame.cut(cur, several, "contours")["half"] == HALF, "one claimed cell out of the window does not stop the square"
(terrain / "terrain.json").write_text(json.dumps({**TERRAIN, "lat": away[0], "lon": away[1]}))
assert frame.cut(cur, wide, "contours") is None, "heights drawn round another home do not hold this square"
(terrain / "terrain.json").write_text(json.dumps(TERRAIN))
(terrain / "drawing.json").write_text(json.dumps(DRAWING))
assert frame.cut(cur, wide, "contours") is None and frame.cut(cur, fr, "contours") is not None, \
    "a drawing made before the square was read still draws the cell"

# ---------------------------------------------------------------- a cell across the 180th meridian
at = (-35.1234, 179.9999)                                                     # made up, open sea
cell = h3.latlng_to_cell(*at, 8)
lat, lon = h3.cell_to_latlng(cell)
assert max(v[1] for v in h3.cell_to_boundary(cell)) - min(v[1] for v in h3.cell_to_boundary(cell)) > 180
os.environ.update(NODE_LAT=str(lat), NODE_LON=str(lon))
wipe()
refetched(5000, (lat, lon))
for lng in (lon, 50.0):                         # one in the cell, one far round the world on the same parallel
    add("building", poly([[lng, lat], [lng + 0.0002, lat], [lng + 0.0002, lat + 0.0002], [lng, lat]]))
round_the_world = frame.frame((lat, lon), [cell])
try:
    for shape in frame.SHAPES:
        assert frame.cut(cur, round_the_world, shape) is None, f"{shape}: nothing is cut there"
except ValueError:
    raise AssertionError("the cut was made and only the last guard stopped it") from None

# ---------------------------------------------------------------- the routes, from the rows to the file
os.environ.update(NODE_LAT=str(LAT), NODE_LON=str(LON), ADMIN_TOKEN="test-admin", SHARE_LEVEL="off")
import logging                         # noqa: E402
import re                              # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
import cells                           # noqa: E402
import main                            # noqa: E402
logging.getLogger().handlers = []      # the app's own lines are not this suite's
cells._db = lambda: contextlib.nullcontext(con)     # this transaction, so nothing stays
beside = sorted(set(h3.grid_disk(HOME, 1)) - {HOME})[0]
wipe()
refetched(10000)
add("building", poly(box(0, 0, 10)))
add("building", on_edge(5, 25))
add("road", line((-3000, 0), (3000, 0)))
cur.execute("DELETE FROM node_cells")
cur.execute("DELETE FROM sensors WHERE local")
web, key = TestClient(main.app), {"Authorization": "Bearer test-admin"}


def read(path):
    r = web.get(path, headers=key)
    assert r.status_code == 200, f"{path} answered {r.status_code}"
    return r


alone = read("/frame/roads").json()
assert alone == frame.cut(cur, fr, "roads") and alone["cells"] == 1, "a node that never claimed a cell has its own"

# Postgres compiles a query it guesses is dear, which takes longer here than running it
cut, jit = frame.cut, []


def watched(c, *a):
    c.execute("SHOW jit")
    jit.append(c.fetchone()["jit"])
    return cut(c, *a)


cur.execute("SET LOCAL jit = on")
frame.cut = watched
read("/frame/roads")
frame.cut = cut
assert jit == ["off"], "a drawing's queries run as they are, without being compiled first"
# the page asks for the square and falls back, shape by shape
assert read("/frame/roads?sheet=1").json() == frame.cut(cur, wide, "roads")
assert read("/frame/roads?sheet=1").json()["half"] == HALF and "half" not in alone
refetched(limit(need) - 4)
assert read("/frame/roads?sheet=1").json() == {**alone, "half": None}, "a fetch that ends short of it: the cut to the cell"
assert read("/frame/water?sheet=1").json()["half"] == HALF, "each shape falls back by itself"
refetched(10000)
cur.execute("INSERT INTO node_cells (cell, claimed_by) VALUES (%s, 'keeper') ON CONFLICT (cell) DO NOTHING", (beside,))
pair = frame.frame((LAT, LON), [HOME, beside])
roads = read("/frame/roads").json()
assert roads == frame.cut(cur, pair, "roads") and roads["cells"] == 2, "a claimed cell is drawn too"
assert len(roads["outline"]) == 2 and all_inside(pair, roads)
drawn, page = read("/frame/cell.svg").text, read("/frame/cell.png").content
assert drawn == frame.svg([c for c in (frame.cut(cur, pair, s_) for s_ in frame.SHAPES[:-1]) if c], pair)
assert page[:8] == b"\x89PNG\r\n\x1a\n"
for said in (json.dumps(roads), drawn):
    assert HOME not in said and beside not in said and "home" not in said, "no cell id and no name"
    assert not any(near(float(n), here) for n in re.findall(r"-?\d+\.\d+", said) for here in (LAT, LON, *MID))
# with a claimed cell the page gets all the cells whatever it asks, and the two files never hold the square
for shape in ("roads", "water"):
    assert read(f"/frame/{shape}?sheet=1").json() == {**read(f"/frame/{shape}").json(), "half": None}, shape
for path in ("/frame/cell.svg", "/frame/cell.png"):
    assert read(path + "?sheet=1").content == read(path).content, f"{path} is cut to the cells whatever is asked"
refetched(limit(far) - 4)
said = " ".join("".join(t.itertext()) for t in ET.fromstring(read("/frame/cell.svg").text) if t.tag.endswith("text"))
assert re.search("Not in this drawing: buildings, green areas(,| and) roads", said), \
    "a fetch that ends short of the cell: the file says what it leaves out"
wipe()
missing = web.get("/frame/roads", headers=key)
assert missing.status_code == 404 and missing.json() == {"detail": frame.missing("roads", pair)}

con.rollback()
con.close()
print("  ✓ frame on PostGIS: cut to the cells held, holes and a ring left empty, repaired shapes, satellite, water, contours, "
      "one answer wherever the house is, the square the page reads, the routes")
