"""Notes that keep their number and their day: the dates in every answer, `seen` on a change (409 when somebody else
got there first), the notes as CSV in metres from the middle of the node's cell, and `on_house` on a shared map.

On a real Postgres with PostGIS, in a schema of its own. The node stands over the open ocean.

Run: RHO_PG_URL=postgresql://... PYTHONPATH=app PACKS_DIR=packs python3 tests/test_notes_pg.py
"""
import os
import sys
import threading

url = os.getenv("RHO_PG_URL")
if not url:
    print("  - notes on a real database skipped (set RHO_PG_URL to a Postgres with init.sql applied)")
    sys.exit(0)
import atexit  # noqa: E402
import csv  # noqa: E402
import io  # noqa: E402
import logging  # noqa: E402
import math  # noqa: E402
import time  # noqa: E402

LAT, LON = -33.012345, -140.067891                     # open ocean; nobody lives there
SCHEMA = "notes_test"
DSN = url + ("&" if "?" in url else "?") + f"options=-csearch_path%3D{SCHEMA},public"
os.environ.update(DATABASE_URL=DSN, NODE_LAT=str(LAT), NODE_LON=str(LON), NODE_NAME="invented", ADMIN_TOKEN="admin-tok",
                  ACT_TOKEN="act-tok", PACKS_ENABLED="", NODE_TZ="UTC")

import h3  # noqa: E402
import psycopg  # noqa: E402
from psycopg.rows import dict_row  # noqa: E402

with psycopg.connect(url, autocommit=True) as con:
    con.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")
    con.execute(f"CREATE SCHEMA {SCHEMA}")
    for t in ("place_maps", "place_marks", "place_maps_unshared", "actions", "readings", "sensors"):
        con.execute(f"CREATE TABLE {SCHEMA}.{t} (LIKE public.{t} INCLUDING ALL)")
atexit.register(lambda: psycopg.connect(url, autocommit=True).execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))

import db as node_db  # noqa: E402

_kw = node_db._kwargs                                   # the pool sets its own options, so the schema goes in here
node_db._kwargs = lambda: (k := _kw()) | {"options": k["options"] + f" -c search_path={SCHEMA},public"}

import ground  # noqa: E402
import main  # noqa: E402
import settings  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

settings._cache = {"at": time.time() + 1e9, "rows": {"BACKUP_TOKEN": "backup-tok", "SHARE_LEVEL": "open"}}
logging.disable(logging.CRITICAL)
c = TestClient(main.app)
H = {"Authorization": "Bearer act-tok"}
db = psycopg.connect(DSN, row_factory=dict_row, autocommit=True)
assert db.execute("SELECT 1 FROM place_maps").fetchone() is None

MID = ground.middle(LAT, LON)
KY = 111_320.0
KX = KY * math.cos(math.radians(MID[0]))


def at(east, north):
    """[lon, lat] so many metres from the middle of the node's cell."""
    return [MID[1] + east / KX, MID[0] + north / KY]


mid = c.post("/place/maps", json={"name": "Walk", "actor": "Ana"}, headers=H).json()["map"]["id"]


def draw(kind, gtype, coords, **props):
    r = c.post(f"/place/maps/{mid}/marks", headers=H, json={"type": "Feature", "actor": "Ana",
               "properties": {"kind": kind, **props}, "geometry": {"type": gtype, "coordinates": coords}})
    assert r.status_code == 200, r.text
    return r.json()["mark"]


def marks():
    return {m["id"]: m for m in c.get(f"/place/maps/{mid}/marks", headers=H).json()["marks"]}


def patch(kid, **body):
    return c.patch(f"/place/marks/{kid}", json={"actor": "Ana", **body}, headers=body.pop("headers", H))


# --- the first day and the number stay --------------------------------------------------------------
a = draw("note", "Point", at(100, 0), note="Water stands here, after rain\nand \"smells\"")
assert a["created_at"] and a["updated_at"] == a["created_at"], a
db.execute("UPDATE place_marks SET created_at = '2026-03-04 05:06:07+00', updated_at = '2026-03-04 05:06:07+00' WHERE id = %s",
           (a["id"],))
born = marks()[a["id"]]["created_at"]
one = patch(a["id"], label="Puddle").json()["mark"]
two = patch(a["id"], colour=2).json()["mark"]
assert one["id"] == two["id"] == a["id"] and one["created_at"] == two["created_at"] == born, (born, one, two)
assert two["updated_at"] > one["updated_at"] > born, two
print("  a note changed twice keeps its number and its first day")

