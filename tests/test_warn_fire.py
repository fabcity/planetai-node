"""Smoke declared by the fire pack for warnings ahead: the `warn:` block, the pack's day values for the air forecast,
the fires upwind and the calm morning, and the outcome read from `smoke_days`.

The fires come from the pack's own file under PACK_OUT, so the test writes one there. The day values and the outcome
are replayed in DuckDB over readings built for the case (tests/trustdb.py); that part skips when duckdb is absent.

    PYTHONPATH=app python3 tests/test_warn_fire.py
"""
import json
import math
import os
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "tests"))
os.environ.setdefault("DATABASE_URL", "postgresql://unused/never-connected")
os.environ["PACKS_DIR"] = str(ROOT / "packs")
os.environ["PACKS_ENABLED"] = "fire,forecast"
LAT, LON = -8.8271, 115.15709
os.environ["NODE_LAT"], os.environ["NODE_LON"] = str(LAT), str(LON)
os.environ["PACK_OUT"] = tempfile.mkdtemp()
for k in ("FIRE_LOCAL_KM", "FIRE_REGION_KM"):
    os.environ.pop(k, None)

import feeds  # noqa: E402
import ground  # noqa: E402
import packs  # noqa: E402
import warn as W  # noqa: E402
import yaml  # noqa: E402

TZ = ZoneInfo("Asia/Makassar")
UTC = timezone.utc

# ---- hazards(): what the fire pack declares
SET = {}
get = lambda k, d="": SET.get(k, d)  # noqa: E731
hz = {h.id: h for h in W.hazards(get=get)}
assert set(hz) == {"rain", "heat", "smoke"}, set(hz)
smoke = hz["smoke"]
assert (smoke.pack, smoke.feed, smoke.sources, smoke.line, smoke.half, smoke.unit) == (
    "fire", "air", ("forecast-cams", "firms-upwind"), 25.0, 12.5, "µg/m³"), smoke
assert smoke.reach == 1.0 and smoke.scored == ("calm-morning",) and smoke.icon == "😷" and smoke.feed in feeds.names()
assert smoke.per_source == {"forecast-cams": (25.0, 12.5), "firms-upwind": (25.0, 13.0)}, smoke.per_source
assert smoke.reads == {"forecast-cams": ("forecast-cams",),
                       "firms-upwind": ("firms-fires", "forecast-bmkg", "forecast-om"),
                       "calm-morning": ("forecast-bmkg", "forecast-om")}, smoke.reads
for state in ("possible", "still_on", "off", "back_on"):
    assert set(smoke.words[state]) == {"en", "id"}, state
    for lang in ("en", "id"):
        line = W.render(smoke, state, lang, {"icon": smoke.icon, "when": {"en": "tomorrow", "id": "besok"}, "lo": 1, "hi": 2})
        assert line and "{" not in line and line.count("\n") <= 1, (state, lang, line)
        assert "BMKG" not in line and "µg" not in line and "mm" not in line, (state, lang, line)
assert "Smoke" in W.render(smoke, "possible", "en", {"icon": "x", "when": {"en": "tomorrow"}})
# the air forecast at its line, the fires at half of theirs (13), and the other way round; each source has its own half
assert W.agrees(smoke, {"forecast-cams": 26, "firms-upwind": 13})
assert not W.agrees(smoke, {"forecast-cams": 26, "firms-upwind": 12})       # half of 25 fires, rounded up, is 13
assert W.agrees(smoke, {"forecast-cams": 12.5, "firms-upwind": 25})
assert not W.agrees(smoke, {"forecast-cams": 12.4, "firms-upwind": 25})     # half of 25 µg/m³ is 12.5
assert not W.agrees(smoke, {"forecast-cams": 24, "firms-upwind": 24})
assert not W.agrees(smoke, {"forecast-cams": 26, "firms-upwind": None})
SET.update(WARN_SMOKE_PM25="30", WARN_SMOKE_FIRES="10")                    # both lines are settings
s2 = {h.id: h for h in W.hazards(get=get)}["smoke"]
assert s2.per_source == {"forecast-cams": (30.0, 15.0), "firms-upwind": (10.0, 5.0)} and s2.line == 30.0, s2
SET.update(WARN_SMOKE_PM25="", WARN_SMOKE_FIRES="")                          # blank is the default
assert {h.id: h for h in W.hazards(get=get)}["smoke"].per_source == smoke.per_source
SET.clear()
os.environ["PACKS_ENABLED"] = "forecast"                                   # the fire pack off declares nothing
assert "smoke" not in {h.id for h in W.hazards(get=get)}
os.environ["PACKS_ENABLED"] = "fire,forecast"
print("ok  hazards() reads the fire pack's smoke")

