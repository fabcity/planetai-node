"""The place pack's two circles, on a real PostGIS: the shapes reach 1500 m, every number stays inside PLACE_RADIUS_M.

An invented town is laid out in metres round a point in the open ocean, with a warung, a school, a shop, a park, a road
and footprints between the two circles. A pretended Overpass answers the query the pack really sends, and a pretended
Earth Engine the regions it really asks for, so what is checked is what the node would store and say. FIGURES are what
the pack said of this town while it fetched and counted one and the same circle, before 25 Dec 2026.

Needs a Postgres with init.sql applied, at RHO_PG_URL (CI's lint job starts one); without it the suite skips. The pack
commits, so everything happens in a schema of its own, dropped at the end.
Run: RHO_PG_URL=postgresql://planetai:x@127.0.0.1:5432/planetai PYTHONPATH=app PACKS_DIR=packs python3 tests/test_place_radius_pg.py
"""
import os
import sys

url = os.getenv("RHO_PG_URL")
if not url:
    print("  - the place pack's two circles skipped (set RHO_PG_URL to a Postgres with init.sql applied)")
    sys.exit(0)
import atexit  # noqa: E402
import contextlib  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import logging  # noqa: E402
import math  # noqa: E402
import re  # noqa: E402
import runpy  # noqa: E402
import subprocess  # noqa: E402
import tempfile  # noqa: E402
import time  # noqa: E402
import traceback  # noqa: E402
from pathlib import Path  # noqa: E402
from types import SimpleNamespace  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PACK = ROOT / "packs/place"
LAT, LON = -33.012345, -140.067891                     # open ocean; nobody lives there
SCHEMA = "place_radius_test"
DSN = url + ("&" if "?" in url else "?") + f"options=-csearch_path%3D{SCHEMA},public"
os.environ.update(DATABASE_URL=DSN, NODE_LAT=str(LAT), NODE_LON=str(LON), PLACE_REFRESH_DAYS="30", NODE_NAME="invented")
sys.path.insert(0, str(PACK))
import httpx  # noqa: E402
import psycopg  # noqa: E402
from psycopg.rows import dict_row  # noqa: E402
from psycopg.types.json import Jsonb  # noqa: E402

import adapter as A  # noqa: E402
import cells  # noqa: E402
import geo  # noqa: E402
import satellite as S  # noqa: E402
import settings  # noqa: E402
import wall  # noqa: E402

settings._cache = {"at": time.time() + 1e9, "rows": {}}
geo.db = lambda: psycopg.connect(DSN, row_factory=dict_row, autocommit=True)     # the route, on this suite's schema
HOME = cells.home(LAT, LON)

# ------------------------------------------------------------------ the town, in metres east and north of the house
KY = 111_320.0
KX = KY * math.cos(math.radians(LAT))


def point(x, y):
    return {"lon": LON + x / KX, "lat": LAT + y / KY}


def box(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]


