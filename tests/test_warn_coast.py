"""Swell declared by the coast pack for warnings ahead, and the sea asked of a second wave model.

The `warn:` block in packs/coast/pack.yaml, the pack's day values and outcome, the second sea request in
packs/forecast/adapter.py (sensor `forecast-gfswave`), and Next days leaving that sensor out. The day values are
replayed in DuckDB over readings built for the case (tests/trustdb.py); that part skips when duckdb is absent.

    PYTHONPATH=app python3 tests/test_warn_coast.py
"""
import datetime as dt
import logging
import os
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "tests"))
sys.path.append(str(ROOT / "packs" / "forecast"))      # after app/: the pack has its own warn.py
os.environ.setdefault("DATABASE_URL", "postgresql://unused/never-connected")
os.environ["PACKS_DIR"] = str(ROOT / "packs")
os.environ["PACKS_ENABLED"] = "coast"

import feeds  # noqa: E402
import packs  # noqa: E402
import warn as W  # noqa: E402     # app/warn.py, before the adapter puts its own folder first on the path
import yaml  # noqa: E402

import adapter as A  # noqa: E402
import days as D  # noqa: E402

TZ = ZoneInfo("Asia/Makassar")
UTC = timezone.utc
LAT, LON = -8.8271, 115.15709

# ---- hazards(): what the coast pack declares
SET = {}
get = lambda k, d="": SET.get(k, d)  # noqa: E731
hz = {h.id: h for h in W.hazards(get=get)}
assert set(hz) == {"swell"}, hz
swell = hz["swell"]
assert (swell.pack, swell.feed, swell.sources, swell.line, swell.half, swell.unit) == (
    "coast", "waves", ("forecast-marine", "forecast-gfswave"), 2.5, 1.25, "m"), swell
assert swell.icon == "🌊" and swell.reach is None and swell.scored == () and swell.feed in feeds.NAMES
assert swell.reads == {"forecast-marine": ("forecast-marine",), "forecast-gfswave": ("forecast-gfswave",)}, swell.reads
for state in ("possible", "still_on", "off", "back_on"):
    assert set(swell.words[state]) == {"en", "id"}, state
    for lang in ("en", "id"):
        fill = {"icon": swell.icon, "when": {"en": "tomorrow", "id": "besok"}, "lo": 2.6, "hi": 3.1}
        line = W.render(swell, state, lang, fill)
        assert line and "{" not in line and line.count("\n") <= 1, (state, lang, line)
        assert "BMKG" not in line, "the swell words name the wave models, not BMKG"
assert "wave models" in W.render(swell, "possible", "en", {"icon": "x", "when": {"en": "tomorrow"}, "lo": 2.6, "hi": 3.1})
assert "up to 3.1 m" in W.render(swell, "still_on", "en", {"icon": "x", "when": {"en": "tomorrow"}, "hi": 3.1})
assert W.agrees(swell, {"forecast-marine": 2.6, "forecast-gfswave": 1.3})
assert W.agrees(swell, {"forecast-marine": 1.25, "forecast-gfswave": 2.5})
assert not W.agrees(swell, {"forecast-marine": 2.6, "forecast-gfswave": 1.2})
assert not W.agrees(swell, {"forecast-marine": 2.6, "forecast-gfswave": None})
assert not W.agrees(swell, {"forecast-marine": 2.4, "forecast-gfswave": 2.4})
SET.update(WARN_SWELL_M="3")                      # the starting line is a setting, read when asked
s3 = {h.id: h for h in W.hazards(get=get)}["swell"]
assert (s3.line, s3.half) == (3.0, 1.5), s3
SET.update(WARN_SWELL_M="")                       # blank is the default
assert {h.id: h for h in W.hazards(get=get)}["swell"].line == 2.5
os.environ["PACKS_ENABLED"] = "air-quality"       # a pack that is not on declares nothing
assert W.hazards(get=get) == []
os.environ["PACKS_ENABLED"] = "coast"
SET.clear()
print("ok  hazards() reads the coast pack's swell")