# --- two people change one note ---------------------------------------------------------------------
had = marks()[a["id"]]["updated_at"]
r = patch(a["id"], note="the first one's words", seen=had)
assert r.status_code == 200, r.text
r = patch(a["id"], note="the second one's words", seen=had)
assert r.status_code == 409, (r.status_code, r.text)
d = r.json()["detail"]
assert set(d) == {"say", "mark"} and set(d["say"]) == {"en", "es", "id"}, d
assert d["mark"] == marks()[a["id"]] and d["mark"]["note"] == "the first one's words", d
assert db.execute("SELECT note FROM place_marks WHERE id = %s", (a["id"],)).fetchone()["note"] == "the first one's words"
r = patch(a["id"], note="the second one's words", seen=d["mark"]["updated_at"])
assert r.status_code == 200 and r.json()["mark"]["note"] == "the second one's words", r.text
assert patch(a["id"], note="x", seen="yesterday").status_code == 422
assert patch(a["id"], note="x", seen="2026-03-04T05:06:07").status_code == 422, "a time needs its zone"
print("  the second of two changes gets 409 and the first one's words stay")

had = marks()[a["id"]]["updated_at"]
with psycopg.connect(DSN) as other:                    # somebody else is in the middle of saving
    other.execute("UPDATE place_marks SET note = 'theirs', updated_at = now() WHERE id = %s", (a["id"],))
    said = []
    t = threading.Thread(target=lambda: said.append(patch(a["id"], note="mine", seen=had)))
    t.start()
    time.sleep(1.0)
    assert not said, "the change did not wait for the one being saved"
t.join(20)
assert said and said[0].status_code == 409 and said[0].json()["detail"]["mark"]["note"] == "theirs", said[0].text
print("  two changes arriving together: the second waits and is told")

# --- one deletes what another has just changed ------------------------------------------------------
b = draw("note", "Point", at(120, 0), note="first words")
had = b["updated_at"]
assert patch(b["id"], note="somebody else's words").status_code == 200
r = c.delete(f"/place/marks/{b['id']}", params={"actor": "Ana", "seen": had}, headers=H)
assert r.status_code == 409, (r.status_code, r.text)
d = r.json()["detail"]
assert set(d) == {"say", "mark"} and set(d["say"]) == {"en", "es", "id"} and d["mark"]["note"] == "somebody else's words", d
assert "not deleted" in d["say"]["en"], d["say"]
assert marks()[b["id"]]["note"] == "somebody else's words"
assert c.delete(f"/place/marks/{b['id']}", params={"seen": "2026-03-04T05:06:07"}, headers=H).status_code == 422, "a time needs its zone"
r = c.delete(f"/place/marks/{b['id']}", params={"actor": "Ana", "seen": d["mark"]["updated_at"]}, headers=H)
assert r.status_code == 200 and b["id"] not in marks(), r.text
print("  a note changed since the page read it is not deleted")

for headers, code in (({}, 403), ({"Authorization": "Bearer nope"}, 403), ({"Authorization": "Bearer backup-tok"}, 401)):
    r = c.patch(f"/place/marks/{a['id']}", json={"note": "z", "seen": had}, headers=headers)
    assert r.status_code == code and "words" not in r.text, (r.status_code, r.text)
print("  the 409 and its note are for the household's token only")

# --- on the house -----------------------------------------------------------------------------------
home = draw("note", "Point", [LON, LAT], note="=2+2")
far = draw("line", "LineString", [at(0, 300), at(200, 300)], label="+ a path, \"old\"")
assert "on_house" not in home and "on_house" not in marks()[home["id"]], "an unshared map says nothing"
db.execute("UPDATE place_maps SET shared = true WHERE id = %s", (mid,))
got = marks()
assert got[home["id"]]["on_house"] is True and "on_house" not in got[far["id"]], got
assert patch(home["id"], colour=3).json()["mark"]["on_house"] is True
assert patch(home["id"]).json()["mark"]["on_house"] is True
r = patch(home["id"], note="late", seen=born)
assert r.status_code == 409 and r.json()["detail"]["mark"]["on_house"] is True, r.text
assert draw("note", "Point", [LON, LAT], note="- again")["on_house"] is True
db.execute("UPDATE place_maps SET shared = false, held = false WHERE id = %s", (mid,))
assert "on_house" not in marks()[home["id"]]
print("  on_house marks the household's own cell while the map is shared")

# --- the CSV ----------------------------------------------------------------------------------------
db.execute("UPDATE place_marks SET note = %s WHERE id = %s", ("\tindented", far["id"]))
area = draw("area", "Polygon", [[at(-50, -50), at(50, -50), at(50, 50), at(-50, 50), at(-50, -50)]], note="@garden")
db.execute("UPDATE place_marks SET label = NULL, note = %s WHERE id = %s", ("\tfirst", area["id"]))
cross = draw("line", "LineString", [[LON - 0.003, LAT], [LON + 0.003, LAT]], label="past the door")
round_it = draw("area", "Polygon", [[[LON - 0.003, LAT - 0.003], [LON + 0.003, LAT - 0.003], [LON + 0.003, LAT + 0.003],
                                     [LON - 0.003, LAT + 0.003], [LON - 0.003, LAT - 0.003]]], label="the block")