NODES = {   # id: (x, y, tags)
    1: (100, 50, {"amenity": "restaurant", "name": "Warung One"}),
    2: (-200, 300, {"amenity": "pharmacy"}),
    3: (400, -100, {"shop": "supermarket", "name": "Market Three", "opening_hours": "24/7"}),
    4: (0, -350, {"amenity": "place_of_worship", "name": "Shrine Four"}),
    5: (-300, -300, {"tourism": "hotel"}),
    6: (250, 250, {"amenity": "bank"}),
    7: (150, -200, {"shop": "clothes", "name": "Clothes Seven"}),
    8: (-350, 100, {"amenity": "school", "name": "School Eight"}),
    9: (990, 0, {"amenity": "cafe", "name": "Cafe Nine"}),
    # between the two circles
    21: (1100, 0, {"amenity": "restaurant", "name": "Warung Out"}),
    22: (0, 1100, {"amenity": "school", "name": "School Out"}),
    23: (-780, -780, {"shop": "clothes", "name": "Clothes Out"}),
    24: (0, -1100, {"amenity": "clinic"}),
    # between them too, and past the 1200 m the shapes reached until 25 Dec 2026
    31: (1300, 0, {"amenity": "restaurant", "name": "Canteen Out"}),
    32: (0, 1450, {"amenity": "school", "name": "College Out"}),
    33: (-1050, -1050, {"amenity": "clinic"}),
    34: (-1400, 100, {"shop": "supermarket", "name": "Market Out"}),
    # outside both
    41: (1600, 0, {"amenity": "restaurant", "name": "Warung Far"}),
}
WAYS = {    # id: (corners, tags)
    500: (box(20, 20, 35, 32), {"building": "yes"}),
    501: (box(60, -40, 90, -20), {"building": "commercial"}),
    502: (box(990, 40, 1015, 55), {"building": "yes"}),                # on the counting circle: whole, and counted
    503: (box(-120, 60, -100, 75), {"building": "house", "shop": "general"}),
    510: (box(200, 300, 300, 420), {"leisure": "park"}),
    511: (box(-1040, -60, -940, 60), {"landuse": "farmland"}),         # on the counting circle
    520: ([(-200, 0), (0, 0), (1300, 0)], {"highway": "residential"}), # out of the counting circle: its whole length counts
    521: ([(0, 0), (0, 200)], {"highway": "footway"}),
    530: (box(-500, 400, -450, 460), {"natural": "water"}),
    # between the two circles
    601: (box(1090, 100, 1110, 120), {"building": "retail"}),
    602: (box(-1150, 200, -1130, 215), {"building": "yes"}),
    610: (box(300, 1050, 400, 1120), {"landuse": "forest"}),
    620: ([(600, 900), (900, 700)], {"highway": "tertiary"}),
    630: (box(-700, 850, -650, 900), {"natural": "water"}),
    # past 1200 m
    701: (box(1300, 100, 1320, 120), {"building": "yes"}),
    710: (box(300, 1250, 400, 1420), {"landuse": "forest"}),
    720: ([(900, 900), (1000, 950)], {"highway": "tertiary"}),
    730: (box(-800, 1000, -750, 1050), {"natural": "water"}),
    # outside both
    751: (box(1600, 100, 1620, 120), {"building": "yes"}),
}
RELATIONS = {
    800: (box(-60, -90, -20, -60), {"building": "apartments", "type": "multipolygon"}),
    801: (box(700, -900, 730, -870), {"building": "yes", "type": "multipolygon"}),         # between the two circles
    802: (box(900, -1130, 930, -1100), {"building": "commercial", "type": "multipolygon"}),  # past 1200 m
}
#                          corners, confidence, more than one part
FOOTPRINTS = [(box(21, 21, 34, 31), 0.9, False), (box(60, -40, 90, -20), 0.8, False), (box(-61, -90, -20, -60), 0.7, False),
              (box(270, -10, 290, 10), 0.85, False),                   # on a side of the quadrants
              (box(-420, 210, -400, 225), 0.75, True),
              (box(992, 40, 1014, 54), 0.72, False),                   # on the counting circle
              (box(-10, 993, 10, 1009), 0.66, False),                  # on it and on a side of the quadrants
              (box(1091, 101, 1109, 119), 0.95, False),                # the seven between the two circles
              (box(-1150, 201, -1131, 214), 0.95, False),
              (box(1050, -8, 1070, 8), 0.95, True),
              (box(1180, 200, 1200, 215), 0.95, False),
              (box(1260, 100, 1290, 120), 0.95, False),                # on the line between the two rings
              (box(1300, 100, 1320, 120), 0.95, False),
              (box(1480, 200, 1500, 215), 0.95, False),                # the last of them on the outer circle
              (box(100, 100, 110, 110), 0.5, False),                   # under the confidence asked for
              (box(1600, 100, 1620, 120), 0.95, False)]                # outside both
YEARS = [(2022, 8.0, 5.0), (2023, 9.0, 5.5)]

# What the pack said of this town while it fetched and counted the one circle of 1000 m.
FIGURES = {
    "buildings": 5.0, "built_share": 0.0008427915658266397, "commercial_share": 0.4, "businesses_per_km2": 1.909859317102744,
    "poi_food": 2.0, "poi_retail": 2.0, "poi_education": 1.0, "poi_health": 1.0, "poi_worship": 1.0, "poi_lodging": 1.0, "poi_services": 1.0,
    "roads_km": 1.5014856677734434, "green_share": 0.00761861059632291, "green_ha": 2.3934571079969404,
    "nearest_school_m": 100.0, "nearest_health_m": 300.0, "nearest_market_m": 200.0,        # the shrine is past the reach
    "sat_buildings": 7.0, "sat_confidence": 0.7685714364051819, "osm_building_coverage": 0.7142857142857143}
