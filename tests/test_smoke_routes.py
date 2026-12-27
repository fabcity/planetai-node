"""GET /smoke: the states, that a stranger may read it and it names no place, the sums, the hours, an empty record, the
404s (the pack left out, a private node), a write that fails, a write already running, a fresh record, an unlock that
closes the connection, and rows made under another rule.

Run: PACKS_DIR=packs PYTHONPATH=app python3 tests/test_smoke_routes.py
The mounted module (what app/packs.py::routers() loaded) has `db`, `smoke` and `issues` replaced by fakes: nothing here
opens a database.
"""
import contextlib
import json
import os
import time
import types
from datetime import date

os.environ.update(PACKS_DIR="packs", ADMIN_TOKEN="admin-tok", NODE_LAT="-8.8", NODE_LON="115.1", NODE_KIND="community",
                  DATABASE_URL="postgresql://unused/never-connected")
os.environ.pop("NODE_TZ", None)

try:
    from fastapi.testclient import TestClient
except ImportError:
    print("smoke routes: skipped (pip install -r app/requirements.txt)")
    raise SystemExit(0)

import settings  # noqa: E402
ROWS = {"PACKS_ENABLED": "", "SHARE_LEVEL": "open"}
settings._cache = {"at": time.time() + 1e9, "rows": ROWS}

import main  # noqa: E402
main._HOUSE["at"] = 1e12     # there is no database here to read the node's own sensors from
import packs  # noqa: E402

main._INDOOR.update(at=1.0, ids=set(), names=set())    # a community node has read its indoor sensors: none
RT = packs.ROUTES["fire"]
CORE = RT.smoke_core
RID = CORE.rule_id()
STORE, CALLS = [], []
ARR = {"look": [], "days": []}      # the newest look for smoke arriving, and the local days the node said so
LOCK = {"free": True}


class Cur:
    def __init__(self, con):
        self.con = con

    def execute(self, sql, args=None):
        if self.con.closed:
            raise RuntimeError("the connection is closed")
        self.sql = sql
        if FAIL and FAIL[0] in sql:
            raise RuntimeError("the database went away")
        CALLS.append(("sql", " ".join(sql.split())))

    def fetchone(self):
        if "pg_try_advisory_lock" in self.sql:
            return {"ok": LOCK["free"]}
        return {}

    def fetchall(self):
        if "smoke-local" in self.sql:
            return ARR["look"]
        return [{"day": d} for d in ARR["days"]] if "FROM alerts" in self.sql else []


class Con:
    def __init__(self):
        self.closed = False
        OPENED.append(self)

    def close(self):
        self.closed = True

    @contextlib.contextmanager
    def cursor(self):
        yield Cur(self)


OPENED = []


@contextlib.contextmanager
def fake_db():
    yield Con()


def write(cur, decl, since=None, now=None):
    CALLS.append(("write",))
    if WRITE_ERR:
        raise RuntimeError("the outdoor series is gone")
    return 0


WRITE_ERR = []
FAIL = []
RT.db = types.SimpleNamespace(db=fake_db)
RT.issues = types.SimpleNamespace(load=lambda: {})
FRESH = {"v": False}


def rows(cur):
    cur.execute("SELECT the stored rows")
    return list(STORE)


def fresh(cur):
    CALLS.append(("fresh",))
    return FRESH["v"]


def starts_on(d):
    def start(cur, *a, **k):
        CALLS.append(("start",))
        cur.execute("SELECT the first reading")
        return d
    return start


# ---- smoke.fresh, the real one, on a cursor that answers its two questions
REAL = RT.smoke
from datetime import datetime, timedelta, timezone  # noqa: E402


class FreshCur:
    def __init__(self, row):
        self.row, self.q = row, None

    def execute(self, sql, args=None):
        self.q = sql

    def fetchone(self):
        return {"tz": "Asia/Makassar"} if "TimeZone" in self.q else self.row


