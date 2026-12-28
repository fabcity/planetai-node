"""What the keeper sees of warnings ahead: GET /warn (admin only, community nodes only), the view it is built from, the
heads-ups Next days draws, the text `planetai run forecast warn` prints, and the Data section's place on the page.
The three tables are lists behind a fake cursor; nothing opens a database.

    PYTHONPATH=app python3 tests/test_warn_routes.py
"""
import importlib.util
import json
import logging
import os
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
os.environ.update(NODE_KIND="community", NODE_NAME="Ungasan", ADMIN_TOKEN="admin-tok", NODE_TZ="Asia/Makassar",
                  DATABASE_URL="postgresql://unused/never-connected", PACKS_DIR=str(ROOT / "packs"),
                  PACKS_ENABLED="forecast,coast,fire", PACK_OUT=__import__("tempfile").mkdtemp())

import yaml  # noqa: E402

import settings  # noqa: E402
import warn as W  # noqa: E402
import warn_pg as P  # noqa: E402

ROWS = {"SHARE_LEVEL": "open", "ACT_TOKEN": "act-tok"}
settings._cache = {"at": time.time() + 1e9, "rows": ROWS}
TZ = ZoneInfo("Asia/Makassar")
at = lambda s: datetime.fromisoformat(s).replace(tzinfo=TZ)  # noqa: E731
NOW = at("2026-12-09T10:00")
D8, D9, D10, D11 = date(2026, 12, 8), date(2026, 12, 9), date(2026, 12, 10), date(2026, 12, 11)

# the hazards as the three packs declare them, read from their pack.yaml (the fire pack's module needs the ground
# library to load, which this suite does not)
HZ = []
for pack in ("forecast", "coast", "fire"):
    for b in yaml.safe_load((ROOT / "packs" / pack / "pack.yaml").read_text())["warn"]:
        HZ.append(W._hazard(pack, b, settings.get))
BY = {h.id: h for h in HZ}
assert [h.id for h in HZ] == ["rain", "heat", "swell", "smoke"]
assert BY["rain"].half_rule == "half" and BY["heat"].half_rule == "minus2" and BY["swell"].half_rule == "swell"
assert BY["smoke"].source_rules == {"forecast-cams": "half", "firms-upwind": "fires"} and BY["smoke"].reach == 1
assert BY["swell"].measured is False and BY["rain"].measured and BY["heat"].measured and BY["smoke"].measured
W.hazards = lambda get=None: list(HZ)
print("  _hazard keeps the rule names, and the coast pack says nothing measures its swell")


class Cur:
    """warn_runs, warn_heads and warn_outcomes as the keeper's queries read them, and nothing else."""

    def __init__(self):
        self.runs, self.heads, self.outcomes, self.sql = [], [], [], []
        self.rows = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def cursor(self):
        return self

    def execute(self, sql, args=()):
        s = " ".join(sql.split())
        self.sql.append(s)
        if s.startswith("SELECT source, day, value, at FROM warn_runs WHERE hazard = %s AND day >= %s"):
            h, since = args
            self.rows = [dict(r) for r in sorted(self.runs, key=lambda r: r["at"]) if r["hazard"] == h and r["day"] >= since]
        elif s.startswith("SELECT day, state, sent, texts, opened_at FROM warn_heads WHERE hazard = %s AND day >= %s"):
            h, since = args
            self.rows = [dict(r) for r in sorted(self.heads, key=lambda r: r["day"]) if r["hazard"] == h and r["day"] >= since]
        elif s.startswith("SELECT day, value, src FROM warn_outcomes WHERE hazard = %s AND day >= %s"):
            h, since = args
            self.rows = [dict(r) for r in sorted(self.outcomes, key=lambda r: r["day"]) if r["hazard"] == h and r["day"] >= since]
        elif s.startswith("SELECT hazard, day, state, sent, texts FROM warn_heads WHERE day = ANY(%s)"):
            self.rows = [dict(r) for r in sorted(self.heads, key=lambda r: (r["hazard"], r["day"])) if r["day"] in args[0]]
        else:
            raise AssertionError(f"SQL the fake does not know: {s}")

    def fetchall(self):
        return self.rows


def run(hazard, source, day, value, when):
    return dict(hazard=hazard, source=source, day=day, value=value, at=at(when))