PLACED = 19
RADIUS, SHAPES = 1000, 1500
GIVEN = 5000                                            # the most outlines Earth Engine gives in one answer


def distance(corners):
    """How far a line of corners is from the house, which is at 0, 0."""
    best = math.hypot(*corners[0])
    for (x0, y0), (x1, y1) in zip(corners, corners[1:]):
        dx, dy = x1 - x0, y1 - y0
        t = max(0.0, min(1.0, -(x0 * dx + y0 * dy) / (dx * dx + dy * dy)))
        best = min(best, math.hypot(x0 + t * dx, y0 + t * dy))
    return best


def elements(radius):
    """[(type, id, tags, distance, the element with its shape)] within a radius, as Overpass holds them."""
    out = []
    for i, (x, y, tags) in NODES.items():
        out.append(("node", i, tags, math.hypot(x, y), {**point(x, y), "tags": tags}))
    for i, (pts, tags) in WAYS.items():
        out.append(("way", i, tags, distance(pts), {"geometry": [point(*p) for p in pts], "tags": tags}))
    for i, (pts, tags) in RELATIONS.items():
        out.append(("relation", i, tags, distance(pts),
                    {"members": [{"type": "way", "role": "outer", "geometry": [point(*p) for p in pts]}], "tags": tags}))
    return [e for e in out if e[3] <= radius]


class Overpass:
    """Answers the query it is given: each `( … );` is a set, and each `out ids;` or `out geom;` writes the last one."""

    def __init__(self, down=False, remark=None):
        self.asked, self.down, self.remark = [], down, remark

    def __call__(self, *a, **k):                       # stands in for httpx.Client too
        return self

    def post(self, address, data=None, timeout=None, headers=None):
        query = data["data"]
        self.asked.append(query)
        if self.down:
            raise httpx.ConnectTimeout("Overpass is out")
        out, blocks = [], re.findall(r"\(\n(.*?)\n\);\s*out (\w+);", query, re.S)
        assert blocks and query.count("out ") == len(blocks), query
        for block, how in blocks:
            seen = {}
            for line in block.strip().splitlines():
                m = re.fullmatch(r'\s*(way|relation|nwr)\(around:(\d+),(-?[\d.]+),(-?[\d.]+)\)\["(\w+)"\];', line)
                assert m, line
                assert (float(m[3]), float(m[4])) == (LAT, LON), "asked round another point"
                for kind, i, tags, _, el in elements(int(m[2])):
                    if m[1] in (kind, "nwr") and m[5] in tags:
                        seen[kind, i] = {"type": kind, "id": i, **(el if how == "geom" else {})}
            out += [seen[k] for k in sorted(seen, key=lambda k: (("node", "way", "relation").index(k[0]), k[1]))]
        body = {"elements": out, **({"remark": self.remark} if self.remark else {})}
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: json.loads(json.dumps(body)))


class Area:
    """A region of the ground: a test on one point, in metres from the house."""

    def __init__(self, holds):
        self.holds = holds

    def intersection(self, other, _error):
        return Area(lambda x, y: self.holds(x, y) and other.holds(x, y))

    def difference(self, other, _error):
        return Area(lambda x, y: self.holds(x, y) and not other.holds(x, y))


class Outlines:
    def __init__(self, held):
        self.held = held

    def filterBounds(self, area):
        """Whole outlines, each one any point of which is in the area, as Earth Engine keeps them."""
        def touches(pts):
            x0, y0 = pts[0]
            x1, y1 = pts[2]
            n = 60 if x1 - x0 > 5 else 2
            return any(area.holds(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * j / n) for i in range(n + 1) for j in range(n + 1))
        return Outlines([f for f in self.held if touches(f[0])])

    def filter(self, keep):
        return Outlines([f for f in self.held if keep(f)])

    def getInfo(self):
        if len(self.held) > GIVEN:
            raise RuntimeError(f"Collection query aborted after accumulating over {GIVEN} elements.")
        rings = [([[point(*p)["lon"], point(*p)["lat"]] for p in pts], conf, parts, pts) for pts, conf, parts in self.held]
        return {"features": [{"type": "Feature", "properties": {"confidence": conf, "area_in_meters": (pts[2][0] - pts[0][0]) * (pts[2][1] - pts[0][1])},
                              "geometry": {"type": "MultiPolygon", "coordinates": [[ring]]} if parts else {"type": "Polygon", "coordinates": [ring]}}
                             for ring, conf, parts, pts in rings]}


