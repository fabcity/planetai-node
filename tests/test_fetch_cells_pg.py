"""The place pack fetches the shapes of the cells a node covers, one cell at a time, on a real PostGIS.
An invented town sits round a point in the open ocean: one building in the middle of each of the nineteen cells, and one
on the line between two of the outer ones. A pretended map server answers the queries the pack really sends, round the
point or inside a cell's boundary, and Earth Engine is absent unless a check brings its own.
Needs a Postgres with init.sql applied, at RHO_PG_URL (CI's lint job starts one); without it the suite skips. The pack
commits, so everything happens in a schema of its own, dropped at the end.
Run: RHO_PG_URL=postgresql://planetai:x@127.0.0.1:5432/planetai PYTHONPATH=app PACKS_DIR=packs python3 tests/test_fetch_cells_pg.py
"""
import os
import sys

url = os.getenv("RHO_PG_URL")
if not url:
    print("  - the place pack's cell by cell fetch skipped (set RHO_PG_URL to a Postgres with init.sql applied)")
    sys.exit(0)

import atexit  # noqa: E402
import json  # noqa: E402
import logging  # noqa: E402
import math  # noqa: E402
import re  # noqa: E402
import tempfile  # noqa: E402
import time  # noqa: E402
import traceback  # noqa: E402
from pathlib import Path  # noqa: E402
from types import SimpleNamespace  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LAT, LON = -33.012345, -140.067891                     # open ocean; nobody lives there
SCHEMA = "fetch_cells_test"
DSN = url + ("&" if "?" in url else "?") + f"options=-csearch_path%3D{SCHEMA},public"
os.environ.update(DATABASE_URL=DSN, NODE_LAT=str(LAT), NODE_LON=str(LON), PLACE_REFRESH_DAYS="30", NODE_NAME="invented")
os.environ.pop("PLACE_RADIUS_M", None)
os.environ.pop("EE_KEY_FILE", None)
sys.path.insert(0, str(ROOT / "packs/place"))

import h3  # noqa: E402
import httpx  # noqa: E402
import psycopg  # noqa: E402
from psycopg.rows import dict_row  # noqa: E402

import adapter as A  # noqa: E402
import cells  # noqa: E402
import frame  # noqa: E402
import satellite as S  # noqa: E402
import settings  # noqa: E402

logging.disable(logging.CRITICAL)
settings._cache = {"at": time.time() + 1e9, "rows": {}}

HOME = cells.home(LAT, LON)
NINETEEN = set(h3.grid_disk(HOME, 2))
OUTER = sorted(set(h3.grid_ring(HOME, 2)))
EAST = next(c for c in OUTER[1:] if h3.are_neighbor_cells(OUTER[0], c))
LINE = (OUTER[0], EAST)                                  # two outer cells, past the place's own 1500 m circle
TOUCH = sorted(h3.grid_ring(HOME, 1))[0]                 # one of the six a private node may add


# ------------------------------------------------------------------ the town and the map server
def square(lat, lon, half_m=10.0):
    dlat, dlon = half_m / 111_320, half_m / (111_320 * math.cos(math.radians(lat)))
    return [(lat - dlat, lon - dlon), (lat - dlat, lon + dlon), (lat + dlat, lon + dlon), (lat + dlat, lon - dlon), (lat - dlat, lon - dlon)]


def town():
    held = {100 + n: square(*h3.cell_to_latlng(c)) for n, c in enumerate(sorted(NINETEEN))}
    (a, b), (c, d) = h3.cell_to_latlng(LINE[0]), h3.cell_to_latlng(LINE[1])
    held[900] = square((a + c) / 2, (b + d) / 2, 25.0)
    return held


BUILDINGS = town()
ASKED = re.compile(r'\s*(way|relation|nwr)\((?:around:(\d+),(-?[\d.]+),(-?[\d.]+)|poly:"([^"]+)")\)\["(\w+)"\];')


