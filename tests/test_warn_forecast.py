"""Rain and heat declared by the forecast pack for warnings ahead: the `warn:` block and what reads it
(`warn.hazards()`), the pack's day values and outcomes, and the felt temperature with wind.

The day values and outcomes are replayed in DuckDB over readings built for the case (tests/trustdb.py, as
test_feed_rules does); that part skips when duckdb is absent.

    PYTHONPATH=app python3 tests/test_warn_forecast.py
"""
import logging
import math
import os
import statistics
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "tests"))
os.environ.setdefault("DATABASE_URL", "postgresql://unused/never-connected")
os.environ["PACKS_DIR"] = str(ROOT / "packs")
os.environ["PACKS_ENABLED"] = "forecast"
os.environ["NODE_LAT"], os.environ["NODE_LON"] = "-8.8", "115.15"

import feeds  # noqa: E402
import packs  # noqa: E402
import warn as W  # noqa: E402
from issues.engine import apparent  # noqa: E402

TZ = ZoneInfo("Asia/Makassar")
UTC = timezone.utc

# ---- felt temperature: the two-argument form is what it always was, the wind form takes 0.70 of the wind off
assert abs(apparent(33, 80) - (33 + 0.33 * (80 / 100.0 * 6.105 * math.exp(17.27 * 33 / (237.7 + 33))) - 4.0)) < 1e-12
assert apparent(33, 80) == apparent(33, 80, None)
assert apparent(None, 80, 2) is None and apparent(33, None, 2) is None
for ta, rh, ws in ((33, 80, 2), (28.5, 61, 0.0), (36, 70, 5.5)):
    sql_form = ta + 0.33 * (rh / 100 * 6.105 * math.exp(17.27 * ta / (237.7 + ta))) - 0.70 * ws - 4.00
    assert abs(apparent(ta, rh, ws) - sql_form) < 1e-9, (ta, rh, ws)
print("ok  felt temperature with wind")

# ---- the forecast pack's rules: heat_ahead is gone, rain_ahead stays
ids = {r["id"] for r in packs.load_rules()}
assert "forecast/heat_ahead" not in ids and "forecast/rain_ahead" in ids, ids
print("ok  heat_ahead no longer loads")

# ---- hazards(): what the forecast pack declares
SET = {}
get = lambda k, d="": SET.get(k, d)  # noqa: E731
hz = {h.id: h for h in W.hazards(get=get)}
assert set(hz) == {"rain", "heat"}, hz
rain, heat = hz["rain"], hz["heat"]
assert (rain.pack, rain.feed, rain.sources, rain.line, rain.half, rain.unit) == (
    "forecast", "rain", ("forecast-bmkg", "forecast-om"), 50.0, 25.0, "mm"), rain
assert (heat.pack, heat.feed, heat.sources, heat.line, heat.half, heat.unit) == (
    "forecast", "heat", ("forecast-bmkg", "forecast-om"), 39.0, 37.0, "°C"), heat
assert rain.icon and heat.icon and rain.reach is None and heat.scored == ()
assert rain.reads == {"forecast-bmkg": ("forecast-bmkg",), "forecast-om": ("forecast-om",)}
for h in hz.values():
    assert h.feed in feeds.names()
    for state in ("possible", "still_on", "off", "back_on"):
        assert set(h.words[state]) == {"en", "id"}, (h.id, state)
        for lang in ("en", "id"):
            fill = {"icon": h.icon, "when": {"en": "tomorrow", "id": "besok"}, "lo": 30, "hi": 52}
            line = W.render(h, state, lang, fill)
            assert line and "{" not in line and line.count("\n") <= 1, (h.id, state, lang, line)