def _point(at):
    x, y = (at[0] - LON) * KX, (at[1] - LAT) * KY
    return SimpleNamespace(buffer=lambda r: Area(lambda a, b: math.hypot(a - x, b - y) <= r))


def _rectangle(b):
    x0, y0, x1, y1 = (b[0] - LON) * KX, (b[1] - LAT) * KY, (b[2] - LON) * KX, (b[3] - LAT) * KY
    return Area(lambda a, b: x0 - 1e-6 <= a <= x1 + 1e-6 and y0 - 1e-6 <= b <= y1 + 1e-6)


EE = SimpleNamespace(Geometry=SimpleNamespace(Point=_point, Rectangle=_rectangle),
                     Filter=SimpleNamespace(gte=lambda name, least: lambda f: f[1] >= least),
                     FeatureCollection=lambda _name: Outlines(list(FOOTPRINTS)))
COUNTED_YEARS = []                                      # the radius each yearly count was asked for
S.init_ee = lambda: EE
S.yearly = lambda ee, lat, lon, radius_m: (COUNTED_YEARS.append(radius_m), list(YEARS))[1]


# ------------------------------------------------------------------ the database, new for every check
def run(sql, args=None, one=False):
    with psycopg.connect(DSN, autocommit=True) as con:
        cur = con.execute(sql, args)
        rows = cur.fetchall() if cur.description else []
        return rows[0][0] if one else rows


def drop():
    with psycopg.connect(url, autocommit=True) as con:
        con.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")


def fresh():
    drop()
    with psycopg.connect(url, autocommit=True) as con:
        con.execute("CREATE EXTENSION IF NOT EXISTS postgis")
        con.execute(f"CREATE SCHEMA {SCHEMA}")
        for t in ("sensors", "readings"):
            con.execute(f"CREATE TABLE {SCHEMA}.{t} (LIKE public.{t} INCLUDING ALL)")
    COUNTED_YEARS.clear()


# The tables as the pack made them until 25 Dec 2026: a node that updates has these, and what one circle put in them.
TABLES_BEFORE = """
CREATE TABLE place_features (osm_id BIGINT PRIMARY KEY, osm_type TEXT NOT NULL, kind TEXT NOT NULL, category TEXT, name TEXT,
  tags JSONB NOT NULL, geom geometry(Geometry, 4326) NOT NULL, fetched_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX place_features_geom ON place_features USING GIST (geom);
CREATE INDEX place_features_kind ON place_features (kind);
CREATE TABLE place_runs (run_at TIMESTAMPTZ PRIMARY KEY, radius_m INT NOT NULL, n_features INT NOT NULL, source TEXT NOT NULL,
  lat DOUBLE PRECISION, lon DOUBLE PRECISION);
CREATE TABLE place_buildings_sat (id BIGSERIAL PRIMARY KEY, source TEXT NOT NULL, confidence REAL, area_m2 REAL,
  geom geometry(Geometry, 4326) NOT NULL, fetched_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX place_buildings_sat_geom ON place_buildings_sat USING GIST (geom);
CREATE TABLE place_yearly (year INT PRIMARY KEY, buildings REAL, height_m REAL, fetched_at TIMESTAMPTZ DEFAULT now());
"""


def before(radius):
    """A node that fetched one circle a day ago, before the update."""
    fresh()
    with psycopg.connect(DSN) as con, con.cursor() as cur:
        cur.execute(TABLES_BEFORE)
        rows = 0
        for kind, i, tags, _, el in elements(radius):
            if set(tags) & {"building", "shop", "amenity", "tourism", "highway", "leisure", "landuse", "natural"}:
                el = {"type": kind, "id": i, **el}
                g = A._geojson(el)
                k = A._kind(tags, g)
                cur.execute("INSERT INTO place_features (osm_id, osm_type, kind, category, name, tags, geom, fetched_at) VALUES (%s,%s,%s,%s,%s,%s, "
                            "ST_SetSRID(ST_GeomFromGeoJSON(%s),4326), now() - interval '1 day') ON CONFLICT DO NOTHING",
                            (i if kind == "node" else i * 10 + (1 if kind == "way" else 2), kind, k, A._category(tags) if k in ("poi", "building") else None,
                             tags.get("name"), Jsonb(tags), json.dumps(g)))
                rows += cur.rowcount
        cur.execute("INSERT INTO place_runs (run_at, radius_m, n_features, source, lat, lon) VALUES (now() - interval '1 day', %s, %s, 'overpass', %s, %s)", (radius, rows, LAT, LON))
        for f in Outlines(FOOTPRINTS).filterBounds(Area(lambda x, y: math.hypot(x, y) <= radius)).filter(lambda f: f[1] >= 0.65).getInfo()["features"]:
            cur.execute("INSERT INTO place_buildings_sat (source, confidence, area_m2, geom) VALUES ('open_buildings_v3', %s, %s, ST_SetSRID(ST_GeomFromGeoJSON(%s),4326))",
                        (f["properties"]["confidence"], f["properties"]["area_in_meters"], json.dumps(f["geometry"])))
        cur.executemany("INSERT INTO place_yearly (year, buildings, height_m) VALUES (%s,%s,%s)", YEARS)