NOW = datetime(2026, 12, 8, 2, tzinfo=timezone.utc)                  # 10:00 on 8 Dec in Bali: yesterday is the 7th
Y = date(2026, 12, 7)
assert REAL.fresh(FreshCur({"day": Y, "made_at": NOW - timedelta(minutes=20)}), NOW)
assert not REAL.fresh(FreshCur({"day": Y, "made_at": NOW - timedelta(minutes=61)}), NOW), "made over an hour ago"
assert not REAL.fresh(FreshCur({"day": date(2026, 12, 6), "made_at": NOW}), NOW), "yesterday not written yet"
assert not REAL.fresh(FreshCur(None), NOW), "no row under the rule"
assert not REAL.fresh(FreshCur({"day": Y, "made_at": None}), NOW)
print("  fresh: yesterday's row, made in the last hour, and nothing else")

RT.smoke = types.SimpleNamespace(write=write, rows=rows, fresh=fresh, start=starts_on(date(2026, 9, 15)))


def day(d, smoke, judged=24, mask=0, sector=None, wind="none", peak=None, first=None, rule=None):
    return {"day": d, "smoke_hours": smoke, "judged_hours": judged, "high_hours": smoke, "peak": peak, "first_hour": first,
            "hour_mask": mask, "sector": sector, "wind": wind, "stations": 3, "distance": "ring", "rule": rule or RID}


def m(*hours):
    return sum(1 << h for h in hours)


c = TestClient(main.app)
get = lambda: c.get("/smoke")      # noqa: E731  no token: a stranger


# ---- an empty record names its start
r = get()
assert r.status_code == 200, r.text
assert r.json()["schema"] == "smoke-days-v0" and r.json()["days"] == [] and r.json()["starts"] == "2026-09-15", r.json()
RT.smoke.start = starts_on(None)
assert get().json()["starts"] is None
RT.smoke.start = starts_on(date(2026, 9, 15))
del CALLS[:]
get()
assert [x for x in CALLS if x == ("start",)] == [("start",)], "the start is asked for once a request"
print("  no rows: an empty list and the day the record can begin (null while the node has no outdoor air)")

# ---- the states, the rule from smoke_core, the privacy of the body
STORE[:] = [day("2026-10-01", 0, judged=10),
            day("2026-10-02", 3, mask=m(17, 18, 19), sector="NW", wind="measured", peak=52.4, first=17),
            day("2026-10-03", 1, mask=m(18), sector="N", wind="forecast", peak=30.0, first=18),
            day("2026-11-04", 2, mask=m(18, 19, 20), wind="calm", peak=None, first=18),
            day("2026-11-05", 0, judged=24),
            day("2026-11-06", 2, mask=m(8, 9), wind="mixed", peak=40.6, first=8),
            day("2026-11-07", 0, judged=18),
            day("2026-11-08", 2, judged=17, mask=m(5, 6), sector="E", wind="measured", peak=60.0, first=5),
            day("2026-09-01", 5, mask=m(1), wind="none", rule="99/9/9/9/9")]
j = get().json()
assert j["rule"] == {"line": CORE.RULE["line"], "ratio": CORE.RULE["ratio"], "hours": CORE.RULE["hours"],
                     "stations": CORE.RULE["stations"]}, j["rule"]
st = {d["day"]: d["state"] for d in j["days"]}
assert st == {"2026-10-01": "unheard", "2026-10-02": "smoke", "2026-10-03": "clear", "2026-11-04": "smoke",
              "2026-11-05": "clear", "2026-11-06": "smoke", "2026-11-07": "clear", "2026-11-08": "unheard"}, st
assert j["from"] == "2026-10-01" and j["to"] == "2026-11-08" and j["distance"] == "ring"
d2 = [d for d in j["days"] if d["day"] == "2026-10-02"][0]
assert d2 == {"day": "2026-10-02", "state": "smoke", "smoke_hours": 3, "peak": 52, "first_hour": 17, "sector": "NW",
              "wind": "measured", "arriving": False}, d2
