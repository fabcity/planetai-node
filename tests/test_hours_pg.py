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
for d in [*(ROOT / "tests/fixtures/packs-try").glob("try-*"), ROOT / "packs/air-quality", ROOT / "packs/heat"]:
    (Path(shelf.name) / d.name).symlink_to(d)
# a pack section reads single sensors by name (engine._fed): a device out of `stats`, anything else out of
# `observations`. This one reads both, a gauge of the same private source being put there for the one check below
(Path(shelf.name) / "zz-cupboard").mkdir()
(Path(shelf.name) / "zz-cupboard" / "pack.yaml").write_text(
    "id: zz-cupboard\nname: Cupboard\nkind: data\ndomain: other\nmetrics: [pm25, temp, humidity]\nsections:\n"
    "  - id: zz-cupboard\n    stage: observe\n    title: { en: Cupboard, id: Lemari, es: Armario }\n    readouts:\n"
    + "".join(f"      - {{ metric: {m}, sensor_id: {s}, unit: x, dp: 1, label: {{ en: {m}, id: {m}, es: {m} }} }}\n"
              for s in ("zz-gauge", "zz-hush") for m in ("pm25", "temp", "humidity")))
os.environ.setdefault("DATABASE_URL", url)
os.environ.update(PACKS_DIR=shelf.name, NODE_LAT=str(LAT), NODE_LON=str(LON), NODE_TZ="Asia/Makassar")
import psycopg  # noqa: E402
from fastapi import HTTPException  # noqa: E402
from psycopg.rows import dict_row  # noqa: E402

import settings  # noqa: E402
settings._cache = {"at": time.time() + 1e9, "rows": {}}
import cells  # noqa: E402
import hours  # noqa: E402
import layers  # noqa: E402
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
            "SELECT 'zz-private-src', m, 'private', 'test' FROM unnest(ARRAY['pm25', 'temp']) m")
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
# heat: today, and a day the usual hours are made of. The hush's temperature is private and its humidity is not.
for k in [*range(24), *range(48, 72)]:
    for sid, t_, rh in ((YARD, 27.0, 70.0), ("zz-hush", 49.9, 99.0)):   # "feels like" is derived from both
        heard(sid, "temp", t_, k)
        heard(sid, "humidity", rh, k)
cur.execute("REFRESH MATERIALIZED VIEW usual_by_hour")
heard("zz-peer-node", "fc_try_tide_m", 555.0, 5)       # another node's reading does not fill our gap
heard("zz-council-desk", "minutes_pages", 17, 2)
heard(HOUSE, "compost_temp_c", 66.6, 1)
heard(HOUSE, "turnout_pct", 61.6, 1)

NEVER = (HOUSE, YARD, ROOM, "zz-", "-33.0", "-140.0", "777.7", "555")
SHAPE = ("key", "unit", "dp", "model", "line", "hours", "low", "high", "heard", "of")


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
        assert (a["low"], a["high"]) == tuple(f(h["value"] for h in a["hours"]) for f in (min, max)), a
        assert [h["at"] for h in a["hours"]] == [at(k) for k in range(23, -1, -1) if k != 5], a["hours"]
        assert a["hours"][-1] == {"at": at(0), "value": 1.0, "over": False}, a["hours"][-1]
        assert all(h["value"] for h in a["hours"]), "a missing hour is not a zero"

        # read once a year: no hours, and one sentence in three languages
        status, a = ask("minutes", trusted)
        assert status == 200 and tuple(a) == SHAPE + ("why",), (status, a)
        assert (a["hours"], a["heard"], a["of"]) == ([], 0, 0), a
        assert (a["low"], a["high"]) == (None, None), a
        assert set(a["why"]) == {"en", "id", "es"} and all(a["why"].values()), a["why"]
        assert a["why"]["en"] == "This is read once a year, so it has no hours to show.", a["why"]

    # the line of an issue: 15.0 is on it and not over, 15.5 is over. A reader without a token gets the street.
    status, a = ask("air", False)
    assert status == 200 and a["line"] == 15 and a["model"] is False and a["heard"] == 24, a
    over = {h["at"]: h["over"] for h in a["hours"]}
    assert over[at(3)] is False and over[at(4)] is True and sum(over.values()) == 1, over
    # With a token a home gets the room. A community node shows the street to everybody, so its hours are the street's.
    street, (status, a) = a, ask("air", True)
    if kind == "community":
        assert (status, a) == (200, street), "a community node's hours are the street's, with a token too"
    else:
        assert [h["value"] for h in a["hours"]] == [43.21] * 24, "a token reads the hours of the figure it is shown"
    main._INDOOR["at"] = 0.0
    shown = layers.layers(SimpleNamespace(state=SimpleNamespace(share_trusted=True)))["layers"]
    figure = next(x for x in shown if x["key"] == "air")["figure"]["value"]
    assert figure == a["hours"][-1]["value"], (kind, figure, a["hours"][-1])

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