# ---- the settings are declared the way WARN_HEAT_FELT and WARN_SWELL_M are
import settings  # noqa: E402
for key, default in (("WARN_SMOKE_PM25", "25"), ("WARN_SMOKE_FIRES", "25")):
    assert settings.RUNTIME[key][0] == "alerts", key
    assert key in (ROOT / ".env.example").read_text(), key
    assert yaml.safe_load((ROOT / "data" / "env_defaults.yml").read_text())[key]["default"] == default, key
    assert f"`{key}`" in (ROOT / "docs" / "site" / "configuration.md").read_text(), key
print("ok  WARN_SMOKE_PM25 and WARN_SMOKE_FIRES are settings")

# ---- the pack's day values and outcome
try:
    import duckdb  # noqa: F401
    import trustdb
except ImportError:
    print("  - day values and outcome skipped (pip install duckdb)")
    sys.exit(0)

fw = packs.module("fire", "warn")
assert fw is not None and callable(fw.day_values) and callable(fw.outcome)
fa = packs.module("fire")


class Cur:
    """psycopg's cursor over DuckDB: %s placeholders, rows as dicts."""
    def __init__(self, con):
        self.con, self.res = con, None

    def execute(self, sql, params=()):
        self.res = self.con.execute(sql.replace("%s", "?"), list(params))
        return self

    def fetchall(self):
        cols = [d[0] for d in self.res.description]
        return [dict(zip(cols, r)) for r in self.res.fetchall()]


def local(y, mo, d, h, mi=0):
    return datetime(y, mo, d, h, mi, tzinfo=TZ).astimezone(UTC)


WHO = [("forecast-cams", "forecast-cams", "CAMS", LAT, LON, False, False, "model"),
       ("forecast-cams-8a1", "forecast-cams", "CAMS neighbour", -8.7, 115.25, False, False, "model"),
       ("forecast-bmkg", "forecast-bmkg", "BMKG", LAT, LON, False, False, "model"),
       ("forecast-om", "forecast-om", "Open-Meteo", LAT, LON, False, False, "model"),
       ("forecast-om-8a1", "forecast-om", "Open-Meteo neighbour", -8.7, 115.25, False, False, "model"),
       ("bmkg-synop", "bmkg-synop", "Ngurah Rai SYNOP", -8.75, 115.17, False, False, "portal")]


def node(rows, who=WHO):
    n = trustdb.Node(rows, who, tz="Asia/Makassar")
    # DuckDB has no to_regclass: the catalogue answers the same question, and a missing table gives NULL
    n.con.execute("CREATE MACRO to_regclass(n) AS (SELECT any_value(table_name) FROM information_schema.tables "
                  "WHERE table_name = n)")
    return n, Cur(n.con)


d8, d9, d10, d11, d12 = (date(2026, 12, n) for n in (8, 9, 10, 11, 12))
NOW = local(2026, 12, 9, 12)

