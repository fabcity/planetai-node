"""What the map lacks round the node: `planetai run place gaps` and GET /place/gaps give the same figures.

The place is made up, in the open sea. The command's file holds no coordinate and the route is closed to a stranger.
Needs a Postgres with init.sql applied, at RHO_PG_URL; without it the suite skips. One transaction, rolled back.
Run: RHO_PG_URL=postgresql://planetai:x@127.0.0.1:5432/planetai PYTHONPATH=app PACKS_DIR=packs python3 tests/test_place_lacks_pg.py
"""
import contextlib
import io
import json
import logging
import math
import os
import re
import runpy
import sys
import tempfile
import time

url = os.getenv("RHO_PG_URL")
if not url:
    print("  - what the map lacks skipped (set RHO_PG_URL to a Postgres with init.sql applied)")
    sys.exit(0)
LAT, LON = -34.21137, -23.77713
OUT = tempfile.mkdtemp()
os.environ.update(NODE_LAT=str(LAT), NODE_LON=str(LON), NODE_NAME="test-node", PACK_OUT=OUT, PACKS_DIR="packs",
                  ADMIN_TOKEN="test-admin", SHARE_LEVEL="off")
os.environ.pop("PLACE_RADIUS_M", None)
os.environ.setdefault("DATABASE_URL", url)
sys.path.insert(0, "app")
import psycopg                         # noqa: E402
from psycopg.rows import dict_row      # noqa: E402
import settings                        # noqa: E402
settings._cache = {"at": time.time() + 1e9, "rows": {}}
import db                              # noqa: E402
import main                            # noqa: E402
import packs                           # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

logging.getLogger().handlers = []
con = psycopg.connect(url, row_factory=dict_row)
cur = con.cursor()
cur.execute("DROP TABLE IF EXISTS place_features, place_buildings_sat, place_runs")      # in this transaction only
db.db = lambda: contextlib.nullcontext(con)
client = TestClient(main.app)
TOKEN = {"Authorization": "Bearer test-admin"}
KEYS = ["map", "satellite", "only_satellite", "untyped", "no_hours", "unnamed_places", "unnamed_roads", "empty",
        "map_at", "satellite_at"]


def route():
    got = client.get("/place/gaps", headers=TOKEN)
    assert got.status_code == 200, got.status_code
    return got.json()


class Same:
    """The test's own transaction, handed to the command as its connection."""
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def cursor(self):
        return con.cursor(row_factory=psycopg.rows.tuple_row)

    def commit(self):
        pass


def command() -> tuple[str, str]:
    """What `planetai run place gaps` prints, and what it writes."""
    real, psycopg.connect = psycopg.connect, lambda *a, **k: Same()
    said = io.StringIO()
    try:
        with contextlib.redirect_stdout(said):
            runpy.run_path("packs/place/gaps.py", run_name="__main__")
    finally:
        psycopg.connect = real
    with open(os.path.join(OUT, "place-gaps.md")) as f:
        return said.getvalue(), f.read()


# ---------------------------------------------------------------- a node with no map
none = route()
assert list(none) == KEYS and all(none[k] is None for k in KEYS if k != "empty") and none["empty"] == [], none

# ---------------------------------------------------------------- a map, and no satellite table
cur.execute(packs.module("place", on_only=False).DDL)
# fetched, and nothing there: that is nought, and before any fetch it is not known
assert route() == none, "tables with nothing fetched into them"
cur.execute("SAVEPOINT blank")
cur.execute("INSERT INTO place_runs (run_at, radius_m, n_features, source, lat, lon) VALUES "
            "(now(), 1000, 0, 'overpass', %s, %s)", (LAT, LON))
blank = route()
assert blank["map_at"] and [blank[k] for k in ("map", "untyped", "no_hours", "unnamed_places", "unnamed_roads")] == [0] * 5, blank
assert len(blank["empty"]) == 8, blank["empty"]
cur.execute("ROLLBACK TO SAVEPOINT blank")
N = [0]


def add(kind, x, y, name=None, category=None, counted=True, **tags):
    """A thing x metres east and y north of the node: a 10 m square for a building, a line for a road."""
    N[0] += 1
    lon = LON + x / (111195 * math.cos(math.radians(LAT)))
    lat = LAT + y / 111195
    d = 5 / 111195
    g = {"type": "Polygon", "coordinates": [[[lon - d, lat - d], [lon + d, lat - d], [lon + d, lat + d],
                                             [lon - d, lat + d], [lon - d, lat - d]]]} if kind == "building" else \
        {"type": "LineString", "coordinates": [[lon, lat], [lon + 4 * d, lat]]} if kind == "road" else \
        {"type": "Point", "coordinates": [lon, lat]}
    cur.execute("INSERT INTO place_features (osm_id, osm_type, kind, category, name, tags, geom, counted) VALUES "
                "(%s, 'way', %s, %s, %s, %s, ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326), %s)",
                (N[0], kind, category, name, json.dumps(tags), json.dumps(g), counted))


