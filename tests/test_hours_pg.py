"""GET /layers/{key}/hours on a real database: a layer's last day, hour by hour.

An hour nobody heard is missing, never zero. An hour on the line is not over it. A layer read once a day or less has
no hours and says why. A layer that only something inside the house reads answers a reader without a token with the
404 an unknown key gets, and no answer holds a sensor id or a coordinate. Needs a Postgres with init.sql applied, at
RHO_PG_URL (CI's lint job starts one); without it the suite skips. One transaction, rolled back: nothing stays. The
place, the sensors and the figures are all made up.
Run: RHO_PG_URL=postgresql://planetai:x@127.0.0.1:5432/planetai PYTHONPATH=app PACKS_DIR=packs python3 tests/test_hours_pg.py
"""
import os
import sys
import time

url = os.getenv("RHO_PG_URL")
if not url:
    print("  - the hours of a layer on a real database skipped (set RHO_PG_URL to a Postgres with init.sql applied)")
    sys.exit(0)
import json  # noqa: E402
import re  # noqa: E402
import tempfile  # noqa: E402
from contextlib import nullcontext  # noqa: E402
from datetime import datetime, timedelta, timezone  # noqa: E402
from pathlib import Path  # noqa: E402
from types import SimpleNamespace  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LAT, LON = -33.012345, -140.067891                     # open ocean; nobody lives there
shelf = tempfile.TemporaryDirectory()                  # the invented packs, and the real one whose issue has a line
for d in [*(ROOT / "tests/fixtures/packs-try").glob("try-*"), ROOT / "packs/air-quality"]:
    (Path(shelf.name) / d.name).symlink_to(d)
os.environ.setdefault("DATABASE_URL", url)
os.environ.update(PACKS_DIR=shelf.name, NODE_LAT=str(LAT), NODE_LON=str(LON), NODE_TZ="Asia/Makassar")
import psycopg  # noqa: E402
from fastapi import HTTPException  # noqa: E402
from psycopg.rows import dict_row  # noqa: E402

import settings  # noqa: E402
settings._cache = {"at": time.time() + 1e9, "rows": {}}
import cells  # noqa: E402
import hours  # noqa: E402
import main  # noqa: E402

con = psycopg.connect(url, row_factory=dict_row)
cur = con.cursor()
main.db = lambda: nullcontext(con)                     # the route reads inside this transaction
cells.home(LAT, LON)
HOUSE, YARD, ROOM = "zz-attic-9931", "zz-gate-2718", "zzatticroom"
#          id, source, name, kind, indoor, local, cadence
SENSORS = [(HOUSE, "zz-src", ROOM, "sensor", True, True, None),
           (YARD, "zz-src", "zz gate", "sensor", False, True, None),
           ("zz-hush", "zz-private-src", "zz hush", "sensor", False, True, None),
           ("zz-peer-node", "zz-src", "zz peer", "peer", False, False, "PT1H"),
           ("zz-council-desk", "zz-src", "zz desk", "sensor", False, True, "P1Y"),
           ("zz-tide-cast", "zz-src", "zz tide cast", "model", False, False, "PT1H"),
           ("cams-point", "zz-src", "zz air model", "model", False, False, "PT1H")]