assert "felt up to 52 °C" in W.render(heat, "still_on", "en", {"icon": "x", "when": {"en": "tomorrow"}, "hi": 52})
assert "52 mm" in W.render(rain, "still_on", "en", {"icon": "x", "when": {"en": "tomorrow"}, "hi": 52})
assert W.agrees(rain, {"forecast-bmkg": 52, "forecast-om": 26})
assert W.agrees(heat, {"forecast-bmkg": 39.5, "forecast-om": 37})
assert not W.agrees(heat, {"forecast-bmkg": 39.5, "forecast-om": 36.9})
# the starting lines are settings, read when asked
SET.update(RAIN_HEAVY_MM="60", WARN_HEAT_FELT="36")
hz = {h.id: h for h in W.hazards(get=get)}
assert (hz["rain"].line, hz["rain"].half, hz["heat"].line, hz["heat"].half) == (60.0, 30.0, 36.0, 34.0)
SET.update(WARN_HEAT_FELT="")             # a blank setting is the default
assert {h.id: h for h in W.hazards(get=get)}["heat"].line == 39.0
_c = type("C", (logging.Handler,), {"lines": [], "emit": lambda self, r: self.lines.append(r.getMessage())})()
logging.getLogger("planetai.warn").addHandler(_c)
SET.update(WARN_HEAT_FELT="hot")          # an unreadable setting is the default, and says so once
assert {h.id: h for h in W.hazards(get=get)}["heat"].line == 39.0
assert sum("WARN_HEAT_FELT" in m and "'hot'" in m for m in _c.lines) == 1, _c.lines
SET.update(WARN_HEAT_FELT="")
_c.lines.clear()
W.hazards(get=get)
assert not _c.lines, _c.lines              # blank is not worth a line
logging.getLogger("planetai.warn").removeHandler(_c)
SET.clear()
os.environ["PACKS_ENABLED"] = "air-quality"                      # a pack that is not on declares nothing
assert W.hazards(get=get) == []
os.environ["PACKS_ENABLED"] = "forecast"
print("ok  hazards() reads the forecast pack's rain and heat")

# ---- hazards(): the optional keys, and what is skipped
FAKE_WORDS = {s: {"en": "{icon} x", "id": "{icon} y"} for s in ("possible", "still_on", "off", "back_on")}
FAKE = {"id": "fake", "path": "/nowhere", "warn": [
    {"id": "smoke", "feed": "air", "sources": ["cams", "fires"], "scored": ["calm-morning"],
     "line": {"setting": "WARN_SMOKE_PM25", "default": 25}, "half": "half", "unit": "µg/m³", "icon": "x",
     "reach": 35, "reads": {"cams": ["forecast-cams"], "fires": ["firms-1", "firms-2"]},
     "source_lines": {"fires": {"line": {"setting": "WARN_SMOKE_FIRES", "default": 25}, "half": "fires"},
                      "cams": {"line": 25, "half": "half"}}, "words": FAKE_WORDS},
    {"id": "swell", "feed": "waves", "sources": ["a", "b"], "line": 2.5, "half": "swell", "unit": "m", "icon": "x",
     "words": FAKE_WORDS},
    {"id": "odd", "feed": "air", "sources": ["a", "b"], "line": 10, "half": "minus2", "unit": "u", "icon": "x",
     "words": FAKE_WORDS},
    {"id": "nofeed", "feed": "no-such-feed", "sources": ["a", "b"], "line": 1, "half": "half", "unit": "u",
     "icon": "x", "words": FAKE_WORDS},
    {"id": "badhalf", "feed": "air", "sources": ["a", "b"], "line": 1, "half": "nonsense", "unit": "u",
     "icon": "x", "words": FAKE_WORDS}]}
NOWARN = {"id": "nowarn", "path": "/nowhere", "warn": [
    {"id": "orphan", "feed": "air", "sources": ["a", "b"], "line": 1, "half": "half", "unit": "u", "icon": "x",
     "words": FAKE_WORDS}]}
real_manifests, real_module = packs.manifests, packs.module
packs.manifests = lambda: [FAKE, NOWARN, {"id": "plain", "path": "/nowhere"}]
packs.module = lambda pack, name="adapter", on_only=True: object() if (pack, name) == ("fake", "warn") else None