# CAMS: the highest hourly fc_pm25 at the node's own point in the day's window
cams = [(local(2026, 12, 10, 9), "forecast-cams", "fc_pm25", 31.0), (local(2026, 12, 10, 15), "forecast-cams", "fc_pm25", 44.4),
        (local(2026, 12, 10, 21), "forecast-cams", "fc_pm25", 20.0),
        (local(2026, 12, 11, 3), "forecast-cams", "fc_pm25", 52.0),            # 03:00 on the 11th is the 10th's night
        (local(2026, 12, 11, 8), "forecast-cams", "fc_pm25", 18.0),
        (local(2026, 12, 11, 14), "forecast-cams", "fc_pm25", 9.0),
        (local(2026, 12, 12, 10), "forecast-cams", "fc_pm25", 24.96),             # kept as it is: 24.96 is not 25.0
        (local(2026, 12, 10, 12), "forecast-cams-8a1", "fc_pm25", 99.0),         # a neighbouring cell: never read
        (local(2026, 12, 10, 12), "forecast-cams", "fc_uv", 12.0)]                # another metric
n, cur = node(cams)
got = fw.day_values(cur, "smoke", "forecast-cams", [d9, d10, d11, d12], TZ)
assert got == {d10: (52.0, 3), d11: (18.0, 8), d12: (24.96, 10)}, got                              # no row, no day; the earliest hour on a tie
assert fw.day_values(cur, "smoke", "forecast-cams", [], TZ) == {}
assert fw.day_values(cur, "rain", "forecast-cams", [d10], TZ) == {}
assert fw.day_values(cur, "smoke", "forecast-gone", [d10], TZ) == {}
assert fw.day_values(cur, "smoke", "predict", [d10], TZ) == {}, "a source the pack does not give is no row"
print("ok  CAMS day values")


# ---- fires upwind, from the pack's own file
def dest(lat, lon, bearing, km):
    """The point km away from (lat, lon) along a compass bearing."""
    p1, l1, b, d = math.radians(lat), math.radians(lon), math.radians(bearing), km / 6371.0
    p2 = math.asin(math.sin(p1) * math.cos(d) + math.cos(p1) * math.sin(d) * math.cos(b))
    l2 = l1 + math.atan2(math.sin(b) * math.sin(d) * math.cos(p1), math.cos(d) - math.sin(p1) * math.sin(p2))
    return math.degrees(p2), math.degrees(l2)


MID = ground.middle(LAT, LON)
CHECKED = (NOW - timedelta(hours=2)).timestamp()


def spot(bearing, km, ago_h=3.0, checked=CHECKED, frp=10.0):
    la, lo = dest(*MID, bearing, km)
    assert abs((fa.bearing(*MID, la, lo) - bearing + 180) % 360 - 180) < 0.5
    return [checked - ago_h * 3600, la, lo, frp]


def state(spots_by_sat, checked=CHECKED, ok=...):
    """The pack's file: `checked` is the last attempt and `ok` the last poll a satellite answered (the same, by default)."""
    f = Path(os.environ["PACK_OUT"]) / "fire" / "state.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    body = {"checked": checked, "files": {s: {"spots": sp} for s, sp in spots_by_sat.items()}}
    if ok is not None:
        body["ok"] = checked if ok is ... else ok
    f.write_text(json.dumps(body))
    return f


def wind(sid, d, hours, deg):
    return [(local(2026, 12, d, h), sid, "fc_wind_direction", v) for h, v in zip(hours, deg)]


A, B = spot(120, 30), spot(200, 40)
old, far = spot(130, 60, ago_h=30.0), spot(130, 200)
state({"noaa-20": [A, B, old, far], "noaa-21": [[A[0] + 3000, A[1], A[2], 12.0]]})       # the same burning place, seen twice
rows = (wind("forecast-bmkg", 10, (8, 12, 16), (130, 135, 140))
        + wind("forecast-bmkg", 9, (5,), (300,))                                           # 05:00 on the 9th is the 8th's: outside both
        + wind("forecast-om", 9, (9, 14), (125, 125))                                      # only Open-Meteo for the 9th
        + wind("forecast-bmkg", 12, (10, 14), (20, 20)) + wind("forecast-om", 12, (10, 14), (120, 120))
        + wind("forecast-om-8a1", 11, (10, 14), (120, 120)))                               # another point: never read