# ------------------------------------------------------------------ what the node does
def poll(radius=None, overpass=None):
    """One poll of the pack: (its figures, its sensor, how many times it asked Overpass)."""
    hc = overpass or Overpass()
    if radius is None:
        os.environ.pop("PLACE_RADIUS_M", None)
    else:
        os.environ["PLACE_RADIUS_M"] = str(radius)
    asked = len(hc.asked)
    (sensor,), readings = A.fetch(hc)
    return {m: v for _, _, m, v in readings if not m.endswith("_yearly")}, sensor, len(hc.asked) - asked


def same(got, want):
    assert got.keys() == want.keys(), (sorted(got.keys() ^ want.keys()))
    off = {k: (got[k], want[k]) for k in want if not math.isclose(got[k], want[k], rel_tol=1e-9, abs_tol=1e-9)}
    assert not off, off


def names():
    return {n for (n,) in run("SELECT name FROM place_features WHERE name IS NOT NULL")}


def drawn():
    """What the dashboard's plan is given."""
    fc = geo.place_geojson(kinds="building,poi,green,road,other,sat", tolerance=0.000001)
    assert "error" not in fc["diag"], fc["diag"]
    # the rows it says it holds are the ones it draws from, so the answer never mentions the shapes past the count
    for t in ("place_features", "place_buildings_sat"):
        held = [c for (c,) in run(f"SELECT coalesce((to_jsonb(x)->>'counted')::boolean, TRUE) FROM {t} x")]
        assert fc["diag"]["rows"][t] == sum(held), (t, fc["diag"]["rows"][t], sum(held), len(held))
    return sorted((f["properties"]["kind"], f["properties"].get("name") or "", json.dumps(f["geometry"])) for f in fc["features"])


def script(name, *lines, overpass=None):
    """One of the pack's own scripts, as `planetai run place …` runs it: what it printed."""
    said, was = io.StringIO(), httpx.Client
    httpx.Client = overpass or Overpass()
    try:
        with contextlib.redirect_stdout(said):
            runpy.run_path(str(PACK / name), run_name="__main__")
    finally:
        httpx.Client = was
    for line in lines:
        assert line in said.getvalue(), (line, said.getvalue())
    return said.getvalue()


def gaps():
    """The figures of `planetai run place gaps`: every line of the briefing under its title."""
    with tempfile.TemporaryDirectory() as out:
        p = subprocess.run([sys.executable, str(PACK / "gaps.py")], env={**os.environ, "PACK_OUT": out}, capture_output=True, text=True, timeout=120)
        assert p.returncode == 0, p.stderr[-400:]
        return Path(out, "place-gaps.md").read_text().split("OpenStreetMap against", 1)[1]


def wall_radius():
    with psycopg.connect(DSN, row_factory=dict_row) as con:
        return wall._inner_m(HOME, con.execute(wall._RUN).fetchone())


# ------------------------------------------------------------------ the checks
CHECKS = []


def check(f):
    CHECKS.append(f)
    return f


@check
def what_stands_at_1100_m_is_stored():
    """a feature at 1100 m is stored, and the run says how far it fetched"""
    fresh()
    poll()
    assert {"Warung Out", "School Out", "Clothes Out"} <= names(), names()
    assert "Warung Far" not in names(), "outside both circles"
    kinds = dict(run("SELECT kind, count(*) FROM place_features WHERE osm_id IN (6011, 6021, 6101, 6201, 6301, 8012) GROUP BY kind"))
    assert kinds == {"building": 3, "green": 1, "road": 1, "other": 1}, kinds
    assert run("SELECT count(*) FROM place_buildings_sat", one=True) == 14, "seven footprints in the counting circle, seven round it"
    assert run("SELECT radius_m FROM place_runs", one=True) == SHAPES