class _Catch(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


catch = _Catch()
logging.getLogger("planetai.warn").addHandler(catch)
try:
    SET.update(WARN_SMOKE_FIRES="30")
    got = {h.id: h for h in W.hazards(get=get)}
finally:
    packs.manifests, packs.module = real_manifests, real_module
assert set(got) == {"smoke", "swell", "odd"}, set(got)
s = got["smoke"]
assert (s.line, s.half, s.reach, s.scored) == (25.0, 12.5, 35.0, ("calm-morning",)), s
assert s.reads == {"cams": ("forecast-cams",), "fires": ("firms-1", "firms-2")}
assert s.per_source == {"fires": (30.0, 15), "cams": (25.0, 12.5)}, s.per_source          # fires: ceil(30 / 2)
assert got["swell"].half == 1.25 and got["odd"].half == 8.0
assert sum("no-such-feed" in m for m in catch.lines) == 1, catch.lines                      # one line each
assert sum("nonsense" in m for m in catch.lines) == 1, catch.lines
assert sum("nowarn" in m and "warn.py" in m for m in catch.lines) == 1, catch.lines
logging.getLogger("planetai.warn").removeHandler(catch)
bare = {"id": "t", "feed": "air", "sources": ["a", "b"], "line": 1, "half": "half", "unit": "u", "icon": "x",
        "words": {"possible": {"en": "p"}, "still_on": {"en": "s"}, False: {"en": "o"}, "back_on": {"en": "b"}}}
assert W._hazard("fake", bare, get).words["off"] == {"en": "o"}                 # YAML reads a bare off: as false
print("ok  optional keys read, bad declarations left out with one line each")

# ---- the pack's day values and outcomes
try:
    import duckdb  # noqa: F401
    import trustdb
except ImportError:
    print("  - day values and outcomes skipped (pip install duckdb)")
    sys.exit(0)

fw = packs.module("forecast", "warn")
assert fw is not None and callable(fw.day_values) and callable(fw.outcome)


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


def node(rows, who):
    n = trustdb.Node(rows, who, tz="Asia/Makassar")
    return n, Cur(n.con)


MODELS = [("forecast-bmkg", "forecast-bmkg", "BMKG", -8.8, 115.15, False, False, "model"),
          ("forecast-om", "forecast-om", "Open-Meteo", -8.8, 115.15, False, False, "model"),
          ("forecast-om-2", "forecast-om", "Open-Meteo 2", -8.7, 115.25, False, False, "model")]

# 30 mm in the night of the 9th, 22:00 to 03:00; 7 mm at 04:00 on the 9th, which is the 8th's; 12 mm on the 10th's afternoon
rows = []
for sid in ("forecast-bmkg", "forecast-om"):
    rows += [(local(2026, 12, 9, 22) + timedelta(hours=i), sid, "fc_rain", 5.0) for i in range(6)]
    rows += [(local(2026, 12, 9, 4), sid, "fc_rain", 7.0), (local(2026, 12, 10, 15), sid, "fc_rain", 12.0)]
rows += [(local(2026, 12, 9, 22), "forecast-om-2", "fc_rain", 99.0)]          # another forecast point: never read
n, cur = node(rows, MODELS)
d9, d10, d11 = date(2026, 12, 9), date(2026, 12, 10), date(2026, 12, 11)
assert fw.day_values(cur, "rain", "forecast-om", [d9], TZ) == {d9: (30.0, 22)}
assert fw.day_values(cur, "rain", "forecast-bmkg", [d9, d10, d11], TZ) == {d9: (30.0, 22)}   # no row, no day; the 10th stops at 15:00: cut short
assert fw.day_values(cur, "rain", "forecast-gone", [d9], TZ) == {}
# a day the forecast cuts short has no rain value: the last step must reach 03:00 the next morning (3 h before the end)
cut = []
for sid, step_h in (("forecast-bmkg", 3), ("forecast-om", 1)):
    for k, last_h in (("a", 21), ("b", 24 + 3)):          # steps on the 12th end at 21:00, on the 13th at 03:00 the 14th
        day0 = datetime(2026, 12, 12 if k == "a" else 13, 6, tzinfo=TZ)
        t0 = day0
        while t0 <= day0 + timedelta(hours=last_h - 6):
            cut.append((t0.astimezone(UTC), sid, "fc_rain", 4.0))
            t0 += timedelta(hours=step_h)
n2, cur2 = node(cut, MODELS)
d12, d13 = date(2026, 12, 12), date(2026, 12, 13)
for sid in ("forecast-bmkg", "forecast-om"):
    got = fw.day_values(cur2, "rain", sid, [d12, d13], TZ)
    assert d12 not in got, (sid, got)                       # last step 21:00 is earlier than 03:00 the next morning
    assert d13 in got, (sid, got)                           # last step 03:00 the next morning is enough
assert fw.day_values(cur2, "rain", "forecast-bmkg", [d12, d13], TZ)[d13][0] == 4.0 * 8
assert fw.day_values(cur, "nonsense", "forecast-om", [d9], TZ) == {}
print("ok  rain day values")

# heat: 33 °C, 80 %, 7.2 km/h (2 m/s) at 14:00 is the day's felt peak; a cooler hour, an hour with no wind row (1 m/s),
# an hour with no humidity (skipped), and an hour of the next day's morning that still belongs to the 9th
def hour(sid, y, mo, d, h, t=None, rh=None, ws=None):
    ts = local(y, mo, d, h)
    return [(ts, sid, m, v) for m, v in (("fc_temp", t), ("fc_humidity", rh), ("fc_wind_speed", ws)) if v is not None]


rows = (hour("forecast-om", 2026, 12, 9, 14, 33, 80, 7.2) + hour("forecast-om", 2026, 12, 9, 9, 30, 70, 10.8)
        + hour("forecast-om", 2026, 12, 9, 17, 31, 80)                    # cooler, with no wind row
        + hour("forecast-om", 2026, 12, 11, 12, 30, 70)                   # no wind row: counts 1 m/s
        + hour("forecast-om", 2026, 12, 9, 12, 45, None, 3.6)             # no humidity: not counted
        + hour("forecast-om", 2026, 12, 10, 3, 31, 75, 3.6)               # 03:00 on the 10th: the 9th
        + hour("forecast-om", 2026, 12, 10, 14, 32, 70, 3.6)
        + hour("forecast-bmkg", 2026, 12, 9, 13, 32, 85, 3.6) + hour("forecast-bmkg", 2026, 12, 9, 16, 31, 85, 3.6)
        + hour("forecast-om-2", 2026, 12, 9, 14, 40, 90, 0.0))            # another forecast point: never read
n, cur = node(rows, MODELS)
r = fw.day_values(cur, "heat", "forecast-om", [d9, d10, d11], TZ)
assert r[d9] == (round(apparent(33, 80, 2.0), 1), 14), r
assert r[d10] == (round(apparent(32, 70, 1.0), 1), 14), r
assert r[d11] == (round(apparent(30, 70, 1.0), 1), 12), r                # the step with no wind row counts 1 m/s
r2 = fw.day_values(cur, "heat", "forecast-bmkg", [d9], TZ)                 # the steps as they are, no interpolation
assert r2 == {d9: (round(apparent(32, 85, 1.0), 1), 13)}, r2
print("ok  heat day values")

# ---- outcomes
NODE_PT = (-8.8, 115.15)
who = [("ds-near", "digital-subak", "Digital Subak Near", -8.82, 115.17, False, False, "portal"),
       ("ds-mid", "digital-subak", "Digital Subak Mid", -8.84, 115.19, False, False, "portal"),
       ("ds-far", "digital-subak", "Digital Subak Far", -8.60, 115.40, False, False, "portal"),
       ("bmkg-synop", "bmkg-synop", "BMKG Ngurah Rai", -8.75, 115.17, False, False, "portal")]
gauge = lambda sid, h, v, d=9: (local(2026, 12, d, h, 5), sid, "rainfall_1h", v)  # noqa: E731


def full(sid, wet, hours=24):
    """The first `hours` hourly buckets of the 9th (06:00 to 06:00), dry except the (hour, day) -> mm in `wet`."""
    out = []
    for i in range(hours):
        h = (6 + i) % 24
        d = 9 if 6 + i < 24 else 10
        out.append(gauge(sid, h, wet.get((h, d), 0.0), d))
    return out


assert fw.GAUGE_HOURS == 20
NEAR_WET = {(22, 9): 2.0, (23, 9): 3.0, (1, 10): 0.5}
rows = (full("ds-near", NEAR_WET) + [gauge("ds-near", 5, 9.0, 9)]             # 05:05 on the 9th: the 8th's
        + full("ds-far", {(22, 9): 40.0}) + [gauge("ds-near", 7, 9.0, 10)])
n, cur = node(rows, who)
got = fw.outcome(cur, "rain", d9, TZ)
assert got == (5.5, "digital-subak (ds-near)"), got
assert fw.outcome(cur, "rain", d10, TZ) is None                              # one bucket of the 10th is not a day
assert fw.outcome(cur, "rain", date(2026, 12, 20), TZ) is None             # nothing measured that day
assert fw.outcome(cur, "nonsense", d9, TZ) is None

# a gauge that missed hours of the day is skipped: the next gauge in range, then the airport, then nothing
partial = [gauge("ds-near", 22, 2.0), gauge("ds-near", 23, 3.0), gauge("ds-near", 1, 0.5, 10)]    # 3 of 24 hours
n, cur = node(partial + full("ds-mid", {(23, 9): 7.0}), who)
assert fw.outcome(cur, "rain", d9, TZ) == (7.0, "digital-subak (ds-mid)"), fw.outcome(cur, "rain", d9, TZ)
n, cur = node(partial + full("ds-far", {(22, 9): 40.0}), who)                # the full gauge is past 10 km
assert fw.outcome(cur, "rain", d9, TZ) is None
synop_at = lambda h, v: (local(2026, 12, 10, h), "bmkg-synop", "rainfall_24h", v)  # noqa: E731
n, cur = node(partial + [synop_at(5, 14.0)], who)
assert fw.outcome(cur, "rain", d9, TZ) == (14.0, "ngurah-rai-synop (window approximate)")
n, cur = node(full("ds-near", NEAR_WET, 19), who)                            # 19 buckets: below the floor
assert fw.outcome(cur, "rain", d9, TZ) is None
n, cur = node(full("ds-near", NEAR_WET, 20), who)                            # 20 buckets: it counts
assert fw.outcome(cur, "rain", d9, TZ) == (5.5, "digital-subak (ds-near)"), fw.outcome(cur, "rain", d9, TZ)

# no Digital Subak within 10 km: the airport's SYNOP total nearest 06:00 local the next morning, and it says so
synop = lambda ts, v: (ts, "bmkg-synop", "rainfall_24h", v)  # noqa: E731
rows = [gauge("ds-far", 22, 40.0),
        synop(local(2026, 12, 10, 4), 11.0), synop(local(2026, 12, 10, 8), 12.0),       # 2 h either side of 06:00
        synop(local(2026, 12, 10, 5), 14.0), synop(local(2026, 12, 11, 6), 99.0)]       # the nearest, and the next day's
n, cur = node(rows, who)
assert fw.outcome(cur, "rain", d9, TZ) == (14.0, "ngurah-rai-synop (window approximate)"), fw.outcome(cur, "rain", d9, TZ)
n, cur = node([gauge("ds-far", 22, 40.0)], who)                              # a far gauge and no SYNOP: no outcome
assert fw.outcome(cur, "rain", d9, TZ) is None
n, cur = node([synop(local(2026, 12, 10, 15), 20.0)], who)                   # a SYNOP report far from 06:00 is another day's
assert fw.outcome(cur, "rain", d9, TZ) is None
print("ok  rain outcomes")

# heat: the median over public outdoor sensors that hold temperature and humidity, at least two, wind from the same
# sensor or the nearest portal, else 1 m/s
who = [("o1", "smartcitizen", "o1", -8.8, 115.15, False, False, "sensor"),
       ("o2", "airgradient", "o2", -8.81, 115.15, False, False, "sensor"),
       ("o3", "purpleair", "o3", -8.8, 115.16, False, False, "sensor"),
       ("in1", "smartcitizen", "in1", -8.8, 115.15, True, False, "sensor"),
       ("pv", "x-private", "pv", -8.8, 115.15, False, False, "sensor"),
       ("pp", "digital-subak", "pp", -8.8, 115.151, False, False, "portal"),    # the nearest portal, and private
       ("po", "bmkg-synop", "po", -8.75, 115.17, False, False, "portal"),
       ("pf", "bmkg-synop", "pf", -8.9, 115.3, False, False, "portal")]


def both(sid, h, t, rh, ws=None, d=9):
    ts = local(2026, 12, d, h, 10)
    out = [(ts, sid, "temp", t), (ts, sid, "humidity", rh)]
    return out + ([(ts, sid, "wind_speed", ws)] if ws is not None else [])


rows = (both("o1", 14, 33.0, 80.0) + both("o2", 14, 35.0, 70.0) + both("in1", 14, 40.0, 90.0)
        + both("pv", 14, 41.0, 90.0) + [(local(2026, 12, 9, 14, 10), "po", "wind_speed", 7.2)]
        + [(local(2026, 12, 9, 14, 10), "pp", "wind_speed", 36.0)]        # the nearest portal, but private
        + [(local(2026, 12, 9, 14, 10), "pf", "wind_speed", 18.0)]        # one further off: not the nearest public
        + both("o1", 16, 38.0, 80.0)                                       # 16:00: one sensor only, so no hour
        + both("o1", 10, 30.0, 60.0) + both("o2", 10, 31.0, 60.0) + both("o3", 10, 32.0, 60.0))
n, cur = node(rows, who)
n.con.execute("INSERT INTO channel_roles (source, metric, role, comparable, declared_by) VALUES "
              "('x-private','temp','private',false,'t'), ('x-private','humidity','private',false,'t'), "
              "('digital-subak','wind_speed','private',false,'t')")
got = fw.outcome(cur, "heat", d9, TZ)
want = round(statistics.median([apparent(33.0, 80.0, 2.0), apparent(35.0, 70.0, 2.0)]), 1)
assert got is not None and got[0] == want, (got, want)
assert got[1] == "median of 2 outdoor stations at 14:00", got
# the 10:00 hour has three sensors and a wind of 1 m/s: the median is the middle one, and it is lower than 14:00
ten = sorted(apparent(t, 60.0, 1.0) for t in (30.0, 31.0, 32.0))[1]
assert ten < want
assert fw.outcome(cur, "heat", d10, TZ) is None
n, cur = node(both("o1", 14, 33.0, 80.0) + both("in1", 14, 40.0, 90.0) + both("o2", 15, 35.0, 70.0), who)
assert fw.outcome(cur, "heat", d9, TZ) is None                              # never two outdoor sensors in one hour
print("ok  heat outcomes")
print("warn forecast: rain and heat declared, read and scored from the stored forecasts")