n, cur = node(rows)
got = fw.day_values(cur, "smoke", "firms-upwind", [d9, d10, d11, d12], TZ, now=NOW)
assert got[d10] == (1.0, None), got                  # wind from 135: the fire at 120 is upwind, the one at 200 and the old and far are not
assert got[d9] == (1.0, None), got                   # no BMKG that day: Open-Meteo's 125
assert got[d11] == (0.0, None), got                  # a look, and no wind forecast (the neighbour's is not read): 0, never a missing row
assert got[d12] == (0.0, None), got                  # BMKG wins over Open-Meteo: wind from 20, nothing upwind
assert set(got) == {d9, d10, d11, d12}
assert fw.day_values(cur, "smoke", "firms-upwind", [], TZ, now=NOW) == {}
assert fw.day_values(cur, "rain", "firms-upwind", [d10], TZ, now=NOW) == {}

# the circular mean runs across north: 350 and 10 are 0, not 180
state({"noaa-20": [spot(5, 25), spot(180, 25), spot(90, 25)]})
n, cur = node(wind("forecast-bmkg", 10, (8, 14), (350, 10)))
assert fw.day_values(cur, "smoke", "firms-upwind", [d10], TZ, now=NOW) == {d10: (1.0, None)}
# the ring is the pack's own: FIRE_REGION_KM
state({"noaa-20": [spot(130, 100), spot(130, 140)]})
n, cur = node(wind("forecast-bmkg", 10, (8,), (135,)))
assert fw.day_values(cur, "smoke", "firms-upwind", [d10], TZ, now=NOW) == {d10: (2.0, None)}
os.environ["FIRE_REGION_KM"] = "120"
assert fw.day_values(cur, "smoke", "firms-upwind", [d10], TZ, now=NOW) == {d10: (1.0, None)}
os.environ.pop("FIRE_REGION_KM")

# the look: at most 12 h old, otherwise no value at all (never 0)
state({"noaa-20": [spot(130, 30)]})
assert fw.day_values(cur, "smoke", "firms-upwind", [d10], TZ, now=NOW) == {d10: (1.0, None)}
assert fw.day_values(cur, "smoke", "firms-upwind", [d10], TZ, now=datetime.fromtimestamp(CHECKED + 12 * 3600, UTC)) == {d10: (1.0, None)}
assert fw.day_values(cur, "smoke", "firms-upwind", [d10], TZ, now=datetime.fromtimestamp(CHECKED + 12 * 3600 + 1, UTC)) == {}
assert fw.day_values(cur, "smoke", "firms-upwind", [d10], TZ, now=NOW + timedelta(days=2)) == {}
Path(os.environ["PACK_OUT"], "fire", "state.json").write_text("{not json")
assert fw.day_values(cur, "smoke", "firms-upwind", [d10], TZ, now=NOW) == {}, "an unreadable file is no look"
Path(os.environ["PACK_OUT"], "fire", "state.json").unlink()
assert fw.day_values(cur, "smoke", "firms-upwind", [d10], TZ, now=NOW) == {}, "no file, no look"
state({"noaa-20": []})
assert fw.day_values(cur, "smoke", "firms-upwind", [d10], TZ, now=NOW) == {d10: (0.0, None)}, "a look that saw no fire is 0"
# the look is the last poll a satellite answered (`ok`), not the last attempt (`checked`, which moves after a failure too)
state({"noaa-20": [spot(130, 30)]}, checked=CHECKED, ok=CHECKED - 13 * 3600)
assert fw.day_values(cur, "smoke", "firms-upwind", [d10], TZ, now=NOW) == {}, "attempted a minute ago, answered 15 h ago: no value, not 0"
state({"noaa-20": [spot(130, 30)]}, checked=CHECKED, ok=None)
assert fw.day_values(cur, "smoke", "firms-upwind", [d10], TZ, now=NOW) == {}, "a file from before `ok` existed: no value until the next good poll"
state({"noaa-20": [spot(130, 30, checked=CHECKED - 5 * 3600)]}, checked=CHECKED, ok=CHECKED - 5 * 3600)
assert fw.day_values(cur, "smoke", "firms-upwind", [d10], TZ, now=NOW) == {d10: (1.0, None)}, "the window is anchored on the good look"
state({"noaa-20": [spot(130, 30, ago_h=3.0)]}, checked=CHECKED, ok=CHECKED - 5 * 3600)
assert fw.day_values(cur, "smoke", "firms-upwind", [d10], TZ, now=NOW) == {d10: (0.0, None)}, "a spot after the good look is not part of its 24 hours"
# a file that parses and has the wrong shape, or a bad ring in the environment: no value and one line, never an exception
import logging  # noqa: E402
lines = []
h = type("H", (logging.Handler,), {"emit": lambda self, r: lines.append(r.getMessage())})()
logging.getLogger("planetai.warn").addHandler(h)
f = Path(os.environ["PACK_OUT"]) / "fire" / "state.json"
for body in ({"checked": CHECKED, "ok": CHECKED, "files": []},
             {"checked": CHECKED, "ok": CHECKED, "files": {"noaa-20": {"spots": [[1, 2, 3]]}}},
             {"checked": CHECKED, "ok": CHECKED, "files": {"noaa-20": {"spots": "x"}}},
             {"checked": CHECKED, "ok": CHECKED, "files": {"noaa-20": {}}},
             {"checked": CHECKED, "ok": "soon", "files": {}},
             [1, 2]):
    f.write_text(json.dumps(body))
    before = len(lines)
    assert fw.day_values(cur, "smoke", "firms-upwind", [d10], TZ, now=NOW) == {}, body
    assert len(lines) == before + 1, (body, lines)