r = c.get(f"/place/maps/{mid}/notes.csv", headers=H, params={"actor": "Ana"})
assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv"), (r.status_code, r.text)
assert ".csv" in r.headers["content-disposition"] and "invented-walk-" in r.headers["content-disposition"]
rows = list(csv.reader(io.StringIO(r.text, newline="")))
assert rows[0] == ["number", "day", "kind", "words", "east_m", "north_m", "length_m", "area_m2"], rows[0]
by = {int(x[0]): dict(zip(rows[0], x)) for x in rows[1:]}
assert len(by) == 7 and sorted(by) == [int(x[0]) for x in rows[1:]], rows
p = by[a["id"]]
assert p["day"] == "2026-03-04" and p["kind"] == "note", p
assert abs(int(p["east_m"]) - 100) <= 2 and abs(int(p["north_m"])) <= 2 and p["length_m"] == p["area_m2"] == "", p
assert p["words"] == "Puddle\ntheirs", repr(p["words"])
assert abs(int(by[far["id"]]["east_m"]) - 100) <= 2 and abs(int(by[far["id"]]["north_m"]) - 300) <= 2, by[far["id"]]
assert 195 <= int(by[far["id"]]["length_m"]) <= 205 and 9800 <= int(by[area["id"]]["area_m2"]) <= 10200, by
# what touches the house's own cell leaves without its place or size, and a line through the cell does too
PLACE = ("east_m", "north_m", "length_m", "area_m2")
for kid in (home["id"], cross["id"], round_it["id"]):
    assert [by[kid][k] for k in PLACE] == [""] * 4 and by[kid]["day"] and by[kid]["kind"] and by[kid]["words"], by[kid]
assert by[home["id"]]["words"] == "'=2+2" and by[far["id"]]["words"].startswith("'+ a path, \"old\""), by
assert by[area["id"]]["words"] == "'\tfirst", repr(by[area["id"]]["words"])
for start in ("=", "+", "-", "@", "\t", "\r"):
    db.execute("UPDATE place_marks SET label = NULL, note = %s WHERE id = %s", (start + "x", area["id"]))
    cell = [x for x in csv.reader(io.StringIO(c.get(f"/place/maps/{mid}/notes.csv", headers=H).text, newline=""))
            if x[0] == str(area["id"])][0][3]
    assert cell == "'" + start + "x", (start, cell)
text = c.get(f"/place/maps/{mid}/notes.csv", headers=H).text
for private in (f"{LAT:.3f}", f"{LON:.3f}", f"{MID[0]:.3f}", f"{MID[1]:.3f}", h3.latlng_to_cell(LAT, LON, 8),
                h3.latlng_to_cell(LAT, LON, 10)):
    assert private not in text, private
led = db.execute("SELECT actor, choice FROM actions WHERE choice = 'downloaded:csv'").fetchall()
assert led and led[0]["actor"] == "Ana", led
assert c.get("/place/maps/999999999/notes.csv", headers=H).status_code == 404
for headers in ({}, {"Authorization": "Bearer backup-tok"}):
    r = c.get(f"/place/maps/{mid}/notes.csv", headers=headers)
    assert r.status_code in (401, 403) and "Puddle" not in r.text, (r.status_code, r.text)
assert c.get(f"/place/maps/{mid}.geojson", headers=H).status_code == 200, "today's files keep their addresses"
print("  notes.csv: metres from the middle of the cell, words whole, no coordinate or cell id, no formula, no place for what touches the house")

# --- the figures of GET /questions: one reading of the map, never one figure of today beside another of last month ---
import questions  # noqa: E402

db.execute("INSERT INTO sensors (sensor_id, source, name) VALUES ('place-point', 'openstreetmap', 'Around here')")
for ts, held in (("2026-02-01", {"nearest_school_m": 300, "nearest_market_m": 900}),
                 ("2026-03-01", {"nearest_school_m": 400})):
    for metric, value in held.items():
        db.execute("INSERT INTO readings (ts, sensor_id, metric, value) VALUES (%s, 'place-point', %s, %s)", (ts, metric, value))
db.commit()
assert questions.figures() == {"nearest_school_m": 400}, questions.figures()
print("  a figure the newest reading of the map left out is not filled in from an older one")
db.close()