PAST_1200 = "ST_Distance(geom::geography, ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography) > 1200"


@check
def what_stands_past_1200_m_is_stored_and_not_counted():
    """what stands between 1200 and 1500 m is stored, of every kind, and none of it is counted"""
    fresh()
    got, _, _ = poll()
    assert {"Canteen Out", "College Out", "Market Out"} <= names(), names()
    kinds = dict(run(f"SELECT kind, count(*) FROM place_features WHERE {PAST_1200} GROUP BY kind", (LON, LAT)))
    assert kinds == {"building": 2, "poi": 4, "green": 1, "road": 1, "other": 1}, kinds
    assert run(f"SELECT count(*) FROM place_buildings_sat WHERE {PAST_1200}", (LON, LAT), one=True) == 3
    for t in ("place_features", "place_buildings_sat"):
        assert run(f"SELECT count(*) FROM {t} WHERE counted AND {PAST_1200}", (LON, LAT), one=True) == 0, t
    same(got, FIGURES)


@check
def a_node_that_fetched_1200_m_fetches_once():
    """a node whose shapes reach 1200 m fetches once more, at its next poll, says why, and nothing it says moves"""
    fresh()
    now, A.SHAPES_M = A.SHAPES_M, 1200
    try:
        first, sensor, asked = poll()
        assert asked == 1 and "Canteen Out" not in names() and run("SELECT radius_m FROM place_runs", one=True) == 1200
    finally:
        A.SHAPES_M = now
    same(first, FIGURES)
    want = drawn(), gaps(), wall_radius()
    said = io.StringIO()
    ear = logging.StreamHandler(said)
    A.log.addHandler(ear)
    level = A.log.level
    A.log.setLevel(logging.INFO)
    try:
        got, after, asked = poll()
    finally:
        A.log.removeHandler(ear)
        A.log.setLevel(level)
    assert asked == 1 and "refreshing (shapes from 1200 to 1500 m)" in said.getvalue(), (asked, said.getvalue())
    same(got, first)
    assert (drawn(), gaps(), wall_radius()) == want
    assert (after["name"], after["meta"]["features"], after["meta"]["radius_m"]) == (sensor["name"], sensor["meta"]["features"], sensor["meta"]["radius_m"])
    assert "Canteen Out" in names() and run("SELECT count(*) FROM place_buildings_sat", one=True) == 14
    got, _, asked = poll()
    assert asked == 0, "asked Overpass again"
    same(got, FIGURES)


@check
def the_shapes_are_not_refused_before_the_count():
    """where buildings stand as close as the counting circle can take in one answer, the ones round it still arrive"""
    global GIVEN
    town = [(box(x - 1, y - 1, x + 1, y + 1), 0.9, False) for x in range(-1550, 1600, 100) for y in range(-1550, 1600, 100)]
    near = {r: [f for f in town if distance(f[0]) <= r] for r in (RADIUS, SHAPES)}
    fresh()
    kept, FOOTPRINTS[:] = list(FOOTPRINTS), town
    GIVEN = max(sum(1 for f in near[RADIUS] if (f[0][0][0] > 0, f[0][0][1] > 0) == side) for side in ((a, b) for a in (0, 1) for b in (0, 1)))
    try:
        got, _, _ = poll()
        assert got.get("sat_buildings") == len(near[RADIUS]), (GIVEN, got.get("sat_buildings"), len(near[RADIUS]))
        assert run("SELECT count(*) FROM place_buildings_sat", one=True) == len(near[SHAPES])
    finally:
        GIVEN, FOOTPRINTS[:] = 5000, kept


