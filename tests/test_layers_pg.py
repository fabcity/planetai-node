"""GET /layers on a real database: what a reader without a token is never given.

No indoor sensor, private channel, coordinate, room, sensor id or cell id reaches a stranger, and a private channel
reaches nobody. Also here, the two week-long reads /issues makes, taken through the cursor a community node gives a
stranger. Needs a Postgres with init.sql applied, at RHO_PG_URL (CI's lint job starts one); without it the suite
skips. One transaction, rolled back: nothing stays. The place, the sensors and the figures are all made up.
Run: RHO_PG_URL=postgresql://planetai:x@127.0.0.1:5432/planetai PYTHONPATH=app PACKS_DIR=packs python3 tests/test_layers_pg.py
"""
import os
import sys
import time

url = os.getenv("RHO_PG_URL")
if not url:
    print("  - layers on a real database skipped (set RHO_PG_URL to a Postgres with init.sql applied)")
    sys.exit(0)
import json  # noqa: E402
import re  # noqa: E402
from contextlib import nullcontext  # noqa: E402
from datetime import datetime, timezone  # noqa: E402
from pathlib import Path  # noqa: E402
from types import SimpleNamespace  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LAT, LON = -33.012345, -140.067891                     # open ocean; nobody lives there
os.environ.setdefault("DATABASE_URL", url)
os.environ.update(PACKS_DIR=str(ROOT / "tests/fixtures/packs-try"), NODE_LAT=str(LAT), NODE_LON=str(LON))
os.environ.pop("NODE_TZ", None)
import h3  # noqa: E402
import psycopg  # noqa: E402
from psycopg.rows import dict_row  # noqa: E402

import settings  # noqa: E402
settings._cache = {"at": time.time() + 1e9, "rows": {}}
import cells  # noqa: E402
import layers  # noqa: E402
import main  # noqa: E402
from issues import api, engine  # noqa: E402

con = psycopg.connect(url, row_factory=dict_row)
cur = con.cursor()
main.db = lambda: nullcontext(con)                     # the route reads inside this transaction
home = cells.home(LAT, LON)
near = sorted(cells.ring(home))[0]
for c, by in ((home, "home"), (near, "keeper")):
    cur.execute("INSERT INTO node_cells (cell, claimed_by) VALUES (%s, %s) ON CONFLICT DO NOTHING", (c, by))

INDOOR, ROOM, CHILD = "zz-indoor-probe-9931", "zzatticroom", "zz-child-probe-4417"
#          id, source, name, kind, indoor, local, cadence, meta
SENSORS = [(INDOOR, "zz-src", ROOM, "sensor", True, True, "PT1H", None),
           (CHILD, "zz-src", "zzcellarroom", "child", True, False, "PT1H", None),
           ("try-beds-probe", "zz-src", "zz bed probe", "sensor", False, True, "P1D", None),
           ("zz-bird-post-7", "zz-src", "zz bird post", "sensor", False, True, "P1D", None),
           ("zz-council-desk", "zz-private-src", "zz council desk", "sensor", False, True, "P1D", None),
           ("zz-lamp-counter", "zz-src", "zz lamp counter", "sensor", False, False, "P1D",
            '{"licence": "non-commercial"}'),
           ("try-noise-mast", "zz-src", "zz mast", "sensor", False, True, "PT1H", None),
           ("zz-peer-node", "zz-src", "zz peer", "peer", False, False, "PT1H", None),
           ("zz-some-facility", "zz-src", "zz facility", "facility", False, False, "PT1H", None),
           ("zz-tide-cast", "zz-src", "zz tide cast", "model", False, False, "PT1H", None)]
for sid, src, name, kind, indoor, local, cadence, meta in SENSORS:
    cur.execute("INSERT INTO sensors (sensor_id, source, name, lat, lon, kind, indoor, local, cadence, meta) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)",
                (sid, src, name, LAT, LON, kind, indoor, local, cadence, meta))
cur.execute("INSERT INTO channel_roles (source, metric, role, declared_by) "
            "VALUES ('zz-private-src', 'turnout_pct', 'private', 'test')")


def read(sid, metric, value, ago="1 hour"):
    cur.execute("INSERT INTO readings (ts, sensor_id, metric, value) VALUES (now() - %s::interval, %s, %s, %s)",
                (ago, sid, metric, value))


