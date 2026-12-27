"""POST /report/write on a real database: written on demand, sent to nobody, no copy kept.

The table of sent reports does not grow, no message and no pack event leaves, a reader without the household's token
gets nothing, each kind of node writes its own report and no other, and without the rooms no room name and no figure
from inside is anywhere in the answer. Needs a Postgres with init.sql applied, at RHO_PG_URL (CI's lint job starts
one); without it the suite skips. One transaction, rolled back: nothing stays. The place, the sensors and the figures
are all made up.
Run: RHO_PG_URL=postgresql://planetai:x@127.0.0.1:5432/planetai PYTHONPATH=app PACKS_DIR=packs python3 tests/test_report_write_pg.py
"""
import os
import sys
import time

url = os.getenv("RHO_PG_URL")
if not url:
    print("  - a report written on demand on a real database skipped (set RHO_PG_URL to a Postgres with init.sql applied)")
    sys.exit(0)
import json  # noqa: E402
import re  # noqa: E402
import tempfile  # noqa: E402
import threading  # noqa: E402
import types  # noqa: E402
from contextlib import nullcontext  # noqa: E402
from pathlib import Path  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
LAT, LON = -33.012345, -140.067891                     # open ocean; nobody lives there
TOKEN = "zz-made-up-household-token"
os.environ.setdefault("DATABASE_URL", url)
os.environ.update(PACKS_DIR=str(ROOT / "packs"), PACK_OUT=tempfile.mkdtemp(), NODE_KIND="home", NODE_TZ="Etc/UTC",
                  NODE_NAME="zz test node", ADMIN_TOKEN=TOKEN)
os.environ.pop("NODE_LAT", None)                       # first, a node that was never given its place
os.environ.pop("NODE_LON", None)
import h3  # noqa: E402
import psycopg  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from psycopg.rows import dict_row  # noqa: E402

import settings  # noqa: E402
ROWS: dict = {}
settings._cache = {"at": time.time() + 1e9, "rows": ROWS}
import events_wire  # noqa: E402
import index  # noqa: E402
import main  # noqa: E402
import packs  # noqa: E402
import written  # noqa: E402
from issues import api as issues_api  # noqa: E402

con = psycopg.connect(url, row_factory=dict_row)
cur = con.cursor()
main.db = lambda: nullcontext(con)                     # the routes read inside this transaction
sent: list = []                                        # a message or a pack event that would have left the node
main.notify = lambda *a, **k: sent.append("notify")
packs.emit = lambda *a, **k: sent.append("emit")
client = TestClient(main.app)
AUTH = {"Authorization": f"Bearer {TOKEN}"}
bad = 0


def check(ok, what):
    global bad
    bad += 0 if ok else 1
    print(f"  {'' if ok else 'x '}{what}")


def write(body=None, headers=AUTH):
    return client.post("/report/write", json=body if body is not None else {}, headers=headers)


def report(body=None) -> dict:
    r = write(body)
    assert r.status_code == 200, f"the report did not come out: {r.status_code}"
    return r.json()


def count() -> int:
    cur.execute("SELECT count(*) AS n FROM reports")
    return cur.fetchone()["n"]


def settle():
    for t in threading.enumerate():
        if t.name == "report-send":
            t.join(5)


# a node switched on an hour ago: nothing read, no place given
r = report()
check(r["schema"] == "report-v1" and r["layers"] and r["where"]["cells"] == 0,
      "a node with no place and nothing read still writes its report")

os.environ.update(NODE_LAT=str(LAT), NODE_LON=str(LON))
INDOOR, ROOM, YARD = "zz-indoor-probe-9931", "zzatticroom", "zz-yard-probe-5521"
for sid, name, indoor in ((INDOOR, ROOM, True), (YARD, "zz gatepost", False)):
    cur.execute("INSERT INTO sensors (sensor_id, source, name, lat, lon, kind, indoor, local, cadence) "
                "VALUES (%s, 'zz-src', %s, %s, %s, 'sensor', %s, TRUE, 'PT1H')", (sid, name, LAT, LON, indoor))
for sid, value, ago in ((INDOOR, 777, "4 minutes"), (YARD, 137, "5 minutes")):
    cur.execute("INSERT INTO readings (ts, sensor_id, metric, value) VALUES (now() - %s::interval, %s, 'pm25', %s)",
                (ago, sid, value))


def said(r: dict) -> str:
    return json.dumps(r, ensure_ascii=False)


def gives_nothing_away(r: dict) -> bool:
    text = said(r)
    return not any(x in text for x in (INDOOR, YARD, str(LAT)[:7], str(LON)[:8])) and not re.search(r"\b8[0-9a-f]{14}\b", text)