def head(hazard, day, state, opened, sent=False, texts=None):
    return dict(hazard=hazard, day=day, state=state, sent=sent, opened_at=at(opened),
                texts=texts if texts is not None else {"en": f"{hazard} {state}\nsecond line", "id": f"{hazard} {state} id"})


cur = Cur()
# rain: three days that mattered. The 5th was warned two days ahead and happened; the 6th was warned and did not; the 7th
# happened with no warning. Today's (the 9th) and tomorrow's heads-ups are open.
for d, bm, om, out in ((5, 60, 30, 70), (6, 60, 40, 2), (7, 10, 5, 80)):
    day = date(2026, 12, d)
    cur.runs += [run("rain", "forecast-bmkg", day, bm, f"2026-12-{d - 2:02d}T10:00"), run("rain", "forecast-om", day, om, f"2026-12-{d - 2:02d}T10:00"),
                 run("rain", "forecast-bmkg", day, bm, f"2026-12-{d - 1:02d}T10:00"), run("rain", "forecast-om", day, om, f"2026-12-{d - 1:02d}T10:00")]
    cur.outcomes.append(dict(hazard="rain", day=day, value=out, src="digital-subak", made_at=at(f"2026-12-{d + 1:02d}T07:00")))
cur.heads += [head("rain", date(2026, 12, 5), "lapsed", "2026-12-03T10:00"), head("rain", date(2026, 12, 6), "off", "2026-12-04T10:00"),
              head("rain", D10, "possible", "2026-12-09T09:00"), head("rain", D9, "still_on", "2026-12-07T10:00"),
              head("heat", D9, "possible", "2026-12-08T10:00"), head("rain", date(2026, 11, 1), "lapsed", "2026-10-30T10:00")]
# swell: two models, four days seen the day before, nothing measured
for d, a, b in ((5, 3.0, 3.0), (6, 3.0, 1.3), (7, 3.0, 1.0), (8, 1.0, 1.0)):
    cur.runs += [run("swell", "forecast-marine", date(2026, 12, d), a, f"2026-12-{d - 1:02d}T10:00"),
                 run("swell", "forecast-gfswave", date(2026, 12, d), b, f"2026-12-{d - 1:02d}T10:00")]

view = P.keeper_view(cur, NOW)
assert [h["id"] for h in view["hazards"]] == ["rain", "heat", "swell", "smoke"]
rain, heat, swell, smoke = view["hazards"]
assert set(rain) == {"id", "feed", "line", "unit", "live", "open", "card", "bar", "proposals", "outcome_source"}, set(rain)
assert (rain["id"], rain["feed"], rain["line"], rain["live"], rain["outcome_source"]) == ("rain", "rain", 50.0, False, "digital-subak")
assert [(o["day"], o["state"], o["sent"]) for o in rain["open"]] == [("2026-12-09", "still_on", False), ("2026-12-10", "possible", False)], rain["open"]
assert rain["open"][0]["texts"] == {"en": "rain still_on\nsecond line", "id": "rain still_on id"}
print("  /warn's body: the hazards in the packs' order, each with its shape, the open heads-ups (not lapsed, not old) and its outcome source")

pair = rain["card"]["tomorrow"]["pair"]       # the 5th: no heads-up in the rows; the 6th: opened + off; the 7th: missed
assert rain["card"]["tomorrow"]["forecast-bmkg"]["hits"] == 1 and set(rain["card"]) == {"today", "tomorrow", "after"}
assert (pair["days_reached"], pair["hits"], pair["misses"], pair["false_alarms"]) == (2, 1, 1, 0), pair
assert rain["card"]["after"]["pair"]["hits"] == 1 and rain["card"]["after"]["pair"]["right_offs"] == 1, rain["card"]["after"]
# the 6th had a heads-up taken back and nothing happened: a right off, counted at the leads it was open at, never a false alarm
assert rain["bar"] == {"met": False, "days": 3, "warned": 2, "false_per_hit": 1.0}, rain["bar"]
assert [p["line"] for p in rain["proposals"]] == [30, 40, 50, 60, 70] and all("source_lines" not in p for p in rain["proposals"])
assert next(p for p in rain["proposals"] if p["line"] == 50) == {"line": 50, "hits": 1, "misses": 1, "false_alarms": 1}, rain["proposals"]   # the 6th opens at any line up to 60
print("  the scorecard is built from the tables: leads, the heads-up carried to the later leads, proposals at the five lines")

