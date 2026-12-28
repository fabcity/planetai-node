"""GET /place/kilometre: what each small cell of the node's kilometre holds, and the drawing of one cell to take.

The place is made up, in the open sea, and every shape is laid out in metres from the middle of its cell. No assert
prints a coordinate or a cell id. Needs a Postgres with init.sql applied, at RHO_PG_URL; without it the suite skips.
One transaction, rolled back: nothing stays.
Run: RHO_PG_URL=postgresql://planetai:x@127.0.0.1:5432/planetai PYTHONPATH=app PACKS_DIR=packs python3 tests/test_kilometre_pg.py
"""
import contextlib
import io
import json
import logging
import math
import os
import re
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

url = os.getenv("RHO_PG_URL")
if not url:
    print("  - the kilometre's cells skipped (set RHO_PG_URL to a Postgres with init.sql applied)")
    sys.exit(0)
LAT, LON = -34.21137, -23.77713
os.environ.update(NODE_LAT=str(LAT), NODE_LON=str(LON), NODE_NAME="test-node", PACK_OUT=tempfile.mkdtemp(),
                  PACKS_DIR="packs", ADMIN_TOKEN="test-admin", SHARE_LEVEL="off")
os.environ.pop("PLACE_RADIUS_M", None)
os.environ.setdefault("DATABASE_URL", url)
sys.path.insert(0, "app")
import h3                              # noqa: E402
import psycopg                         # noqa: E402
from psycopg.rows import dict_row      # noqa: E402
import settings                        # noqa: E402
settings._cache = {"at": time.time() + 1e9, "rows": {}}
import cells                           # noqa: E402
import ground                          # noqa: E402
import kilometre                       # noqa: E402
import main                            # noqa: E402
import packs                           # noqa: E402
from fastapi import FastAPI            # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

logging.getLogger().handlers = []
MID = ground.middle(LAT, LON)
KY = 6371007.2 * math.pi / 180
KX = KY * math.cos(math.radians(MID[0]))


def ll(x, y):
    """[lon, lat] of a point x metres east and y north of the cell's middle."""
    return [MID[1] + x / KX, MID[0] + y / KY]


def at(lat, lon):
    return (lon - MID[1]) * KX, (lat - MID[0]) * KY


def square(x, y, half):
    return {"type": "Polygon", "coordinates": [[ll(x - half, y - half), ll(x + half, y - half), ll(x + half, y + half),
                                                ll(x - half, y + half), ll(x - half, y - half)]]}


def line(*points):
    return {"type": "LineString", "coordinates": [ll(x, y) for x, y in points]}


con = psycopg.connect(url, row_factory=dict_row)
cur = con.cursor()
cur.execute("DROP TABLE IF EXISTS place_features, place_buildings_sat, place_runs, place_cell_features, place_cell_buildings_sat")     # in this transaction only
cur.execute("DELETE FROM node_cells")
cur.execute(packs.module("place", on_only=False).DDL)
cells._db = lambda: contextlib.nullcontext(con)
client = TestClient(main.app)
TOKEN = {"Authorization": "Bearer test-admin"}


def get(path="/place/kilometre", **params):
    return client.get(path, params=params, headers=TOKEN)


# ---------------------------------------------------------------- a node with no map
got = get()
assert got.status_code == 200, got.status_code
none = got.json()
assert none["map_at"] is None and none["list"] == [] and none["names"] == [] and none["empty"] == [] == none["kinds"]
assert none["whole"] == {"map": None, "satellite": None, "only_satellite": None, "road_m": None, "path_m": None,
                         "mapped_of_hundred": None}
