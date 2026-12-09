"""Today's hours on a real database: app/tgday.py's reads against init.sql's tables.

The measured hours are the outdoor public stations' (an indoor sensor, a private channel and a child that does not sign
never move them), the forecast hours are the node's own point (a neighbouring cell never counts), and every list has
48 slots from local midnight. Needs a Postgres with init.sql applied, at RHO_PG_URL (CI's lint job starts one);
without it the suite skips. One transaction, rolled back: nothing stays.
Run: RHO_PG_URL=postgresql://planetai:x@127.0.0.1:5432/planetai PYTHONPATH=app PACKS_DIR=packs python3 tests/test_tgday_pg.py
"""
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

url = os.getenv("RHO_PG_URL")
if not url:
    print("  - today's hours on a real database skipped (set RHO_PG_URL to a Postgres with init.sql applied)")
    sys.exit(0)
os.environ.setdefault("DATABASE_URL", url)
import psycopg  # noqa: E402
from psycopg.rows import dict_row  # noqa: E402
import settings  # noqa: E402
settings._cache = {"at": time.time() + 1e9, "rows": {}}
import tgday  # noqa: E402

WITA = ZoneInfo("Asia/Makassar")
START = datetime(2026, 12, 1, 0, 0, tzinfo=WITA)
NOW = START + timedelta(hours=9, minutes=30)
at = lambda h, m=0: START + timedelta(hours=h, minutes=m)  # noqa: E731

# the frame: local midnight and now as hours since it
assert tgday.frame(datetime(2026, 12, 9, 1, 30, tzinfo=timezone.utc), WITA) == (datetime(2026, 12, 9, 0, 0, tzinfo=WITA), 9.5)
assert tgday.N == 48

con = psycopg.connect(url, row_factory=dict_row)
cur = con.cursor()
for sid, src, kind, indoor in (("t-out", "t-src", "sensor", False), ("t-out2", "t-src", "sensor", False),
                               ("t-in", "t-src", "sensor", True), ("t-priv", "t-privsrc", "sensor", False),
                               ("child-x/a", "child", "child", False), ("forecast-om", "forecast-om", "model", False),
                               ("forecast-om-8a1", "forecast-om", "model", False), ("forecast-cams", "forecast-cams", "model", False),
                               ("marine-point", "open-meteo-marine", "model", False), ("firms-fires", "firms", "model", False)):
    cur.execute("INSERT INTO sensors (sensor_id, source, name, kind, indoor) VALUES (%s, %s, %s, %s, %s)",
                (sid, src, sid, kind, indoor))
cur.execute("INSERT INTO channel_roles (source, metric, role, declared_by) VALUES ('t-privsrc', 'pm25', 'private', 'test')")
rows = [("t-out", "pm25", at(1), 12.0), ("t-out", "pm25", at(2), 14.0), ("t-out2", "pm25", at(2), 18.0),
        ("t-in", "pm25", at(1), 900.0), ("t-priv", "pm25", at(1), 900.0), ("child-x/a", "pm25", at(1), 900.0),
        ("t-out", "pm25", at(10), 77.0),                                   # after now: not measured yet
        ("forecast-om", "fc_temp", at(10), 30.0), ("forecast-om", "fc_temp", at(10, 30), 31.0),
        ("forecast-om-8a1", "fc_temp", at(10), 99.0), ("forecast-om", "fc_temp", at(30), 27.0),
        ("forecast-om", "fc_temp", at(48), 55.0),                          # the day after tomorrow: outside the 48
        ("marine-point", "swell_height_m", at(3), 0.8),
        ("firms-fires", "fires_local_24h", NOW - timedelta(hours=2), 2.0),
        ("firms-fires", "fires_local_24h", NOW - timedelta(hours=1), 3.0),
        ("firms-fires", "fires_nearest_km", NOW - timedelta(days=3), 14.0)]   # too old
for sid, m, ts, v in rows:
    cur.execute("INSERT INTO readings (ts, sensor_id, metric, value) VALUES (%s, %s, %s, %s)", (ts, sid, m, v))