@check
def every_figure_stays():
    """every figure is what one circle of 1000 m gave, and so is the sensor that carries them"""
    fresh()
    got, sensor, _ = poll()
    same(got, FIGURES)
    assert sensor["name"] == "Around here, 1000 m" and sensor["meta"]["radius_m"] == RADIUS, sensor
    assert sensor["meta"]["features"] == PLACED, sensor["meta"]["features"]
    assert run("SELECT n_features FROM place_runs", one=True) == PLACED
    assert COUNTED_YEARS == [RADIUS], ("the yearly count is made in the counting circle", COUNTED_YEARS)
    yearly = [(m, v) for _, _, m, v in A.fetch(Overpass())[1] if m.endswith("_yearly")]
    assert yearly == [("sat_buildings_yearly", 8.0), ("sat_height_m_yearly", 5.0), ("sat_buildings_yearly", 9.0), ("sat_height_m_yearly", 5.5)], yearly


@check
def a_node_set_to_1000_gets_the_shapes_too():
    """PLACE_RADIUS_M=1000 written in .env changes nothing: the same figures, the same shapes"""
    fresh()
    got, _, _ = poll(1000)
    same(got, FIGURES)
    assert "Warung Out" in names() and run("SELECT radius_m FROM place_runs", one=True) == SHAPES


@check
def a_wider_radius_is_kept_for_both():
    """a node set to 2000 m fetches and counts 2000 m, and asks for one circle"""
    fresh()
    hc = Overpass()
    got, sensor, _ = poll(2000, hc)
    assert run("SELECT radius_m FROM place_runs", one=True) == 2000 and sensor["meta"]["radius_m"] == 2000
    assert "Warung Far" in names()
    assert got["buildings"] == FIGURES["buildings"] + 6 and got["poi_food"] == FIGURES["poi_food"] + 3, got
    assert got["sat_buildings"] == 15 and COUNTED_YEARS == [2000], (got["sat_buildings"], COUNTED_YEARS)
    assert sensor["meta"]["features"] == run("SELECT count(*) FROM place_features", one=True)
    assert set(re.findall(r"around:(\d+)", hc.asked[0])) == {"2000"} and hc.asked[0].count("out ") == 1, hc.asked[0]
    assert drawn() and len([1 for k, _, _ in drawn() if k == "building"]) == got["buildings"]


@check
def a_smaller_radius_counts_less_and_draws_as_far():
    """a node set to 300 m counts 300 m and still has the shapes to 1500"""
    fresh()
    got, sensor, _ = poll(300)
    assert got["buildings"] == 4 and got["poi_food"] == 1 and got["poi_education"] == 0, got
    assert got["sat_buildings"] == 4 and COUNTED_YEARS == [300], (got["sat_buildings"], COUNTED_YEARS)
    assert sensor["name"] == "Around here, 300 m" and "Warung Out" in names()
    assert run("SELECT radius_m FROM place_runs", one=True) == SHAPES


@check
def a_restart_does_not_fetch():
    """a restart does not fetch again, whatever the radius, and says the same"""
    for radius in (None, 1000, 1200, 1500, 2000, 300):
        fresh()
        first, _, asked = poll(radius)
        assert asked == 1, asked
        again, _, asked = poll(radius)
        assert asked == 0, (radius, "asked Overpass again")
        same(again, first)
    fresh()
    poll()
    assert poll(1000)[2] == 0, "writing the default in .env is no change"


@check
def a_new_radius_fetches():
    """a node that changes its radius fetches once more, and only once"""
    fresh()
    poll()
    for radius in (2000, 1500, 1200, 1000, 300):
        got, sensor, asked = poll(radius)
        assert asked == 1 and sensor["meta"]["radius_m"] == radius, (radius, asked)
        assert poll(radius)[2] == 0, (radius, "asked twice")
    same(poll(1000)[0], FIGURES)


@check
def a_node_from_before_fetches_once():
    """a node from before the update fetches once, at its next poll, and no figure moves"""
    before(1000)
    got, _, asked = poll(1000)
    assert asked == 1, asked
    same(got, FIGURES)
    assert "Warung Out" in names() and run("SELECT count(*) FROM place_buildings_sat", one=True) == 14
    got, _, asked = poll(1000)
    assert asked == 0, "asked Overpass again"
    same(got, FIGURES)
    fresh()
    want, _, _ = poll(1200)
    before(1200)                                       # one that counts 1200 m gets the shapes too, and says the same
    got, _, asked = poll(1200)
    assert asked == 1, asked
    same(got, want)
    before(1500)                                       # its circle is wide enough already, and it is the one it counts
    first, _, asked = poll(1500)
    assert asked == 0, "nothing to widen"
    before(1500)
    got, _, asked = poll(1000)                         # and one that comes down to 1000 counts 1000
    assert asked == 1 and first["buildings"] > got["buildings"], (asked, first["buildings"], got["buildings"])
    same(got, FIGURES)