# a stranger is refused by the share level; the backup token passes that and is refused by the router itself
assert client.get("/place/kilometre").status_code == 403, "nobody without a token"
os.environ["BACKUP_TOKEN"] = "test-backup"
settings._cache = {"at": time.time() + 1e9, "rows": {}}
r = client.get("/place/kilometre", headers={"Authorization": "Bearer test-backup"})
assert r.status_code == 401, f"the household's token is needed, not {r.status_code}"
bare = FastAPI()
bare.include_router(kilometre.router)
assert TestClient(bare).get("/place/kilometre").status_code == 401, "the router asks for the token by itself"

# ---------------------------------------------------------------- the whole plan, with no map
PLAN = "/place/kilometre/plan"
LISTS = ("buildings", "only_satellite", "roads", "paths", "green", "water", "streams", "places")
got = get(PLAN)
assert got.status_code == 200 and got.headers["cache-control"] == "no-store", got.status_code
flat = got.json()
assert list(flat) == ["as_of", "radius_m", "map_at", "satellite_at", "cell", *LISTS, "left_out"], list(flat)
assert flat["map_at"] is None and flat["only_satellite"] is None and flat["left_out"] == {}
assert all(flat[k] == [] for k in LISTS if k != "only_satellite")
assert flat["cell"]["edge_m"] > 400 and flat["cell"]["outline"][0] == flat["cell"]["outline"][-1]
assert client.get(PLAN).status_code == 403
assert TestClient(bare).get(PLAN).status_code == 401, "the plan asks for the token too"

# ---------------------------------------------------------------- twelve squares and three roads
SMALL = kilometre.touching(MID, 1000, 9)
CENTRE = [at(*h3.cell_to_latlng(c)) for c in SMALL]
N = [0]


def add(kind, geom, name=None, category=None, **tags):
    N[0] += 1
    cur.execute("INSERT INTO place_features (osm_id, osm_type, kind, category, name, tags, geom) VALUES "
                "(%s, 'way', %s, %s, %s, %s, ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326))",
                (N[0], kind, category, name, json.dumps(tags), json.dumps(geom)))


def fetched(radius):
    cur.execute("DELETE FROM place_runs")
    cur.execute("INSERT INTO place_runs (run_at, radius_m, n_features, source, lat, lon) VALUES "
                "(now(), %s, 0, 'overpass', %s, %s)", (radius, LAT, LON))


fetched(10000)
A, B, C, D, E = 0, 1, 2, 3, 4          # cells by their place in the numbering
# nine squares of 40 m: three in A, two in B and two in C set out alike, one in D, one in E
for i, dx, dy in ((A, -50, 0), (A, 0, 0), (A, 50, 0), (B, -40, 0), (B, 40, 0), (C, -40, 0), (C, 40, 0), (D, 0, 0),
                  (E, 0, 50)):
    add("building", square(CENTRE[i][0] + dx, CENTRE[i][1] + dy, 20), building="yes")
# and three larger: a school in D, a pond and a green in E
add("building", square(CENTRE[D][0] + 60, CENTRE[D][1], 30), name="school one", category="education", amenity="school")
add("other", square(CENTRE[E][0] - 50, CENTRE[E][1] - 30, 40), natural="water")
add("green", square(CENTRE[E][0] + 50, CENTRE[E][1] - 30, 40), leisure="park")
# three roads: 60 m inside A, a 50 m path inside B, and 600 m across the middle of the kilometre
add("road", line((CENTRE[A][0] - 30, CENTRE[A][1] + 40), (CENTRE[A][0] + 30, CENTRE[A][1] + 40)), highway="residential")
add("road", line((CENTRE[B][0] - 25, CENTRE[B][1] + 40), (CENTRE[B][0] + 25, CENTRE[B][1] + 40)), highway="footway")
add("road", line((-300, 420), (300, 420)), highway="primary")
add("poi", {"type": "Point", "coordinates": ll(*CENTRE[B])}, name="warung one", category="food", amenity="cafe")
add("poi", {"type": "Point", "coordinates": ll(*CENTRE[B])}, category="health", amenity="clinic")