assert j["arriving"] is None
assert [d for d in j["days"] if d["day"] == "2026-11-04"][0]["peak"] is None
assert not any(d["day"] == "2026-09-01" for d in j["days"]), "a row of another rule is not this record"
body = get().text.lower().replace('"stations":', "")      # the rule's own count of stations
for w in ("sensor", "lat", "lon", "bearing", "bad-", "station", "degrees"):
    assert w not in body, w
print("  unheard under 18 judged hours, smoke at the rule's hours, clear otherwise; the body names no place; rows of another rule left out")

# ---- the sums
assert sum(x["smoke"] + x["clear"] + x["unheard"] for x in j["months"]) == len(j["days"])
assert j["months"] == [{"month": "2026-10", "smoke": 1, "clear": 1, "unheard": 1},
                       {"month": "2026-11", "smoke": 2, "clear": 2, "unheard": 1}], j["months"]
assert sum(j["sectors"].values()) == 3, j["sectors"]       # the smoke days only: NW, calm, mixed
assert j["sectors"]["NW"] == 1 and j["sectors"]["calm"] == 1 and j["sectors"]["mixed"] == 1 and j["sectors"]["none"] == 0
assert j["sectors"]["N"] == 0 and j["sectors"]["E"] == 0, "a clear or unheard day's wind is not counted"
assert list(j["sectors"]) == list(CORE.SECTORS) + ["calm", "mixed", "none"]
print("  months add up to all days; sectors to the smoke days only")

# ---- hours from masks, smoke days only
assert len(j["hours"]) == 24
assert j["hours"][18] == 2 and j["hours"][17] == 1 and j["hours"][19] == 2 and j["hours"][20] == 1 and j["hours"][8] == 1, j["hours"]
assert j["hours"][5] == 0, "an unheard day's hours are not counted"
STORE[:] = [day("2026-10-02", 3, mask=m(17, 18, 19), sector="NW", wind="measured", first=17),
            day("2026-10-03", 3, mask=m(18, 19, 20), sector="NW", wind="measured", first=18)]
h = get().json()["hours"]
assert h[18] == 2 and h[17] == 1 and sum(h) == 6, h
print("  hours[h] counts the smoke days whose mask has bit h")

# ---- high: the judged days on which most judged hours were over the line
assert j["high"] == 0, j["high"]
hi = lambda d, high, judged=24: {**day(d, 0, judged=judged), "high_hours": high}   # noqa: E731
KEEP = list(STORE)
STORE[:] = [hi("2026-10-01", 13), hi("2026-10-02", 12), hi("2026-10-03", 20, judged=10), hi("2026-10-04", 18, judged=20), hi("2026-10-05", None)]
j2 = get().json()
STORE[:] = KEEP
assert j2["high"] == 2 and isinstance(j2["high"], int), j2["high"]     # 13 of 24 and 18 of 20; 12 of 24 is not most; an unheard day is not counted
print("  high counts the judged days with more than half their judged hours over the line, unheard days left out")

# ---- smoke arriving: the side it comes from now, and the days the node said so
ARR["look"] = [{"metric": "smoke_local", "value": 1.0}, {"metric": "smoke_local_sector", "value": 1.0},
               {"metric": "smoke_local_pm25", "value": 61.0}, {"metric": "smoke_local_km_from", "value": 10.0},
               {"metric": "smoke_local_km_to", "value": 25.0}]
ARR["days"] = [date(2026, 10, 3), date(2026, 11, 5)]      # the 5th of November is outside the two stored days
j = get().json()
assert j["arriving"] == {"sector": 1, "from": 10, "to": 25}, j["arriving"]
assert [d["day"] for d in j["days"] if d["arriving"]] == ["2026-10-03"]
assert "61" not in json.dumps(j["arriving"]), "the reading itself stays on the node"
FAIL[:] = ["smoke-local"]
j = get().json()
assert j["arriving"] is None and not any(d["arriving"] for d in j["days"]) and len(j["days"]) == 2, "a failed read adds nothing"
FAIL.clear()
ARR["look"], ARR["days"] = [], []
print("  smoke arriving: a direction of eight and a band while the newest look says so, the days it was said, nothing on a failed read")