# /issues and /issues/days, asked as a browser asks: a private channel is the household's (main._shows_private).
# Anyone else gets the answer they would get if those readings had never been taken, figure for figure.
from fastapi.testclient import TestClient  # noqa: E402

os.environ.update(ADMIN_TOKEN="admin-tok", ACT_TOKEN="act-tok", AGGREGATE_TOKEN="agg-tok", SHARE_LEVEL="open")
lan = TestClient(main.app)                                   # a stranger on the WiFi
here = TestClient(main.app, client=("127.0.0.1", 51000))     # the machine the node runs on
ADMIN = {"Authorization": "Bearer admin-tok"}
READERS = {"no token": (lan, {}, False),
           "another node's token": (lan, {"Authorization": "Bearer agg-tok"}, False),
           "an agent with the admin token": (lan, {**ADMIN, "X-Agent": "t"}, False),
           "an agent on the machine": (here, {"X-Agent": "t"}, False),
           "the admin token": (lan, ADMIN, True),
           "the act token": (lan, {"Authorization": "Bearer act-tok"}, True),
           "the machine": (here, {}, True)}


def said(client, headers, path):
    main._INDOOR["at"] = 0.0
    r = client.get(path, headers=headers)
    assert r.status_code == 200, (path, r.status_code, r.text[:200])
    text = re.sub(r"\d{4}-\d\d-\d\dT[0-9:.+-]+", "<time>", r.text)                  # two answers, one clock apart
    return json.loads(re.sub(r'"(age|silent)_minutes":\s*[\d.]+', r'"\1_minutes":0', text))


def never_read(client, headers, path):
    with con.transaction():
        cur.execute("DELETE FROM readings WHERE sensor_id = 'zz-hush' AND metric IN ('pm25', 'temp')")
        cur.execute("REFRESH MATERIALIZED VIEW usual_by_hour")
        body = said(client, headers, path)
        raise psycopg.Rollback()
    return body


def cupboard(client, headers):
    with con.transaction():
        cur.execute("INSERT INTO sensors (sensor_id, source, name, lat, lon, kind, indoor, local, cadence) "
                    "VALUES ('zz-gauge', 'zz-private-src', 'zz gauge', %s, %s, 'portal', false, false, 'PT1H')",
                    (LAT, LON))
        for metric, value in (("pm25", 777.7), ("temp", 49.9), ("humidity", 99.0)):
            heard("zz-gauge", metric, value, 0)
        body = said(client, headers, "/issues")
        raise psycopg.Rollback()
    return next(c for c in body["sections"] if c["id"] == "zz-cupboard")


for kind in ("community", ""):
    os.environ["NODE_KIND"] = kind
    for who, (client, headers, private) in READERS.items():
        card = cupboard(client, headers)
        shown = {(r["sensor_id"], r["metric"]): r["value"] for r in card["readouts"]}
        # a private node gives a reader who is not of the house its own sensors under other ids (test_own_ids_pg)
        ids = main._own_ids() if not kind and who in ("no token", "another node's token") else {}
        every = {(ids.get(s, s), m): v for s in ("zz-gauge", "zz-hush")
                 for m, v in (("pm25", 777.7), ("temp", 49.9), ("humidity", 99.0))}
        # a private one is taken out of the card altogether: not shown, not counted and not waited for
        kept = every if private else {k: v for k, v in every.items() if k[1] == "humidity"}
        assert (shown, card["expected"], card["missing"]) == (kept, len(kept), []), (kind or "house", who, card)
    for path in ("/issues", "/issues/days"):
        for who, (client, headers, private) in READERS.items():
            minute = None
            while minute != time.time() // 60:      # both answers inside one minute: a caption says "read at 21:30"
                minute = time.time() // 60
                a, b = said(client, headers, path), never_read(client, headers, path)
            assert ("777.7" in json.dumps(a)) is private or path == "/issues/days", (kind or "house", path, who)
            assert (a == b) is not private, (kind or "house", path, who)
    hush = [s for s in said(lan, ADMIN, "/issues")["stations"] if s["sensor_id"] == "zz-hush"]
    assert hush and hush[0]["read"]["pm25"]["value"] == 777.7, hush
    assert {h["mean"] for h in hush[0]["series"]["pm25"]} == {777.7}, hush