state({"noaa-20": [spot(130, 30)]})
for k, v in (("FIRE_REGION_KM", "wide"), ("FIRE_LOCAL_KM", "near")):
    os.environ[k] = v
    before = len(lines)
    assert fw.day_values(cur, "smoke", "firms-upwind", [d10], TZ, now=NOW) == {}, (k, v)
    assert len(lines) == before + 1, (k, lines)
    os.environ.pop(k)
logging.getLogger("planetai.warn").removeHandler(h)
state({"noaa-20": [spot(130, 30)]})
os.environ["PACKS_ENABLED"] = "forecast"                                   # the fire pack off: its file is not read
assert fw.day_values(cur, "smoke", "firms-upwind", [d10], TZ, now=NOW) == {}
os.environ["PACKS_ENABLED"] = "fire,forecast"
# the clock is the real one when none is passed: a look made now is read
n, cur = node(wind("forecast-bmkg", 10, (8,), (135,)))
real = datetime.now(UTC).timestamp()
state({"noaa-20": [spot(130, 30, checked=real)]}, checked=real, ok=real)
assert fw.day_values(cur, "smoke", "firms-upwind", [d10], TZ) == {d10: (1.0, None)}
print("ok  fires upwind day values")

# ---- the calm morning: the forecast wind under 3.6 km/h every hour 04:00-10:00, and three dry days before
def speed(sid, d, vals, first=4):
    return [(local(2026, 12, d, first + i), sid, "fc_wind_speed", v) for i, v in enumerate(vals)]


def synop(d, mm):                                         # the airport's 24 h total, reported at 06:00 the next morning
    return [(local(2026, 12, d + 1, 6), "bmkg-synop", "rainfall_24h", mm)]