for i in range(5):
    add("building", i * 40, 0, building="yes")
add("building", 0, 100, building="yes")
add("building", 40, 100, building="house")
add("building", 80, 100, building="house")
add("building", 120, 100, category="education", building="school")     # a school with no point of its own
add("building", 3000, 0, counted=False, building="yes")                 # outside the circle
for i in range(3):
    add("poi", i * 20, 200, name=f"warung {i}", category="food", amenity="cafe")
add("poi", 0, 220, name="pharmacy one", category="health", amenity="pharmacy", opening_hours="24/7")
for i in range(2):
    add("poi", i * 20, 240, category="market", amenity="marketplace")
for i in range(5):
    add("road", i * 60, 300, highway="residential")
add("road", 0, 320, highway="footway")
add("road", 0, 340, name="Jalan One", highway="residential")

got = route()
assert list(got) == KEYS
assert got["satellite"] is None and got["only_satellite"] is None and got["satellite_at"] is None, "never 0"
assert (got["map"], got["untyped"], got["no_hours"], got["unnamed_places"], got["unnamed_roads"]) == (9, 6, 3, 2, 5), got
assert got["empty"] == ["shops", "worship", "services", "staying"], got["empty"]
assert got["map_at"] and re.fullmatch(r"\d{4}-\d{2}-\d{2}", got["map_at"])
said, wrote = command()
assert "No satellite footprints yet" in wrote and "**9**" in wrote

# ---------------------------------------------------------------- the satellite: seven, four of them not on the map
cur.execute(packs.module("place", "satellite", on_only=False).DDL)
for i in range(7):
    x, y = (i * 40, 0) if i < 3 else (i * 40, -200)
    lon, lat, d = LON + x / (111195 * math.cos(math.radians(LAT))), LAT + y / 111195, 5 / 111195
    cur.execute("INSERT INTO place_buildings_sat (source, confidence, area_m2, geom) VALUES "
                "('open_buildings_v3', 0.9, 100, ST_MakeEnvelope(%s, %s, %s, %s, 4326))", (lon - d, lat - d, lon + d, lat + d))

got = route()
assert (got["map"], got["satellite"], got["only_satellite"]) == (9, 7, 4), got
assert got["satellite_at"]
said, wrote = command()


def figure(pattern):
    found = re.search(pattern, wrote)
    assert found, pattern
    return int(found.group(1).replace(",", ""))


assert figure(r"sees about \*\*([\d,]+)\*\*") == got["satellite"]
assert figure(r"the map has \*\*([\d,]+)\*\*") == got["map"]
assert figure(r"About \*\*([\d,]+)\*\* satellite footprints") == got["only_satellite"]
assert figure(r"([\d,]+) of the mapped buildings") == got["untyped"]
assert figure(r"without opening hours:\*\* (\d+)") == got["no_hours"]
assert figure(r"Unnamed places: (\d+)") == got["unnamed_places"]
assert figure(r"should have names: (\d+)") == got["unnamed_roads"]
assert "Nothing on the map at all:** retail, worship, services, lodging." in wrote
assert "- warung 0" in wrote

# ---------------------------------------------------------------- the command says nothing about where
for text in (said, wrote):
    for number in re.findall(r"-?\d+\.\d+", text):
        assert not any(abs(abs(float(number)) - abs(v)) < 0.05 for v in (LAT, LON)), "a coordinate"

# footprints that came without a confidence are still counted, with no mean to give
cur.execute("SAVEPOINT unsure")
cur.execute("UPDATE place_buildings_sat SET confidence = NULL")
printed, written = command()
assert "satellite footprints" in printed and "The satellite sees about" in written and "mean" not in written, written
cur.execute("ROLLBACK TO SAVEPOINT unsure")

# ---------------------------------------------------------------- a stranger gets nothing, at any sharing level
for level in ("off", "open"):
    os.environ["SHARE_LEVEL"] = level
    settings._cache = {"at": time.time() + 1e9, "rows": {}}
    refused = client.get("/place/gaps")
    assert refused.status_code in (401, 403), f"a stranger got {refused.status_code} at SHARE_LEVEL={level}"
    assert "untyped" not in refused.text
con.rollback()
print("test_place_lacks_pg ok")