class Server:
    """`asked` is one entry per request: the cell asked for, or None for the place's own circle."""

    def __init__(self, down=None, spoilt=None):
        self.asked, self.down, self.spoilt = [], down, spoilt

    def post(self, address, data=None, timeout=None, headers=None):
        query, cell, out = data["data"], None, []
        for block, how in re.findall(r"\(\n(.*?)\n\);\s*out (\w+);", query, re.S):
            seen = {}
            for line in block.strip().splitlines():
                m = ASKED.fullmatch(line)
                assert m, line
                if m[5]:
                    pts = [tuple(map(float, p)) for p in zip(*[iter(m[5].split())] * 2)]
                    cell = h3.latlng_to_cell(sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts), 8)
                    assert len(pts) == len(h3.cell_to_boundary(cell)), "not a cell's boundary"
                    inside = lambda ring: any(h3.latlng_to_cell(*p, 8) == cell for p in ring)  # noqa: E731
                else:
                    centre = (float(m[3]), float(m[4]))
                    assert centre == (LAT, LON), "asked round another point"
                    inside = lambda ring: any(h3.great_circle_distance(centre, p, unit="m") <= int(m[2]) for p in ring)  # noqa: E731
                if m[6] != "building" or m[1] == "relation":
                    continue
                for i, ring in BUILDINGS.items():
                    if inside(ring):
                        tags = {"building": "yes", **({"name": "bad\u0000name"} if cell and cell == self.spoilt else {})}
                        body = {"tags": tags, "geometry": [{"lat": lat, "lon": lon} for lat, lon in ring]}
                        seen[i] = {"type": "way", "id": i, **(body if how == "geom" else {})}
            out += [seen[i] for i in sorted(seen)]
        self.asked.append(cell)
        if cell and self.down:
            raise self.down
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: json.loads(json.dumps({"elements": out})))


# ------------------------------------------------------------------ the database, new for every check
def run(sql, args=None, one=False):
    with psycopg.connect(DSN, autocommit=True) as con:
        cur = con.execute(sql, args)
        rows = cur.fetchall() if cur.description else []
        return rows[0][0] if one else rows


def drop():
    with psycopg.connect(url, autocommit=True) as con:
        con.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")


def fresh(kind, claims=()):
    """A node of that kind, started, holding `claims` besides what its kind gives it."""
    drop()
    os.environ["NODE_KIND"] = kind
    S.init_ee = no_earth_engine
    with psycopg.connect(url, autocommit=True) as con:
        con.execute("CREATE EXTENSION IF NOT EXISTS postgis")
        con.execute(f"CREATE SCHEMA {SCHEMA}")
        for t in ("sensors", "readings", "node_cells", "actions"):
            con.execute(f"CREATE TABLE {SCHEMA}.{t} (LIKE public.{t} INCLUDING ALL)")
    with cursor() as cur:
        cells.fill(cur, HOME)
        cells.load(cur, HOME)
        for c in claims:
            cur.execute("INSERT INTO node_cells (cell, claimed_by) VALUES (%s, 'keeper')", (c,))


class cursor:
    """One committed transaction with dict rows, as the app's own connections give them."""

    def __enter__(self):
        self.con = psycopg.connect(DSN, row_factory=dict_row)
        return self.con.cursor()

    def __exit__(self, kind, value, trace):
        (self.con.rollback if kind else self.con.commit)()
        self.con.close()


def no_earth_engine():
    raise RuntimeError("EE_KEY_FILE must point at a readable service-account key")


def poll(server=None):
    """One poll of the pack: the cells it asked the map server for (None for the place's own circle)."""
    hc = server or Server()
    before = len(hc.asked)
    A.fetch(hc)
    return hc.asked[before:]


def state(cell):
    got = run("SELECT fetched_at, tried_at, error FROM node_cells WHERE cell = %s", (cell,))
    return got[0] if got else None


def rows(cell):
    return sorted(run("SELECT osm_id, name FROM place_cell_features WHERE cell = %s", (cell,)))


def old(cell, days=31):
    run("UPDATE node_cells SET fetched_at = now() - make_interval(days => %s) WHERE cell = %s", (days, cell))