dry = synop(6, 0.0) + synop(7, 0.4) + synop(8, 0.9)       # the three days before the 9th: dry is under 1 mm
calm = speed("forecast-bmkg", 9, [0.0, 1.0, 2.0, 3.0, 3.5, 3.5])
n, cur = node(calm + dry)
assert fw.day_values(cur, "smoke", "calm-morning", [d9], TZ) == {d9: (1.0, None)}
n, cur = node(speed("forecast-bmkg", 9, [0.0, 1.0, 2.0, 3.0, 3.5, 3.6]) + dry)         # 3.6 is not under 3.6
assert fw.day_values(cur, "smoke", "calm-morning", [d9], TZ) == {d9: (0.0, None)}
n, cur = node(speed("forecast-bmkg", 9, [0.0, 1.0, 2.0, 3.0, 3.5, 3.5]) + speed("forecast-bmkg", 9, [9.0], first=10) + dry)
assert fw.day_values(cur, "smoke", "calm-morning", [d9], TZ) == {d9: (1.0, None)}, "10:00 is outside the window"
n, cur = node(speed("forecast-bmkg", 9, [9.0], first=3) + calm + dry)
assert fw.day_values(cur, "smoke", "calm-morning", [d9], TZ) == {d9: (1.0, None)}, "03:00 is outside the window"
wet = synop(6, 0.0) + synop(7, 1.0) + synop(8, 0.0)       # 1.0 mm is not under 1 mm
n, cur = node(calm + wet)
assert fw.day_values(cur, "smoke", "calm-morning", [d9], TZ) == {d9: (0.0, None)}
n, cur = node(calm + synop(6, 0.0) + synop(8, 0.0))       # a day nothing measured is no evidence it was dry
assert fw.day_values(cur, "smoke", "calm-morning", [d9], TZ) == {d9: (0.0, None)}
n, cur = node(calm)
assert fw.day_values(cur, "smoke", "calm-morning", [d9], TZ) == {d9: (0.0, None)}
n, cur = node(speed("forecast-om", 9, [1.0] * 6) + dry)    # no BMKG wind: Open-Meteo's
assert fw.day_values(cur, "smoke", "calm-morning", [d9], TZ) == {d9: (1.0, None)}
n, cur = node(speed("forecast-om", 9, [1.0] * 6) + speed("forecast-bmkg", 9, [8.0] * 6) + dry)
assert fw.day_values(cur, "smoke", "calm-morning", [d9], TZ) == {d9: (0.0, None)}, "BMKG wins over Open-Meteo"
n, cur = node(speed("forecast-om-8a1", 9, [1.0] * 6) + dry)    # another point: never read; no wind, no row
assert fw.day_values(cur, "smoke", "calm-morning", [d9], TZ) == {}
n, cur = node(dry)
assert fw.day_values(cur, "smoke", "calm-morning", [d9], TZ) == {}
n, cur = node(calm + dry + speed("forecast-bmkg", 10, [1.0] * 6))      # the 10th has a wind forecast and the 9th has no rain figure yet
got = fw.day_values(cur, "smoke", "calm-morning", [d9, d10, d11], TZ)
assert got == {d9: (1.0, None), d10: (0.0, None)}, got
n, cur = node(calm + dry)
os.environ["PACKS_ENABLED"] = "fire"                                       # the forecast pack off: no rain figures, so no evidence of dry
assert fw.day_values(cur, "smoke", "calm-morning", [d9], TZ) == {d9: (0.0, None)}
os.environ["PACKS_ENABLED"] = "fire,forecast"
print("ok  calm morning day values")

# ---- the outcome, from smoke_days
n, cur = node([])
assert fw.outcome(cur, "smoke", d9, TZ) is None, "no smoke_days table: None, not an error"
assert fw.outcome(cur, "nonsense", d9, TZ) is None
n.con.execute("CREATE TABLE smoke_days (day DATE PRIMARY KEY, smoke_hours INT NOT NULL)")
assert fw.outcome(cur, "smoke", d9, TZ) is None, "no row for the day"
n.con.execute("INSERT INTO smoke_days VALUES ('2026-12-09', 3), ('2026-12-10', 1), ('2026-12-11', 2), ('2026-12-12', 0)")
assert fw.outcome(cur, "smoke", d9, TZ) == (1.0, "smoke_days")
assert fw.outcome(cur, "smoke", d10, TZ) == (0.0, "smoke_days")
assert fw.outcome(cur, "smoke", d11, TZ) == (1.0, "smoke_days"), "two hours is a smoke day"
assert fw.outcome(cur, "smoke", d12, TZ) == (0.0, "smoke_days")
assert fw.outcome(cur, "smoke", d8, TZ) is None
assert fw.outcome(cur, "rain", d9, TZ) is None
print("ok  smoke outcome")
print("warn fire: smoke declared, read and scored from the stored forecasts and the pack's own file")