for sid, src, name, kind, indoor, local, cadence in SENSORS:
    cur.execute("INSERT INTO sensors (sensor_id, source, name, lat, lon, kind, indoor, local, cadence) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (sid, src, name, LAT, LON, kind, indoor, local, cadence))
cur.execute("INSERT INTO channel_roles (source, metric, role, declared_by) "
            "VALUES ('zz-private-src', 'pm25', 'private', 'test')")
cur.execute("SELECT now() AS n")
NOW = cur.fetchone()["n"]                              # the transaction's clock stands still
TOP = NOW.replace(minute=0, second=0, microsecond=0)


def heard(sid, metric, value, ago):
    """One reading in the hour that began `ago` hours before this one; this hour's is taken now."""
    cur.execute("INSERT INTO readings (ts, sensor_id, metric, value) VALUES (%s, %s, %s, %s)",
                (NOW if ago == 0 else TOP - timedelta(hours=ago) + timedelta(minutes=1), sid, metric, value))


for k in range(-3, 30):                                # hours to come, the last day, and some of the day before
    if k != 5:                                         # one hour nobody heard
        heard("zz-tide-cast", "fc_try_tide_m", 1 + k / 100, k)
for k in range(24):
    heard(YARD, "pm25", {3: 15.0, 4: 15.5}.get(k, 9.0), k)
    heard(HOUSE, "pm25", 43.21, k)
    heard("zz-hush", "pm25", 777.7, k)
    heard("cams-point", "pm25_model", 12.0, k)
    heard(HOUSE, "blank_ch7", 88.8, k)                 # a layer nothing outside the house reads
heard("zz-peer-node", "fc_try_tide_m", 555.0, 5)       # another node's reading does not fill our gap
heard("zz-council-desk", "minutes_pages", 17, 2)
heard(HOUSE, "compost_temp_c", 66.6, 1)
heard(HOUSE, "turnout_pct", 61.6, 1)

NEVER = (HOUSE, YARD, ROOM, "zz-", "-33.0", "-140.0", "777.7", "555")
SHAPE = ("key", "unit", "dp", "model", "line", "hours", "heard", "of")


def ask(key, trusted):
    """The route's answer as a reader gets it: (status, body)."""
    main._INDOOR["at"] = 0.0
    try:
        body = hours.layer_hours(key, SimpleNamespace(state=SimpleNamespace(share_trusted=trusted)))
    except HTTPException as e:
        return e.status_code, {"detail": e.detail}
    text = re.sub(r"\d{4}-\d\d-\d\dT[0-9:.+-]+", "<time>", json.dumps(body, ensure_ascii=False))
    for secret in NEVER + (() if trusted else ("43.21", "88.8", "66.6", "61.6")):
        assert secret not in text, (key, trusted, secret)
    assert not re.search(r"\b8[0-9a-f]{14}\b", text), "a cell id"
    return 200, body


def at(ago):
    return (TOP - timedelta(hours=ago)).astimezone(timezone(timedelta(hours=8))).isoformat()


for kind in ("community", ""):
    os.environ["NODE_KIND"] = kind
    for trusted in (False, True):
        # a day with one hour missing: 23 of 24, in order, in the node's own time, and nothing from ahead
        status, a = ask("tide", trusted)
        assert status == 200 and tuple(a) == SHAPE, (status, a)
        assert (a["key"], a["unit"], a["dp"], a["model"], a["line"]) == ("tide", "m", 1, True, None), a
        assert (a["heard"], a["of"], len(a["hours"])) == (23, 24, 23), a
        assert [h["at"] for h in a["hours"]] == [at(k) for k in range(23, -1, -1) if k != 5], a["hours"]
        assert a["hours"][-1] == {"at": at(0), "value": 1.0, "over": False}, a["hours"][-1]
        assert all(h["value"] for h in a["hours"]), "a missing hour is not a zero"

        # read once a year: no hours, and one sentence in three languages
        status, a = ask("minutes", trusted)
        assert status == 200 and tuple(a) == SHAPE + ("why",), (status, a)
        assert (a["hours"], a["heard"], a["of"]) == ([], 0, 0), a
        assert set(a["why"]) == {"en", "id", "es"} and all(a["why"].values()), a["why"]
        assert a["why"]["en"] == "This is read once a year, so it has no hours to show.", a["why"]

    # the line of an issue: 15.0 is on it and not over, 15.5 is over. A reader without a token gets the street.
    status, a = ask("air", False)
    assert status == 200 and a["line"] == 15 and a["model"] is False and a["heard"] == 24, a
    over = {h["at"]: h["over"] for h in a["hours"]}
    assert over[at(3)] is False and over[at(4)] is True and sum(over.values()) == 1, over
    status, a = ask("air", True)
    assert [h["value"] for h in a["hours"]] == [43.21] * 24, "a token reads the hours of the figure it is shown"

    # inside the house: the same answer as a key nobody has, whatever the layer's beat
    nothing = ask("no-such-layer", False)
    assert nothing[0] == 404, nothing
    for key in ("channel-seven", "compost", "turnout"):
        assert ask(key, False) == nothing, (key, ask(key, False))
    assert ask("birds", False) == nothing, "a layer nobody has read says no more than one read inside"
    assert ask("no-such-layer", True) == nothing
    status, a = ask("channel-seven", True)
    assert status == 200 and a["heard"] == 24 and a["hours"][0]["value"] == 88.8, a
    status, a = ask("birds", True)
    assert status == 200 and a["hours"] == [] and a["why"], a
print("  a day of a layer: hours nobody heard are missing, on the line is not over it, a yearly layer says why")
print("  no token: nothing from inside the house, and the same 404 as for a key that does not exist")

# two checks keep the inside from a stranger, and each has to hold without the other
inside = {"metrics": ["pm25"], "sensor_id": HOUSE}
room = ({"headline": "room", "stack": {"room": {"value": 43.21}}}, {"distances": {"room": {"from": "sensor", **inside}}})
for trusted in (True, False):
    assert bool(hours._heard(cur, inside, NOW, "Asia/Makassar", trusted)) is trusted, "the hours themselves"
    assert bool(hours._of_issue(cur, *room, NOW, "Asia/Makassar", trusted)) is trusted, "which sensor is read"
print("  each of the two checks on the inside holds alone")

# with no sensor outside, a reader without a token gets the model's hours, marked as a model's; with neither, a 404
cur.execute("DELETE FROM readings WHERE sensor_id = %s", (YARD,))
status, a = ask("air", False)
assert status == 200 and a["model"] is True and {h["value"] for h in a["hours"]} == {12.0}, (status, a)
status, a = ask("air", True)
assert a["model"] is False and {h["value"] for h in a["hours"]} == {43.21}, a
cur.execute("DELETE FROM readings WHERE sensor_id = 'cams-point'")
assert ask("air", False) == nothing, ask("air", False)
print("  no sensor outside: the model's hours, and they say so; nothing outside at all: the 404")

# a layer that is read by the hour and has been quiet for a day says so
cur.execute("DELETE FROM readings WHERE sensor_id = 'zz-tide-cast' AND ts > %s", (TOP - timedelta(hours=24),))
status, a = ask("tide", False)
assert status == 200 and (a["hours"], a["heard"], a["of"]) == ([], 0, 24) and a["why"]["en"], a
print("  a quiet day is an empty list with a reason")

# the hours are the node's own, on the half hour too
quarter = datetime(2026, 7, 1, 10, 10, tzinfo=timezone.utc)
steps = hours.last_day(quarter, "Asia/Kolkata")
assert len(steps) == 24 and steps[-1].isoformat() == "2026-07-01T15:00:00+05:30", steps[-1]
con.rollback()
print("ok")