assert heat["outcome_source"] is None and heat["card"]["tomorrow"]["pair"]["days_reached"] == 0 and [o["state"] for o in heat["open"]] == ["possible"]
assert swell["card"] == {"agreed_days": 2, "days_seen": 4} and swell["outcome_source"] is None and swell["proposals"] == []
assert not any(k in swell["card"] for k in ("hits", "misses", "false_alarms", "tomorrow")), swell["card"]
assert swell["bar"]["met"] is False and smoke["card"]["tomorrow"]["pair"]["days_reached"] == 0
print("  swell's card says how often the two models agreed and counts no hit or miss; a hazard with no record is all zeros")

# live follows WARN_LIVE, and the bar follows the three settings
assert not any(h["live"] for h in view["hazards"])
ROWS["WARN_LIVE"] = " rain , swell,nonsense "
v2 = P.keeper_view(cur, NOW)
assert [h["live"] for h in v2["hazards"]] == [True, False, True, False], [h["live"] for h in v2["hazards"]]
ROWS.update(WARN_BAR_DAYS="2", WARN_BAR_WARNED="1", WARN_BAR_FALSE_PER_HIT="0")
v3 = P.keeper_view(cur, NOW)
assert v3["hazards"][0]["bar"] == {"met": True, "days": 2, "warned": 1, "false_per_hit": 0.0}, v3["hazards"][0]["bar"]
ROWS.update(WARN_BAR_DAYS="x", WARN_BAR_WARNED="", WARN_BAR_FALSE_PER_HIT="-")
assert P.keeper_view(cur, NOW)["hazards"][0]["bar"] == {"met": False, "days": 3, "warned": 2, "false_per_hit": 1.0}, "unreadable settings are the defaults"
for k in ("WARN_LIVE", "WARN_BAR_DAYS", "WARN_BAR_WARNED", "WARN_BAR_FALSE_PER_HIT"):
    ROWS.pop(k)
print("  live is true only for a hazard named in WARN_LIVE; the bar reads its three settings, and a bad one is the default")

# a private node reads nothing
os.environ["NODE_KIND"] = "home"
p = Cur()
assert P.keeper_view(p, NOW) == {"hazards": []} and p.sql == []
assert P.heads_by_day(p, [D9]) == {} and p.sql == []
os.environ["NODE_KIND"] = "community"

# Next days: the open heads-ups of each date, with their words and whether they were sent
by = P.heads_by_day(cur, [D9, D10, D11])
assert sorted(by) == ["2026-12-09", "2026-12-10"], by
assert [(w["hazard"], w["state"], w["sent"], w["live"]) for w in by["2026-12-09"]] == [("heat", "possible", False, False), ("rain", "still_on", False, False)]
assert by["2026-12-10"][0]["texts"]["id"] == "rain possible id"
cur.heads.append(head("rain", D11, "lapsed", "2026-12-09T09:00"))
assert "2026-12-11" not in P.heads_by_day(cur, [D9, D10, D11]), "a lapsed heads-up is not drawn"
ROWS["WARN_LIVE"] = "rain"
assert [w["live"] for w in P.heads_by_day(cur, [D9])["2026-12-09"]] == [False, True]
ROWS.pop("WARN_LIVE")
print("  Next days' heads-ups: by date, lapsed ones left out, live only for a hazard in WARN_LIVE")

# ---- the text `planetai run forecast warn` prints is the same figures
txt = W.as_text(view)
assert "rain  line 50" in txt and "in shadow" in txt and "2026-12-10  possible  not sent" in txt and "rain possible" in txt
assert "second line" not in txt, "the first line of each heads-up only"
assert "nothing measures this here" in txt and "agreed on 2 of 4 days" in txt and "bar not met" in txt
assert "a line of 30 on the day before" in txt and "what happened is read from digital-subak" in txt
print("  as_text prints the same view")

# the script itself: in its own folder first on sys.path, as `planetai run` starts it, it must still find app/warn.py
src = (ROOT / "packs/forecast/warn.py").read_text()
assert 'if __name__ == "__main__":' in src and "keeper_view" in src and "as_text" in src

# ---- the route
try:
    from fastapi.testclient import TestClient