kilometre.forget()
got = get()
assert got.status_code == 200 and got.headers["cache-control"] == "no-store"
body = got.json()
assert list(body) == ["as_of", "cells", "edge_m", "sides", "radius_m", "map_at", "satellite_at", "whole", "list", "names",
                      "empty", "kinds", "sorted"]
assert sum(k["n"] for k in body["kinds"]) == len(body["list"]) and all(k["n"] for k in body["kinds"])
assert {(k["key"], k["en"]) for k in body["kinds"]} == {(r["kind"]["key"], r["kind"]["en"]) for r in body["list"]}
assert body["cells"] == "small" and body["radius_m"] == 1000 and 150 < body["edge_m"] < 230 and body["map_at"]
rows = body["list"]
assert [r["n"] for r in rows] == list(range(1, len(SMALL) + 1))
assert list(rows[0]) == ["n", "kind", "inside", "outline", "map", "satellite", "only_satellite", "road_m", "path_m",
                         "names", "share", "less"], list(rows[0])
assert set(rows[0]["kind"]) == {"key", "en", "id", "es"}
assert body["sides"]["small"] == body["edge_m"] > body["sides"]["street"] > 0, body["sides"]
assert sum(k["n"] for k in body["kinds"]) == len(rows) and all(set(k) == {"key", "en", "id", "es", "n"} and k["n"] for k in body["kinds"])
for r in rows:
    for key, place in (r["less"] or {}).items():
        have = {"roof": r["share"]["roof"], "green": r["share"]["green"], "names": len(r["names"])}.get(key, r.get(key))
        assert body["sorted"][key][place] == have, (r["n"], key, place)
for r, c in zip(rows, SMALL):
    ring = [at(*p) for p in h3.cell_to_boundary(c)]
    assert r["outline"][0] == r["outline"][-1] and len(r["outline"]) == len(ring) + 1
    assert all(min(math.dist(p, q) for q in ring) <= 1 for p in r["outline"]), "metres from the middle of the home cell"
    assert r["satellite"] is None and r["only_satellite"] is None, "no satellite count is not none"
    assert sum(r["share"].values()) == 100 and all(isinstance(v, int) for v in r["share"].values())
    assert list(r["share"]) == ["roof", "green", "road", "water", "open"]
    assert 0 < r["inside"] <= 100
assert [r["map"] for r in rows[:5]] == [3, 2, 2, 2, 1] and sum(r["map"] for r in rows[5:]) == 0
assert body["whole"]["map"] == sum(r["map"] for r in rows) == 10
assert body["whole"]["satellite"] is None and body["satellite_at"] is None
assert body["whole"]["mapped_of_hundred"] is None, "no count, no share of it"
assert abs(body["whole"]["road_m"] - 660) <= 2, body["whole"]
assert abs(body["whole"]["path_m"] - 50) <= 1, body["whole"]
for key in ("road_m", "path_m"):
    assert abs(sum(r[key] for r in rows) - body["whole"][key]) <= 1
assert rows[A]["path_m"] == 0 and abs(rows[B]["path_m"] - 50) <= 1
assert rows[A]["road_m"] >= 59 and rows[C]["road_m"] >= 0

cell_m2 = h3.cell_area(SMALL[0], unit="m^2")
assert abs(rows[A]["share"]["roof"] - 100 * 4800 / cell_m2) <= 1
assert abs(rows[D]["share"]["roof"] - 100 * 5200 / h3.cell_area(SMALL[D], unit="m^2")) <= 1
assert abs(rows[E]["share"]["water"] - 100 * 6400 / h3.cell_area(SMALL[E], unit="m^2")) <= 1
assert abs(rows[E]["share"]["green"] - 100 * 6400 / h3.cell_area(SMALL[E], unit="m^2")) <= 1
assert abs(rows[A]["share"]["road"] - 100 * 360 / cell_m2) <= 1, rows[A]["share"]