# somebody answered an alert: the report is printed and left around, so it never names them
WHO = "zz-wayan-4417"
cur.execute("INSERT INTO alert_events (issue, kind, level, opened_at, last_seen_at, rooms) "
            "VALUES ('air', 'level', 'act', now() - interval '30 minutes', now(), %s) RETURNING id", ([ROOM],))
EVENT = cur.fetchone()["id"]
cur.execute("INSERT INTO actions (event_id, stage, actor, note) VALUES (%s, 'acknowledged', %s, %s)", (EVENT, WHO, WHO))
os.environ["ALERT_ENGINE"] = "events"      # the engine under which the page's sentence says who answered
for body in ({}, {"rooms": False}, {"lang": "id"}):
    r = report(body)
    check(WHO not in said(r), f"who answered is in no report ({body or 'with the rooms'})")
del os.environ["ALERT_ENGINE"]

# sent to nobody, and no copy kept
before = count()
first, second = report(), report()
settle()
check(count() == before, "the table of sent reports does not grow, however often it is written")
check(sent == [], "no message and no pack event leaves the node")
check(not any("report-v1" in p.read_text(errors="ignore") for p in Path(os.environ["PACK_OUT"]).rglob("*") if p.is_file()),
      "no copy is kept in the node's folder either")
check(first["kind"] == "home" and first["rooms"] is True and first["lang"] == "en" and first["where"]["cells"] >= 1
      and first["text"] and second["schema"] == "report-v1", "a house gets the house's report, with its rooms")
check("137" in said(first) and "777" in said(first), "it has the figure from the yard and the one from inside")
check(gives_nothing_away(first), "no sensor id, coordinate or cell id is in it")
check(not re.search(r"\d\d:\d\d:\d\d\.\d", said(first)), "every time in it is kept to the second")

# without the rooms
r = report({"rooms": False})
check(r["rooms"] is False and ROOM not in said(r) and "777" not in said(r) and "137" in said(r),
      "without the rooms, no room name and nothing from inside is anywhere in the answer")
check(gives_nothing_away(r), "no sensor id, coordinate or cell id either")
r = report({"rooms": "no"})
check(r["rooms"] is False and "777" not in said(r), "anything but a plain yes leaves the rooms out")
r = report({"rooms": False})
check(any(x["key"] == "air" and x["line"] for x in r["layers"]), "the air keeps the street's own sentence without the rooms")
# a figure a layer picks up from whichever sensor sent it last: the one indoors is not asked for
cur.execute("INSERT INTO readings (ts, sensor_id, metric, value) VALUES (now(), %s, 'fc_wind_speed', 8123)", (INDOOR,))
check("8123" in said(report()), "a layer can show a reading that came from inside")
check("8123" not in said(report({"rooms": False})), "and never without the rooms")
cur.execute("DELETE FROM readings WHERE metric = 'fc_wind_speed' AND sensor_id = %s", (INDOOR,))

# A reading the household marked private: their own report has it, one that can be passed on never does.
cur.execute("INSERT INTO channel_roles (source, metric, role, declared_by) VALUES ('zz-src', 'pm25', 'private', 'test')")
check("137" in said(report()), "the house's own report still has a reading marked private")
r = report({"rooms": False})
check("137" not in said(r) and "777" not in said(r), "and a report that can be passed on has none of it")
cur.execute("DELETE FROM channel_roles WHERE source = 'zz-src'")

# The satellite's numbers for the household's own square would point at the house. A report that can be passed on
# carries the public square's, as a reader without the token gets on the page. Two made-up shares stand for the two.
kept = issues_api._earth
issues_api._earth = lambda public=True: {"latest": {"share_over_threshold": 0.111 if public else 0.444,
                                                    "year_a": 2024, "year_b": 2025, "threshold": 0.2}, "changes": []}
own, passed_on = said(report()), said(report({"rooms": False}))
check("44.4" in own, "the house's own report has the satellite's figure for its own square")
check("44.4" not in passed_on and "11.1" in passed_on, "without the rooms it has the public square's figure only")

# the language
check(report({"lang": "id"})["lang"] == "id", "Indonesian when it is asked for")
check(report({"lang": "fr"})["lang"] == "en", "English for a language the report is not written in")
ROWS["ALERT_LOCALE"] = "es"
check(report()["lang"] == "en", "a node that speaks Spanish gets English until the report speaks Spanish")
ROWS["ALERT_LOCALE"] = "id"
check(report()["lang"] == "id", "left out, the report is in the node's own language")
ROWS.pop("ALERT_LOCALE")
asked, live = [], events_wire.live
events_wire.live = lambda cur, decl, locale, now, **kw: (asked.append(locale), live(cur, decl, locale, now, **kw))[1]
report({"lang": "id"})
events_wire.live = live
check("id" in asked, "what the node is asking about is read in the report's language")

# one report for each kind of node
r = write({"kind": "community"})
check(r.status_code == 409 and r.json()["detail"].endswith("."), "a house is not asked for a community's report")
check(report({"kind": "home"})["kind"] == "home", "naming the node's own kind changes nothing")