except ImportError:
    print("warn routes: route checks skipped (pip install -r app/requirements.txt)")
    raise SystemExit(0)

logging.disable(logging.WARNING)
import main  # noqa: E402
import warn_routes  # noqa: E402

warn_routes._db = lambda: cur
c = TestClient(main.app)
adm = {"Authorization": "Bearer admin-tok"}
assert c.get("/warn").status_code == 403, "no token, or a token the node does not know, gets 403 from the share level, as on /subscribers"
assert c.get("/warn", headers={"Authorization": "Bearer act-tok"}).status_code == 401, "a node token that is not the admin one is refused with 401"
assert c.get("/warn", headers={"Authorization": "Bearer nope"}).status_code == 403
os.environ["NODE_KIND"] = "home"
r = c.get("/warn", headers=adm)
assert r.status_code == 409 and r.json() == {"error": main.placewords.NO_ACT}, r.text
os.environ["NODE_KIND"] = "community"
r = c.get("/warn", headers=adm)
assert r.status_code == 200, r.text
body = r.json()
assert [h["id"] for h in body["hazards"]] == ["rain", "heat", "swell", "smoke"] and body["hazards"][0]["card"]["tomorrow"]["pair"]["hits"] == 1
assert body["hazards"][2]["card"] == {"agreed_days": 2, "days_seen": 4}
assert json.dumps(body)
print("  /warn: 403 with no token, 401 with the reply token, 409 on a private node, 200 with the shape from seeded rows")
assert not any("feed_queue" in s for s in cur.sql), "nothing here touches feed_queue"
assert c.post("/warn", headers=adm).status_code == 405 and c.delete("/warn", headers=adm).status_code == 405, "a view, never a write"
# Next days: the forecast route hands the keeper's screen each day's open heads-ups, and a stranger none
import packs  # noqa: E402

RT = packs.ROUTES["forecast"]
RT.q = lambda *a, **k: []
RT._issue_lines = lambda: {}
RT.warn_pg.open_heads = lambda days: P.heads_by_day(cur, days)
RULE = {"key": "rain", "label": {"en": "Rain"}, "line": 50, "unit": "mm", "sources": ["forecast-om"], "day_starts": 6, "crosses": []}
RT.warn_pg.watching = lambda days, now, cur=None, off=frozenset(): [RULE]
today = datetime.now(TZ).date()
cur.heads[:] = [head("rain", today + timedelta(days=1), "possible", "2026-12-09T09:00")]
mine = RT.forecast(72, trusted=True)
assert [d["date"] for d in mine["days"]] == [(today + timedelta(days=k)).isoformat() for k in range(3)]
tomorrow = mine["days"][1]["warnings"]
assert [(w["hazard"], w["state"], w["sent"], w["live"]) for w in tomorrow] == [("rain", "possible", False, False)], tomorrow
assert mine["days"][0]["warnings"] == [] and mine["days"][2]["warnings"] == []
assert all("warnings" not in d for d in RT.forecast(72, trusted=False)["days"]), "a stranger reads no heads-up"
assert mine["watches"] == [RULE] and RT.forecast(72, trusted=False)["watches"] == [], "a rule says what is not sent yet: the keeper's only"
print("  the forecast route adds each day's open heads-ups for the keeper's screen, and none for a stranger")

# the script, started as `planetai run forecast warn` starts it: its own folder first on sys.path. It must find the app's
# modules (it gets as far as asking the database) and not itself
import subprocess  # noqa: E402

if importlib.util.find_spec("psycopg"):
    r = subprocess.run([sys.executable, "-c", 'import os, runpy, sys; import settings; p = sys.argv[1]; sys.argv = sys.argv[1:]; '
                        'sys.path[0] = os.path.dirname(p); runpy.run_path(p, run_name="__main__")', str(ROOT / "packs/forecast/warn.py")],
                       cwd=ROOT / "app", capture_output=True, text=True,
                       env={**os.environ, "DATABASE_URL": "postgresql://x:x@127.0.0.1:1/x"})
    assert "OperationalError" in r.stderr and "ImportError" not in r.stderr, r.stderr[-800:]
    print("  planetai run forecast warn starts with its own folder first on the path and reaches the database")
print("warn routes: the keeper's view, Next days' heads-ups, the text, the route")