# two cells that hold the same stand the same
assert (rows[B]["share"]["roof"], rows[B]["map"]) == (rows[C]["share"]["roof"], rows[C]["map"])
assert rows[B]["less"]["map"] == rows[C]["less"]["map"] and rows[B]["less"]["roof"] == rows[C]["less"]["roof"]
whole_in = [r for r in rows if r["inside"] >= 50]
assert rows[A]["less"]["map"] == len(whole_in) - 1
outside = [r for r in rows if r["inside"] < 50]
assert outside and all(r["less"] is None and r["kind"]["key"] == "outside" for r in outside)

# names, and the groups with nothing at all
assert rows[B]["names"] == [{"name": "warung one", "group": "eating"}]
assert rows[D]["names"] == [{"name": "school one", "group": "school"}]
assert [(g["group"], g["n"], g["places"]) for g in body["names"]] == [
    ("eating", 1, [{"name": "warung one", "cell": B + 1}]), ("school", 1, [{"name": "school one", "cell": D + 1}])]
assert set(body["names"][0]["word"]) == {"en", "id", "es"}
empty = {g["group"]: g["word"] for g in body["empty"]}
assert "health" not in empty, "a clinic with no name is still a clinic"
assert set(empty) == {"market", "shops", "worship", "services", "staying"} and empty["worship"]["es"]


# nothing in the answer says where
def nowhere(text):
    assert not re.search(r"\b8[0-9a-f]{14}\b", text), "an h3 id"
    assert not any(h3.latlng_to_cell(LAT, LON, r) in text for r in range(16)), "an h3 id"
    for number in re.findall(r"-?\d+\.\d+", text):
        assert not any(abs(abs(float(number)) - abs(v)) < 0.05 for v in (LAT, LON, *MID)), "a coordinate"


nowhere(got.text)

# ---------------------------------------------------------------- the plan: the same map, shape by shape
def points(shape):
    """Every [x, y] of a line or an area."""
    return [p for part in shape for p in points(part)] if isinstance(shape[0], list) else [shape]


def shapes_of(plan):
    return [p for k in LISTS[:-1] for p in points(plan[k] or [[0, 0]])] + [p["at"] for p in plan["places"]]


got = get(PLAN)
plan = got.json()
nowhere(got.text)
assert plan["map_at"] == body["map_at"] and plan["left_out"] == {} and plan["only_satellite"] is None
assert [len(plan[k]) for k in ("buildings", "roads", "paths", "green", "water", "streams")] == [10, 2, 1, 1, 1, 0]
assert all(isinstance(v, int) for p in shapes_of(plan) for v in p), "whole metres"
assert all(math.hypot(*p) <= 1001 for p in shapes_of(plan)), "nothing past the circle"
assert all(a[0] == ring[-1] for a, ring in [(ring[0:1], ring) for b in plan["buildings"] for ring in b])
corner = (CENTRE[D][0] + 60, CENTRE[D][1])
assert any(math.dist((sum(p[0] for p in b[0][:-1]) / (len(b[0]) - 1), sum(p[1] for p in b[0][:-1]) / (len(b[0]) - 1)),
                     corner) <= 2 for b in plan["buildings"]), "the school stands where it was put"
assert [(p["name"], p["group"]) for p in sorted(plan["places"], key=lambda p: p["name"])] == [
    ("school one", "school"), ("warung one", "eating")]