# the household's alone
bare = FastAPI()
bare.include_router(written.router)
check(TestClient(bare).post("/report/write", json={}).status_code == 401, "without the household's token, 401")
check(TestClient(bare).post("/report/write", json={}, headers={"Authorization": "Bearer zz-wrong"}).status_code == 401,
      "and the same for a wrong one")
for level in ("off", "open"):
    ROWS["SHARE_LEVEL"] = level
    r = write(headers={})
    check(r.status_code in (401, 403) and "report-v1" not in r.text, f"on the node, a stranger gets nothing at SHARE_LEVEL={level}")
ROWS.pop("SHARE_LEVEL")


# the drawing of the place, from the cut to the cells, when the node has it
class Cut(dict):
    reached = None


def cut(cur, fr, shape):
    if shape == "roads":
        cur.execute("SELECT zz_no_such_column")        # one shape that cannot be cut
    return Cut(schema="frame-v0", shape=shape, unit="m", cells=len(fr), outline=[[[0, 0], [9, 0], [0, 9], [0, 0]]],
               polygons=[], lines=[], note={"en": "zz"}, credit="zz made-up map credit")


real = sys.modules.get("frame")
sys.modules["frame"] = types.SimpleNamespace(SHAPES=("roads", "buildings"), frame=lambda home, cells: cells, cut=cut)
r = report()
if real is None:
    del sys.modules["frame"]
else:
    sys.modules["frame"] = real
check(list(r["where"]["drawing"].get("cuts", {})) == ["buildings"] and r["where"]["outline"]
      and "zz made-up map credit" in r["credits"], "the drawing is cut to the cells and credited; a shape that fails is left out")

# and with the module that does cut them, on ground made up for this test
cur.execute(packs.module("place", on_only=False).DDL)
cur.execute("DELETE FROM place_runs; DELETE FROM place_features")
cur.execute("INSERT INTO place_runs (run_at, radius_m, n_features, source, lat, lon) VALUES "
            "(now(), 10000, 2, 'overpass', %s, %s)", (LAT, LON))
mid_lat, mid_lon = h3.cell_to_latlng(h3.latlng_to_cell(LAT, LON, 8))
ring = [[mid_lon + dx, mid_lat + dy] for dx, dy in ((-2e-4, -2e-4), (2e-4, -2e-4), (2e-4, 2e-4), (-2e-4, -2e-4))]
for n, (kind, geom) in enumerate((("building", {"type": "Polygon", "coordinates": [ring]}),
                                  ("road", {"type": "LineString", "coordinates": ring[:2]})), 1):
    cur.execute("INSERT INTO place_features (osm_id, osm_type, kind, name, tags, geom) VALUES "
                "(%s, 'way', %s, 'zz', '{}', ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326))", (n, kind, json.dumps(geom)))
r = report()
drawn = r["where"]["drawing"].get("cuts", {})
check(drawn.get("buildings", {}).get("polygons") and drawn.get("roads", {}).get("lines") and r["where"]["outline"]
      and any("OpenStreetMap" in c for c in r["credits"]), "on real ground the drawing holds the building and the road")
check(gives_nothing_away(r), "and the drawing is in metres, with no coordinate or cell id in it")

# the chat's own report is as it was
# One transaction holds the whole test, so the read-only role a pack statement takes would still be on at the insert.
# A node's connections end it with each statement (db.py). Here pack SQL runs as the owner, for this check only.
con.execute("RESET ROLE")
index._ro["missing"] = True
before, sent[:] = count(), []
r = client.post("/report/now", headers=AUTH)
settle()
check(r.status_code == 200 and count() == before + 1 and sorted(sent) == ["emit", "notify"],
      "the chat's report is still stored and sent")

# a community
os.environ["NODE_KIND"] = "community"
r = report({"rooms": True})
check(r["kind"] == "community" and r["rooms"] is False and r["ask"] is None, "a community gets the community's report")
check(ROOM not in said(r) and "777" not in said(r) and "137" in said(r),
      "it names no room and uses nothing from inside, whatever is asked")
check(gives_nothing_away(r), "no sensor id, coordinate or cell id is in it")
places = r["where"]["places"]
check(len(places) == r["where"]["cells"] == len(r["where"]["outline"]) and places[0]["state"] == "map"
      and places[0]["roof"] >= 0 and r["where"]["ground"].get("roof") == places[0]["roof"],
      "each cell held has its own figures off the map")
check("44.4" not in said(r) and "11.1" in said(r), "and the satellite's figure is the public square's")
issues_api._earth = kept
check(write({"kind": "home"}).status_code == 409, "and is not asked for a house's report")

con.rollback()
con.close()
if bad:
    print(f"\n  {bad} FAILED")
    sys.exit(1)
print("  all passed")