pm = tgday.measured(cur, "pm25", START, NOW)
assert len(pm) == 48, len(pm)
assert pm[1] == 12.0, f"indoor, private and an unsigned child stay out: {pm[1]}"
assert pm[2] == 16.0, f"the median of the outdoor stations: {pm[2]}"
assert all(v is None for i, v in enumerate(pm) if i not in (1, 2)), pm
print("ok  measured: outdoor and public only, a median per hour, nothing after now")

fc = tgday.ahead(cur, "forecast-om", "fc_temp", START)
assert len(fc) == 48 and fc[10] == 30.5 and fc[30] == 27.0, fc
assert 99.0 not in fc and 55.0 not in fc, "a neighbouring cell and the third day stay out"
print("ok  ahead: the node's own point, hourly, 48 slots")

cur.execute("INSERT INTO readings (ts, sensor_id, metric, value) VALUES (%s, 'child-x/a', 'swell_height_m', 9.0)", (at(3),))
sw = tgday.recorded(cur, "swell_height_m", START, NOW)
assert sw[3] == 0.8 and len(sw) == 48, sw
print("ok  recorded: a public model point's past hours, a child's never")

assert tgday.fresh(cur, "forecast-om", NOW), "a point with no issue time is taken as it is"
cur.execute("INSERT INTO readings (ts, sensor_id, metric, value) VALUES (%s, 'forecast-om', 'fc_lead_hours', 50)", (at(10),))
assert not tgday.fresh(cur, "forecast-om", NOW), "issued 40 hours before now: stale"
cur.execute("INSERT INTO readings (ts, sensor_id, metric, value) VALUES (%s, 'forecast-om', 'fc_lead_hours', 3)", (at(12),))
assert tgday.fresh(cur, "forecast-om", NOW), "a newer issue makes it current"
print("ok  fresh: a forecast issued more than 26 hours ago is not shown")

got = tgday.latest(cur, "firms-fires", ["fires_local_24h", "fires_nearest_km"], NOW)
assert got == {"fires_local_24h": 3.0}, got
print("ok  latest: the newest value of each, a day and a bit back")

cur.execute("INSERT INTO readings (ts, sensor_id, metric, value) VALUES (%s, 'forecast-cams', 'fc_pm25', 21.7)", (at(23),))
os.environ["NODE_TZ"] = "Asia/Makassar"
for sid, v in (("t-out", 15.0), ("t-out2", 17.0)):   # the stations this hour: Air's figure now
    cur.execute("INSERT INTO readings (ts, sensor_id, metric, value) VALUES (%s, %s, 'pm25', %s)", (at(9, 10), sid, v))
fig = tgday.figures(cur, ["air", "fire", "weekly", "surf"], "en", NOW)
assert set(fig["figures"]) == {"air", "fire"}, fig["figures"].keys()
assert fig["figures"]["air"]["head"] == "16\u00a0µg/m³" and fig["figures"]["air"]["bars"][23] == 21.7, fig["figures"]["air"]
assert fig["figures"]["fire"]["head"] == "3 fires", fig["figures"]["fire"]
assert fig["sources"] == [tgday.CREDIT["forecast-cams"]] and "Open-Meteo" in fig["sources"][0], fig["sources"]
assert fig["hours"] == {"start": START.isoformat(), "now": 9.5}, fig["hours"]
cur.execute("INSERT INTO readings (ts, sensor_id, metric, value) VALUES (%s, 'forecast-cams', 'fc_uv', 9)", (at(12),))
assert tgday.CREDIT["forecast-cams"] in tgday.figures(cur, ["heat"], "en", NOW)["sources"], "the UV is credited"
real = tgday.air
tgday.air = lambda *a: 1 / 0  # noqa: E731 — one builder failing
try:
    fig = tgday.figures(cur, ["air", "fire"], "en", NOW)
finally:
    tgday.air = real
assert set(fig["figures"]) == {"fire"}, "one row failing leaves the others"
assert tgday.figures(cur, ["rain", "heat"], "en", NOW)["figures"].get("rain") is None, "no forecast rain, no rain row"
print("ok  figures: only the picked feeds that have one, credits only for what was used")

con.rollback()
con.close()