assert all(list(p) == ["name", "group", "at"] for p in plan["places"])
assert math.dist([p for p in plan["places"] if p["name"] == "warung one"][0]["at"], CENTRE[B]) <= 2
# a road that runs past the circle stops at it
cur.execute("SAVEPOINT long")
add("road", line((-3000, 0), (3000, 0)), highway="primary")
add("building", square(2000, 0, 20), building="yes")
kilometre.forget()
long_ = get(PLAN).json()
assert len(long_["roads"]) == 3 and len(long_["buildings"]) == 10 and long_["left_out"] == {}
assert 995 <= max(abs(p[0]) for p in points(long_["roads"])) <= 1001
# more than the answer carries is counted, and the nearest are the ones sent
kept_cap = kilometre.PLAN_MOST["buildings"]
kilometre.PLAN_MOST["buildings"] = 4
kilometre.forget()
short = get(PLAN).json()
kilometre.PLAN_MOST["buildings"] = kept_cap
assert len(short["buildings"]) == 4 and short["left_out"] == {"buildings": 6}
assert max(math.hypot(*b[0][0]) for b in short["buildings"]) <= max(math.hypot(*b[0][0]) for b in plan["buildings"])
cur.execute("ROLLBACK TO SAVEPOINT long")
kilometre.forget()

# ---------------------------------------------------------------- read once, until the map is fetched again
first = get().json()["as_of"]
time.sleep(1.1)                                              # past the second it was read in, so a second read would show
assert get().json()["as_of"] == first
cur.execute("UPDATE place_features SET fetched_at = now() + interval '1 hour'")
add("building", square(*CENTRE[C], 5), building="yes")
after = get().json()
assert after["whole"]["map"] == 11 and after["list"][C]["map"] == 3, "a map fetched again is read again"

# ---------------------------------------------------------------- the satellite
cur.execute(packs.module("place", "satellite", on_only=False).DDL)


def seen(geom):
    N[0] += 1
    cur.execute("INSERT INTO place_buildings_sat (id, source, confidence, area_m2, geom) VALUES "
                "(%s, 'open_buildings_v3', 0.9, 100, ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326))", (N[0], json.dumps(geom)))


seen(square(CENTRE[A][0], CENTRE[A][1], 5))                  # a roof the map has
seen(square(CENTRE[A][0], CENTRE[A][1] - 40, 5))             # and one it lacks
sat = get().json()
assert sat["satellite_at"] and sat["whole"]["satellite"] == 2 and sat["whole"]["only_satellite"] == 1
assert sat["whole"]["mapped_of_hundred"] == 50, "of the satellite's two, one is drawn"
assert (sat["list"][A]["satellite"], sat["list"][A]["only_satellite"], sat["list"][B]["satellite"]) == (2, 1, 0)
assert abs(sat["list"][A]["share"]["roof"] - 100 * 4900 / cell_m2) <= 1, "a roof only the satellite sees is a roof"

kilometre.forget()
plan = get(PLAN).json()
assert plan["satellite_at"] == sat["satellite_at"]
assert len(plan["only_satellite"]) == 1 and len(plan["buildings"]) == 11, "apart from the map's own"
assert math.hypot(plan["only_satellite"][0][0][0][0] - CENTRE[A][0], plan["only_satellite"][0][0][0][1] - CENTRE[A][1] + 40) < 9

# ---------------------------------------------------------------- a cell the fetch did not reach says so
fetched(900)
cur.execute("UPDATE place_features SET fetched_at = now()")
part = get().json()["list"]
assert {r["kind"]["key"] for r in part[:1]} != {"part"} and any(r["kind"]["key"] == "part" for r in part)
assert all(r["less"] is None for r in part if r["kind"]["key"] == "part")
fetched(10000)
cur.execute("UPDATE place_features SET fetched_at = now() + interval '1 second'")

# ---------------------------------------------------------------- street size, and 5,000 buildings in time
cur.execute("SAVEPOINT many")
cur.execute("""INSERT INTO place_features (osm_id, osm_type, kind, tags, geom)
               SELECT 1000 + i, 'way', 'building', '{"building": "yes"}',
                      ST_MakeEnvelope(x, y, x + %(w)s, y + %(h)s, 4326)
               FROM (SELECT i, %(x)s + (i %% 100) * %(dx)s AS x, %(y)s + (i / 100) * %(dy)s AS y
                     FROM generate_series(0, 4999) i) g""",
            {"w": 8 / KX, "h": 8 / KY, "x": ll(-750, 0)[0], "y": ll(0, -600)[1], "dx": 15 / KX, "dy": 24 / KY})