read(INDOOR, "compost_temp_c", 77.7)
read(INDOOR, "bed_moisture_pct", 63.7)
read(INDOOR, "noise_db", 87.3)
read(CHILD, "compost_temp_c", 76.6, "30 minutes")
read("try-beds-probe", "bed_moisture_pct", 41)
read("try-beds-probe", "beds_covered", 0.99)
read("try-noise-mast", "noise_db", 52)
read("zz-bird-post-7", "bird_species", 23, "-3 minutes")       # a clock a little ahead is still now
read("zz-bird-post-7", "bird_species", 555, "-10 minutes")     # more than that is not yet
read("zz-peer-node", "bird_species", 444, "-1 minute")
read("zz-some-facility", "bird_species", 333, "-1 minute")
read("zz-council-desk", "turnout_pct", 88.8)
read("zz-council-desk", "minutes_pages", 17)
read("zz-lamp-counter", "lamps_out", 6)
read("zz-tide-cast", "fc_try_tide_m", 1.5, "57 minutes")
read("zz-tide-cast", "fc_try_tide_m", 2.5, "-3 minutes")      # a forecast's next hour, a few minutes off

NEVER = (INDOOR, CHILD, ROOM, "zzcellarroom", "zz-bird-post-7", "zz-council-desk", "zz-lamp-counter", "zz-private-src",
         home, near, "-33.0", "-140.0", "88.8", "555", "444", "333")


def request(trusted):
    return SimpleNamespace(state=SimpleNamespace(share_trusted=trusted))


def answer(trusted):
    """The route's answer, its layers by key, and its text with the times taken out so a secret number is not
    found inside one."""
    main._INDOOR["at"] = 0.0
    a = layers.layers(request(trusted))
    text = re.sub(r"\d{4}-\d\d-\d\dT[0-9:.+-]+", "<time>", json.dumps(a, ensure_ascii=False))
    return a, {x["key"]: x for x in a["layers"]}, text


for kind in ("community", ""):
    os.environ["NODE_KIND"] = kind
    ans, by, text = answer(False)
    assert ans["kind"] == ("community" if kind else "home"), ans["kind"]
    for secret in NEVER + ("77.7", "76.6", "63.7", "87.3"):
        assert secret not in text, (kind, secret, text[max(0, text.find(secret) - 200):text.find(secret) + 80])
    assert not re.search(r"\b8[0-9a-f]{14}\b", text), "a cell id"
    assert by["compost"]["state"] == "absent", by["compost"]
    assert by["birds"]["figure"]["value"] == 23, by["birds"]
    assert by["minutes"]["figure"]["value"] == 17 and by["turnout"]["state"] == "absent", by["turnout"]
    assert by["turnout"]["drawing"]["values"] == {"share": None, "pages": 17.0}, by["turnout"]
    assert by["lamps"]["usable"]["free"] is False and by["lamps"]["usable"]["word"] != "usable", by["lamps"]

    ans, by, text = answer(True)
    for secret in NEVER:
        assert secret not in text, (kind, "with a token", secret)
    assert by["compost"]["figure"]["value"] == 76.6, by["compost"]
    assert by["turnout"]["state"] == "absent", "a private channel reaches nobody"
print("  no token: no indoor or private reading, coordinate, room, sensor id or cell id; a token adds indoor only")

rows = layers.latest(cur, True)
assert {r["sensor_id"] for r in rows}.isdisjoint({"zz-peer-node", "zz-some-facility"}), rows
assert not [r for r in rows if r["metric"] == "turnout_pct"], rows
assert [r["nc"] for r in rows if r["metric"] == "lamps_out"] == [True], rows
assert not [r for r in layers.latest(cur, False) if r["sensor_id"] in (INDOOR, CHILD)]
assert [r["value"] for r in rows if r["sensor_id"] == "zz-tide-cast"] == [1.5], "a forecast was read ahead of now"
print("  the newest reading: never private, a peer or a facility; only a sensor may be a few minutes ahead")

os.environ["NODE_KIND"] = "community"
ans, by, _ = answer(False)
assert by["noise"]["usable"]["whole"] is True, by["noise"]["usable"]
settings._cache["rows"]["TRY_NOISE_RADIUS_M"] = "1"           # reaches the home cell's middle, not the neighbour's
ans, by, _ = answer(False)
assert by["noise"]["usable"]["whole"] is False, by["noise"]["usable"]
del settings._cache["rows"]["TRY_NOISE_RADIUS_M"]
print("  reach: the pack's footprint against every cell the node holds")