# ---- the settings are declared the way WARN_HEAT_FELT is
import settings  # noqa: E402
for key, default in (("WARN_SWELL_M", "2.5"), ("WARN_SWELL_S", "12")):
    assert settings.RUNTIME[key][0] == "alerts", key
    assert key in (ROOT / ".env.example").read_text(), key
    assert yaml.safe_load((ROOT / "data" / "env_defaults.yml").read_text())[key]["default"] == default, key
    assert f"`{key}`" in (ROOT / "docs" / "site" / "configuration.md").read_text(), key
print("ok  WARN_SWELL_M and WARN_SWELL_S are settings")

# ---- the second sea request, in the adapter
def hourly_payload(keys, lat=LAT, lon=LON, hours=100):
    t0 = dt.datetime.now(dt.timezone.utc).replace(minute=0, second=0, microsecond=0) - dt.timedelta(hours=2)
    h = {"time": [(t0 + dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(hours)]}
    h.update({k: [float(i) for i in range(hours)] for k in keys})
    return {"latitude": lat, "longitude": lon, "hourly": h}


class R:
    def __init__(s, j): s.j = j
    def raise_for_status(s): pass
    def json(s): return s.j


SEA_KEYS = ["wave_height", "swell_wave_height", "swell_wave_period", "swell_wave_direction"]
PT = {"sid": "forecast-marine", "cell": None, "lat": LAT, "lon": LON}
os.environ["COAST_MAX_KM"] = "30"


class Spy:
    def __init__(s, j): s.j, s.asked = j, []
    def get(s, url, params=None, headers=None, timeout=None): s.asked.append((url, params)); return R(s.j)


hc = Spy(hourly_payload(SEA_KEYS, LAT - .035, LON - .03))
gs, gr = A.gfswave(hc, [PT])
assert len(hc.asked) == 1 and hc.asked[0][0] == A.MARINE, hc.asked
params = hc.asked[0][1]
assert params["models"] == "ncep_gfswave016" and params["hourly"] == ",".join(A.MARINE_MAP) and params["forecast_days"] == 4, params
assert (params["latitude"], params["longitude"]) == (str(LAT), str(LON)), "the same sea point as the first request"
assert [x["sensor_id"] for x in gs] == ["forecast-gfswave"] and gs[0]["kind"] == "model" and gs[0]["local"] is False
assert (gs[0]["lat"], gs[0]["lon"]) == (LAT - .035, LON - .03), "the cell the API snapped to is the sensor's place"
assert {m for _t, _s, m, _v in gr} == {"fc_wave_m", "fc_swell_m", "fc_swell_s", "fc_swell_dir", "fc_lead_hours"}
assert {s for _t, s, _m, _v in gr} == {"forecast-gfswave"}
assert "NOAA GFS Wave" in gs[0]["meta"]["attribution"] and "Open-Meteo Marine" in gs[0]["meta"]["attribution"]
assert A.gfswave(Spy(hourly_payload(SEA_KEYS, LAT + 1.0, LON)), [PT]) == ([], []), "a cell 110 km off is not this node's sea"
hc = Spy(hourly_payload(SEA_KEYS, LAT - .035, LON - .03))
ms, mr = A.marine(hc, [PT])
assert "models" not in hc.asked[0][1] and [x["sensor_id"] for x in ms] == ["forecast-marine"], "the first request is as it was"
assert "MFWAM" in ms[0]["meta"]["attribution"]
pack = yaml.safe_load((ROOT / "packs" / "forecast" / "pack.yaml").read_text())
assert "NOAA GFS Wave" in pack["attribution"] and "MFWAM" in pack["attribution"], pack["attribution"]
ch = {(c["source"], c["metric"]): c for c in yaml.safe_load((ROOT / "packs" / "forecast" / "channels.yml").read_text())}
for m, unit in (("fc_swell_m", "m"), ("fc_swell_s", "s"), ("fc_swell_dir", "°"), ("fc_lead_hours", "h")):
    c = ch[("forecast-gfswave", m)]
    assert c["role"] == "derived" and c["comparable"] is False and c["unit"] == unit, (m, c)
assert ("forecast-gfswave", "fc_wave_m") not in ch, "only what warnings ahead reads is declared"
print("ok  the sea asked of a second wave model")

# fetch: the same switch, the same stamps, one request failing never stops the other
real_pack_on, coast = A._pack_on, [True]
A._pack_on = lambda pid: coast[0] and pid == "coast"
A.write_wind_field = lambda *a: {}


class Route:
    def __init__(s, bad=()):
        s.bad, s.asked = set(bad), []     # `bad`: model names that fail; None is the first sea request

    def get(s, url, params=None, headers=None, timeout=None):
        model = (params or {}).get("models") if url == A.MARINE else None
        s.asked.append((url, model))
        if url == A.MARINE and model in s.bad:
            raise RuntimeError("429")
        if url == A.MARINE:
            return R(hourly_payload(SEA_KEYS, LAT - .035, LON - .03))
        if url == A.CAMS:
            return R(hourly_payload(["pm2_5", "uv_index"]))
        return R(hourly_payload(A.OM_HOURLY.split(",")))


def fresh(**env):
    os.environ["PACK_OUT"] = tempfile.mkdtemp()
    os.environ.update({"FORECAST_BMKG": "0", "FORECAST_OPENMETEO": "1", "NODE_SCALE": "home", "FORECAST_POLL_HOURS": "6",
                       "NODE_LAT": str(LAT), "NODE_LON": str(LON)})
    os.environ.update(env)
    coast[0] = True


stamp = lambda src: os.path.join(os.environ["PACK_OUT"], f"forecast.{src}.last")  # noqa: E731


def aged(src, minutes):
    m = os.stat(stamp(src)).st_mtime - minutes * 60
    os.utime(stamp(src), (m, m))
    return A._due(src)


fresh()
hc = Route(); sens, rd = A.fetch(hc)
assert hc.asked.count((A.MARINE, None)) == 1 and hc.asked.count((A.MARINE, "ncep_gfswave016")) == 1, hc.asked
assert {s["sensor_id"] for s in sens} == {"forecast-om", "forecast-cams", "forecast-marine", "forecast-gfswave"}, sens
assert any(s == "forecast-gfswave" and m == "fc_swell_s" for _t, s, m, _v in rd)
assert not A._due("marine") and not A._due("gfswave"), "each of the two sea requests has stamped its own clock"
hc = Route(); A.fetch(hc)
assert hc.asked == [], "nothing is due again"

fresh(); coast[0] = False                                 # the coast pack is off: no sea at all, from either model
hc = Route(); A.fetch(hc)
assert not any(u == A.MARINE for u, _ in hc.asked), hc.asked
fresh(FORECAST_OPENMETEO="0")                             # one switch for every Open-Meteo source
hc = Route(); sens, rd = A.fetch(hc)
assert hc.asked == [] and not sens

fresh()                                                   # the first sea request fails: the second is still asked and stored
hc = Route(bad=[None]); sens, rd = A.fetch(hc)
assert {s["sensor_id"] for s in sens} >= {"forecast-gfswave"} and "forecast-marine" not in {s["sensor_id"] for s in sens}
assert not any(s == "forecast-marine" for _t, s, _m, _v in rd), "a failure writes nothing for that sensor"
assert aged("marine", 31) and not aged("gfswave", 31), "the failed one retries in half an hour, the other waits its six hours"
fresh()                                                   # the second fails: the first is still stored
hc = Route(bad=["ncep_gfswave016"]); sens, rd = A.fetch(hc)
assert "forecast-marine" in {s["sensor_id"] for s in sens} and "forecast-gfswave" not in {s["sensor_id"] for s in sens}
assert not any(s == "forecast-gfswave" for _t, s, _m, _v in rd)
assert aged("gfswave", 31) and not aged("marine", 31)
assert hc.asked.count((A.MARINE, "ncep_gfswave016")) == 1, "a refusal is not retried on the next poll"
fresh()                                                   # a cell too far off: asked once, nothing stored, not asked again soon


class FarSea(Route):
    def get(s, url, params=None, headers=None, timeout=None):
        if url == A.MARINE and (params or {}).get("models"):
            s.asked.append((url, params["models"]))
            return R(hourly_payload(SEA_KEYS, LAT + 1.0, LON))
        return Route.get(s, url, params, headers, timeout)


sens, rd = A.fetch(FarSea())
assert "forecast-gfswave" not in {s["sensor_id"] for s in sens} and not A._due("gfswave") and not aged("gfswave", 31)
A._pack_on = real_pack_on
print("ok  fetch: same switch, own stamp, one failing never stops the other")

# ---- Next days does not draw the second model as a cell
GFS = "forecast-gfswave"
assert D.base(GFS) == GFS, "forecast-gfswave is its own source, not a neighbouring cell of forecast-marine"
assert D.base("forecast-marine-8a1") == "forecast-marine" and D.base(GFS) != D.base("forecast-marine")
NOW = datetime(2026, 11, 3, 6, 20, tzinfo=UTC)
T0 = datetime(2026, 11, 3, 15, tzinfo=TZ).astimezone(UTC)


def synth(sid, **fns):
    return [{"sensor_id": sid, "ts": (T0 + timedelta(hours=i)).isoformat(), "metric": m, "value": round(f(i), 2)}
            for i in range(72) for m, f in fns.items()]


def sensor(sid, lat, lon, **meta):
    return {"sensor_id": sid, "name": sid, "lat": lat, "lon": lon, "meta": meta}


sea = dict(fc_wave_m=lambda i: 1.0 + (i % 24) / 24)
w_sea = sensor("forecast-marine", -8.86, 115.16, distance_km=3.2)
w_gfs = sensor(GFS, -8.9, 115.2, distance_km=9.0)
rows = synth("forecast-marine", **sea)
gfs_rows = synth(GFS, fc_swell_m=lambda i: 3.0, fc_swell_s=lambda i: 14.0, fc_wave_m=lambda i: 9.0)


def answer(who, rows, **kw):
    return D.answer(who=who, rows=rows, issue_lines={}, ahead=[], tz="Asia/Makassar", now=NOW,
                    point={"lat": LAT, "lon": LON}, hours=72, **{"openmeteo": True, "coast": True, **kw})


alone = answer([w_sea], rows)
both = answer([w_sea, w_gfs], rows + gfs_rows)
assert both == alone, "the second model's sensor and rows change nothing Next days says"
assert GFS not in {s["sensor_id"] for s in both["sources"]} and GFS not in {h["source"] for h in both["hours"]}
assert all(r["source"] == "forecast-marine" for x in both["days"] for k, r in x["rows"].items() if k == "sea")
assert answer([w_sea, w_gfs], rows + gfs_rows, coast=False) == answer([], [], coast=False), "no coast, no sea, from either model"
assert answer([w_sea, w_gfs], rows + gfs_rows, openmeteo=False, coast=False) == answer([], [], openmeteo=False, coast=False)
print("ok  Next days leaves forecast-gfswave out")

# ---- the pack's day values and outcome
try:
    import duckdb  # noqa: F401
    import trustdb
except ImportError:
    print("  - day values skipped (pip install duckdb)")
    sys.exit(0)

cw = packs.module("coast", "warn")
assert cw is not None and callable(cw.day_values) and callable(cw.outcome)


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


def local(y, mo, d, h):
    return datetime(y, mo, d, h, tzinfo=TZ).astimezone(UTC)


def node(rows):
    who = [("forecast-marine", "forecast-marine", "Sea", -8.86, 115.16, False, False, "model"),
           ("forecast-gfswave", "forecast-gfswave", "Sea 2", -8.9, 115.2, False, False, "model"),
           ("forecast-marine-8a1", "forecast-marine", "Sea neighbour", -8.7, 115.3, False, False, "model")]
    n = trustdb.Node(rows, who, tz="Asia/Makassar")
    return n, Cur(n.con)


def step(sid, h, m=None, s=None, d=9):
    ts = local(2026, 12, d, h)
    return [(ts, sid, k, v) for k, v in (("fc_swell_m", m), ("fc_swell_s", s)) if v is not None]


d9, d10, d11 = date(2026, 12, 9), date(2026, 12, 10), date(2026, 12, 11)
rows = (step("forecast-marine", 9, 2.8, 10) + step("forecast-marine", 13, 2.6, 13)       # the taller one is too short-period
        + step("forecast-marine", 15, 2.1, 14)
        + step("forecast-marine", 3, 3.4, 15, d=10)                                      # 03:00 on the 10th is the 9th's night
        + step("forecast-marine", 12, 1.9, 11, d=10)                                     # the 10th: nothing reaches the period
        + step("forecast-marine", 14, 3.0, None, d=11)                                   # no period: not counted
        + step("forecast-gfswave", 8, 1.3, 12) + step("forecast-gfswave", 10, 1.1, 20)
        + step("forecast-marine-8a1", 12, 9.9, 20))                                      # another point: never read
n, cur = node(rows)
fm = cw.day_values(cur, "swell", "forecast-marine", [d9, d10, d11], TZ, get=get)
assert fm == {d9: (3.4, 3), d10: (0.0, None), d11: (0.0, None)}, fm
SET.update(WARN_SWELL_S="14")                                                            # the period is a setting too
fm14 = cw.day_values(cur, "swell", "forecast-marine", [d9], TZ, get=get)
assert fm14 == {d9: (3.4, 3)}, fm14
SET.update(WARN_SWELL_S="16")
assert cw.day_values(cur, "swell", "forecast-marine", [d9], TZ, get=get) == {d9: (0.0, None)}
SET.clear()
rows2 = rows[:6]                                                                         # 9th: 2.8 m at 10 s, 2.6 m at 13 s, 2.1 m at 14 s
n, cur = node(rows2)
assert cw.day_values(cur, "swell", "forecast-marine", [d9], TZ, get=get) == {d9: (2.6, 13)}, \
    cw.day_values(cur, "swell", "forecast-marine", [d9], TZ, get=get)
gf = cw.day_values(cur, "swell", "forecast-gfswave", [d9], TZ, get=get)
assert gf == {}, "no rows for the sensor, no day"
n, cur = node(rows)
assert cw.day_values(cur, "swell", "forecast-gfswave", [d9], TZ, get=get) == {d9: (1.3, 8)}, "per source, at its own sensor; 20 s at 1.1 m is lower"
assert cw.day_values(cur, "swell", "forecast-gfswave", [d10], TZ, get=get) == {}
assert cw.day_values(cur, "swell", "forecast-marine", [], TZ, get=get) == {}
assert cw.day_values(cur, "rain", "forecast-marine", [d9], TZ, get=get) == {}
assert cw.day_values(cur, "swell", "forecast-gone", [d9], TZ, get=get) == {}
SET.update(WARN_SWELL_S="long")                                                          # unreadable: the default, and one line says so
_c = type("C", (logging.Handler,), {"lines": [], "emit": lambda self, r: self.lines.append(r.getMessage())})()
logging.getLogger("planetai.warn").addHandler(_c)
assert cw.day_values(cur, "swell", "forecast-marine", [d9], TZ, get=get) == {d9: (3.4, 3)}
assert sum("WARN_SWELL_S" in m for m in _c.lines) == 1, _c.lines
logging.getLogger("planetai.warn").removeHandler(_c)
SET.clear()
# an hour of 12.0 s counts: the period is "at or above"
n, cur = node(step("forecast-marine", 11, 2.7, 12.0))
assert cw.day_values(cur, "swell", "forecast-marine", [d9], TZ, get=get) == {d9: (2.7, 11)}
print("ok  swell day values")

# nothing on the node measures the sea
for h in ("swell", "rain", "nonsense"):
    assert cw.outcome(cur, h, d9, TZ) is None
n, cur = node(rows)
assert cw.outcome(cur, "swell", d9, TZ) is None
print("ok  swell has no outcome")