kilometre.forget()
started = time.perf_counter()
full = get(cells="street")
took = time.perf_counter() - started
assert full.status_code == 200
full = full.json()
assert took < 2, f"{took:.1f} s"
assert full["cells"] == "street" and 55 < full["edge_m"] < 90 and len(full["list"]) > 150
assert full["whole"]["map"] == sum(r["map"] for r in full["list"]) == 5011
assert all(sum(r["share"].values()) == 100 for r in full["list"])
nowhere(json.dumps(full))
started = time.perf_counter()
big = get(PLAN)
took = time.perf_counter() - started
assert big.status_code == 200 and took < 2, f"{took:.1f} s"
assert len(big.json()["buildings"]) == 5011 and big.json()["left_out"] == {}
assert len(big.content) < 700_000, len(big.content)
nowhere(big.text)
cur.execute("ROLLBACK TO SAVEPOINT many")
assert get(cells="large").status_code == 422
# ---------------------------------------------------------------- one cell to take
import frame                                        # noqa: E402
from io import BytesIO                              # noqa: E402
from PIL import Image                               # noqa: E402

kilometre.forget()
edge = get().json()["edge_m"]
SVG = "{http://www.w3.org/2000/svg}"
NAMES = ("school one", "warung one", "test-node")


def drawing(n, size="small"):
    """The SVG of cell `n`, checked for what a file that leaves must not hold: its words and its shapes' points."""
    r = get(f"/place/kilometre/{size}/{n}.svg")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml"), r.status_code
    assert r.headers["cache-control"] == "no-store"
    paths, words = [], []
    for el in ET.fromstring(r.text).iter():
        assert el.tag in (SVG + "svg", SVG + "path", SVG + "text"), "no title, metadata, image or link"
        assert "id" not in el.attrib and "class" not in el.attrib
        assert not any("href" in k or k.startswith("data-") for k in el.attrib)
        if el.tag == SVG + "text":
            words.append(el.text)
        elif el.tag == SVG + "path":
            assert re.fullmatch(r"(M-?\d+,-?\d+( -?\d+,-?\d+)+Z?)+", el.attrib["d"]), "whole metres"
            paths.append([(int(x), -int(y)) for x, y in re.findall(r"(-?\d+),(-?\d+)", el.attrib["d"])])
    nowhere(r.text)
    assert not any(name in r.text for name in NAMES), "no name of a place"
    return r, paths, words


r, paths, words = drawing(A + 1)
assert r.headers["content-disposition"] == f'attachment; filename="cell-{A + 1}-{edge}m.svg"'
assert drawing(12)[0].headers["content-disposition"] == f'attachment; filename="cell-12-{edge}m.svg"'
fr = frame.frame((LAT, LON), [SMALL[A]])
bar, shapes = paths[-1], paths[:-1]
assert all(frame.inside(fr, x, y) for path in shapes for x, y in path), "nothing outside the cell"
assert len(shapes) >= 4, "the cell, its buildings, its road and its outline"
# a scale bar under the drawing, with its length, and no other figure in the file
long = max(x for x, _ in bar) - min(x for x, _ in bar)
assert max(y for _, y in bar) < min(y for path in shapes for _, y in path), "under the drawing"
assert long in (10, 20, 50, 100) and words.count(f"{long} m") == 1, (long, words)
said = " ".join(w for w in words if w != f"{long} m")
assert said.count(frame.OSM) == 1, "the credit, once"
assert not re.search(r"\d", said.replace(frame.OSM, "").replace(frame.FOOTPRINTS, "")), "no figure"