# the week /issues reads, through the cursor a community node gives a stranger
for h in range(1, 7 * 24, 5):
    for sid, v in ((INDOOR, 66.0), (CHILD, 67.0), ("try-beds-probe", 40.0)):
        read(sid, "compost_temp_c", v, f"{h} hours 30 minutes")
# one channel of one sensor reaches back past the week
read("try-beds-probe", "compost_temp_c", 39.0, "8 days")
cur.execute(engine.WEEK_SQL, (["compost_temp_c", "bed_moisture_pct"],))
older = {(r["sensor_id"], r["metric"]): r["older"] for r in cur.fetchall()}
assert older[("try-beds-probe", "compost_temp_c")] is True and older[(INDOOR, "compost_temp_c")] is False, older
assert older[("try-beds-probe", "bed_moisture_pct")] is False, ("older is the channel's own", older)
main._INDOOR["at"] = 0.0
ids, names = main._indoor_ids(), main._INDOOR["names"]
assert {INDOOR, CHILD} <= ids, ids
asked = {engine.WEEK_SQL: (["compost_temp_c"],), engine.PAIRS_SQL: (["compost_temp_c"],) * 2}
for sql, args in asked.items():
    open_ = api._NoIndoor(cur, ids, names)
    open_.execute(sql, args)
    got = open_.fetchall()
    assert got, sql[:40]
    assert not [r for r in got if r["sensor_id"] in (INDOOR, CHILD) or r.get("indoor")], (sql[:40], got[:3])
cur.execute(engine.WEEK_SQL, asked[engine.WEEK_SQL])
assert any(r["sensor_id"] == INDOOR for r in cur.fetchall()), "the indoor week is there to be left out"
# this house's own indoor rows say so themselves, so they go even before the list of ids has caught up
unlisted = api._NoIndoor(cur, set())
unlisted.execute(engine.WEEK_SQL, asked[engine.WEEK_SQL])
assert not [r for r in unlisted.fetchall() if r["sensor_id"] == INDOOR]
# the outdoor mean of an hour holds no indoor reading
cur.execute(engine.PAIRS_SQL, asked[engine.PAIRS_SQL])
here = {r["v"] for r in cur.fetchall() if r["sensor_id"] is None}
assert here == {40.0}, here
print("  the week's two reads give a stranger no indoor row, and the outdoor mean holds no indoor reading")

# the hours a reading's day is drawn from each say whether they may leave the node
hourly = engine._read(cur)["hourly"]
may = {m: {r["may_leave"] for r in hourly if r["metric"] == m} for m in ("turnout_pct", "bird_species")}
assert may == {"turnout_pct": {False}, "bird_species": {True}}, may
print("  a private channel's hours say they may not leave, so no day is drawn for it")

# a device's latest row says how often it speaks, so a readout of it is dated by its own beat
beats = {r.get("cadence") for r in engine._read(cur)["stats"] if r["sensor_id"] == "try-beds-probe"}
assert beats == {"P1D"}, beats
print("  a device that reports once a day is not called late after an hour")

# what a readout's sensor is comes from the sensor, so it is known with nothing heard today
cur.execute(engine.HELD_SQL, ([INDOOR, "zz-council-desk", "try-beds-probe"],))
held = {(r["sensor_id"], r["indoor"], r["private"]) for r in cur.fetchall()}
assert held == {(INDOOR, True, None), ("zz-council-desk", False, "turnout_pct"), ("try-beds-probe", False, None)}, held
cur.execute(engine.HELD_SQL, ([],))
assert not cur.fetchall()
print("  private and indoor are read from the sensors themselves, so a quiet one is kept back too")

# a device clock ahead: the readout takes the newest reading that has happened, asked of `readings` itself
read("try-beds-probe", "bed_moisture_pct", 7, "-2 days")
beds = [{"id": "beds", "readouts": [{"sensor_id": "try-beds-probe", "metric": "bed_moisture_pct"}]}]
rows, _ = engine._fed(cur, engine._read(cur), beds, True, True, set(), datetime.now(timezone.utc))
got = [r["value"] for r in rows if (r["sensor_id"], r["metric"]) == ("try-beds-probe", "bed_moisture_pct")]
assert got == [41.0], got
print("  a reading stamped two days ahead does not stand in for the one the device sent today")

con.rollback()