print("  /issues and /issues/days: a private channel is in the household's answer and in nobody else's")

# The alert events carry figures too: a peak, an action filled with averages, a message with both. A room with a
# private channel is in the household's events only; an event without one keeps its peak and loses the sentences,
# which were filled from every sensor of the house.
def event(issue, rooms, peak, said_):
    cur.execute("INSERT INTO alert_events (issue, kind, level, opened_at, last_seen_at, peak, rooms) "
                "VALUES (%s, 'sustained', 'act', now() - interval '1 hour', now(), %s, %s) RETURNING id",
                (issue, peak, rooms))
    eid = cur.fetchone()["id"]
    cur.execute("INSERT INTO event_messages (event_id, reason, kind, sent, mode, text) "
                "VALUES (%s, 'open', 'sustained', true, 'events', %s)", (eid, said_))
    cur.execute("INSERT INTO alerts (rule_id, sensor_id, level, text, event_id) "
                "VALUES ('zz/' || %s, %s, 'act', %s, %s)", (issue, rooms_ids[rooms[0]], said_, eid))
    return eid


rooms_ids = {"zz hush": "zz-hush", "zz gate": YARD}
os.environ["ALERT_ENGINE"] = "events"
HUSHED = event("air", ["zz hush"], 777.7, "hush says 777.7")
MIXED = event("heat", ["zz gate", "zz hush"], 41.5, "the gate and the hush say 41.5")
OPENLY = event("water", ["zz gate"], 12.3, "the gate says 12.3, inside 808.8")
WARM = event("heat", ["zz gate"], 31.5, "the gate is warm")
WIRE = []                                              # what a reader with no token gets wrong, all of it at once


def rung(rule, eid=None, sid="zz-hush"):
    """An alert of a sensor with a private channel, and the answer somebody gave it."""
    cur.execute("INSERT INTO alerts (rule_id, sensor_id, level, text, event_id) VALUES (%s, %s, 'act', 'x', %s) "
                "RETURNING id", (rule, sid, eid))
    aid = cur.fetchone()["id"]
    cur.execute("INSERT INTO actions (alert_id, stage, actor, note) VALUES (%s, 'acknowledged', 'zz', 'zz note')", (aid,))
    return aid


PACK = (main.issues.api.load().get("water") or {}).get("pack") or "water"
BELL, TIED, GATE = rung(f"{PACK}/zz"), rung("zz/tied", OPENLY), rung(f"{PACK}/zz", sid=YARD)
cur.execute("INSERT INTO sensors (sensor_id, source, name, lat, lon, kind, indoor, local) "
            "VALUES ('om-point', 'zz-forecast', 'zz forecast', %s, %s, 'model', false, false)", (LAT, LON))
cur.execute("INSERT INTO channel_roles (source, metric, role, declared_by) "
            "VALUES ('zz-forecast', 'temp_model', 'private', 'test')")
cur.execute("DELETE FROM readings WHERE metric = 'temp'")     # no thermometer outside: the forecast answers for it
heard("om-point", "temp_model", 66.6, 0)

