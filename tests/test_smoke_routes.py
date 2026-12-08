"""GET /smoke: the states, that a stranger may read it and it names no place, the sums, the hours, an empty record, the
404, a write that fails, a write already running, and rows made under another rule.

Run: PACKS_DIR=packs PYTHONPATH=app python3 tests/test_smoke_routes.py
The mounted module (what app/packs.py::routers() loaded) has `db`, `smoke` and `issues` replaced by fakes: nothing here
opens a database.
"""
import contextlib
import os
import time
import types
from datetime import date

os.environ.update(PACKS_DIR="packs", ADMIN_TOKEN="admin-tok", NODE_LAT="-8.8", NODE_LON="115.1",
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
import packs  # noqa: E402

RT = packs.ROUTES["fire"]
CORE = RT.smoke_core
RID = CORE.rule_id()
STORE, CALLS = [], []
LOCK = {"free": True}


class Cur:
    def execute(self, sql, args=None):
        self.sql = sql
        if FAIL and FAIL[0] in sql:
            raise RuntimeError("the database went away")
        CALLS.append(("sql", " ".join(sql.split())))

    def fetchone(self):
        if "pg_try_advisory_lock" in self.sql:
            return {"ok": LOCK["free"]}
        return {}


class Con:
    closed = False

    def close(self):
        Con.closed = True

    @contextlib.contextmanager
    def cursor(self):
        yield Cur()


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
RT.smoke = types.SimpleNamespace(write=write, rows=lambda cur: list(STORE), start=lambda cur, *a, **k: date(2026, 9, 15))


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
RT.smoke.start = lambda cur, *a, **k: None
assert get().json()["starts"] is None
RT.smoke.start = lambda cur, *a, **k: date(2026, 9, 15)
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
              "wind": "measured"}, d2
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
assert [x[0] for x in CALLS].index("write") < len(CALLS)
print("  a failed write still answers; a held lock means no walk; the lock is released")

# ---- the lock itself failing: no walk, and a failed unlock closes the connection; never a 500
del CALLS[:]
FAIL[:] = ["pg_try_advisory_lock"]
r = get()
assert r.status_code == 200 and len(r.json()["days"]) == 2 and ("write",) not in CALLS, r.text
FAIL[:] = ["pg_advisory_unlock"]
Con.closed = False
r = get()
assert r.status_code == 200 and len(r.json()["days"]) == 2 and Con.closed, "a lock that cannot be released closes its connection"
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
print("smoke routes: ok")