@check
def nothing_breaks_in_between():
    """between the update and that fetch, and while Overpass is out, everything answers as before"""
    fresh()
    poll(1000)
    want = drawn(), gaps(), wall_radius()
    before(1000)
    assert (drawn(), wall_radius()) == (want[0], want[2]), "before the pack has touched its tables"
    assert gaps() == want[1]
    before(1000)
    was = run("SELECT * FROM place_runs"), run("SELECT osm_id FROM place_features ORDER BY 1"), run("SELECT id FROM place_buildings_sat ORDER BY 1")
    for hc in (Overpass(down=True), Overpass(remark="runtime error: Query timed out in \"query\" at line 14 after 91 seconds.")):
        try:
            poll(1000, hc)
            raise AssertionError("an answer that failed was taken")
        except (httpx.HTTPError, RuntimeError):
            pass
        assert was == ([r[:6] for r in run("SELECT run_at, radius_m, n_features, source, lat, lon FROM place_runs")],
                       run("SELECT osm_id FROM place_features ORDER BY 1"), run("SELECT id FROM place_buildings_sat ORDER BY 1")), "what was stored changed"
        assert (drawn(), gaps(), wall_radius()) == want
    got, _, asked = poll(1000)
    assert asked == 1
    same(got, FIGURES)
    assert (drawn(), gaps(), wall_radius()) == want


@check
def readers_keep_to_the_counting_circle():
    """the plan, the mapping briefing and the wall answer for the counting circle"""
    fresh()
    poll()
    kinds = [k for k, _, _ in drawn()]
    assert not [n for _, n, _ in drawn() if n.endswith(" Out")], "drawn past the kilometre"
    assert (kinds.count("building"), kinds.count("sat")) == (FIGURES["buildings"], 3), kinds
    said = gaps()
    assert "sees about **7** (confidence ≥ 0.65, mean 0.77); the map has **5**. About **3** satellite footprints" in said, said
    assert "2 of the mapped buildings are just" in said and " Out" not in said, said
    assert wall_radius() == int(RADIUS - wall.circum_m(HOME)), wall_radius()


@check
def one_number_two_things():
    """a building in the circle is not lost to a shop outside it that is stored under the same number"""
    fresh()
    NODES[5001] = (1010, 300, {"shop": "bakery"})      # way 500 is stored as 5001 too
    try:
        got, _, _ = poll()
    finally:
        del NODES[5001]
    assert run("SELECT osm_type, kind FROM place_features WHERE osm_id = 5001") == [("way", "building")]
    same(got, FIGURES)


@check
def the_pack_s_own_scripts():
    """`planetai run place refresh` and `verify` fetch both circles and speak of the one they count"""
    os.environ["PLACE_RADIUS_M"] = "1000"
    fresh()
    script("refresh.py", f"place: {PLACED} features")
    assert poll(1000)[2] == 0, "the poll after a forced refresh asked again"
    same(poll(1000)[0], FIGURES)
    S.yearly = lambda ee, lat, lon, radius_m: [(2023, 7.0, 5.0)] if radius_m == RADIUS else [(2023, 7000.0, 5.0)]
    try:
        for start in (fresh, lambda: before(1000), lambda: (fresh(), poll(1000))):
            start()
            script("verify.py", "✓ 2:", f"✓ 3: OpenStreetMap: {PLACED} features within 1000 m", "✓ 5: Open Buildings V3: 7 footprints, mean confidence 0.77", "✓ 6:")
            assert poll(1000)[2] == 0
    finally:
        S.yearly = lambda ee, lat, lon, radius_m: (COUNTED_YEARS.append(radius_m), list(YEARS))[1]


if __name__ == "__main__":
    atexit.register(drop)
    failed = 0
    for f in CHECKS:
        try:
            f()
            print(f"  {f.__doc__}")
        except Exception as e:  # noqa: BLE001
            failed += 1
            at = traceback.extract_tb(e.__traceback__)[-1]
            print(f"  FAILED {f.__name__}: {type(e).__name__} at {Path(at.filename).name}:{at.lineno}: {str(e)[:600]}")
    if failed:
        sys.exit(f"{failed} of {len(CHECKS)} checks failed")