r = get(f"/place/kilometre/small/{A + 1}.png")
assert r.status_code == 200 and r.headers["content-type"] == "image/png" and r.headers["cache-control"] == "no-store"
assert r.headers["content-disposition"] == f'attachment; filename="cell-{A + 1}-{edge}m.png"'
im = Image.open(BytesIO(r.content))
assert im.format == "PNG" and im.info == {} and not im.getexif(), "nothing beside the pixels"
assert not any(chunk in r.content for chunk in (b"tEXt", b"iTXt", b"zTXt", b"eXIf", b"iCCP"))
assert im.width == 1600
plain = frame.png([c for c in [frame.cut(con.cursor(), fr, s) for s in frame.SHAPES] if c], fr)
assert r.content != plain, "the PNG has the scale bar too"

street = get("/place/kilometre", cells="street").json()
assert drawing(1, "street")[0].headers["content-disposition"] == \
    f'attachment; filename="cell-1-{street["edge_m"]}m.svg"'

# part 3's own files are as they were: no bar
assert not any(re.fullmatch(r"\d+ m", w.text or "") for w in
               ET.fromstring(client.get("/frame/cell.svg", headers=TOKEN).text).iter(SVG + "text"))

for n in (0, len(SMALL) + 1, -1):
    for kind in ("svg", "png"):
        assert get(f"/place/kilometre/small/{n}.{kind}").status_code == 404, f"there is no cell {n}"
# a number means a cell only under the radius it was given under
CELL = f"/place/kilometre/small/{A + 1}"
FILES = (f"{CELL}.svg", f"{CELL}.png", f"{CELL}/request")
for path in FILES:
    r = get(path, layer="streams", radius=1000)
    assert r.status_code == 200, (path, r.status_code)
    r = get(path, layer="streams", radius=1500)
    assert r.status_code == 409 and "radius" in r.json()["detail"], (path, r.status_code)
    assert r.headers.get("content-type", "").startswith("application/json")
os.environ["PLACE_RADIUS_M"] = "600"
for path in FILES:
    assert get(path, layer="streams", radius=1000).status_code == 409, path
    assert get(path, layer="streams", radius="far").status_code == 422, path
del os.environ["PLACE_RADIUS_M"]
assert get("/place/kilometre/large/1.svg").status_code == 422
for kind in ("svg", "png"):
    assert client.get(f"/place/kilometre/small/1.{kind}").status_code == 403
    assert TestClient(bare).get(f"/place/kilometre/small/1.{kind}").status_code == 401
# ---------------------------------------------------------------- six states a node can be in
F = 5                                  # a cell with nothing in it so far


def home_fetched():
    cur.execute("INSERT INTO node_cells (cell, claimed_by, fetched_at) VALUES (%s, 'home', now()) "
                "ON CONFLICT (cell) DO UPDATE SET fetched_at = now()", (h3.latlng_to_cell(LAT, LON, 8),))


def moved():
    """A building the node's own fetch has in F, and a cell's later fetch has five kilometres away."""
    add("building", square(*CENTRE[F], 20), building="yes")
    cur.execute("INSERT INTO place_cell_features (cell, osm_id, osm_type, kind, tags, geom, fetched_at) VALUES "
                "('far', %s, 'way', 'building', '{}', ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326), now() + interval '1 hour')",
                (N[0], json.dumps(square(5000, 5000, 20))))


def own_fetch_draws_its_small_cells():
    fetched(100)
    home_fetched()
    assert get("/place/kilometre/small/1.svg").status_code == 200, "the home cell's own fetch holds this small cell"
    assert get(f"/place/kilometre/small/{len(SMALL)}.svg").status_code == 404, "and not one outside it"


def overlapping_roofs_count_once():
    for dx in (-5, 5):
        add("building", square(CENTRE[F][0] + dx, CENTRE[F][1], 50), building="yes")
    share = get().json()["list"][F]["share"]["roof"]
    assert abs(share - 100 * 110 * 100 / h3.cell_area(SMALL[F], unit="m^2")) <= 1, f"{share}% roof"