for kind in ("community", ""):
    os.environ["NODE_KIND"] = kind
    for who, (client, headers, private) in READERS.items():
        body = said(client, headers, "/issues")
        rows = {e["id"]: e for e in body["events"]["open"]}
        days_ = [e["id"] for e in said(client, headers, "/issues/days")["events"]]
        text = json.dumps(body)
        if private:
            assert set(rows) >= {HUSHED, MIXED, OPENLY} and set(days_) >= {HUSHED, MIXED, OPENLY}, (kind, who, rows)
            assert rows[OPENLY]["message"]["text"].endswith("808.8") and rows[HUSHED]["peak"] == 777.7, (kind, who)
            assert "hush says" in text, (kind, who)
            assert {BELL, TIED, GATE} <= set(rows[OPENLY]["alerts"]), (kind, who, rows[OPENLY]["alerts"])
            assert {BELL, TIED, GATE} <= {x["alert_id"] for x in body["asks"]["actions"]}, (kind, who)
            assert rows[WARM]["context"]["outside"] == 66.6, (kind, who, rows[WARM]["context"])
            assert body["events"]["sent_24h"] == 11, (kind, who, body["events"]["sent_24h"])   # 4 messages, 7 alerts
            continue
        assert HUSHED not in rows and MIXED not in rows and HUSHED not in days_ and MIXED not in days_, (kind, who)
        assert OPENLY in rows and OPENLY in days_, (kind or "house", who, sorted(rows))
        assert rows[OPENLY]["peak"] == 12.3 and rows[OPENLY]["message"]["text"] is None, rows[OPENLY]
        assert rows[OPENLY]["action"] is None and not any(rows[OPENLY]["context"].values()), rows[OPENLY]
        for secret in ("hush says", "777.7", "808.8", "41.5"):
            assert secret not in text, (kind or "house", who, secret)
        # What it is told about: the gate's own two messages, the gate's four alerts, and the answer to one of them.
        for what, got, want in (
                ("an event's alerts", {BELL, TIED, GATE} & set(rows[OPENLY]["alerts"]), {GATE}),
                ("the answers", {BELL, TIED, GATE} & {x["alert_id"] for x in body["asks"]["actions"]}, {GATE}),
                ("a forecast's private channel", rows[WARM]["context"]["outside"], None),
                ("sent in a day", body["events"]["sent_24h"], 6)):
            if got != want:
                WIRE.append((kind or "house", who, what, got, want))
assert not WIRE, WIRE[:4]
print("  the alert events: a private room's stay with the household, and no sentence is filled from one for others")

# with no sensor outside, a reader without a token gets the model's hours, marked as a model's; with neither, a 404
cur.execute("DELETE FROM readings WHERE sensor_id = %s", (YARD,))
status, a = ask("air", False)
assert status == 200 and a["model"] is True and {h["value"] for h in a["hours"]} == {12.0}, (status, a)
status, a = ask("air", True)
assert a["model"] is False and {h["value"] for h in a["hours"]} == {43.21}, a
cur.execute("DELETE FROM readings WHERE sensor_id = 'cams-point'")
assert ask("air", False) == nothing, ask("air", False)
# what only the inside reads: a home's own reader gets its hours, and a community node gives them to nobody
for kind in ("community", ""):
    os.environ["NODE_KIND"] = kind
    status, a = ask("air", True)
    if kind:
        assert status == 200 and (a["hours"], a["low"], a["high"]) == ([], None, None) and a["why"]["en"], (kind, a)
        assert "43.21" not in json.dumps(a), "a community node sent the hours of its own room"
    else:
        assert {h["value"] for h in a["hours"]} == {43.21}, (kind, a)
    assert ask("air", False) == nothing, (kind, ask("air", False))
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

# the hour that comes twice when the clocks go back is two hours, each with its own readings
cur.execute("SET LOCAL TIME ZONE 'America/New_York'")  # as the node's own connection does with its zone
cur.execute("DELETE FROM readings WHERE sensor_id = 'zz-tide-cast'")   # whatever day it is today, only this night's two readings
for hour, value in ((5, 10.0), (6, 20.0)):             # 01:00 before the change, and 01:00 after it
    cur.execute("INSERT INTO readings (ts, sensor_id, metric, value) VALUES (%s, %s, 'fc_try_tide_m', %s)",
                (datetime(2026, 11, 1, hour, 10, tzinfo=timezone.utc), "zz-tide-cast", value))
got = hours._heard(cur, {"metrics": ["fc_try_tide_m"], "sensor_id": "zz-tide-cast"},
                   datetime(2026, 11, 1, 9, 30, tzinfo=timezone.utc), "America/New_York", False)
assert [(b.isoformat(), v) for b, v in got] == [("2026-11-01T01:00:00-04:00", 10.0), ("2026-11-01T01:00:00-05:00", 20.0)], got
print("  the night the clocks go back: two hours called 01:00, each with its own value")
con.rollback()
print("ok")