# ---- the route answers from what is stored when the write fails or another request holds the lock
del CALLS[:]
WRITE_ERR.append(1)
r = get()
assert r.status_code == 200 and len(r.json()["days"]) == 2 and ("write",) in CALLS, r.text
WRITE_ERR.clear()
del CALLS[:]
LOCK["free"] = False
r = get()
assert r.status_code == 200 and len(r.json()["days"]) == 2 and ("write",) not in CALLS, "no lock, no walk"
LOCK["free"] = True
del CALLS[:]
get()
assert ("write",) in CALLS
sqls = [x[1] for x in CALLS if x[0] == "sql"]
assert any("pg_try_advisory_lock" in s for s in sqls) and any("pg_advisory_unlock" in s for s in sqls)
order = [x[0] if x[0] != "sql" else x[1] for x in CALLS]
at = lambda pred: next(i for i, x in enumerate(order) if pred(x))   # noqa: E731
assert at(lambda x: "pg_try_advisory_lock" in x) < at(lambda x: x == "fresh") < at(lambda x: x == "write") \
    < at(lambda x: "the stored rows" in x) < at(lambda x: "pg_advisory_unlock" in x), order
assert ("start",) not in CALLS, "rows under the rule: the start is not asked for"
print("  a failed write still answers; a held lock means no walk; lock, fresh, write, read, then unlock")

# ---- fresh: yesterday's row made in the last hour is not written again
del CALLS[:]
FRESH["v"] = True
r = get()
assert r.status_code == 200 and ("fresh",) in CALLS and ("write",) not in CALLS, CALLS
FRESH["v"] = False
print("  a fresh record is read, not walked again")

# ---- the lock itself failing: no walk, and a failed unlock closes the connection; never a 500
del CALLS[:]
FAIL[:] = ["pg_try_advisory_lock"]
r = get()
assert r.status_code == 200 and len(r.json()["days"]) == 2 and ("write",) not in CALLS, r.text
FAIL[:] = ["pg_advisory_unlock"]
del OPENED[:]
r = get()
assert r.status_code == 200 and len(r.json()["days"]) == 2 and OPENED[-1].closed, "a lock that cannot be released closes its connection"
keep = list(STORE)
STORE[:] = []
del OPENED[:]
r = get()
assert r.status_code == 200 and r.json()["starts"] == "2026-09-15" and OPENED[-1].closed, ("an empty record reads its start before the unlock", r.text)
STORE[:] = keep
FAIL.clear()
print("  a lock that fails to take or to release never makes it a 500")

# ---- rows of another rule only: the record has not begun under this one
keep = list(STORE)
STORE[:] = [day("2026-09-01", 5, mask=m(1), rule="99/9/9/9/9")]
j = get().json()
assert j["days"] == [] and j["starts"] == "2026-09-15", j
STORE[:] = keep
print("  rows of another rule only: empty, and it names its start")

# ---- the gate
ROWS["PACKS_ENABLED"] = "forecast"
assert get().status_code == 404, "the pack left out of PACKS_ENABLED is a 404"
ROWS["PACKS_ENABLED"] = ""
print("  404 while the pack is left out")

# ---- a private node keeps no record: 404, and nothing is written
del CALLS[:]
for k in ("home", ""):
    os.environ["NODE_KIND"] = k
    r = get()
    assert r.status_code == 404 and "community node" in r.json()["detail"], r.text
assert not CALLS, "a private node asks nothing of the database"
os.environ["NODE_KIND"] = "district"
assert get().status_code == 200, "a district keeps it too"
os.environ["NODE_KIND"] = "community"
print("  a private node answers 404 and writes nothing")
print("smoke routes: ok")