def a_moved_thing_is_counted_where_it_is():
    moved()
    assert get().json()["list"][F]["map"] == 0, "an old copy is counted"


def a_moved_building_hides_no_roof():
    moved()
    seen(square(*CENTRE[F], 5))
    assert get().json()["list"][F]["only_satellite"] == 1, "an old copy hides a roof the satellite sees"


def a_cell_fetched_is_read_again():
    fetched(100)
    assert get().json()["list"] == []
    home_fetched()
    assert get().json()["list"], "the answer kept from before the cell was fetched"


def fetched_and_empty_is_zero():
    cur.execute("DELETE FROM place_features")
    bare_map = get().json()
    assert len(bare_map["list"]) == len(SMALL) and bare_map["map_at"], "a fetch that found nothing is a fetch"
    assert bare_map["whole"]["map"] == 0 and {r["map"] for r in bare_map["list"]} == {0}
    assert len(bare_map["empty"]) == 8 and bare_map["names"] == []
    drawn = get(PLAN).json()
    assert drawn["map_at"] == bare_map["map_at"] and drawn["buildings"] == [], "the plan counts that fetch too"
    cur.execute("DELETE FROM place_runs")
    kilometre.forget()
    assert get().json()["map_at"] is None and get().json()["list"] == [], "never fetched is not zero"


for state in (own_fetch_draws_its_small_cells, overlapping_roofs_count_once, a_moved_thing_is_counted_where_it_is,
              a_moved_building_hides_no_roof, a_cell_fetched_is_read_again, fetched_and_empty_is_zero):
    cur.execute("SAVEPOINT state")
    kilometre.forget()
    state()
    cur.execute("ROLLBACK TO SAVEPOINT state")
    kilometre.forget()

# a cell the fetch did not reach is not handed out as blank ground
fetched(600)
cur.execute("UPDATE place_features SET fetched_at = now() + interval '2 seconds'")
cur.execute("UPDATE place_buildings_sat SET fetched_at = now() + interval '2 seconds'")
assert get(f"/place/kilometre/small/{len(SMALL)}.svg").status_code == 404

# the request a program would send: a placeholder for the id, and it works once the id is filled in
asked = kilometre.request("hydro", "streams")
assert asked.startswith("# hydro/streams\n") and asked.count("{cell}") == 1
assert kilometre.request("", "green").startswith("# green\n")
nowhere(asked)
body_ = re.search(r"-d '(.*)'", asked).group(1).replace("{cell}", SMALL[A])
assert "POST" in asked and "/area" in asked
r = client.post("/area", content=body_, headers=TOKEN | {"Content-Type": "application/json"})
assert r.status_code == 200, r.status_code
for bad in (("hydro", "a\nrm"), ("a b", "streams"), ("hydro", "")):
    try:
        kilometre.request(*bad)
    except ValueError:
        pass
    else:
        raise AssertionError("a name that is not a key went into the text")
# ---------------------------------------------------------------- the same request, whole, for one cell
ASKED = f"/place/kilometre/small/{A + 1}/request"
kept = io.StringIO()
heard = logging.StreamHandler(kept)
logging.getLogger().addHandler(heard)
r = get(ASKED, pack="hydro", layer="streams")
logging.getLogger().removeHandler(heard)
assert r.status_code == 200 and r.headers["cache-control"] == "no-store", r.status_code
assert r.json() == {"text": kilometre.request("hydro", "streams").replace("{cell}", SMALL[A])}, "the text, whole"
assert SMALL[A] not in kept.getvalue(), "the id is not logged"
assert client.get(ASKED, params={"layer": "streams"}).status_code == 403
assert TestClient(bare).get(ASKED, params={"layer": "streams"}).status_code == 401
assert get(ASKED, layer="a b").status_code == 422 and get(ASKED).status_code == 422
assert get("/place/kilometre/small/999/request", layer="streams").status_code == 404
con.rollback()
print("test_kilometre_pg ok")