def due():
    with cursor() as cur:
        return cells.next_to_fetch(cur)


def drawn():
    with cursor() as cur:
        mine = cells.load(cur, HOME)
        return frame.cut(cur, frame.frame((LAT, LON), sorted(mine)), "buildings")


CHECKS = []


def check(f):
    CHECKS.append(f)
    return f


# ------------------------------------------------------------------ what is checked
@check
def a_new_community_node_fetches_its_nineteen_cells_one_a_poll_nearest_first():
    fresh("community")
    server = Server()
    assert poll(server) == [None], "the first poll is the place's own circle and nothing else"
    order = []
    for n in range(19):
        asked = poll(server)
        assert len(asked) == 1 and asked[0], asked
        order += asked
        if n == 3:
            got = drawn()
            assert got and got["polygons"], "the page can be used while the rest are on their way"
    assert order == cells._outward(HOME, NINETEEN), order
    assert all(state(c)[0] and state(c)[2] is None for c in NINETEEN)
    assert poll(server) == [], "all nineteen are held, so nothing is asked"


@check
def the_nineteen_are_drawn_and_a_building_on_the_line_is_counted_once():
    fresh("community")
    for _ in range(20):
        poll()
    assert run("SELECT count(*) FROM place_cell_features WHERE osm_id = 9001", one=True) == 2, "both cells hold it"
    got = drawn()
    assert got.get("reached", got["cells"]) == 19, got.get("reached")
    assert len(got["polygons"]) == len(BUILDINGS) == 20, len(got["polygons"])


@check
def a_node_that_covers_only_its_own_cell_asks_for_no_cell():
    fresh("private")
    assert poll() == [None]
    assert poll() == []
    assert due() is None


@check
def a_private_node_fetches_the_cell_it_added():
    fresh("private", [TOUCH])
    poll()
    assert [poll()[0] for _ in range(2)] == [HOME, TOUCH]
    assert poll() == []
    assert rows(TOUCH)


@check
def a_refresh_of_the_place_leaves_an_added_cells_rows_alone():
    fresh("private", [TOUCH])
    for _ in range(3):
        poll()
    before, at = rows(TOUCH), state(TOUCH)
    assert before and at[0]
    run("UPDATE place_runs SET run_at = run_at - interval '31 days'")
    assert poll() == [None], "the month is up: the circle is fetched again, and no cell in the same poll"
    assert rows(TOUCH) == before and state(TOUCH) == at


@check
def a_fetch_that_dies_half_way_leaves_the_old_rows_and_an_error():
    fresh("private", [TOUCH])
    for _ in range(3):
        poll()
    before = rows(TOUCH)
    old(TOUCH)
    at = state(TOUCH)[0]
    assert poll(Server(spoilt=TOUCH)) == [TOUCH]          # a name the database will not take, after the old rows went
    assert rows(TOUCH) == before, rows(TOUCH)
    fetched, tried, error = state(TOUCH)
    assert fetched == at and tried and error


@check
def a_cell_that_never_came_has_no_rows_and_an_error():
    fresh("private", [TOUCH])
    poll()
    poll()
    assert poll(Server(down=httpx.ConnectTimeout("the map server is out"))) == [TOUCH]
    fetched, tried, error = state(TOUCH)
    assert rows(TOUCH) == [] and fetched is None and tried and "out" in error


@check
def an_hour_is_an_hour():
    fresh("private", [TOUCH])
    poll()
    poll()
    poll(Server(down=httpx.ConnectTimeout("out")))
    run("UPDATE node_cells SET tried_at = now() - interval '59 minutes' WHERE cell = %s", (TOUCH,))
    assert due() is None and poll() == []
    run("UPDATE node_cells SET tried_at = now() - interval '61 minutes' WHERE cell = %s", (TOUCH,))
    assert due() == TOUCH and poll() == [TOUCH]
    assert state(TOUCH)[2] is None and rows(TOUCH)


@check
def a_node_restarted_in_the_middle_goes_on_with_the_same_cell():
    fresh("community")
    poll()
    poll()
    second = due()
    try:
        poll(Server(down=KeyboardInterrupt()))      # the process is gone: nothing gets to record anything
    except KeyboardInterrupt:
        pass
    assert state(second) == (None, None, None) and rows(second) == []
    assert poll() == [second]


@check
def a_cell_taken_away_loses_its_rows_and_added_again_is_fetched_again():
    fresh("private", [TOUCH])
    for _ in range(3):
        poll()
    run("DELETE FROM node_cells WHERE cell = %s", (TOUCH,))
    assert poll() == []
    assert rows(TOUCH) == []
    run("INSERT INTO node_cells (cell, claimed_by) VALUES (%s, 'keeper')", (TOUCH,))
    assert poll() == [TOUCH] and rows(TOUCH)


@check
def a_node_at_the_edge_of_its_cell_still_holds_every_cell_it_covers():
    global LAT, LON
    was = (LAT, LON)
    (lat, lon), (vlat, vlon) = h3.cell_to_latlng(HOME), h3.cell_to_boundary(HOME)[0]
    LAT, LON = lat + 0.95 * (vlat - lat), lon + 0.95 * (vlon - lon)
    os.environ.update(NODE_LAT=str(LAT), NODE_LON=str(LON))
    try:
        assert h3.latlng_to_cell(LAT, LON, 8) == HOME
        fresh("community")
        for _ in range(20):
            poll()
        assert any(h3.great_circle_distance((LAT, LON), h3.cell_to_latlng(c), unit="m") > A.SHAPES_M for c in NINETEEN)
        without = [c for n, c in enumerate(sorted(NINETEEN)) if 100 + n not in [osm // 10 for osm, _ in rows(c)]]   # stored as id and type
        assert not without, f"{len(without)} cells without the building at their own middle"
    finally:
        LAT, LON = was
        os.environ.update(NODE_LAT=str(LAT), NODE_LON=str(LON))


class Ground:
    """A region Earth Engine is asked about: a test on one point."""

    def __init__(self, holds):
        self.holds = holds

    def intersection(self, other, _error):
        return Ground(lambda p: self.holds(p) and other.holds(p))


class Footprints:
    def __init__(self, held, broken, cap):
        self.held, self.broken, self.cap = held, broken, cap

    def filterBounds(self, area):
        return Footprints([f for f in self.held if any(area.holds(p) for p in f[0])], self.broken, self.cap)

    def filter(self, keep):
        return Footprints([f for f in self.held if keep(f)], self.broken, self.cap)

    def getInfo(self):
        if self.broken:
            raise RuntimeError("Earth Engine is out")
        if len(self.held) > self.cap:                    # Earth Engine gives no answer past its limit
            raise RuntimeError("Collection query aborted: too many elements")
        return {"features": [{"properties": {"confidence": conf, "area_in_meters": 100.0},
                              "geometry": {"type": "Polygon", "coordinates": [[[lon, lat] for lat, lon in ring]]}}
                             for ring, conf in self.held]}


def within(ring, point):
    """Is (lat, lon) inside a ring of [lon, lat] corners."""
    lat, lon = point
    crossed = [x1 + (lat - y1) * (x2 - x1) / (y2 - y1) for (x1, y1), (x2, y2) in zip(ring, ring[1:]) if (y1 > lat) != (y2 > lat)]
    return sum(lon < x for x in crossed) % 2 == 1


def earth_engine(broken=False, buildings=None, cap=5000):
    held = [(ring, 0.9) for ring in buildings or BUILDINGS.values()] + [(square(*h3.cell_to_latlng(TOUCH), 3.0), 0.2)]
    return SimpleNamespace(
        Geometry=SimpleNamespace(Polygon=lambda coords: Ground(lambda p: within(coords[0], p)),
                                 Rectangle=lambda b: Ground(lambda p: b[1] <= p[0] <= b[3] and b[0] <= p[1] <= b[2])),
        Filter=SimpleNamespace(gte=lambda name, least: lambda f: f[1] >= least),
        FeatureCollection=lambda _name: Footprints(held, broken, cap))


@check
def satellite_footprints_only_where_earth_engine_is_set():
    fresh("private", [TOUCH])
    poll()
    poll()
    poll()
    assert run("SELECT count(*) FROM place_cell_buildings_sat", one=True) == 0
    assert state(TOUCH)[0], "without Earth Engine a cell from the map alone is whole"
    ee = earth_engine()
    S.init_ee = lambda: ee
    old(TOUCH)
    assert poll() == [TOUCH]
    got = run("SELECT confidence FROM place_cell_buildings_sat WHERE cell = %s", (TOUCH,))
    assert len(got) == len(rows(TOUCH)) and all(c[0] >= 0.65 for c in got), got
    broken = earth_engine(broken=True)
    S.init_ee = lambda: broken
    old(TOUCH)
    poll()
    assert len(run("SELECT 1 FROM place_cell_buildings_sat")) == len(got), "the old footprints stay"
    assert "Earth Engine is out" in state(TOUCH)[2]


@check
def a_cell_taken_away_while_its_map_is_fetched_is_not_sent_to_the_satellite():
    class Leaving(Server):
        def post(self, address, **more):
            got = super().post(address, **more)
            if self.asked[-1:] == [TOUCH]:
                with psycopg.connect(DSN, autocommit=True) as other:
                    other.execute("DELETE FROM node_cells WHERE cell = %s", (TOUCH,))
            return got

    fresh("private", [TOUCH])
    asked, was = [], A._satellite_of
    A._satellite_of = lambda cell: asked.append(cell)
    try:
        for _ in range(3):
            poll(Leaving())
    finally:
        A._satellite_of = was
    assert run("SELECT count(*) FROM node_cells WHERE cell = %s", (TOUCH,), one=True) == 0, "it was taken away"
    assert TOUCH not in asked, asked


@check
def a_cell_that_stops_counting_while_it_is_fetched_is_left_alone():
    """Undo leaves a cell from before stored. It is not the node's any more, so it is neither sent on nor written."""
    near = next(c for c in sorted(h3.grid_ring(HOME, 3)) if any(o in NINETEEN for o in h3.grid_ring(c, 1)))
    far = next(c for c in sorted(h3.grid_ring(near, 1)) if h3.grid_distance(HOME, c) == 4)

    def part():
        with psycopg.connect(DSN, autocommit=True) as other:
            other.execute("DELETE FROM node_cells WHERE cell = %s", (near,))

    class Parting(Server):
        def post(self, address, **more):
            got = super().post(address, **more)
            if self.asked[-1:] == [far]:
                part()
            return got

    was = A._satellite_of
    try:
        for when in ("map", "satellite"):
            fresh("community", [near, far])
            poll()
            run("UPDATE node_cells SET fetched_at = now(), error = NULL WHERE cell <> %s", (far,))
            run("UPDATE node_cells SET fetched_at = NULL, error = NULL WHERE cell = %s", (far,))
            asked = []
            A._satellite_of = lambda cell: (asked.append(cell), part() if when == "satellite" else None)[1]
            assert poll(Parting() if when == "map" else Server()) == [far], when
            assert asked == ([] if when == "map" else [far]), (when, asked)
            assert run("SELECT count(*) FROM node_cells WHERE cell = %s", (far,), one=True) == 1, "it stays stored"
            assert state(far)[0] is None and not rows(far), (when, state(far))
    finally:
        A._satellite_of = was


@check
def a_cell_gets_its_map_when_the_satellite_is_out():
    fresh("private", [TOUCH])
    broken = earth_engine(broken=True)
    S.init_ee = lambda: broken
    for _ in range(3):
        poll()
    fetched, _, why = state(TOUCH)
    assert fetched and rows(TOUCH), "the map is in"
    assert "Earth Engine is out" in why, why
    assert poll() == [], "it waits for the monthly refresh, as the place's own circle does"


@check
def a_satellite_that_is_set_up_and_will_not_start_is_written_down():
    def refused():
        raise RuntimeError("the key was refused")

    fresh("private", [TOUCH])
    S.init_ee = refused
    with tempfile.NamedTemporaryFile(suffix=".json") as key:
        os.environ["EE_KEY_FILE"] = key.name
        try:
            for _ in range(3):
                poll()
        finally:
            os.environ.pop("EE_KEY_FILE")
    fetched, _, why = state(TOUCH)
    assert fetched and rows(TOUCH), "the map is in"
    assert "the key was refused" in (why or ""), why


@check
def a_dense_cell_is_asked_in_halves_and_a_building_on_the_cut_comes_once():
    lat, lon = h3.cell_to_latlng(TOUCH)
    corners = h3.cell_to_boundary(TOUCH)
    towards = lambda i: square(lat + (corners[i][0] - lat) / 2, lon + (corners[i][1] - lon) / 2)  # noqa: E731
    fresh("private", [TOUCH])
    ee = earth_engine(buildings=[square(lat, lon), towards(1), towards(4)], cap=2)
    S.init_ee = lambda: ee
    for _ in range(3):
        poll()
    assert state(TOUCH)[2] is None, state(TOUCH)[2]
    assert run("SELECT count(*) FROM place_cell_buildings_sat WHERE cell = %s", (TOUCH,), one=True) == 3


@check
def a_footprint_only_the_satellite_has_is_drawn_once():
    fresh("community")
    for _ in range(20):
        poll()
    before = len(drawn()["polygons"])
    (a, b), (c, d) = h3.cell_to_latlng(LINE[0]), h3.cell_to_latlng(LINE[1])
    ring = square((a + c) / 2 + 0.0006, (b + d) / 2, 20.0)              # on the line, clear of what the map has
    shape = json.dumps({"type": "Polygon", "coordinates": [[[lon, lat] for lat, lon in ring]]})
    for cell in LINE:                                                    # each of the two cells was given the whole of it
        run("INSERT INTO place_cell_buildings_sat (cell, source, confidence, area_m2, geom) "
            "VALUES (%s, 'open_buildings_v3', 0.9, 100, ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326))", (cell, shape))
    got = drawn()
    assert len(got["polygons"]) == before + 1, (before, len(got["polygons"]))
    assert frame.FOOTPRINTS in got["credit"]


@check
def a_point_and_a_way_with_one_stored_number_are_both_kept():
    fresh("community")
    poll()                                                                      # the pack's tables
    lat, lon = h3.cell_to_latlng(HOME)
    ring = [{"lat": a, "lon": b} for a, b in square(lat, lon)]
    els = [{"type": "node", "id": 101, "lat": lat, "lon": lon, "tags": {"amenity": "cafe"}},     # a way's number is its
           {"type": "way", "id": 10, "geometry": ring, "tags": {"building": "yes"}}]              # id * 10 + 1
    hc = SimpleNamespace(post=lambda *a, **k: SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"elements": els}))
    with psycopg.connect(DSN, row_factory=dict_row) as con:
        A.fetch_cell(con, hc, HOME)
    kept = run("SELECT osm_type FROM place_cell_features WHERE cell = %s ORDER BY 1", (HOME,))
    assert [r[0] for r in kept] == ["node", "way"], kept


atexit.register(drop)
failed = 0
for f in CHECKS:
    try:
        f()
        print("  ✓", f.__name__.replace("_", " "))
    except Exception as e:  # noqa: BLE001
        failed += 1
        at = traceback.extract_tb(e.__traceback__)
        line = next((x.lineno for x in reversed(at) if x.filename == __file__), 0)
        print("  ✗", f.__name__.replace("_", " "))
        print("     ", f"line {line}, {type(e).__name__}: {(str(e).splitlines() or [''])[0]}"[:300])
print(f"{len(CHECKS) - failed} of {len(CHECKS)} checks passed")
sys.exit(1 if failed else 0)
